package aibridge;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Maps HTTP paths to {@link GameApi} calls. See README for the endpoint list. */
final class Router implements HttpLite.Handler {
  private static final long EDT_TIMEOUT = 20000;

  private final GameApi api;
  private final EventLog events;
  private final AiBridge owner;

  Router(GameApi api, EventLog events, AiBridge owner) {
    this.api = api;
    this.events = events;
    this.owner = owner;
  }

  @Override
  public Object[] handle(HttpLite.Request r) {
    try {
      // Browsers attach Origin to cross-site requests; refuse them so web pages can't drive the game.
      if (r.headers.containsKey("origin")) {
        throw new ApiException(403, "Cross-origin requests are not allowed.");
      }
      final Object result;
      if ("GET".equals(r.method)) {
        result = get(r);
      }
      else if ("POST".equals(r.method)) {
        if (!"1".equals(r.headers.get("x-aibridge"))) {
          throw new ApiException(403, "POST requests need the header 'X-AIBridge: 1'.");
        }
        final Object parsed = r.body == null || r.body.isBlank() ? new LinkedHashMap<>() : Json.parse(r.body);
        if (!(parsed instanceof Map)) throw new ApiException(400, "Body must be a JSON object.");
        @SuppressWarnings("unchecked")
        final Map<String, Object> body = (Map<String, Object>) parsed;
        result = post(r.path, body);
      }
      else {
        throw new ApiException(400, "Only GET and POST are supported.");
      }
      return new Object[]{200, Json.write(result)};
    }
    catch (ApiException e) {
      return new Object[]{e.status, Json.write(Map.of("error", e.getMessage()))};
    }
    catch (IllegalArgumentException e) {
      return new Object[]{400, Json.write(Map.of("error", String.valueOf(e.getMessage())))};
    }
    catch (Exception e) {
      return new Object[]{500, Json.write(Map.of("error", e.getClass().getSimpleName() + ": " + e.getMessage()))};
    }
  }

  private boolean omni(HttpLite.Request r) {
    final boolean asked = "1".equals(r.query.get("omniscient")) || "true".equals(r.query.get("omniscient"));
    if (asked && !owner.isOmniscientAllowed()) {
      throw new ApiException(403, "Omniscient view is switched off in this module (allowOmniscient=false).");
    }
    return asked;
  }

  private static boolean flag(HttpLite.Request r, String k, boolean dflt) {
    final String v = r.query.get(k);
    if (v == null) return dflt;
    return "1".equals(v) || "true".equalsIgnoreCase(v);
  }

