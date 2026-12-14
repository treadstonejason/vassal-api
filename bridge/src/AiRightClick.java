package aibridge;

import java.awt.Point;
import java.awt.event.MouseEvent;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import javax.swing.JMenu;
import javax.swing.JMenuItem;
import javax.swing.JPopupMenu;
import javax.swing.SwingUtilities;
import javax.swing.event.PopupMenuEvent;
import javax.swing.event.PopupMenuListener;

import VASSAL.build.GameModule;
import VASSAL.build.module.map.MenuDisplayer;
import VASSAL.counters.EventFilter;
import VASSAL.counters.GamePiece;
import VASSAL.counters.KeyBuffer;
import VASSAL.counters.Properties;

/**
 * The AI's combat commands live in VASSAL's own right-click menu of a unit - no second menu.
 *
 * This takes the place of each map's MenuDisplayer. The menu is VASSAL's usual one (with the
 * unit's own commands, among them "Mark attacked" / "Clear attacked" from the Attacked badge
 * layer), and below a separator the AI adds, once the sidecar has answered:
 *   - on an enemy unit: "Attack with marked units ..." (your units wearing the Attacked badge
 *     that have not attacked yet), and the other legal attacks on that unit;
 *   - on your own unit: advance after combat (10.7) and taking a pending step loss (10.5).
 * The sidecar is asked off the event thread (it reads the board back through this plugin, so
 * waiting for it here would freeze VASSAL); the menu opens at once and fills in a moment later.
 */
public final class AiRightClick extends MenuDisplayer {
  static volatile int armedCount;
  private static final Map<String, AiRightClick> byMap = new java.util.HashMap<>();
  private static final int MAX_LISTED = 10;

  static void installAll() {
    final GameModule gm = GameModule.getGameModule();
    if (gm == null) return;
    int n = 0;
    for (final VASSAL.build.module.Map m
        : gm.getAllDescendantComponentsOf(VASSAL.build.module.Map.class)) {
      if (byMap.containsKey(m.getMapName())) continue;
      for (final MenuDisplayer old : m.getComponentsOf(MenuDisplayer.class)) {
        m.removeLocalMouseListener(old);
      }
      final AiRightClick menu = new AiRightClick();
      menu.addTo(m);
      byMap.put(m.getMapName(), menu);
      n++;
    }
    armedCount = byMap.size();
    gm.warn("AI: attack commands added to the right-click menu on " + armedCount + " map(s)");
  }

  @Override
  protected void maybePopup(MouseEvent e, boolean specialLaunchAllowed) {
    if (!e.isPopupTrigger()) {
      super.maybePopup(e, specialLaunchAllowed);      // action buttons and the like
      return;
    }
    final GamePiece p = map.findPiece(e.getPoint(), targetSelector);
    if (p == null) return;
    final EventFilter filter = (EventFilter) p.getProperty(Properties.SELECT_EVENT_FILTER);
    if (filter != null && filter.rejectEvent(e)) return;

    JPopupMenu popup = createPopup(p, true);
    if (popup == null) popup = new JPopupMenu();
    final JPopupMenu menu = popup;
    final JMenuItem waiting = new JMenuItem("AI: checking attacks...");
    waiting.setEnabled(false);
    if (menu.getComponentCount() > 0) menu.addSeparator();
    menu.add(waiting);
    menu.addPopupMenuListener(new PopupMenuListener() {
      @Override public void popupMenuCanceled(PopupMenuEvent evt) { map.repaint(); }
      @Override public void popupMenuWillBecomeInvisible(PopupMenuEvent evt) { map.repaint(); }
      @Override public void popupMenuWillBecomeVisible(PopupMenuEvent evt) { }
    });
    final Point pt = map.mapToComponent(e.getPoint());
    if (map.getView().isShowing()) {
      KeyBuffer.getBuffer().setClickPoint(e.getPoint());
      menu.show(map.getView(), pt.x, pt.y);
    }
    e.consume();

    final Point pos = p.getPosition();
    final String mapName = map.getMapName();
    new Thread(() -> fill(menu, waiting, pos, mapName), "ai-menu").start();
  }

  /** Ask the sidecar what this unit can do, then add it to the open menu. */
  private void fill(JPopupMenu menu, JMenuItem waiting, Point pos, String mapName) {
    final List<JMenuItem> items = new ArrayList<>();
    try {
      final String side = AiClient.humanSide();
      final String url = "/attacks?side=" + URLEncoder.encode(side, StandardCharsets.UTF_8)
          + "&map=" + URLEncoder.encode(mapName, StandardCharsets.UTF_8)
          + "&x=" + pos.x + "&y=" + pos.y;
      final Object res = AiClient.getJson(url, 8000);
      if (res instanceof Map) items.addAll(itemsFor((Map<?, ?>) res));
    }
    catch (final java.net.SocketTimeoutException ex) {
      items.add(disabled("AI: busy - right-click again in a moment"));
    }
    catch (final Exception ex) {
      // no sidecar running: VASSAL's own menu is all there is
    }
    SwingUtilities.invokeLater(() -> {
      menu.remove(waiting);
      final int n = menu.getComponentCount();
      if (items.isEmpty() && n > 0 && menu.getComponent(n - 1) instanceof JPopupMenu.Separator) {
        menu.remove(n - 1);
      }
      for (final JMenuItem it : items) menu.add(it);
      if (menu.isVisible()) {
        menu.pack();
        menu.revalidate();
        menu.repaint();
      }
    });
  }

