package aibridge;

import java.awt.Component;
import java.awt.Container;
import java.awt.Point;
import java.awt.Rectangle;
import java.awt.event.ActionEvent;
import java.io.File;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import javax.swing.AbstractButton;
import javax.swing.JToolBar;
import javax.swing.KeyStroke;

import VASSAL.Info;
import VASSAL.build.GameModule;
import VASSAL.build.module.BasicLogger;
import VASSAL.build.module.Chatter;
import VASSAL.build.module.GameState;
import VASSAL.build.module.GlobalOptions;
import VASSAL.command.Logger;
import VASSAL.build.module.PlayerRoster;
import VASSAL.build.module.map.BoardPicker;
import VASSAL.build.module.map.boardPicker.Board;
import VASSAL.build.module.map.boardPicker.board.HexGrid;
import VASSAL.build.module.map.boardPicker.board.MapGrid;
import VASSAL.build.module.map.boardPicker.board.Region;
import VASSAL.build.module.map.boardPicker.board.SquareGrid;
import VASSAL.build.module.map.boardPicker.board.ZonedGrid;
import VASSAL.build.module.map.boardPicker.board.mapgrid.Zone;
import VASSAL.build.module.properties.MutableProperty;
import VASSAL.build.module.properties.GlobalProperty;
import VASSAL.command.Command;
import VASSAL.counters.BasicPiece;
import VASSAL.counters.Decorator;
import VASSAL.counters.Deck;
import VASSAL.counters.DragBuffer;
import VASSAL.counters.GamePiece;
import VASSAL.counters.KeyCommand;
import VASSAL.counters.KeyCommandSubMenu;
import VASSAL.counters.PieceIterator;
import VASSAL.counters.Properties;
import VASSAL.counters.PropertyExporter;
import VASSAL.counters.Stack;
import VASSAL.tools.NamedKeyStroke;

/**
 * All game reads and writes. Every public method here runs on the Swing event thread
 * (the HTTP layer wraps calls in {@link Edt#call}).
 */
final class GameApi {

  private final AiBridge owner;
  private final EventLog events;

  GameApi(AiBridge owner, EventLog events) {
    this.owner = owner;
    this.events = events;
  }

  private static GameModule gm() {
    return GameModule.getGameModule();
  }

  // =============================================================== reads

  Map<String, Object> info() {
    final Map<String, Object> m = new LinkedHashMap<>();
    final GameModule g = gm();
    m.put("module", g.getGameName());
    m.put("moduleVersion", g.getGameVersion());
    m.put("vassalVersion", Info.getVersion());
    m.put("bridgeVersion", AiBridge.VERSION);
    m.put("port", owner.getActualPort());
    m.put("gameStarted", g.getGameState().isGameStarted());
    m.put("mySide", PlayerRoster.getMySide());
    m.put("playerName", GlobalOptions.getInstance().getPlayerId());
    m.put("online", g.isMultiplayerConnected());
    m.put("omniscientAllowed", owner.isOmniscientAllowed());
    m.put("buttonsInstalled", owner.isButtonsInstalled());
    final PlayerRoster r = g.getPlayerRoster();
    if (r != null) {
      m.put("sides", new ArrayList<>(r.getSides()));
      final List<Object> players = new ArrayList<>();
      for (final PlayerRoster.PlayerInfo p : r.getPlayers()) {
        final Map<String, Object> pm = new LinkedHashMap<>();
        pm.put("name", p.playerName);
        pm.put("side", p.getSide());
        pm.put("me", GameModule.getActiveUserId().equals(p.playerId));
        players.add(pm);
      }
      m.put("players", players);
    }
    m.put("revision", events.revision());
    m.put("logNext", events.nextIndex());
    return m;
  }

  List<Object> maps() {
    final List<Object> out = new ArrayList<>();
    for (final VASSAL.build.module.Map map : VASSAL.build.module.Map.getMapList()) {
      final Map<String, Object> m = new LinkedHashMap<>();
      m.put("name", map.getMapName());
      m.put("id", map.getId());
      final List<Object> boards = new ArrayList<>();
      final List<Object> zones = new ArrayList<>();
      for (final Board b : map.getBoards()) {
        final Map<String, Object> bm = new LinkedHashMap<>();
        bm.put("name", b.getName());
        final Rectangle r = b.bounds();
        bm.put("x", r.x);
        bm.put("y", r.y);
        bm.put("width", r.width);
        bm.put("height", r.height);
        bm.put("grid", describeGrid(b.getGrid()));
        boards.add(bm);
        for (final Zone z : zonesOf(b)) {
          final Map<String, Object> zm = new LinkedHashMap<>();
          zm.put("name", z.getName());
          zm.put("board", b.getName());
          final Point c = z.getCenter();
          zm.put("x", c.x);
          zm.put("y", c.y);
          final Rectangle zb = z.getBounds();
          zm.put("bounds", List.of(zb.x + r.x, zb.y + r.y, zb.width, zb.height));
          zm.put("hasGrid", z.getGrid() != null);
          zones.add(zm);
        }
      }
      m.put("boards", boards);
      m.put("zones", zones);
      final BoardPicker bp = boardPicker(map);
      if (bp != null) m.put("possibleBoards", List.of(bp.getAllowableBoardNames()));
      out.add(m);
    }
    return out;
  }

