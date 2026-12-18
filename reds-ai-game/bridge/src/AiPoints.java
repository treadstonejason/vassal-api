package aibridge;

import java.awt.Color;
import java.awt.Font;
import java.util.List;
import java.util.Map;

import javax.swing.BorderFactory;
import javax.swing.JLabel;
import javax.swing.SwingUtilities;

/**
 * The status on the toolbar: turn, resources, the Allied withdrawal and Poland, as the C++
 * general sees the game (GET /status from the sidecar: {"text", "lines", "news", "watch",
 * "over"}). Point at it for the details. News (a resource city changing hands, a victory) shows
 * in red for a while.
 */
final class AiPoints {
  private static final int EVERY_MS = 1000;
  private static final String IDLE = "Reds AI -";
  private static final String IDLE_TIP = "The game as the AI sees it, as soon as the AI is running and a game is open";

  /** Did the sidecar answer the last time it was asked? */
  static volatile boolean alive;

  private AiPoints() {}

  static JLabel label() {
    final JLabel l = new JLabel(IDLE);
    l.setFont(l.getFont().deriveFont(Font.BOLD));
    l.setBorder(BorderFactory.createEmptyBorder(0, 8, 0, 8));
    l.setToolTipText(IDLE_TIP);
    final Color usual = l.getForeground();
    final Thread t = new Thread(() -> {
      for (;;) {
        String text = IDLE;
        String tip = IDLE_TIP;
        String news = "";
        String watch = "";
        boolean over = false;
        boolean answered = false;
        try {
          final Object o = AiClient.getJson("/status", 900);
          answered = true;
          if (o instanceof Map) {
            final Map<?, ?> m = (Map<?, ?>) o;
            if (m.get("watch") != null) watch = String.valueOf(m.get("watch"));
            if (m.get("text") != null) text = String.valueOf(m.get("text"));
            if (m.get("news") != null && !String.valueOf(m.get("news")).isEmpty()) news = "   " + m.get("news");
            over = Boolean.TRUE.equals(m.get("over"));
            if (m.get("lines") instanceof List) {
              final StringBuilder sb = new StringBuilder("<html>");
              boolean first = true;
              for (final Object line : (List<?>) m.get("lines")) {
                if (!first) sb.append("<br>");
                sb.append(String.valueOf(line).replace("&", "&amp;").replace("<", "&lt;"));
                first = false;
              }
              tip = sb.append("</html>").toString();
            }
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
        final boolean done = over;
        SwingUtilities.invokeLater(() -> {
          if (!shown.equals(l.getText())) l.setText(shown);
          AiButtons.watching(watched);
          if (!hint.equals(l.getToolTipText())) l.setToolTipText(hint);
          l.setForeground(fresh ? new Color(190, 0, 0) : done ? new Color(0, 120, 0) : usual);
        });
        try {
          Thread.sleep(EVERY_MS);
        }
        catch (final InterruptedException ex) {
          return;
        }
      }
    }, "ai-status");
    t.setDaemon(true);
    t.start();
    return l;
  }
}
