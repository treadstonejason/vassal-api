package aibridge;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;

import VASSAL.build.AbstractConfigurable;
import VASSAL.build.Buildable;
import VASSAL.build.GameModule;
import VASSAL.build.module.documentation.HelpFile;
import VASSAL.launch.Editor;
import VASSAL.launch.Launcher;

/**
 * AI Bridge: a VASSAL module component that exposes the running game over a local
 * HTTP/JSON API on 127.0.0.1, so an external program (an AI) can read the game and make moves.
 *
 * Add to a module's buildFile.xml, directly under the root element:
 *   &lt;aibridge.AiBridge port="8765" enabled="true" allowOmniscient="false"/&gt;
 * and put the aibridge/*.class files into the .vmod (zip) under aibridge/.
 *
 * The port can be overridden per VASSAL process with the Java property -Daibridge.port=NNNN
 * or the environment variable AIBRIDGE_PORT. If the port is busy, the next 9 ports are tried.
 */
public class AiBridge extends AbstractConfigurable {
  public static final String VERSION = "1.0.0";

  public static final String PORT = "port";
  public static final String ENABLED = "enabled";
  public static final String OMNISCIENT = "allowOmniscient";

  private int port = 8765;
  private boolean enabled = true;
  private boolean allowOmniscient;

  private HttpLite server;
  private final AiButtons buttons = new AiButtons();
  private EventLog events;
  private int actualPort = -1;

  public static String getConfigureTypeName() {
    return "AI Bridge (local API for AI players)";
  }

  @Override
  public String[] getAttributeNames() {
    return new String[]{PORT, ENABLED, OMNISCIENT};
  }

  @Override
  public String[] getAttributeDescriptions() {
    return new String[]{
      "Local port (127.0.0.1 only)",
      "Start the API when the module is opened for play",
      "Let the API reveal hidden/masked pieces when asked (debug only)"
    };
  }

  @Override
  public Class<?>[] getAttributeTypes() {
    return new Class<?>[]{Integer.class, Boolean.class, Boolean.class};
  }

  @Override
  public void setAttribute(String key, Object value) {
    if (PORT.equals(key)) {
      if (value instanceof Integer) port = (Integer) value;
      else if (value != null && !value.toString().isEmpty()) port = Integer.parseInt(value.toString().trim());
    }
    else if (ENABLED.equals(key)) {
      enabled = value instanceof Boolean ? (Boolean) value : Boolean.parseBoolean(String.valueOf(value));
    }
    else if (OMNISCIENT.equals(key)) {
      allowOmniscient = value instanceof Boolean ? (Boolean) value : Boolean.parseBoolean(String.valueOf(value));
    }
  }

  @Override
  public String getAttributeValueString(String key) {
    if (PORT.equals(key)) return String.valueOf(port);
    if (ENABLED.equals(key)) return String.valueOf(enabled);
    if (OMNISCIENT.equals(key)) return String.valueOf(allowOmniscient);
    return null;
  }

  @Override
  public Class<?>[] getAllowableConfigureComponents() {
    return new Class<?>[0];
  }

  @Override
  public HelpFile getHelpFile() {
    return null;
  }

  boolean isOmniscientAllowed() {
    return allowOmniscient;
  }

  int getActualPort() {
    return actualPort;
  }

  AiButtons buttons() {
    return buttons;
  }

  boolean isButtonsInstalled() {
    return buttons.isInstalled();
  }

  int rightClickArmed() {
    return AiRightClick.armedCount;
  }

  /** Scroll a map so that a point (map coordinates) is in the middle of the window. */
  java.util.Map<String, Object> center(java.util.Map<String, Object> body) {
    final int x = (int) Math.round(Double.parseDouble(String.valueOf(body.get("x"))));
    final int y = (int) Math.round(Double.parseDouble(String.valueOf(body.get("y"))));
    final String mapName = body.get("map") == null ? "Maps" : String.valueOf(body.get("map"));
    final VASSAL.build.module.Map map = GameApi.findMap(mapName, true);
    map.centerAt(new java.awt.Point(x, y));
    return java.util.Map.of("ok", true, "map", mapName, "x", x, "y", y);
  }

  /** Test hook: where a map point is on the screen (to click it from outside). */
  java.util.Map<String, Object> screenPoint(java.util.Map<String, Object> body) {
    final int x = (int) Math.round(Double.parseDouble(String.valueOf(body.get("x"))));
    final int y = (int) Math.round(Double.parseDouble(String.valueOf(body.get("y"))));
    final String mapName = body.get("map") == null ? "Maps" : String.valueOf(body.get("map"));
    final VASSAL.build.module.Map map = GameApi.findMap(mapName, true);
    final java.awt.Point c = map.mapToComponent(new java.awt.Point(x, y));
    final java.awt.Point o = map.getView().getLocationOnScreen();
    return java.util.Map.of("ok", true, "x", o.x + c.x, "y", o.y + c.y, "zoom", map.getZoom());
  }

  java.util.Map<String, Object> debugClick(java.util.Map<String, Object> body) {
    final int x = (int) Math.round(Double.parseDouble(String.valueOf(body.get("x"))));
    final int y = (int) Math.round(Double.parseDouble(String.valueOf(body.get("y"))));
    final String mapName = body.get("map") == null ? "Maps" : String.valueOf(body.get("map"));
    AiRightClick.debugClick(mapName, new java.awt.Point(x, y));
    return java.util.Map.of("ok", true, "map", mapName, "x", x, "y", y);
  }

  @Override
  public void addTo(Buildable parent) {
    if (!enabled || Launcher.getInstance() instanceof Editor) return;
    int wanted = port;
    final String override = System.getProperty("aibridge.port", System.getenv("AIBRIDGE_PORT"));
    if (override != null && !override.isBlank()) {
      try {
        wanted = Integer.parseInt(override.trim());
      }
      catch (NumberFormatException ignored) {
        // keep configured port
      }
    }
    events = new EventLog();
    final GameApi api = new GameApi(this, events);
    final Router router = new Router(api, events, this);
    IOException last = null;
    for (int p = wanted; p < wanted + 10; p++) {
      try {
        server = new HttpLite(p, router);
        actualPort = server.getPort();
        break;
      }
      catch (IOException e) {
        last = e;
      }
    }
    if (server == null) {
      GameModule.getGameModule().warn("AI Bridge could not open a local port (" + wanted + "-" + (wanted + 9)
        + "): " + (last == null ? "" : last.getMessage()));
      return;
    }
    javax.swing.SwingUtilities.invokeLater(() -> {
      events.start();
      GameModule.getGameModule().warn("AI Bridge " + VERSION + " listening on http://127.0.0.1:" + actualPort + "/api");
      buttons.install();
    });
  }

  @Override
  public void removeFrom(Buildable parent) {
    if (server != null) server.stop();
    if (events != null) events.stop();
    server = null;
  }

  /** Used by the editor when it writes the buildFile. */
  public Map<String, String> describe() {
    final Map<String, String> m = new LinkedHashMap<>();
    for (final String a : getAttributeNames()) m.put(a, getAttributeValueString(a));
    return m;
  }
}