  private Object get(HttpLite.Request r) throws Exception {
    final String p = r.path;
    switch (p) {
    case "/api":
    case "/api/":
      return Map.of("endpoints", List.of(
        "GET /api/info", "GET /api/maps", "GET /api/grid?map=&board=", "GET /api/pieces?map=&props=1&commands=1",
        "GET /api/piece?id=", "GET /api/decks", "GET /api/properties", "GET /api/log?since=0",
        "GET /api/wait?since=<revision>&timeout=30", "GET /api/state?log_since=0",
        "POST /api/move", "POST /api/command", "POST /api/chat", "POST /api/ask", "POST /api/property", "POST /api/button",
        "POST /api/key", "POST /api/side", "POST /api/center", "POST /api/game/new", "POST /api/game/save", "POST /api/game/load",
        "POST /api/replay/step", "POST /api/create", "POST /api/delete"));
    case "/api/info":
      return Edt.call(api::info, EDT_TIMEOUT);
    case "/api/maps":
      return Edt.call(api::maps, EDT_TIMEOUT);
    case "/api/grid":
      return Edt.call(() -> api.grid(r.query.get("map"), r.query.get("board")), 60000);
    case "/api/pieces": {
      final boolean o = omni(r);
      final boolean props = flag(r, "props", true);
      final boolean cmds = flag(r, "commands", false);
      return Edt.call(() -> api.pieces(r.query.get("map"), o, props, cmds), EDT_TIMEOUT);
    }
    case "/api/piece": {
      final boolean o = omni(r);
      return Edt.call(() -> api.pieceById(r.query.get("id"), o), EDT_TIMEOUT);
    }
    case "/api/decks":
      return Edt.call(api::decks, EDT_TIMEOUT);
    case "/api/ai/command": {
      final String cmd = owner.buttons().poll();
      return java.util.Collections.singletonMap("command", cmd == null ? "" : cmd);
    }
    case "/api/properties":
      return Edt.call(api::properties, EDT_TIMEOUT);
    case "/api/log": {
      final long since = Long.parseLong(r.query.getOrDefault("since", "0"));
      final Map<String, Object> m = new LinkedHashMap<>();
      m.put("lines", events.since(since, 5000));
      m.put("next", events.nextIndex());
      m.put("revision", events.revision());
      return m;
    }
    case "/api/wait": {
      final long since = Long.parseLong(r.query.getOrDefault("since", "0"));
      final long timeout = Math.min(120, Long.parseLong(r.query.getOrDefault("timeout", "30"))) * 1000L;
      final long rev = events.await(since, timeout);
      final Map<String, Object> m = new LinkedHashMap<>();
      m.put("revision", rev);
      m.put("changed", rev > since);
      m.put("logNext", events.nextIndex());
      return m;
    }
    case "/api/state": {
      final boolean o = omni(r);
      final long logSince = Long.parseLong(r.query.getOrDefault("log_since", "0"));
      return Edt.call(() -> {
        final Map<String, Object> m = new LinkedHashMap<>();
        m.put("info", api.info());
        m.put("pieces", api.pieces(null, o, true, flag(r, "commands", false)));
        m.put("decks", api.decks());
        m.put("properties", api.properties());
        m.put("log", events.since(logSince, 5000));
        return m;
      }, EDT_TIMEOUT);
    }
    default:
      throw new ApiException(404, "Unknown endpoint " + p + " (GET /api lists them).");
    }
  }

  private Object post(String path, Map<String, Object> body) throws Exception {
    switch (path) {
    case "/api/move":
      return Edt.call(() -> api.move(body), EDT_TIMEOUT);
    case "/api/command":
      return Edt.call(() -> api.command(body), EDT_TIMEOUT);
    case "/api/ask":
      // a decision for the human: a modal dialog that waits for the answer (up to an hour)
      return Edt.call(() -> AiAsk.ask(body), 3_600_000L);
    case "/api/chat":
      return Edt.call(() -> api.chat(body), EDT_TIMEOUT);
    case "/api/property":
      return Edt.call(() -> api.setProperty(body), EDT_TIMEOUT);
    case "/api/button":
      return Edt.call(() -> api.button(body), EDT_TIMEOUT);
    case "/api/key":
      return Edt.call(() -> api.key(body), EDT_TIMEOUT);
    case "/api/center":
      return Edt.call(() -> owner.center(body), 10000L);
    case "/api/debug/screen":
      return Edt.call(() -> owner.screenPoint(body), 10000L);
    case "/api/create":
      return Edt.call(() -> api.create(body), EDT_TIMEOUT);
    case "/api/delete":
      return Edt.call(() -> api.delete(body), EDT_TIMEOUT);
    case "/api/ai/command":
      owner.buttons().push(GameApi.str(body, "command"));
      return java.util.Collections.singletonMap("ok", true);
    case "/api/side":
      return Edt.call(() -> api.claimSide(body), EDT_TIMEOUT);
    case "/api/game/new":
      return Edt.call(() -> api.newGame(body), 60000);
    case "/api/game/save":
      return Edt.call(() -> api.saveGame(body), 60000);
    case "/api/game/load":
      return Edt.call(() -> api.loadGame(body), 120000);
    case "/api/replay/step":
      return Edt.call(() -> api.replayStep(body), 120000);
    default:
      throw new ApiException(404, "Unknown endpoint " + path + " (GET /api lists them).");
    }
  }
}