  private static List<Zone> zonesOf(Board b) {
    final List<Zone> zs = new ArrayList<>();
    final MapGrid g = b.getGrid();
    if (g instanceof ZonedGrid) {
      zs.addAll(((ZonedGrid) g).getComponentsOf(Zone.class));
    }
    return zs;
  }

  private static Map<String, Object> describeGrid(MapGrid g) {
    if (g == null) return null;
    final Map<String, Object> m = new LinkedHashMap<>();
    MapGrid base = g;
    if (g instanceof ZonedGrid) {
      m.put("type", "zoned");
      base = ((ZonedGrid) g).getBackgroundGrid();
    }
    if (base instanceof HexGrid) {
      final HexGrid h = (HexGrid) base;
      m.put("base", "hex");
      m.put("dx", h.getDx());
      m.put("dy", h.getDy());
      m.put("sideways", h.isSideways());
    }
    else if (base instanceof SquareGrid) {
      final SquareGrid s = (SquareGrid) base;
      m.put("base", "square");
      m.put("dx", s.getDx());
      m.put("dy", s.getDy());
    }
    else if (base != null) {
      m.put("base", base.getClass().getSimpleName());
    }
    if (!m.containsKey("type")) m.put("type", m.getOrDefault("base", "none"));
    return m;
  }

  /** Every snap point (hex/square centre) on a board, with its location name. */
  List<Object> grid(String mapName, String boardName) {
    final VASSAL.build.module.Map map = findMap(mapName, true);
    final List<Object> out = new ArrayList<>();
    for (final Board b : map.getBoards()) {
      if (boardName != null && !boardName.isEmpty() && !boardName.equals(b.getName())) continue;
      final MapGrid g = b.getGrid();
      if (g == null) continue;
      double step = 20;
      MapGrid base = g instanceof ZonedGrid ? ((ZonedGrid) g).getBackgroundGrid() : g;
      if (base instanceof HexGrid) step = Math.min(((HexGrid) base).getDx(), ((HexGrid) base).getDy()) / 3.0;
      else if (base instanceof SquareGrid) step = Math.min(((SquareGrid) base).getDx(), ((SquareGrid) base).getDy()) / 3.0;
      step = Math.max(step, 4);
      final Rectangle r = b.bounds();
      final Set<Point> seen = new LinkedHashSet<>();
      for (double y = r.y; y < r.y + r.height; y += step) {
        for (double x = r.x; x < r.x + r.width; x += step) {
          final Point raw = new Point((int) Math.round(x), (int) Math.round(y));
          final Point s = b.snapTo(raw);
          if (s == null || s.equals(raw) || !r.contains(s)) continue; // no snapping here (gridless zone)
          seen.add(s);
        }
      }
      for (final Point s : seen) {
        final Zone z = map.findZone(s);
        if (z != null && z.getGrid() == null) continue; // inside a box like "Available": listed by /api/maps
        final String name = map.locationName(s);
        final Map<String, Object> m = new LinkedHashMap<>();
        m.put("name", name);
        m.put("board", b.getName());
        m.put("x", s.x);
        m.put("y", s.y);
        if (z != null) m.put("zone", z.getName());
        out.add(m);
      }
    }
    return out;
  }

  /** All pieces on all maps (or one map). Hidden information is withheld unless omniscient. */
  List<Object> pieces(String mapName, boolean omniscient, boolean withProps, boolean withCommands) {
    final List<Object> out = new ArrayList<>();
    if (!gm().getGameState().isGameStarted()) return out;
    for (final VASSAL.build.module.Map map : VASSAL.build.module.Map.getMapList()) {
      if (mapName != null && !mapName.isEmpty() && !matchesMap(map, mapName)) continue;
      for (final GamePiece top : map.getAllPieces()) {
        if (top instanceof Deck) {
          final Deck d = (Deck) top;
          final List<GamePiece> cards = d.asList();
          for (int i = 0; i < cards.size(); i++) {
            final GamePiece c = cards.get(i);
            if (!visible(c, omniscient)) continue;
            final Map<String, Object> pm = piece(c, omniscient, withProps, withCommands);
            if (!omniscient && d.isFaceDown()) {
              pm.put("name", "?");
              pm.remove("properties");
              pm.put("obscured", true);
            }
            out.add(pm);
          }
        }
        else if (top instanceof Stack) {
          for (final GamePiece c : ((Stack) top).asList()) {
            if (visible(c, omniscient)) out.add(piece(c, omniscient, withProps, withCommands));
          }
        }
        else if (visible(top, omniscient)) {
          out.add(piece(top, omniscient, withProps, withCommands));
        }
      }
    }
    return out;
  }

