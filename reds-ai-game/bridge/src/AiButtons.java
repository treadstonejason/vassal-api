package aibridge;

import javax.swing.JButton;
import javax.swing.JToolBar;

import VASSAL.build.GameModule;

/**
 * The Reds! AI's toolbar buttons. Every press is queued for the AI sidecar (reds_control.py),
 * which polls GET /api/ai/command and answers in the chat. The module never needs to know the
 * rules: the sidecar runs the C++ general, which checks every move and rolls every die.
 */
public final class AiButtons {
  private boolean installed;
  private static JButton watch;

  /** What the Watch AI button does next; called on Swing's own thread. */
  static void watching(String state) {
    if (watch == null) return;
    final String text = "on".equals(state) ? "Pause AI" : "paused".equals(state) ? "Go on (AI)" : "Watch AI";
    if (!text.equals(watch.getText())) watch.setText(text);
  }

  private final java.util.Deque<String> queue = new java.util.ArrayDeque<>();

  public synchronized String poll() {
    return queue.poll();
  }

  private synchronized boolean pending(String command) {
    return command != null && queue.contains(command.trim().toUpperCase());
  }

  public synchronized void push(String command) {
    if (command != null && !command.isBlank()) queue.add(command.trim().toUpperCase());
  }

  boolean isInstalled() {
    return installed;
  }

  void install() {
    final GameModule gm = GameModule.getGameModule();
    if (gm == null) return;
    final JToolBar bar = gm.getToolBar();
    if (bar == null) return;
    bar.add(AiPoints.label());
    bar.add(button("Next", "NEXT", "Continue: the game plays on until you have something to decide. "
      + "In your activation or strategic movement: you are done"));
    bar.add(button("Fight", "FIGHT", "Make an attack: pick the hex and the attackers; "
      + "the odds and the possible results are shown before the dice are rolled"));
    bar.add(button("Undo", "UNDO", "Take back your last move in this activation or strategic movement "
      + "(attacks stay made)"));
    bar.add(button("I=Red", "I_RED", "You play the Reds; the AI takes the Whites"));
    bar.add(button("I=White", "I_WHITE", "You play the Whites; the AI takes the Reds"));
    watch = button("Watch AI", "WATCH", "The AI plays both sides while you watch; press again to pause. "
      + "I=Red or I=White gives you a side");
    bar.add(watch);
    bar.add(button("Quit AI", "QUIT", "Stop the AI sidecar"));
    bar.revalidate();
    bar.repaint();
    AiReach.installAll();
    AiCross.installAll();
    installed = true;
  }

  private JButton button(String label, final String command, String tip) {
    final JButton b = new JButton(label);
    b.setToolTipText(tip);
    b.addActionListener(e -> {
      AiReach.clearAll();
      push(command);
      // Say nothing when the sidecar picks the press up (it answers in the chat itself);
      // only if it is still waiting after a few seconds is the AI not running.
      final javax.swing.Timer check = new javax.swing.Timer(4000, ev -> {
        if (pending(command) && !AiPoints.alive) {
          final GameModule gm = GameModule.getGameModule();
          if (gm != null) {
            gm.warn("AI: '" + label + "' is waiting - the AI does not seem to be running. "
              + "Start it with Reds AI.bat (or python reds_control.py).");
          }
        }
      });
      check.setRepeats(false);
      check.start();
    });
    return b;
  }
}
