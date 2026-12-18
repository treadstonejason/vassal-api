package aibridge;

import java.awt.BasicStroke;
import java.awt.Color;
import java.awt.Graphics;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.util.HashMap;
import java.util.Map;

import VASSAL.build.GameModule;
import VASSAL.build.module.map.Drawable;
import VASSAL.build.module.properties.MutableProperty;

/**
 * A faint red cross over every hex already attacked in this combat segment: rule 10.1 lets a
 * hex be attacked only once per segment. The sidecar keeps the list in the global property
 * AiAttackedHexes ("x,y;x,y" map points) and empties it when the next activation starts.
 */
public final class AiCross implements Drawable {
  static final String PROPERTY = "AiAttackedHexes";
  private static final Map<String, AiCross> byMap = new HashMap<>();
  private static final Color CROSS = new Color(200, 0, 0, 165);
  private static final Color HALO = new Color(255, 255, 255, 120);   // keeps it visible on red counters
  private static final int ARM = 26;              // half the cross, in map pixels

  static void installAll() {
    final GameModule gm = GameModule.getGameModule();
    if (gm == null) return;
    for (final VASSAL.build.module.Map m
        : gm.getAllDescendantComponentsOf(VASSAL.build.module.Map.class)) {
      if (!"Main Map".equals(m.getMapName()) || byMap.containsKey(m.getMapName())) continue;
      final AiCross c = new AiCross();
      m.addDrawComponent(c);
      byMap.put(m.getMapName(), c);
    }
  }

  @Override
  public void draw(Graphics g, VASSAL.build.module.Map map) {
    final GameModule gm = GameModule.getGameModule();
    if (gm == null) return;
    final MutableProperty mp = gm.getMutableProperty(PROPERTY);
    final String v = mp == null ? null : mp.getPropertyValue();
    if (v == null || v.isBlank()) return;
    final Graphics2D g2 = (Graphics2D) g.create();
    try {
      g2.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
      final double os = g2.getDeviceConfiguration().getDefaultTransform().getScaleX();
      final double zoom = map.getZoom() * os;
      final int a = (int) Math.round(ARM * zoom);
      final BasicStroke halo = new BasicStroke((float) Math.max(5, 10 * zoom), BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND);
      final BasicStroke line = new BasicStroke((float) Math.max(3, 6 * zoom), BasicStroke.CAP_ROUND, BasicStroke.JOIN_ROUND);
      for (final String pt : v.split(";")) {
        final String[] xy = pt.trim().split(",");
        if (xy.length != 2) continue;
        try {
          final int x = (int) Math.round(Double.parseDouble(xy[0]) * zoom);
          final int y = (int) Math.round(Double.parseDouble(xy[1]) * zoom);
          g2.setColor(HALO);
          g2.setStroke(halo);
          g2.drawLine(x - a, y - a, x + a, y + a);
          g2.drawLine(x - a, y + a, x + a, y - a);
          g2.setColor(CROSS);
          g2.setStroke(line);
          g2.drawLine(x - a, y - a, x + a, y + a);
          g2.drawLine(x - a, y + a, x + a, y - a);
        }
        catch (final NumberFormatException ignored) {
          // a bad entry: skip it
        }
      }
    }
    finally {
      g2.dispose();
    }
  }

  @Override
  public boolean drawAboveCounters() {
    return true;
  }
}