  List<Object> decks() {
    final List<Object> out = new ArrayList<>();
    if (!gm().getGameState().isGameStarted()) return out;
    for (final VASSAL.build.module.Map map : VASSAL.build.module.Map.getMapList()) {
      for (final GamePiece top : map.getAllPieces()) {
        if (!(top instanceof Deck)) continue;
        final Deck d = (Deck) top;
        final Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", d.getId());
        m.put("name", d.getDeckName());
        m.put("map", map.getMapName());
        final Point p = d.getPosition();
        m.put("x", p.x);
        m.put("y", p.y);
        m.put("location", map.locationName(p));
        m.put("count", d.getPieceCount());
        m.put("faceDown", d.isFaceDown());
        final GamePiece t = d.topPiece();
        m.put("top", t == null ? null : t.getId());
        // The contents, so a caller can draw at random: the deck's own "shuffle always" only
        // applies to a draw by mouse, and topPiece() is simply the last piece put in.
        final List<Object> ids = new ArrayList<>();
        for (final GamePiece gp : d.asList()) ids.add(gp.getId());
        m.put("pieces", ids);
        out.add(m);
      }
    }
    return out;
  }

  Map<String, Object> pieceById(String id, boolean omniscient) {
    final GamePiece p = findPiece(id);
    if (!visible(p, omniscient)) throw new ApiException(404, "No visible piece with id " + id);
    return piece(p, omniscient, true, true);
  }

  List<Object> properties() {
    final List<Object> out = new ArrayList<>();
    for (final GlobalProperty gp : gm().getAllDescendantComponentsOf(GlobalProperty.class)) {
      final Map<String, Object> m = new LinkedHashMap<>();
      m.put("name", gp.getConfigureName());
      m.put("value", gp.getPropertyValue());
      m.put("scope", gp.getParent() == null ? null : gp.getParent().getMutablePropertiesContainerId());
      out.add(m);
    }
    return out;
  }

  private static boolean visible(GamePiece p, boolean omniscient) {
    return omniscient || !Boolean.TRUE.equals(p.getProperty(Properties.INVISIBLE_TO_ME));
  }

  private static final Set<String> SKIP_PROPS = Set.of(
    Properties.KEY_COMMANDS, Properties.SNAPSHOT, Properties.VISIBLE_STATE, "localizedName"
  );

  private static final List<String> PUBLIC_PROPS = List.of(
    BasicPiece.LOCATION_NAME, BasicPiece.CURRENT_MAP, BasicPiece.CURRENT_BOARD, BasicPiece.CURRENT_ZONE
  );

  private Map<String, Object> piece(GamePiece p, boolean omniscient, boolean withProps, boolean withCommands) {
    final Map<String, Object> m = new LinkedHashMap<>();
    final boolean obscured = Boolean.TRUE.equals(p.getProperty(Properties.OBSCURED_TO_ME));
    m.put("id", p.getId());
    String name = p.getLocalizedName();
    if (omniscient && obscured) name = Decorator.getInnermost(p).getName();
    m.put("name", name);
    final VASSAL.build.module.Map map = p.getMap();
    final Point pos = p.getPosition();
    m.put("map", map == null ? null : map.getMapName());
    m.put("x", pos.x);
    m.put("y", pos.y);
    if (map != null) {
      m.put("location", map.locationName(pos));
      final Board b = map.findBoard(pos);
      m.put("board", b == null ? null : b.getName());
      final Zone z = map.findZone(pos);
      m.put("zone", z == null ? null : z.getName());
    }
    final Stack parent = p.getParent();
    if (parent instanceof Deck) {
      m.put("deck", ((Deck) parent).getDeckName());
      m.put("deckIndex", parent.indexOf(p));
    }
    else if (parent != null) {
      m.put("stackIndex", parent.indexOf(p));     // 0 = bottom
      m.put("stackSize", parent.getPieceCount());
    }
    m.put("obscured", obscured);
    m.put("restricted", Boolean.TRUE.equals(p.getProperty(Properties.RESTRICTED)));
    m.put("movable", !Boolean.TRUE.equals(p.getProperty(Properties.RESTRICTED_MOVEMENT))
      && !Boolean.TRUE.equals(p.getProperty(Properties.NON_MOVABLE)));

    if (withProps) {
      final Map<String, Object> props = new LinkedHashMap<>();
      if (obscured && !omniscient) {
        for (final String k : PUBLIC_PROPS) {
          final Object v = p.getProperty(k);
          if (v != null) props.put(k, v.toString());
        }
      }
      else if (p instanceof PropertyExporter) {
        final Set<String> names = new LinkedHashSet<>(((PropertyExporter) p).getProperties().keySet());
        for (final String k : names) {
          if (SKIP_PROPS.contains(k) || k.startsWith("DrawingMouseover")) continue;
          final Object v = omniscient ? p.getProperty(k) : p.getLocalizedProperty(k);
          if (v == null) continue;
          final String s = v.toString();
          if (s.length() > 500) continue;
          props.put(k, s);
        }
      }
      m.put("properties", props);
    }
    if (withCommands) {
      m.put("commands", commandsOf(p));
    }
    return m;
  }