  private List<JMenuItem> itemsFor(Map<?, ?> r) {
    final List<JMenuItem> out = new ArrayList<>();
    final Object hex = r.get("hex");
    if (Boolean.TRUE.equals(r.get("own"))) {
      final Object adv2 = r.get("advanceOptions");
      if (adv2 instanceof List) {
        for (final Object hx : (List<?>) adv2) {
          out.add(action("Advance on to " + hx + " (second hex, 10.7)", "Advance",
              pick("advance_pick", r, String.valueOf(hx))));
        }
      }
      if (r.get("advanceTo") != null) {
        out.add(action("Advance into " + r.get("advanceTo") + " (10.7)", "Advance",
            pick("advance_pick", r, null)));
      }
      final Object takeLoss = r.get("takeLoss");
      final int losses = takeLoss instanceof Number ? ((Number) takeLoss).intValue() : 0;
      if (losses > 0) {
        out.add(action("Take step loss (" + losses + " pending, 10.5)", "Step loss",
            pick("step_loss_pick", r, null)));
      }
      return out;
    }
    // an enemy unit (or an empty hex): the attacks on it
    final Object marked = r.get("marked");
    if (marked instanceof Map) {
      out.add(attackItem("Attack with marked units: ", (Map<?, ?>) marked));
    }
    else {
      final String why = str(r.get("markedNote"));
      if (!why.isEmpty()) out.add(disabled("Marked units: " + why));
    }
    final List<Map<?, ?>> attacks = new ArrayList<>();
    if (r.get("attacks") instanceof List) {
      for (final Object o : (List<?>) r.get("attacks")) {
        if (o instanceof Map) attacks.add((Map<?, ?>) o);
      }
    }
    if (!attacks.isEmpty()) {
      final JMenu more = new JMenu(marked instanceof Map
          ? "Other attacks on " + hex + " (" + attacks.size() + ")"
          : "Attacks on " + hex + " (" + attacks.size() + ")");
      int k = 0;
      for (final Map<?, ?> a : attacks) {
        if (k++ >= MAX_LISTED * 3) break;
        more.add(attackItem("Attack with ", a));
      }
      if (marked instanceof Map || attacks.size() > MAX_LISTED) {
        out.add(more);
      }
      else {
        for (final Map<?, ?> a : attacks) out.add(attackItem("Attack with ", a));
      }
    }
    if (out.isEmpty()) {
      final String note = str(r.get("note"));
      if (!note.isEmpty()) out.add(disabled("AI: " + note));
    }
    return out;
  }

  private JMenuItem attackItem(String prefix, Map<?, ?> a) {
    final Object labels = a.get("labels");
    final String who = labels instanceof List ? String.join(", ", strs((List<?>) labels)) : str(labels);
    final String text = prefix + who + "  (" + num(a.get("attack_total")) + " vs "
        + num(a.get("defense_total")) + ", " + str(a.get("column")) + ")";
    return action(text, "Attack", a);
  }

  private static Map<String, Object> pick(String type, Map<?, ?> r, String to) {
    final Map<String, Object> body = new LinkedHashMap<>();
    body.put("type", type);
    if (to != null) body.put("to", to);
    body.put("unit", str(r.get("unit")));
    body.put("name", str(r.get("piece")));
    body.put("hex", str(r.get("hex")));
    return body;
  }

  private static JMenuItem action(String text, String what, Map<?, ?> act) {
    final JMenuItem item = new JMenuItem(text);
    item.addActionListener(ev -> new Thread(() -> {
      try {
        final Map<String, Object> req = new LinkedHashMap<>();
        req.put("action", act);
        warn(what + ": " + AiClient.postJson("/act", Json.write(req)));
      }
      catch (final Exception ex) {
        warn(what + " failed: " + ex.getMessage());
      }
    }, "ai-act").start());
    return item;
  }

  private static JMenuItem disabled(String text) {
    final JMenuItem item = new JMenuItem(text);
    item.setEnabled(false);
    return item;
  }

  private static List<String> strs(List<?> l) {
    final List<String> out = new ArrayList<>();
    for (final Object o : l) out.add(str(o));
    return out;
  }

  private static String str(Object o) {
    return o == null ? "" : String.valueOf(o);
  }

  private static String num(Object o) {
    if (o instanceof Number) {
      final double d = ((Number) o).doubleValue();
      return d == Math.rint(d) ? String.valueOf((long) d) : String.valueOf(d);
    }
    return str(o);
  }

  /** Test hook: open the menu as if this map position had been right-clicked. */
  static void debugClick(String mapName, Point p) {
    final AiRightClick menu = byMap.get(mapName);
    if (menu == null) {
      warn("AI: no menu on map " + mapName);
      return;
    }
    SwingUtilities.invokeLater(() -> {
      menu.map.centerAt(p);
      final MouseEvent e = new MouseEvent(menu.map.getView(), MouseEvent.MOUSE_RELEASED,
          System.currentTimeMillis(), 0, p.x, p.y, 1, true, MouseEvent.BUTTON3);
      menu.maybePopup(e, true);
    });
  }

  private static void warn(String text) {
    final GameModule gm = GameModule.getGameModule();
    if (gm != null) gm.warn(text);
  }
}
