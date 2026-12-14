package aibridge;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.Point;
import java.awt.RenderingHints;
import java.awt.event.MouseEvent;
import java.awt.event.MouseListener;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import javax.swing.SwingUtilities;

import VASSAL.build.GameModule;
import VASSAL.build.module.map.Drawable;
import VASSAL.counters.GamePiece;
import VASSAL.counters.PieceFinder;

/**
 * Left-click one of your activated units and the hexes it may move to are circled on the
 * map: blue for normal movement (9.2), light blue for hexes it can reach only by strategic
 * movement along roads (9.3). The sidecar works the hexes out with the same rules as the move
 * checker (GET /reach). The circles go away on a click elsewhere, a drag, or a toolbar button.
 */
public final class AiReach implements Drawable, MouseListener {
  private static final Map<String, AiReach> byMap = new HashMap<>();
  private static final Color NORMAL_FILL = new Color(30, 100, 255, 85);
  private static final Color NORMAL_EDGE = new Color(20, 70, 230, 230);
  private static final Color STRAT_FILL = new Color(110, 200, 255, 85);
  private static final Color STRAT_EDGE = new Color(60, 165, 235, 230);
  private static final Color START_EDGE = new Color(20, 70, 230, 255);

  private final VASSAL.build.module.Map map;
  private volatile List<int[]> normal = new ArrayList<>();
  private volatile List<int[]> strategic = new ArrayList<>();
  private volatile int[] start;
  private volatile int radius = 20;
  private volatile long token;
  private Point pressAt;

  private AiReach(VASSAL.build.module.Map map) {
    this.map = map;
  }

  static void installAll() {
    final GameModule gm = GameModule.getGameModule();
    if (gm == null) return;
    for (final VASSAL.build.module.Map m
        : gm.getAllDescendantComponentsOf(VASSAL.build.module.Map.class)) {
      if (byMap.containsKey(m.getMapName())) continue;
      final AiReach r = new AiReach(m);
      m.addDrawComponent(r);
      m.addLocalMouseListener(r);
      byMap.put(m.getMapName(), r);
    }
  }

  /** Remove every circle (a toolbar button was pressed, the game moved on). */
  static void clearAll() {
    for (final AiReach r : byMap.values()) r.clear();
  }

  private void clear() {
    token++;
    if (normal.isEmpty() && strategic.isEmpty() && start == null) return;
    normal = new ArrayList<>();
    strategic = new ArrayList<>();
    start = null;
    SwingUtilities.invokeLater(map::repaint);
  }

  // ------------------------------------------------------------------ mouse
  @Override public void mousePressed(MouseEvent e) {
    if (SwingUtilities.isLeftMouseButton(e)) pressAt = e.getPoint();
  }

  @Override public void mouseReleased(MouseEvent e) {
    if (!SwingUtilities.isLeftMouseButton(e)) return;
    final Point p = e.getPoint();
    final boolean dragged = pressAt != null && pressAt.distance(p) > 6;
    pressAt = null;
    if (dragged) {          // a move: the old circles are out of date
      clear();
      return;
    }
    GamePiece hit = map.findPiece(p, PieceFinder.PIECE_IN_STACK);
    if (hit == null) hit = map.findPiece(p, PieceFinder.MOVABLE);
    if (hit == null || hit.getPosition() == null) {
      clear();
      return;
    }
    final Point pos = hit.getPosition();
    final String name = hit.getName();
    final long mine = ++token;
    new Thread(() -> ask(mine, pos, name), "ai-reach").start();
  }

  @Override public void mouseClicked(MouseEvent e) { }
  @Override public void mouseEntered(MouseEvent e) { }
  @Override public void mouseExited(MouseEvent e) { }

  private void ask(long mine, Point pos, String name) {
    try {
      final String url = "/reach?map=" + URLEncoder.encode(map.getMapName(), StandardCharsets.UTF_8)
          + "&x=" + pos.x + "&y=" + pos.y
          + "&name=" + URLEncoder.encode(name == null ? "" : name, StandardCharsets.UTF_8);
      final Object res = AiClient.getJson(url, 5000);
      if (mine != token || !(res instanceof Map)) return;
      final Map<?, ?> r = (Map<?, ?>) res;
      final List<int[]> n = points(r.get("normal"));
      final List<int[]> s = points(r.get("strategic"));
      final Object st = r.get("start");
      final int[] home = st instanceof Map ? point((Map<?, ?>) st) : null;
      final Object rad = r.get("radius");
      SwingUtilities.invokeLater(() -> {
        if (mine != token) return;
        normal = n;
        strategic = s;
        start = (n.isEmpty() && s.isEmpty()) ? null : home;
        if (rad instanceof Number) radius = Math.max(6, ((Number) rad).intValue());
        map.repaint();
      });
    }
    catch (final Exception ex) {
      // no sidecar, or it is busy: no circles this time
    }
  }

  private static List<int[]> points(Object o) {
    final List<int[]> out = new ArrayList<>();
    if (o instanceof List) {
      for (final Object e : (List<?>) o) {
        if (e instanceof Map) {
          final int[] p = point((Map<?, ?>) e);
          if (p != null) out.add(p);
        }
      }
    }
    return out;
  }

  private static int[] point(Map<?, ?> m) {
    final Object x = m.get("x");
    final Object y = m.get("y");
    if (!(x instanceof Number) || !(y instanceof Number)) return null;
    return new int[]{((Number) x).intValue(), ((Number) y).intValue()};
  }

  // ------------------------------------------------------------------ drawing
  @Override
  public void draw(Graphics g, VASSAL.build.module.Map m) {
    final List<int[]> n = normal;
    final List<int[]> s = strategic;
    if (n.isEmpty() && s.isEmpty()) return;
    final Graphics2D g2 = (Graphics2D) g.create();
    try {
      g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
      final double osScale = g2.getDeviceConfiguration().getDefaultTransform().getScaleX();
      final double zoom = m.getZoom() * osScale;
      final int r = (int) Math.round(radius * zoom);
      g2.setStroke(new BasicStroke((float) Math.max(1.5, 2.5 * zoom)));
      ring(g2, s, zoom, r, STRAT_FILL, STRAT_EDGE);
      ring(g2, n, zoom, r, NORMAL_FILL, NORMAL_EDGE);
      final int[] home = start;
      if (home != null) {              // where the unit started this activation
        g2.setColor(START_EDGE);
        g2.setStroke(new BasicStroke((float) Math.max(2, 4 * zoom), BasicStroke.CAP_ROUND,
            BasicStroke.JOIN_ROUND, 1f, new float[]{(float) (6 * zoom), (float) (5 * zoom)}, 0f));
        final int x = (int) Math.round(home[0] * zoom);
        final int y = (int) Math.round(home[1] * zoom);
        final int rr = (int) Math.round(r * 1.35);
        g2.drawOval(x - rr, y - rr, 2 * rr, 2 * rr);
      }
    }
    finally {
      g2.dispose();
    }
  }

  private static void ring(Graphics2D g2, List<int[]> pts, double zoom, int r, Color fill, Color edge) {
    for (final int[] p : pts) {
      final int x = (int) Math.round(p[0] * zoom);
      final int y = (int) Math.round(p[1] * zoom);
      g2.setColor(fill);
      g2.fillOval(x - r, y - r, 2 * r, 2 * r);
      g2.setColor(edge);
      g2.drawOval(x - r, y - r, 2 * r, 2 * r);
    }
  }

  @Override
  public boolean drawAboveCounters() {
    return true;
  }
}