  private static List<Object> commandsOf(GamePiece p) {
    final List<Object> out = new ArrayList<>();
    final Object o = p.getProperty(Properties.KEY_COMMANDS);
    if (!(o instanceof KeyCommand[])) return out;
    for (final KeyCommand kc : (KeyCommand[]) o) {
      if (kc instanceof KeyCommandSubMenu || kc.isMenuSeparator()) continue;
      final String n = kc.getName();
      if (n == null || n.isEmpty()) continue;
      final Map<String, Object> m = new LinkedHashMap<>();
      m.put("name", n);
      m.put("key", keyName(kc.getNamedKeyStroke(), kc.getKeyStroke()));
      m.put("enabled", kc.isEnabled());
      out.add(m);
    }
    return out;
  }

  private static String keyName(NamedKeyStroke nks, KeyStroke ks) {
    if (nks != null && nks.isNamed()) return "named:" + nks.getName();
    if (ks == null) return null;
    return ks.toString().replace("pressed ", "");
  }

  // =============================================================== actions

  /** Moves a piece (or its whole stack) exactly as a mouse drag-and-drop would. */
  Map<String, Object> move(Map<String, Object> body) {
    requireGame();
    final GamePiece p = findPiece(str(body, "piece"));
    GamePiece target = p;
    if (bool(body, "stack") && p.getParent() != null && !(p.getParent() instanceof Deck)) {
      target = p.getParent();
    }
    if (Boolean.TRUE.equals(p.getProperty(Properties.NON_MOVABLE))) {
      throw new ApiException(403, "Piece '" + p.getName() + "' does not move (it is marked as not movable).");
    }
    final String mapName = str(body, "map");
    final VASSAL.build.module.Map dest = mapName == null ? p.getMap() : findMap(mapName, true);
    if (dest == null) throw new ApiException(400, "No destination map given and the piece is not on a map.");
    final Point pt = resolvePoint(dest, body);

    final DragBuffer db = DragBuffer.getBuffer();
    db.clear();
    db.add(target);
    if (db.isEmpty()) {
      throw new ApiException(403, "Your side (" + PlayerRoster.getMySide() + ") is not allowed to move '"
        + p.getLocalizedName() + "'.");
    }
    final Command c;
    try {
      c = dest.getPieceMover().movePieces(dest, pt);
      gm().sendAndLog(c);
    }
    finally {
      db.clear();
      // VASSAL leaves the moved piece selected; the player's next drag of any selected piece
      // would then carry every piece the program moved along with it
      VASSAL.counters.KeyBuffer.getBuffer().clear();
    }
    gm().refreshVisibleMaps();
    events.bump();
    final Map<String, Object> r = new LinkedHashMap<>();
    r.put("ok", c != null && !c.isNull());
    r.put("piece", piece(p, false, false, false));
    return r;
  }

  /** Puts a new piece from the module's palette (a piece slot, by its name) on a map. */
  Map<String, Object> create(Map<String, Object> body) {
    requireGame();
    final String slotName = str(body, "slot");
    VASSAL.build.widget.PieceSlot found = null;
    for (final VASSAL.build.widget.PieceSlot s : gm().getAllDescendantComponentsOf(VASSAL.build.widget.PieceSlot.class)) {
      if (slotName != null && slotName.equals(s.getConfigureName())) {
        found = s;
        break;
      }
    }
    if (found == null) throw new ApiException(404, "The module's palette has no piece '" + slotName + "'.");
    final VASSAL.build.module.Map dest = findMap(str(body, "map"), true);
    final Point pt = resolvePoint(dest, body);
    final GamePiece p = VASSAL.counters.PieceCloner.getInstance().clonePiece(found.getPiece());
    final Command c = dest.placeOrMerge(p, pt);
    gm().sendAndLog(c);
    VASSAL.counters.KeyBuffer.getBuffer().clear();
    gm().refreshVisibleMaps();
    events.bump();
    final Map<String, Object> r = new LinkedHashMap<>();
    r.put("ok", true);
    r.put("piece", piece(p, false, true, false));
    return r;
  }

  /** Takes a piece out of the game. */
  Map<String, Object> delete(Map<String, Object> body) {
    requireGame();
    final GamePiece p = findPiece(str(body, "piece"));
    final Command c = new VASSAL.command.RemovePiece(Decorator.getOutermost(p));
    c.execute();
    gm().sendAndLog(c);
    gm().refreshVisibleMaps();
    events.bump();
    return java.util.Collections.singletonMap("ok", true);
  }

