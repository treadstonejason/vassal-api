package aibridge;

import java.awt.Point;
import java.awt.event.MouseEvent;
import java.awt.event.MouseListener;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import javax.swing.JMenuItem;
import javax.swing.JPopupMenu;

import VASSAL.build.GameModule;
import VASSAL.counters.GamePiece;
import VASSAL.counters.PieceFinder;

/**
 * Right-click fighting, in two stages.
 *
 *   1) right-click your own units -> Mark them as attackers (mark several, one at a time)
 *   2) right-click the enemy unit -> the menu lists the attack built from exactly those marks
 *
 * If nothing is marked, right-clicking an enemy unit lists every legal attack against it,
 * which is the quick way. Everything runs off the UI thread and the menu opens at the pointer.
 */
public final class AiRightClick implements MouseListener {
  private static long lastFire;
  static volatile int armedCount;
  private static final Map<String, AiRightClick> armedByMap = new java.util.HashMap<>();
  /** key -> {name, x, y} */
  private static final Map<String, Object[]> marks = new LinkedHashMap<>();

  private final VASSAL.build.module.Map map;

  private AiRightClick(VASSAL.build.module.Map map) {
    this.map = map;
  }

  static void installAll() {
    final GameModule gm = GameModule.getGameModule();
    if (gm == null) return;
    int n = 0;
    for (final VASSAL.build.module.Map m
        : gm.getAllDescendantComponentsOf(VASSAL.build.module.Map.class)) {
      final AiRightClick listener = new AiRightClick(m);
      m.addLocalMouseListenerFirst(listener);
      armedByMap.put(m.getMapName(), listener);
      n++;
    }
    armedCount = n;
    gm.warn("AI: right-click hook armed on " + n + " map(s)");
  }

  @Override public void mousePressed(MouseEvent e) { maybeAttack(e); }
  @Override public void mouseReleased(MouseEvent e) { }
  @Override public void mouseClicked(MouseEvent e) { }
  @Override public void mouseEntered(MouseEvent e) { }
  @Override public void mouseExited(MouseEvent e) { }

  private void maybeAttack(MouseEvent e) {
    if (e.getButton() != MouseEvent.BUTTON3) return;
    if (System.currentTimeMillis() - lastFire < 400) return;
    lastFire = System.currentTimeMillis();
    final Point mapPt = map.componentToMap(new Point(e.getX(), e.getY()));
    GamePiece hit = map.findPiece(new Point(mapPt), PieceFinder.MOVABLE);
    if (hit == null) hit = map.findPiece(new Point(e.getX(), e.getY()), PieceFinder.MOVABLE);
    if (hit == null) hit = map.findPiece(new Point(mapPt), PieceFinder.PIECE_IN_STACK);
    if (hit == null) hit = map.findPiece(new Point(e.getX(), e.getY()), PieceFinder.PIECE_IN_STACK);
    if (hit == null) {
      GameModule.getGameModule().warn("Right-click a unit counter.");
      return;
    }
    final String name = hit.getName();
    final Point pos = hit.getPosition();
    final String mapName = map.getMapName();
    final java.awt.Component src = e.getComponent();
    e.consume();
    new Thread(() -> resolve(name, pos, mapName, src), "ai-rightclick").start();
  }

  static void debugClick(String mapName, Point p) {
    final AiRightClick listener = armedByMap.get(mapName);
    if (listener == null) {
      GameModule.getGameModule().warn("AI: no listener for map " + mapName);
      return;
    }
    new Thread(() -> listener.showFor(p, mapName, listener.map.getView()), "ai-debug").start();
  }

  /** Debug path: behave as if the user right-clicked at this map position. */
  private void showFor(Point p, String mapName, java.awt.Component src) {
    String nm = "";
    for (final GamePiece gp : map.getPieces()) {
      final Point gpPos = gp.getPosition();
      if (Math.abs(gpPos.x - p.x) <= 2 && Math.abs(gpPos.y - p.y) <= 2) {
        nm = gp.getName();
        break;
      }
    }
    resolve(nm, p, mapName, src);
  }

  private static String key(String name, Point p) {
    return name + "#" + p.x + "," + p.y;
  }

