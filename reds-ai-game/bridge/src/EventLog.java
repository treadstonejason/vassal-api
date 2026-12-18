package aibridge;

import java.awt.Component;
import java.awt.Container;
import java.util.ArrayList;
import java.util.List;
import javax.swing.JTextPane;
import javax.swing.Timer;
import javax.swing.text.Document;

import VASSAL.build.GameModule;
import VASSAL.build.module.Chatter;
import VASSAL.chat.ChatServerConnection;
import VASSAL.counters.GamePiece;
import VASSAL.counters.Stack;

/**
 * Collects the chat / move-report log line by line and keeps a revision number that goes up
 * whenever something happens in the game, so clients can long-poll for "what changed".
 */
final class EventLog {
  private static final int MAX_LINES = 20000;

  private final Object lock = new Object();
  private final List<String> lines = new ArrayList<>();
  private long firstIndex;          // global index of lines.get(0)
  private long revision;

  private JTextPane pane;
  private int consumed;
  private final StringBuilder partial = new StringBuilder();
  private long lastFingerprint;
  private long lastFingerprintAt;
  private Timer timer;

  void start() {
    try {
      GameModule.getGameModule().getServer().addPropertyChangeListener(
        ChatServerConnection.INCOMING_MSG, e -> bump());
    }
    catch (RuntimeException ignored) {
      // no server object; offline only
    }
    timer = new Timer(250, e -> poll());
    timer.start();
  }

  void stop() {
    if (timer != null) timer.stop();
  }

  void bump() {
    synchronized (lock) {
      revision++;
      lock.notifyAll();
    }
  }

  long revision() {
    synchronized (lock) {
      return revision;
    }
  }

  long nextIndex() {
    synchronized (lock) {
      return firstIndex + lines.size();
    }
  }

  /** Lines with global index >= since. */
  List<Object> since(long since, int max) {
    final List<Object> out = new ArrayList<>();
    synchronized (lock) {
      long i = Math.max(since, firstIndex);
      final long end = firstIndex + lines.size();
      for (; i < end && out.size() < max; i++) {
        final java.util.Map<String, Object> m = new java.util.LinkedHashMap<>();
        m.put("index", i);
        m.put("text", lines.get((int) (i - firstIndex)));
        out.add(m);
      }
    }
    return out;
  }

  /** Blocks until revision > sinceRevision or timeout. Returns the current revision. */
  long await(long sinceRevision, long timeoutMs) throws InterruptedException {
    final long deadline = System.currentTimeMillis() + timeoutMs;
    synchronized (lock) {
      while (revision <= sinceRevision) {
        final long left = deadline - System.currentTimeMillis();
        if (left <= 0) break;
        lock.wait(left);
      }
      return revision;
    }
  }

  // ---- runs on the event thread every 250 ms
  private void poll() {
    try {
      readChat();
      final long now = System.currentTimeMillis();
      if (now - lastFingerprintAt > 1000) {       // catch changes that write nothing to the chat log
        final boolean first = lastFingerprintAt == 0;
        lastFingerprintAt = now;
        final long fp = fingerprint();
        if (fp != lastFingerprint) {
          lastFingerprint = fp;
          if (!first) bump();
        }
      }
    }
    catch (RuntimeException ignored) {
      // never let the timer die
    }
  }

  private void readChat() {
    if (pane == null) {
      final Chatter ch = GameModule.getGameModule().getChatter();
      if (ch == null) return;
      pane = findPane(ch);
      if (pane == null) return;
    }
    final Document doc = pane.getDocument();
    final int len = doc.getLength();
    if (len < consumed) {          // chat was cleared
      consumed = 0;
      partial.setLength(0);
    }
    if (len == consumed) return;
    String text;
    try {
      text = doc.getText(consumed, len - consumed);
    }
    catch (javax.swing.text.BadLocationException e) {
      return;
    }
    consumed = len;
    partial.append(text);
    boolean added = false;
    int nl;
    while ((nl = partial.indexOf("\n")) >= 0) {
      final String line = partial.substring(0, nl).replace(' ', ' ').trim();
      partial.delete(0, nl + 1);
      if (!line.isEmpty()) {
        synchronized (lock) {
          lines.add(line);
          if (lines.size() > MAX_LINES) {
            lines.remove(0);
            firstIndex++;
          }
        }
        added = true;
      }
    }
    if (added) bump();
  }

  private static JTextPane findPane(Container c) {
    for (final Component k : c.getComponents()) {
      if (k instanceof JTextPane) return (JTextPane) k;
      if (k instanceof Container) {
        final JTextPane p = findPane((Container) k);
        if (p != null) return p;
      }
    }
    return null;
  }

  /** Cheap hash of where every piece is and what state it is in. */
  private static long fingerprint() {
    long h = 1469598103934665603L;
    if (!GameModule.getGameModule().getGameState().isGameStarted()) return h;
    for (final GamePiece p : GameModule.getGameModule().getGameState().getAllPieces()) {
      h = h * 31 + hashPiece(p);
      if (p instanceof Stack) {
        for (final GamePiece q : ((Stack) p).asList()) {
          h = h * 31 + hashPiece(q);
        }
      }
    }
    return h;
  }

  private static long hashPiece(GamePiece p) {
    long h = String.valueOf(p.getId()).hashCode();
    h = h * 31 + (p.getMap() == null ? 0 : p.getMap().hashCode());
    h = h * 31 + p.getPosition().hashCode();
    h = h * 31 + String.valueOf(p.getState()).hashCode();
    return h;
  }
}