  /** Runs one of the piece's right-click menu commands, or a raw key stroke. */
  Map<String, Object> command(Map<String, Object> body) {
    requireGame();
    final GamePiece p = findPiece(str(body, "piece"));
    if (Boolean.TRUE.equals(p.getProperty(Properties.RESTRICTED))) {
      throw new ApiException(403, "Your side (" + PlayerRoster.getMySide() + ") may not use '"
        + p.getLocalizedName() + "'.");
    }
    final String name = str(body, "command");
    final String key = str(body, "key");
    final Object o = p.getProperty(Properties.KEY_COMMANDS);
    final KeyCommand[] kcs = o instanceof KeyCommand[] ? (KeyCommand[]) o : new KeyCommand[0];
    final String before = p.getState();

    if (name != null) {
      KeyCommand found = null;
      for (final KeyCommand kc : kcs) {
        if (kc instanceof KeyCommandSubMenu || kc.isMenuSeparator()) continue;
        if (name.equals(kc.getName()) || name.equalsIgnoreCase(kc.getName())
          || name.equalsIgnoreCase(kc.getLocalizedMenuText())) {
          found = kc;
          break;
        }
      }
      if (found == null) {
        final List<String> names = new ArrayList<>();
        for (final Object c : commandsOf(p)) names.add((String) ((Map<?, ?>) c).get("name"));
        throw new ApiException(404, "'" + p.getLocalizedName() + "' has no menu command '" + name
          + "'. Available: " + names);
      }
      if (!found.isEnabled()) throw new ApiException(409, "Menu command '" + name + "' is currently disabled.");
      found.setGlobal(false);
      found.actionPerformed(new ActionEvent(this, ActionEvent.ACTION_PERFORMED, name));
    }
    else if (key != null) {
      final KeyStroke ks = parseKey(key);
      boolean listed = false;
      for (final KeyCommand kc : kcs) {
        if (kc.matches(ks)) {
          listed = true;
          break;
        }
      }
      if (!listed && !bool(body, "allowUnlisted")) {
        throw new ApiException(404, "Key '" + key + "' is not on this piece's menu. Pass allowUnlisted=true "
          + "to send it anyway (for hidden trigger keys).");
      }
      final GamePiece outer = Decorator.getOutermost(p);
      if (outer instanceof PropertyExporter) {
        outer.setProperty(Properties.SNAPSHOT, ((PropertyExporter) outer).getProperties());
      }
      final Command c = outer.keyEvent(ks);
      gm().sendAndLog(c);
    }
    else {
      throw new ApiException(400, "Give either 'command' (menu text) or 'key'.");
    }
    gm().refreshVisibleMaps();
    events.bump();
    final Map<String, Object> r = new LinkedHashMap<>();
    final boolean exists = gm().getGameState().getPieceForId(p.getId()) != null;
    r.put("ok", true);
    r.put("changed", !exists || !before.equals(p.getState()));
    r.put("piece", exists ? piece(p, false, true, false) : null);
    return r;
  }

  Map<String, Object> chat(Map<String, Object> body) {
    final String text = str(body, "text");
    if (text == null || text.isEmpty()) throw new ApiException(400, "Missing 'text'.");
    final Chatter ch = gm().getChatter();
    final String id = GlobalOptions.getInstance().getPlayerId();
    final String msg = String.format("&lt;%s&gt; - %s", id.isEmpty() ? "(AI)" : id, text);
    ch.send(msg);
    events.bump();
    return Map.of("ok", true);
  }

  Map<String, Object> setProperty(Map<String, Object> body) {
    requireGame();
    final String name = str(body, "name");
    final String value = str(body, "value");
    if (name == null || value == null) throw new ApiException(400, "Need 'name' and 'value'.");
    final String mapName = str(body, "map");
    final MutableProperty mp = mapName == null ? gm().getMutableProperty(name)
      : findMap(mapName, true).getMutableProperty(name);
    if (mp == null) throw new ApiException(404, "No global property '" + name + "'.");
    final Command c = mp.setPropertyValue(value);
    gm().sendAndLog(c);
    events.bump();
    gm().refreshVisibleMaps();          // overlays such as AiCross draw from properties
    return Map.of("ok", true, "value", mp.getPropertyValue());
  }

