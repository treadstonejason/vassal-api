package aibridge;

import java.awt.Color;
import java.awt.Font;
import java.util.List;
import java.util.Map;

import javax.swing.BorderFactory;
import javax.swing.JLabel;
import javax.swing.SwingUtilities;

/**
 * The victory point counter on the toolbar: the Axis points as they stand and how many the Axis
 * needs (only the Axis earns points, 16.1). The sidecar counts them after every change of the
 * board; point at the counter to see what they are made of. When a city changes hands it says so
 * in red for a minute and a half.
 */
final class AiPoints {
  private static final int EVERY_MS = 1000;

  /** Did the sidecar answer the last time it was asked? */
  static volatile boolean alive;

  private AiPoints() {}

  static JLabel label() {
    final JLabel l = new JLabel("Axis VP -");
    l.setFont(l.getFont().deriveFont(Font.BOLD));
    l.setBorder(BorderFactory.createEmptyBorder(0, 8, 0, 8));
    l.setToolTipText("Axis victory points, as soon as the AI is running and a game is open");
    final Color usual = l.getForeground();
    final Thread t = new Thread(() -> {
      for (;;) {
        String text = "Axis VP -";
        String tip = "Axis victory points, as soon as the AI is running and a game is open";
        boolean won = false;
        String news = "";
        String watch = "";
        boolean answered = false;
        try {
          final Object o = AiClient.getJson("/vp", 900);
          answered = true;
          if (o instanceof Map && ((Map<?, ?>) o).get("watch") != null) watch = String.valueOf(((Map<?, ?>) o).get("watch"));
          if (o instanceof Map && ((Map<?, ?>) o).get("total") instanceof Number) {
            final Map<?, ?> m = (Map<?, ?>) o;
            final int total = ((Number) m.get("total")).intValue();
            final int target = ((Number) m.get("target")).intValue();
            won = total >= target;
            text = "Axis VP " + total + " / " + target;
            if (m.get("news") != null) news = "   " + m.get("news") + "!";
            final StringBuilder sb = new StringBuilder("<html><b>Axis points if the game ended now</b>");
            if (m.get("lines") instanceof List) {
              for (final Object line : (List<?>) m.get("lines")) {
                sb.append("<br>").append(String.valueOf(line).replace("&", "&amp;").replace("<", "&lt;"));
              }
            }
            sb.append("<br>The Axis needs ").append(target).append(" to win; otherwise the Soviets win.</html>");
            tip = sb.toString();
          }
        }
        catch (final Exception ex) {
          // the sidecar is not running (yet): keep the dash
        }
        alive = answered;
        final String watched = watch;
        final String shown = text + news;
        final boolean fresh = !news.isEmpty();
        final String hint = tip;
        final boolean enough = won;
        SwingUtilities.invokeLater(() -> {
          if (!shown.equals(l.getText())) l.setText(shown);
          AiButtons.watching(watched);
          if (!hint.equals(l.getToolTipText())) l.setToolTipText(hint);
          l.setForeground(fresh ? new Color(190, 0, 0) : enough ? new Color(0, 120, 0) : usual);
        });
        try {
          Thread.sleep(EVERY_MS);
        }
        catch (final InterruptedException ex) {
          return;
        }
      }
    }, "ai-points");
    t.setDaemon(true);
    t.start();
    return l;
  }
}
