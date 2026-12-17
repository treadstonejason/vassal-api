package aibridge;

import java.io.IOException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import javax.swing.JButton;
import javax.swing.JOptionPane;
import javax.swing.JToolBar;

import VASSAL.build.GameModule;

/**
 * Toolbar buttons inside the module. Commands are queued for the AI sidecar (which polls
 * GET /api/ai/command). "Fight" is different: it asks the sidecar for the legal attacks and
 * then posts the chosen one back, so the rules engine rolls the die and applies the result -
 * the module never needs to know the combat rules itself.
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
    bar.add(button("AI", "AI_ACT", "Let the AI take its action"));

    final JButton fight = new JButton("Fight");
    fight.setToolTipText("Choose one of your legal attacks; the rules engine rolls and applies it");
    fight.addActionListener(e -> new Thread(AiButtons::fight, "ai-fight").start());
    bar.add(fight);

    bar.add(button("Next", "NEXT", "Continue: the game plays on until you have something to decide"));
    final JButton clearAtk = new JButton("Clear ATK");
    clearAtk.setToolTipText("Take the ATK badge off every unit (it only marks who you mean to attack with)");
    clearAtk.addActionListener(e -> clearAtk());
    bar.add(clearAtk);
    bar.add(button("Manstein", "MANSTEIN", "Play your held Manstein chit now (7.3) - activates 4PzG"));
    bar.add(button("Zhukov", "ZHUKOV", "Play your held Soviet Reinforcements chit now (18.1 Zhukov's Command)"));
    bar.add(button("End turn", "END_TURN", "Finish the turn: plays out every chit left in the cup"));
    bar.add(button("Options", "OPTIONS", "Show the legal actions for your side in the chat"));
    bar.add(button("I=Axis", "I_AXIS", "You play the Axis; the AI takes the Soviet"));
    bar.add(button("I=Soviet", "I_SOVIET", "You play the Soviet; the AI takes the Axis"));
    watch = button("Watch AI", "WATCH", "The AI plays both sides while you watch; press again to pause. I=Axis or I=Soviet gives you a side");
    bar.add(watch);
    bar.add(button("Update", "UPDATE", "Web version: save this game, get the latest version and restart"));
    bar.add(button("Quit AI", "QUIT", "Stop the AI sidecar"));
    bar.revalidate();
    bar.repaint();
    AiRightClick.installAll();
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
        if (pending(command) && !AiPoints.alive) {        // busy playing a chit is not absent
          final GameModule gm = GameModule.getGameModule();
          if (gm != null) {
            gm.warn("AI: '" + label + "' is waiting - the AI sidecar does not seem to be running. "
              + "Start it with AVA AI.bat (or python ava_control.py).");
          }
        }
      });
      check.setRepeats(false);
      check.start();
    });
    return b;
  }

  /** Clear ATK: run every badged unit's own "Clear attacked" command. */
  private static void clearAtk() {
    final GameModule gm = GameModule.getGameModule();
    if (gm == null) return;
    int n = 0;
    for (final VASSAL.build.module.Map m : VASSAL.build.module.Map.getMapList()) {
      for (final VASSAL.counters.GamePiece top : m.getAllPieces()) {
        final java.util.List<VASSAL.counters.GamePiece> pieces = new java.util.ArrayList<>();
        if (top instanceof VASSAL.counters.Stack) {
          final VASSAL.counters.Stack st = (VASSAL.counters.Stack) top;
          for (int i = 0; i < st.getPieceCount(); i++) pieces.add(st.getPieceAt(i));
        }
        else {
          pieces.add(top);
        }
        for (final VASSAL.counters.GamePiece p : pieces) {
          if (!"true".equals(String.valueOf(p.getProperty("Attacked_Active")))) continue;
          final Object o = p.getProperty(VASSAL.counters.Properties.KEY_COMMANDS);
          if (!(o instanceof VASSAL.counters.KeyCommand[])) continue;
          for (final VASSAL.counters.KeyCommand kc : (VASSAL.counters.KeyCommand[]) o) {
            if ("Clear attacked".equals(kc.getName())) {
              kc.setGlobal(false);
              kc.actionPerformed(new java.awt.event.ActionEvent(p, java.awt.event.ActionEvent.ACTION_PERFORMED, "Clear attacked"));
              n++;
              break;
            }
          }
        }
      }
    }
    gm.warn(n == 0 ? "No ATK badges to clear." : "Cleared " + n + " ATK badge(s).");
  }

  private static void fight() {
    final GameModule gm = GameModule.getGameModule();
    try {
      final String side = humanSide();
      final Object optsObj = AiClient.getJson("/options?side=" + side);
      final List<?> opts = optsObj instanceof Map && ((Map<?, ?>) optsObj).get("options") instanceof List
          ? (List<?>) ((Map<?, ?>) optsObj).get("options") : java.util.Collections.emptyList();
      final List<String> rows = new ArrayList<>();
      final List<Object> acts = new ArrayList<>();
      for (final Object o : opts) {
        if (!(o instanceof Map)) continue;
        final Map<?, ?> a = (Map<?, ?>) o;
        if (!"attack".equals(String.valueOf(a.get("type")))) continue;
        final StringBuilder sb = new StringBuilder();
        sb.append("Target ").append(a.get("target")).append("  by ").append(a.get("labels"));
        sb.append("   ").append(a.get("column"));
        if (a.get("surprise") != null) sb.append("   [surprise attack: rivers ignored]");
        rows.add(sb.toString());
        acts.add(a);
      }
      if (rows.isEmpty()) {
        warn("Fight: there are no legal attacks for you right now.");
        return;
      }
      final Object pick = JOptionPane.showInputDialog(null,
          "Choose an attack - the rules engine rolls the die and applies the result:",
          "Fight", JOptionPane.QUESTION_MESSAGE, null, rows.toArray(), rows.get(0));
      if (pick == null) return;
      final int idx = rows.indexOf(String.valueOf(pick));
      if (idx < 0) return;
      final Map<String, Object> body = new LinkedHashMap<>();
      body.put("action", acts.get(idx));
      warn("Fight: " + AiClient.postJson("/act", Json.write(body)));
    } catch (final Exception ex) {
      if (gm != null) gm.warn("Fight failed: " + ex.getMessage());
    }
  }

  private static String humanSide() throws IOException {
    final Object st = AiClient.getJson("/state");
    final Object h = st instanceof Map ? ((Map<?, ?>) st).get("humanSide") : null;
    final String s = h == null ? "" : String.valueOf(h);
    return "Soviet".equals(s) ? "Soviet" : "Axis";
  }

  private static void warn(String text) {
    final GameModule gm = GameModule.getGameModule();
    if (gm != null) gm.warn(text);
  }
}