  /** Clicks a toolbar button (module or map toolbar) found by its text or tooltip. */
  Map<String, Object> button(Map<String, Object> body) {
    final String name = str(body, "name");
    if (name == null) throw new ApiException(400, "Missing 'name'.");
    final List<AbstractButton> all = new ArrayList<>();
    collectButtons(gm().getToolBar(), all);
    for (final VASSAL.build.module.Map map : VASSAL.build.module.Map.getMapList()) {
      final JToolBar tb = map.getToolBar();
      if (tb != null) collectButtons(tb, all);
    }
    final List<String> names = new ArrayList<>();
    for (final AbstractButton b : all) {
      final String t = b.getText() == null ? "" : b.getText().trim();
      final String tip = b.getToolTipText() == null ? "" : b.getToolTipText().trim();
      if (name.equalsIgnoreCase(t) || name.equalsIgnoreCase(tip)) {
        if (!b.isEnabled()) throw new ApiException(409, "Button '" + name + "' is disabled.");
        b.doClick(0);
        events.bump();
        return Map.of("ok", true);
      }
      if (!t.isEmpty()) names.add(t);
      else if (!tip.isEmpty()) names.add(tip);
    }
    throw new ApiException(404, "No toolbar button '" + name + "'. Buttons: " + names);
  }

  private static void collectButtons(Container c, List<AbstractButton> out) {
    if (c == null) return;
    for (final Component k : c.getComponents()) {
      if (k instanceof AbstractButton && k.isVisible()) out.add((AbstractButton) k);
      if (k instanceof Container) collectButtons((Container) k, out);
    }
  }

  /** Fires a module-level hotkey (toolbar buttons, global key commands...). */
  Map<String, Object> key(Map<String, Object> body) {
    final String key = str(body, "key");
    if (key == null) throw new ApiException(400, "Missing 'key'.");
    final KeyStroke ks = parseKey(key);
    gm().fireKeyStroke(new NamedKeyStroke(ks));
    events.bump();
    return Map.of("ok", true);
  }

  Map<String, Object> claimSide(Map<String, Object> body) {
    final String side = str(body, "side");
    final PlayerRoster r = gm().getPlayerRoster();
    if (r == null) throw new ApiException(404, "This module has no player sides.");
    if (side == null || !r.getSides().contains(side)) {
      throw new ApiException(400, "Unknown side '" + side + "'. Sides: " + r.getSides());
    }
    final String me = GameModule.getActiveUserId();
    for (final PlayerRoster.PlayerInfo p : r.getPlayers()) {
      if (side.equals(p.getSide()) && !me.equals(p.playerId)) {
        throw new ApiException(409, "Side '" + side + "' is already taken by " + p.playerName + ".");
      }
    }
    Command c = null;
    for (final PlayerRoster.PlayerInfo p : r.getPlayers()) {
      if (me.equals(p.playerId)) {
        final Command rm = new PlayerRoster.Remove(r, me);
        rm.execute();
        c = rm;
      }
    }
    final Command add = new PlayerRoster.Add(r, me, GlobalOptions.getInstance().getPlayerId(), side);
    add.execute();
    c = c == null ? add : c.append(add);
    gm().sendAndLog(c);
    events.bump();
    return Map.of("ok", true, "mySide", String.valueOf(PlayerRoster.getMySide()));
  }

  /** Closes VASSAL's start-up "Welcome" wizard if it is still open, so it cannot block an AI client. */
  private static void closeWizards() {
    final List<java.awt.Window> open = new ArrayList<>();
    for (final java.awt.Window w : java.awt.Window.getWindows()) {
      if (w instanceof javax.swing.JDialog && w.isShowing() && containsWizard(w)) open.add(w);
    }
    if (open.isEmpty()) return;
    // Closing the welcome wizard normally makes VASSAL quit when "Ask wizard questions at startup" is on.
    // Switch that preference off just while the wizard closes, then put it back.
    final VASSAL.preferences.Prefs prefs = VASSAL.preferences.Prefs.getGlobalPrefs();
    final Object old = prefs.getValue(VASSAL.build.module.WizardSupport.WELCOME_WIZARD_KEY);
    prefs.setValue(VASSAL.build.module.WizardSupport.WELCOME_WIZARD_KEY, Boolean.FALSE);
    for (final java.awt.Window w : open) w.dispose();
    final javax.swing.Timer restore = new javax.swing.Timer(3000,
      e -> prefs.setValue(VASSAL.build.module.WizardSupport.WELCOME_WIZARD_KEY, old == null ? Boolean.TRUE : old));
    restore.setRepeats(false);
    restore.start();
  }

  private static boolean containsWizard(Container c) {
    for (final Component k : c.getComponents()) {
      final String cn = k.getClass().getName().toLowerCase(Locale.ROOT);
      if (cn.contains("netbeans") && cn.contains("wizard")) return true;
      if (k instanceof Container && containsWizard((Container) k)) return true;
    }
    return false;
  }