  private void resolve(String name, Point pos, String mapName, java.awt.Component src) {
    try {
      final String side = AiClient.humanSide();
      final String url = "/attacks?side=" + URLEncoder.encode(side, StandardCharsets.UTF_8)
          + "&map=" + URLEncoder.encode(mapName, StandardCharsets.UTF_8)
          + "&x=" + pos.x + "&y=" + pos.y;
      final Object res = AiClient.getJson(url);
      if (!(res instanceof Map)) return;
      final Map<?, ?> r = (Map<?, ?>) res;
      final boolean own = Boolean.TRUE.equals(r.get("own"));
      final Object hex = r.get("hex");
      final String k = key(name, pos);
      if (own) {
        markMenu(name, pos, hex, mapName, r);
      } else {
        targetMenu(hex, pos, mapName, side, src);
      }
    } catch (final Exception ex) {
      warn("Right-click failed: " + ex.getMessage());
    }
  }

  /** Stage 1: marking a unit as an attacker. */
  private void markMenu(String name, Point pos, Object hex, String mapName, Map<?, ?> res) {
    javax.swing.SwingUtilities.invokeLater(() -> {
      final Point at = pointerIn(map.getView());
      final JPopupMenu menu = new JPopupMenu(name);
      final JMenuItem title = new JMenuItem("Your " + name + " at " + hex);
      title.setEnabled(false);
      menu.add(title);
      menu.addSeparator();
      final String k = key(name, pos);
      if (marks.containsKey(k)) {
        final JMenuItem un = new JMenuItem("Unmark " + name);
        un.addActionListener(ev -> { marks.remove(k); warn("Unmarked " + name + " (" + marks.size() + " marked)"); });
        menu.add(un);
      } else {
        final JMenuItem mark = new JMenuItem("Mark " + name + " as attacker");
        mark.addActionListener(ev -> {
          marks.put(k, new Object[]{name, pos.x, pos.y});
          warn("Marked " + name + " as attacker (" + marks.size() + " marked). Now right-click the enemy unit.");
        });
        menu.add(mark);
      }
      final Object advanceSecond = res.get("advanceOptions");
      if (advanceSecond instanceof List) {
        for (final Object hx : (List<?>) advanceSecond) {
          final JMenuItem adv2 = new JMenuItem("Advance on to " + hx + " (second hex, 10.7)");
          adv2.addActionListener(ev -> new Thread(() -> {
            final Map<String, Object> body = new LinkedHashMap<>();
            body.put("type", "advance_pick");
            body.put("to", String.valueOf(hx));
            body.put("name", name);
            body.put("map", mapName);
            body.put("x", pos.x);
            body.put("y", pos.y);
            try {
              final Map<String, Object> req = new LinkedHashMap<>();
              req.put("action", body);
              warn("Advance: " + AiClient.postJson("/act", Json.write(req)));
            } catch (final Exception ex) {
              warn("Advance failed: " + ex.getMessage());
            }
          }, "ai-advance2").start());
          menu.add(adv2);
        }
      }
      final Object advanceTo = res.get("advanceTo");
      if (advanceTo != null) {
        final JMenuItem adv = new JMenuItem("Advance into " + advanceTo + " (10.7)");
        adv.addActionListener(ev -> new Thread(() -> {
          final Map<String, Object> body = new LinkedHashMap<>();
          body.put("type", "advance_pick");
          body.put("name", name);
          body.put("map", mapName);
          body.put("x", pos.x);
          body.put("y", pos.y);
          try {
            final Map<String, Object> req = new LinkedHashMap<>();
            req.put("action", body);
            warn("Advance: " + AiClient.postJson("/act", Json.write(req)));
          } catch (final Exception ex) {
            warn("Advance failed: " + ex.getMessage());
          }
        }, "ai-advance").start());
        menu.add(adv);
      }
      final Object takeLoss = res.get("takeLoss");
      final int losses = takeLoss instanceof Number ? ((Number) takeLoss).intValue() : 0;
      if (losses > 0) {
        final JMenuItem loss = new JMenuItem("Take step loss (" + losses + " pending, 10.5)");
        loss.addActionListener(ev -> new Thread(() -> {
          final Map<String, Object> body = new LinkedHashMap<>();
          body.put("type", "step_loss_pick");
          body.put("name", name);
          body.put("map", mapName);
          body.put("x", pos.x);
          body.put("y", pos.y);
          try {
            final Map<String, Object> req = new LinkedHashMap<>();
            req.put("action", body);
            warn("Step loss: " + AiClient.postJson("/act", Json.write(req)));
          } catch (final Exception ex) {
            warn("Step loss failed: " + ex.getMessage());
          }
        }, "ai-loss").start());
        menu.add(loss);
      }
      if (!marks.isEmpty()) {
        final JMenuItem clear = new JMenuItem("Clear all marked attackers (" + marks.size() + ")");
        clear.addActionListener(ev -> { marks.clear(); warn("Cleared marked attackers"); });
        menu.add(clear);
        final JMenuItem go = new JMenuItem("Attackers marked: " + markNames());
        go.setEnabled(false);
        menu.add(go);
      }
      menu.show(map.getView(), at.x, at.y);
    });
  }

