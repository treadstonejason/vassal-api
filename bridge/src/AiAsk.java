package aibridge;

import java.awt.BorderLayout;
import java.awt.Component;
import java.awt.Dimension;
import java.awt.FlowLayout;
import java.awt.Window;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import javax.swing.AbstractButton;
import javax.swing.BorderFactory;
import javax.swing.BoxLayout;
import javax.swing.ButtonGroup;
import javax.swing.JButton;
import javax.swing.JCheckBox;
import javax.swing.JDialog;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.JRadioButton;
import javax.swing.JScrollPane;

import VASSAL.build.GameModule;

/**
 * A choice the human player has to make (which chits to select, which unit takes a step loss,
 * who advances after combat ...), asked in a modal dialog inside VASSAL. POST /api/ask with
 * {"title", "message", "options": [..], "multi": bool, "min": n, "max": n, "default": [i..]}.
 * Answers {"choice": [indices]} or {"cancelled": true}. Runs on the Swing thread and blocks the
 * caller until the player answers; the recommended options are ticked already, so OK is
 * always one click.
 */
final class AiAsk {
  private AiAsk() { }

  static Map<String, Object> ask(Map<String, Object> body) {
    final String title = body.get("title") == null ? "Your decision" : String.valueOf(body.get("title"));
    final String message = body.get("message") == null ? "" : String.valueOf(body.get("message"));
    final List<String> options = new ArrayList<>();
    if (body.get("options") instanceof List) {
      for (final Object o : (List<?>) body.get("options")) options.add(String.valueOf(o));
    }
    final boolean multi = Boolean.TRUE.equals(body.get("multi"));
    final int min = num(body.get("min"), multi ? 0 : 1);
    final int max = num(body.get("max"), multi ? options.size() : 1);
    final List<Integer> defaults = new ArrayList<>();
    if (body.get("default") instanceof List) {
      for (final Object o : (List<?>) body.get("default")) defaults.add(num(o, -1));
    }

    final GameModule gm = GameModule.getGameModule();
    final Window owner = gm == null ? null : gm.getPlayerWindow();
    final JDialog dlg = new JDialog(owner, title, java.awt.Dialog.ModalityType.APPLICATION_MODAL);
    dlg.setDefaultCloseOperation(JDialog.DISPOSE_ON_CLOSE);
    final JPanel root = new JPanel(new BorderLayout(8, 8));
    root.setBorder(BorderFactory.createEmptyBorder(12, 12, 12, 12));
    final JLabel text = new JLabel("<html><body style='width:420px'>"
      + message.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>") + "</body></html>");
    root.add(text, BorderLayout.NORTH);

    final JPanel list = new JPanel();
    list.setLayout(new BoxLayout(list, BoxLayout.Y_AXIS));
    final List<AbstractButton> boxes = new ArrayList<>();
    final ButtonGroup group = multi ? null : new ButtonGroup();
    for (int i = 0; i < options.size(); i++) {
      final AbstractButton b = multi ? new JCheckBox(options.get(i)) : new JRadioButton(options.get(i));
      b.setSelected(defaults.contains(i));
      b.setAlignmentX(Component.LEFT_ALIGNMENT);
      if (group != null) group.add(b);
      boxes.add(b);
      list.add(b);
    }
    final JScrollPane scroll = new JScrollPane(list);
    scroll.setPreferredSize(new Dimension(480, Math.min(360, 28 * Math.max(3, options.size()) + 10)));
    root.add(scroll, BorderLayout.CENTER);

    final JLabel count = new JLabel();
    final JButton ok = new JButton("OK");
    final int[] answer = {0};    // 1 = OK
    final Runnable check = () -> {
      int n = 0;
      for (final AbstractButton b : boxes) if (b.isSelected()) n++;
      ok.setEnabled(n >= min && n <= max);
      count.setText(multi ? (n + " selected (" + (min == max ? "exactly " + min : min + "-" + max) + ")") : "");
    };
    for (final AbstractButton b : boxes) b.addActionListener(e -> check.run());
    check.run();
    ok.addActionListener(e -> { answer[0] = 1; dlg.dispose(); });
    final JPanel south = new JPanel(new FlowLayout(FlowLayout.RIGHT));
    south.add(count);
    south.add(ok);
    root.add(south, BorderLayout.SOUTH);
    dlg.setContentPane(root);
    dlg.getRootPane().setDefaultButton(ok);
    dlg.pack();
    // Top right of the VASSAL window, below the toolbar and chat: the map centre (where the
    // sidecar has just scrolled the units in question) stays visible.
    if (owner != null && owner.isShowing()) {
      final java.awt.Rectangle b = owner.getBounds();
      final int x = Math.max(b.x, b.x + b.width - dlg.getWidth() - 30);
      final int y = b.y + Math.min(190, Math.max(0, b.height - dlg.getHeight()));
      dlg.setLocation(x, y);
    }
    else {
      dlg.setLocationRelativeTo(owner);
    }
    dlg.setVisible(true);       // modal: returns when the player answers

    final Map<String, Object> out = new LinkedHashMap<>();
    if (answer[0] != 1) {
      out.put("cancelled", true);
      return out;
    }
    final List<Object> chosen = new ArrayList<>();
    for (int i = 0; i < boxes.size(); i++) if (boxes.get(i).isSelected()) chosen.add(i);
    out.put("choice", chosen);
    return out;
  }

  private static int num(Object o, int dflt) {
    if (o instanceof Number) return ((Number) o).intValue();
    try {
      return o == null ? dflt : Integer.parseInt(String.valueOf(o).trim());
    }
    catch (NumberFormatException e) {
      return dflt;
    }
  }
}