  /** Starts a new game without the setup wizard: picks boards (and optionally a side) for you. */
  Map<String, Object> newGame(Map<String, Object> body) throws Exception {
    closeWizards();
    final GameState gs = gm().getGameState();
    if (gs.isGameStarted()) {
      if (!bool(body, "discardCurrent")) {
        throw new ApiException(409, "A game is already open. Pass discardCurrent=true to close it without saving.");
      }
      gs.setModified(false);
      gs.setup(false);
    }
    final Object boardsObj = body.get("boards");
    if (boardsObj instanceof Map) {
      for (final Map.Entry<?, ?> e : ((Map<?, ?>) boardsObj).entrySet()) {
        final VASSAL.build.module.Map map = findMap(String.valueOf(e.getKey()), false);
        final BoardPicker bp = boardPicker(map);
        if (bp == null) throw new ApiException(404, "Map '" + e.getKey() + "' has no board picker.");
        final List<String> names = new ArrayList<>();
        if (e.getValue() instanceof List) {
          for (final Object n : (List<?>) e.getValue()) names.add(String.valueOf(n));
        }
        else {
          names.add(String.valueOf(e.getValue()));
        }
        final List<Board> boards = new ArrayList<>();
        int col = 0;
        for (final String n : names) {
          final Board b = bp.getBoard(n);
          if (b == null) {
            throw new ApiException(404, "Map '" + e.getKey() + "' has no board '" + n + "'. Boards: "
              + List.of(bp.getAllowableBoardNames()));
          }
          setBoardPosition(b, col++, 0);
          boards.add(b);
        }
        new BoardPicker.SetBoards(bp, boards).execute();
      }
    }
    final String side = str(body, "side");
    if (side != null) {
      final PlayerRoster r = gm().getPlayerRoster();
      if (r != null && r.getSides().contains(side)) {
        new PlayerRoster.Add(r, GameModule.getActiveUserId(), GlobalOptions.getInstance().getPlayerId(), side).execute();
      }
    }
    // Do not let the "start a log file?" question block an unattended AI client.
    final VASSAL.preferences.Prefs prefs = gm().getPrefs();
    final Object oldPrompt = prefs.getValue(BasicLogger.PROMPT_NEW_LOG_START);
    if (oldPrompt != null) prefs.setValue(BasicLogger.PROMPT_NEW_LOG_START, Boolean.FALSE);
    gs.setup(true);
    if (oldPrompt != null) {
      javax.swing.SwingUtilities.invokeLater(() -> javax.swing.SwingUtilities.invokeLater(
        () -> prefs.setValue(BasicLogger.PROMPT_NEW_LOG_START, oldPrompt)));
    }
    events.bump();
    return info();
  }

  private static void setBoardPosition(Board b, int x, int y) {
    try {
      final Field f = Board.class.getDeclaredField("pos");
      f.setAccessible(true);
      f.set(b, new Point(x, y));
    }
    catch (ReflectiveOperationException | RuntimeException ignored) {
      // keep the board's own position
    }
  }

  Map<String, Object> saveGame(Map<String, Object> body) throws Exception {
    requireGame();
    final String file = str(body, "file");
    if (file == null) throw new ApiException(400, "Missing 'file' (full path ending in .vsav).");
    // Don't let the "enter file comments" question block an unattended save (same trick VASSAL uses itself).
    final VASSAL.preferences.Prefs prefs = gm().getPrefs();
    final Object oldPrompt = prefs.getValue(VASSAL.build.module.metadata.SaveMetaData.PROMPT_LOG_COMMENT);
    prefs.setValue(VASSAL.build.module.metadata.SaveMetaData.PROMPT_LOG_COMMENT, Boolean.FALSE);
    try {
      gm().getGameState().saveGame(new File(file));
    }
    finally {
      if (oldPrompt != null) prefs.setValue(VASSAL.build.module.metadata.SaveMetaData.PROMPT_LOG_COMMENT, oldPrompt);
    }
    return Map.of("ok", true, "file", file);
  }

  Map<String, Object> loadGame(Map<String, Object> body) {
    final String file = str(body, "file");
    if (file == null) throw new ApiException(400, "Missing 'file'.");
    final File f = new File(file);
    if (!f.isFile()) throw new ApiException(404, "No such file: " + file);
    final GameState gs = gm().getGameState();
    closeWizards();
    if (gs.isGameStarted()) {
      if (!bool(body, "discardCurrent")) {
        throw new ApiException(409, "A game is already open. Pass discardCurrent=true to close it without saving.");
      }
      gs.setModified(false);
      gs.setup(false);
    }
    gs.loadGame(f, false, true);
    events.bump();
    return Map.of("ok", true, "file", file);
  }

  /** Steps through a loaded .vlog (PBEM): one step, or all remaining with all=true. */
  Map<String, Object> replayStep(Map<String, Object> body) throws Exception {
    final Logger l = gm().getLogger();
    if (!(l instanceof BasicLogger)) throw new ApiException(404, "No log replay available.");
    final BasicLogger bl = (BasicLogger) l;
    final Method step = BasicLogger.class.getDeclaredMethod("step");
    step.setAccessible(true);
    int n = 0;
    final boolean all = bool(body, "all");
    while (bl.hasMoreCommands() && (all || n == 0) && n < 100000) {
      step.invoke(bl);
      n++;
    }
    events.bump();
    return Map.of("ok", true, "steps", n, "remaining", bl.hasMoreCommands());
  }