  /** Stage 2: right-click an enemy unit - attack it with the marked units, or with anyone legal. */
  private void targetMenu(Object hex, Point pos, String mapName, String side, java.awt.Component src) {
    try {
      final List<String> rows = new ArrayList<>();
      final List<Object> acts = new ArrayList<>();
      if (!marks.isEmpty()) {
        final List<Object> marked = new ArrayList<>();
        for (final Object[] m : marks.values()) {
          final Map<String, Object> d = new LinkedHashMap<>();
          d.put("name", m[0]);
          d.put("x", m[1]);
          d.put("y", m[2]);
          marked.add(d);
        }
        final Map<String, Object> body = new LinkedHashMap<>();
        body.put("side", side);
        body.put("map", mapName);
        body.put("x", pos.x);
        body.put("y", pos.y);
        body.put("marks", marked);
        final Object res = AiClient.postJson("/attack-targets", Json.write(body));
        if (res instanceof Map) {
          final Map<?, ?> r = (Map<?, ?>) res;
          final String note = String.valueOf(r.get("note") == null ? "" : r.get("note"));
          if (r.get("options") instanceof List) {
            for (final Object o : (List<?>) r.get("options")) {
              if (!(o instanceof Map)) continue;
              final Map<?, ?> a = (Map<?, ?>) o;
              rows.add("Attack " + a.get("target") + " with " + a.get("labels") + "  " + a.get("column"));
              acts.add(a);
            }
          }
          if (rows.isEmpty()) {
            warn("Marked attackers cannot attack " + hex + ": " + note);
            return;
          }
        }
      } else {
        final String url = "/attacks?side=" + URLEncoder.encode(side, StandardCharsets.UTF_8)
            + "&map=" + URLEncoder.encode(mapName, StandardCharsets.UTF_8)
            + "&x=" + pos.x + "&y=" + pos.y;
        final Object res = AiClient.getJson(url);
        if (res instanceof Map && ((Map<?, ?>) res).get("attacks") instanceof List) {
          for (final Object o : (List<?>) ((Map<?, ?>) res).get("attacks")) {
            if (!(o instanceof Map)) continue;
            final Map<?, ?> a = (Map<?, ?>) o;
            rows.add("Attack " + a.get("target") + " with " + a.get("labels") + "  " + a.get("column"));
            acts.add(a);
          }
        }
        if (rows.isEmpty()) {
          warn("No legal attack against " + hex + " - mark your attackers first (right-click them).");
          return;
        }
      }
      final String title = marks.isEmpty() ? ("Attacks against " + hex)
          : ("Attack " + hex + " with " + markNames());
      warn(title + " (" + rows.size() + " option(s))");
      javax.swing.SwingUtilities.invokeLater(() -> {
        final Point at = pointerIn(map.getView());
        final JPopupMenu menu = new JPopupMenu(title);
        final JMenuItem t = new JMenuItem(title);
        t.setEnabled(false);
        menu.add(t);
        menu.addSeparator();
        for (int i = 0; i < rows.size(); i++) {
          final int idx = i;
          final JMenuItem item = new JMenuItem(rows.get(i));
          item.addActionListener(ev -> new Thread(() -> {
            final Map<String, Object> body = new LinkedHashMap<>();
            body.put("action", acts.get(idx));
            try {
              warn("Attack: " + AiClient.postJson("/act", Json.write(body)));
            } catch (final Exception ex) {
              warn("Attack failed: " + ex.getMessage());
            }
          }, "ai-attack").start());
          menu.add(item);
        }
        menu.show(map.getView(), at.x, at.y);
      });
    } catch (final Exception ex) {
      warn("Right-click attack failed: " + ex.getMessage());
    }
  }

  private static String markNames() {
    final StringBuilder sb = new StringBuilder();
    for (final Object[] m : marks.values()) {
      if (sb.length() > 0) sb.append(", ");
      sb.append(m[0]);
    }
    return sb.toString();
  }

  private Point pointerIn(java.awt.Component c) {
    try {
      final Point screen = java.awt.MouseInfo.getPointerInfo().getLocation();
      final Point in = new Point(screen);
      javax.swing.SwingUtilities.convertPointFromScreen(in, c);
      return in;
    } catch (final RuntimeException ex) {
      return new Point(100, 100);
    }
  }

  private static void warn(String text) {
    final GameModule gm = GameModule.getGameModule();
    if (gm != null) gm.warn(text);
  }
}