  // =============================================================== helpers

  private static void requireGame() {
    if (!gm().getGameState().isGameStarted()) throw new ApiException(409, "No game is open.");
  }

  static GamePiece findPiece(String id) {
    if (id == null) throw new ApiException(400, "Missing 'piece' (a piece id from /api/pieces).");
    final GamePiece p = gm().getGameState().getPieceForId(id);
    if (p == null) throw new ApiException(404, "No piece with id " + id);
    return p;
  }

  private static boolean matchesMap(VASSAL.build.module.Map m, String name) {
    return name.equals(m.getMapName()) || name.equals(m.getConfigureName()) || name.equals(m.getId())
      || name.equalsIgnoreCase(m.getLocalizedMapName());
  }

  static VASSAL.build.module.Map findMap(String name, boolean required) {
    for (final VASSAL.build.module.Map m : VASSAL.build.module.Map.getMapList()) {
      if (matchesMap(m, name)) return m;
    }
    final List<String> names = new ArrayList<>();
    for (final VASSAL.build.module.Map m : VASSAL.build.module.Map.getMapList()) names.add(m.getMapName());
    throw new ApiException(404, "No map '" + name + "'. Maps: " + names);
  }

  private static BoardPicker boardPicker(VASSAL.build.module.Map map) {
    final List<BoardPicker> l = map.getComponentsOf(BoardPicker.class);
    return l.isEmpty() ? null : l.get(0);
  }

  /** location (hex/zone/region name), or x+y in map pixels, optionally limited to one board. */
  private static Point resolvePoint(VASSAL.build.module.Map map, Map<String, Object> body) {
    final String loc = str(body, "location");
    final String boardName = str(body, "board");
    if (loc == null) {
      if (body.get("x") instanceof Number && body.get("y") instanceof Number) {
        return new Point(((Number) body.get("x")).intValue(), ((Number) body.get("y")).intValue());
      }
      throw new ApiException(400, "Give a destination: 'location' (e.g. a hex like \"1419\" or a zone name) or 'x' and 'y'.");
    }
    final Zone z = map.findZone(loc);
    if (z != null && (boardName == null || boardName.equals(z.getBoard().getName()))) {
      return z.getCenter();
    }
    final Region r = map.findRegion(loc);
    if (r != null && (boardName == null || boardName.equals(r.getBoard().getName()))) {
      final Rectangle b = r.getBoard().bounds();
      return new Point(r.getOrigin().x + b.x, r.getOrigin().y + b.y);
    }
    for (final Board b : map.getBoards()) {
      if (boardName != null && !boardName.equals(b.getName())) continue;
      final MapGrid g = b.getGrid();
      if (g == null) continue;
      try {
        final Point p = g.getLocation(loc);
        if (p != null) {
          p.translate(b.bounds().x, b.bounds().y);
          if (b.bounds().contains(p)) return p;     // grids happily invent hexes beyond the board edge
        }
      }
      catch (MapGrid.BadCoords | RuntimeException ignored) {
        // try the next board
      }
    }
    throw new ApiException(404, "Location '" + loc + "' not found on map '" + map.getMapName() + "'.");
  }

  static KeyStroke parseKey(String key) {
    if (key.startsWith("named:")) return new NamedKeyStroke(key.substring(6)).getKeyStroke();
    String k = key.trim().replace('+', ' ').replace("-", " ");
    final String[] parts = k.split("\\s+");
    final StringBuilder sb = new StringBuilder();
    for (int i = 0; i < parts.length; i++) {
      final String w = parts[i];
      if (i < parts.length - 1) sb.append(w.toLowerCase(Locale.ROOT)).append(' ');
      else sb.append(w.toUpperCase(Locale.ROOT));
    }
    final KeyStroke ks = KeyStroke.getKeyStroke(sb.toString());
    if (ks == null) throw new ApiException(400, "Cannot parse key '" + key + "'. Use e.g. \"ctrl F\" or \"named:MyKey\".");
    return ks;
  }

  static String str(Map<String, Object> m, String k) {
    final Object v = m.get(k);
    return v == null ? null : String.valueOf(v);
  }

  static boolean bool(Map<String, Object> m, String k) {
    final Object v = m.get(k);
    return Boolean.TRUE.equals(v) || "true".equalsIgnoreCase(String.valueOf(v)) || "1".equals(String.valueOf(v));
  }

  @SuppressWarnings("unused")
  private static Collection<GamePiece> drain(PieceIterator it) {
    final List<GamePiece> l = new ArrayList<>();
    while (it.hasMoreElements()) l.add(it.nextPiece());
    return l;
  }
}
