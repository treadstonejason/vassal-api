"""
ava_leningrad.py - "A Victory Awaits" (MMP), Leningrad scenario (rule 18.1), on top of vassal_bridge.

Turns the raw VASSAL pieces into game objects an AI can reason about (units, HQs, chits,
hexes, turn), encodes the rule numbers an AI needs (stacking, command range, ZOC, CRT, TEC),
and wraps the moves a player makes (move, flip, eliminate, draw a chit, ...).

    from ava_leningrad import Leningrad
    g = Leningrad()                     # finds the running bridge
    v = g.view()                        # snapshot of the game
    for u in v.units("Soviet", where="map"):
        print(u.label, u.hex, "flipped" if u.flipped else "")
    hq = v.hq("8A")
    print([u.label for u in v.activated_by(hq)])   # rule 8.1: all own units within 4 hexes

Unit strengths are printed on the counter pictures, not stored in the module, so they come
from data/leningrad_units.csv (fill it in). Terrain and hexsides come from
data/leningrad_terrain.csv and data/leningrad_hexsides.csv, made with the map editor.
"""
from collections import deque
import csv
import heapq
import math
import os
import random
import re
from dataclasses import dataclass, field

from vassal_bridge import Bridge, BridgeError, find_bridge

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data")

# --------------------------------------------------------------------------- module layout
MAP = "Maps"                         # the main map window
BOARD = "Leningrad"                  # board chosen for this scenario
DISPLAY = "Leningrad Display"        # scenario card: turn track + boxes
ACTIVATIONS = "Activations"          # chit cup and chit boxes
AVAILABLE_BOX = {"Axis": "LeninGerU", "Soviet": "LeninSovU"}
ELIMINATED_BOX = "LeninElimU"
CUP = "Draw Pile"                    # the deck that plays the role of the cup
CURRENT_CHIT = "Current Chit"
CHIT_POOL = {"Axis": "Axis Available", "Soviet": "Soviet Available"}
USED_CHITS = {"Axis": "Used Axis Chits", "Soviet": "Used Soviet Chits"}
SIDES = ("Axis", "Soviet")

# --------------------------------------------------------------------------- rules
_RNG = random.SystemRandom()   # chit draws (5.0 #2)
STACK_LIMIT = 2                      # 3.1 (HQs count; fortress markers don't, 14.2)
COMMAND_RANGE = 4                    # 8.2
ZOC_MP = 2                           # 9.2: +2 MP to enter or to leave an enemy ZOC
LAST_TURN = 9                        # 18.1: game ends after the Supply Check on turn 9
AXIS_VP_TO_WIN = 54                  # 18.1
MAX_FORTRESS_HEXES = 3               # 18.1: one fortress step per Supply Check from turn 4

# Leningrad scenario turn track (printed on the Leningrad Display).
TURN_TRACK = {
    1: dict(date="22 Jun 41", ger=4, su=2, reinf=None,
            new="GER 4Pz, 16A, 18A, Manstein; SU 8A, 11A; Supply Check", note="Surprise Attack (15.1)"),
    2: dict(date="30 Jun 41", ger=4, su=3, reinf=None, new="SU 27A"),
    3: dict(date="10 Jul 41", ger=4, su=4, reinf=None, new="SU 23A"),
    4: dict(date="20 Jul 41", ger=5, su=5, reinf=dict(ger=2, su=6),
            new="Axis Reinforcements; Soviet Reinforcements; Soviet Army x1",
            note="Axis supply check begins; Soviet fortresses available"),
    5: dict(date="30 Jul 41", ger=5, su=5, reinf=dict(ger=2, su=6), new="Soviet Army x1"),
    6: dict(date="10 Aug 41", ger=5, su=5, reinf=dict(ger=2, su=6), new="Soviet Army x1"),
    7: dict(date="20 Aug 41", ger=5, su=5, reinf=dict(ger=2, su=6), new="Soviet Army x1",
            note="3PzG transfer: 3 units arrive with the Axis Reinforcements"),
    8: dict(date="30 Aug 41", ger=5, su=6, reinf=dict(ger=2, su=6), new=None),
    9: dict(date="10 Sep 41", ger=5, su=6, reinf=dict(ger=2, su=6), new=None),
}
TURN_MARKER_Y0, TURN_ROW_HEIGHT = 216, 100   # Turn Marker y on the display for turn 1, row spacing

# Terrain Effects Chart. mp = (mechanized, foot); shifts = CRT columns left for the defender.
TEC = {
    "plains":      dict(mp=(1, 1), shifts=0, advance=2),
    "light_woods": dict(mp=(2, 1), shifts=1, advance=1),
    "heavy_woods": dict(mp=(3, 2), shifts=2, advance=1),
    "marsh":       dict(mp=(3, 2), shifts=1, advance=1),
    "major_city":  dict(mp=(1, 1), shifts=2, advance=1),
    "lake":        dict(mp=None, shifts=0, advance=0),      # no entry or crossing
    "sea":         dict(mp=None, shifts=0, advance=0),      # all-sea: no entry, no ZOC into it
    "water":       dict(mp=None, shifts=0, advance=0),      # old name for lake/sea
}
CITY_EXTRA_SHIFT = 1        # a (non-major) city adds 1 shift to the hex's other terrain
MINOR_RIVER_MP = 1          # +1 MP to cross; attacker strength halved across any river

# Combat Results Table (Charts & Tables card). Columns are odds; rows are die 1-6.
CRT_COLUMNS = ["1-1", "1.5-1", "2-1", "3-1", "4-1", "5-1", "6-1", "7-1", "8-1", "9-1", "10+"]
CRT = {
    1: ["A2", "A1", "A1", "-", "-", "R", "R", "RR", "RR", "1RR", "1RR"],
    2: ["A1", "A1", "-", "-", "R", "R", "RR", "RR", "1RR", "1RR", "2RR"],
    3: ["A1", "-", "-", "R", "R", "RR", "RR", "1RR", "1RR", "2RR", "2RR"],
    4: ["-", "-", "R", "R", "RR", "RR", "1RR", "1RR", "2RR", "2RR", "3RR"],
    5: ["-", "R", "R", "RR", "RR", "1RR", "1RR", "2RR", "2RR", "3RR", "3RR"],
    6: ["R", "R", "RR", "RR", "1RR", "1RR", "2RR", "2RR", "3RR", "3RR", "4RR"],
}


def odds_column(attack, defense, shifts=0):
    """
    Rule 10.3: strength ratio rounded down to a CRT column, then shifted left `shifts` times.
    Ratios above 10:1 start at the 10:1 column. Returns the column index, or None if the
    attack is cancelled (below 1:1 after shifts).
    """
    if defense <= 0:
        idx = len(CRT_COLUMNS) - 1
    else:
        if attack < defense:
            return None
        r = attack / defense
        if r < 1.5:
            idx = 0
        elif r < 2:
            idx = 1
        else:
            idx = min(int(math.floor(r)), 10)          # 2:1 -> column 2 ... 10:1 -> 10
    idx -= shifts
    return idx if idx >= 0 else None



def result_distribution(column_index):
    """Probability of each result for a column (one six-sided die)."""
    out = {}
    for die in range(1, 7):
        r = CRT[die][column_index]
        out[r] = out.get(r, 0) + 1 / 6
    return out


# Which HQ a command chit activates (7.2). Manstein is the Axis interrupt for 4PzG (7.3).
CHIT_HQ = {"Manstein": "4PzG"}
AXIS_CHITS = {"4PzG", "16A", "18A", "Manstein", "Axis Reinforcement"}
SOVIET_CHITS = {"8A", "11A", "27A", "23A", "34A", "52A", "54A", "3SA", "Reserve", "Sov Reinforcement"}


# --------------------------------------------------------------------------- hex geometry
class HexMap:
    """Hex centres from the live module, with neighbours and distances (flat-topped, columns)."""

    def __init__(self, grid, dx, dy, terrain=None):
        self.pos = {g["name"]: (g["x"], g["y"]) for g in grid}
        self.dx, self.dy = dx, dy
        x0, y0 = grid[0]["x"], grid[0]["y"]
        self.axial = {}
        self.by_axial = {}
        for name, (x, y) in self.pos.items():
            q = round((x - x0) / dx)
            r = round((y - y0) / dy - q / 2)
            self.axial[name] = (q, r)
            self.by_axial[(q, r)] = name
        self.terrain = terrain or {}
        # computed once: this used to re-scan every terrain row on every call, and
        # in_play() is called a million times per game inside the movement search
        self._has_play_area = any(_yes(r.get("in_play")) for r in self.terrain.values())
        # and the per-hex facts are dictionary lookups rather than re-parsing csv strings in
        # the middle of the movement search
        self._terrain_of = {h: (r.get("terrain") or "plains") for h, r in self.terrain.items()}
        self._water = {h: t in ("lake", "sea", "water") for h, t in self._terrain_of.items()}
        self._in_play = {h: _yes(r.get("in_play")) for h, r in self.terrain.items()}
        self._supply = {h: (r.get("supply") or "").strip().lower() for h, r in self.terrain.items()}
        self._city = {h: _yes(r.get("city")) for h, r in self.terrain.items()}
        self.hexsides = load_hexsides()
        # TEC: a lake can be neither entered nor crossed. The printed map draws the lakes along
        # hexsides, and where a shore runs between two land hexes of the play area (Lake Peipus
        # and Pskov, Vortsjarv, Ilmen, Seliger, the Memel strait, Neva Bay) the two hexes are not
        # neighbours: no move, attack, ZOC, retreat, advance, LOC or command range across it
        # (3.2, 3.3, 8.2, 9.2, 10.1, 10.6, 10.7). The map editor marks these shores as "border"
        # hexsides; the play-area border always has water or a hex out of play on one side.
        self.lake_sides = frozenset(k for k, row in self.hexsides.items()
                                    if len(k) == 2 and _yes(row.get("border"))
                                    and all(x in self.pos and not self.is_water(x) and self.in_play(x) for x in k))
        self._nb = {}
        for h, (q, r) in self.axial.items():
            self._nb[h] = tuple(n for n in (self.by_axial[(q + a, r + b)] for a, b in self._DIRS
                                            if (q + a, r + b) in self.by_axial)
                                if frozenset((h, n)) not in self.lake_sides)
        # the movement and supply searches ask these millions of times a game: land inside the
        # play area as one set, and each hex's TEC movement cost (mechanized, foot; None where
        # impassable) - the same answers as is_water(), in_play() and TEC, looked up once
        self.open_land = frozenset(h for h in self.pos if not self.is_water(h) and self.in_play(h))
        self.tec_mp = {h: TEC.get(self.terrain_of(h), TEC["plains"])["mp"] for h in self.pos}
        self.land_nb = {h: tuple(n for n in nb if not self.is_water(n)) for h, nb in self._nb.items()}

    @property
    def hexsides(self):
        return self._hexsides

    @hexsides.setter
    def hexsides(self, rows):
        """{frozenset({a, b}): csv row}. Setting it also parses every hexside once into
        self._edge, keyed both ways: (river, road, railroad, start_line)."""
        self._hexsides = rows
        self._edge = {}
        for key, r in rows.items():
            pair = tuple(key)
            if len(pair) != 2:
                continue
            a, b = pair
            e = ((r.get("river") or "").strip().lower(), _yes(r.get("road")),
                 _yes(r.get("railroad")), _yes(r.get("start_line")))
            self._edge[(a, b)] = self._edge[(b, a)] = e

    def side(self, a, b):
        return self.hexsides.get(frozenset((a, b)), {})

    NO_EDGE = ("", False, False, False)

    def edge(self, a, b):
        """The hexside between a and b as (river, road, railroad, start_line):
        river is 'minor', 'major' or ''; the others are booleans."""
        return self._edge.get((a, b), self.NO_EDGE)

    @classmethod
    def from_bridge(cls, bridge, map_name=MAP, board=BOARD, terrain_csv=None):
        info = next(m for m in bridge.maps() if m["name"] == map_name)
        b = next((b for b in info["boards"] if b["name"] == board), None)
        if b is None:
            raise BridgeError(0, f"Board '{board}' is not in play on map '{map_name}'.")
        grid = bridge.grid(map_name, board)
        terrain = load_terrain(terrain_csv) if terrain_csv else load_terrain()
        return cls(grid, b["grid"]["dx"], b["grid"]["dy"], terrain)

    _DIRS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]

    def neighbours(self, h):
        return self._nb[h]

    def distance(self, a, b):
        (q1, r1), (q2, r2) = self.axial[a], self.axial[b]
        dq, dr = q1 - q2, r1 - r2
        return (abs(dq) + abs(dr) + abs(dq + dr)) // 2

    def within(self, h, n):
        """All hexes at distance <= n from h (including h)."""
        q, r = self.axial[h]
        out = []
        for a in range(-n, n + 1):
            for b in range(max(-n, -a - n), min(n, -a + n) + 1):
                k = (q + a, r + b)
                if k in self.by_axial:
                    out.append(self.by_axial[k])
        return out

    def command_range(self, h, n=None):
        """
        Rule 8.2: the hexes within n of h along a path that cannot cross impassable terrain
        or an all-sea hexside. Enemy units, ZOC, supply and rivers do not block it.
        Returns {hex: distance}.
        """
        n = COMMAND_RANGE if n is None else n
        dist = {h: 0}
        q = deque([h])
        while q:
            cur = q.popleft()
            if dist[cur] >= n:
                continue
            for nb in self.neighbours(cur):
                if nb in dist or self.is_water(nb):
                    continue
                dist[nb] = dist[cur] + 1
                q.append(nb)
        return dist

    def terrain_of(self, h):
        return self._terrain_of.get(h, "plains")

    def is_water(self, h):
        return self._water.get(h, False)

    def in_play(self, h):
        """Inside the Leningrad scenario's play area (needs in_play marks from the map editor)."""
        if not self._has_play_area:
            return h in self.pos            # no play area recorded yet: treat every hex as in play
        return self._in_play.get(h, False)

    def supply(self, h):
        """'axis', 'soviet' or '' for supply source hexes."""
        return self._supply.get(h, "")

    def is_city(self, h):
        return self._city.get(h, False)

    def defense_shifts(self, h):
        """Column shifts in the defender's favour for terrain in hex h (TEC)."""
        t = TEC.get(self.terrain_of(h), TEC["plains"])
        return t["shifts"] + (CITY_EXTRA_SHIFT if self.is_city(h) and self.terrain_of(h) != "major_city" else 0)

    def __contains__(self, h):
        return h in self.pos


def load_terrain(path=None):
    path = path or os.path.join(DATA, "leningrad_terrain.csv")
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {row["hex"]: row for row in csv.DictReader(f)}


def load_hexsides(path=None):
    """
    data/leningrad_hexsides.csv: one row per hexside with a feature.
    columns: hex_a, hex_b, river (minor/major/blank), road (Y/blank), railroad (Y/blank), start_line (Y/blank)
    Returned as {frozenset({a, b}): row}.
    """
    path = path or os.path.join(DATA, "leningrad_hexsides.csv")
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {frozenset((r["hex_a"], r["hex_b"])): r for r in csv.DictReader(f)}


def load_deployment(path=None):
    """
    data/leningrad_deployment.csv (from the map page's "Deployment CSV" button):
    hex, side, formation, kind  - kind is area, range, hex (deployment hex) or hq (HQ deployment hex).
    Returned as {formation: {"side": ..., "area": [...], "range": [...], "hex": [...], "hq": hex or None}}.
    """
    path = path or os.path.join(DATA, "leningrad_deployment.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = out.setdefault(r["formation"], {"side": r["side"], "area": [], "range": [], "hex": [], "hq": None})
            if r["kind"] == "hq":
                d["hq"] = r["hex"]
            elif r["kind"] in ("area", "range", "hex"):
                d[r["kind"]].append(r["hex"])
    return out


def _yes(v):
    return (v or "").strip().upper() in ("Y", "YES", "1", "TRUE")


def load_unit_stats(path=None):
    path = path or os.path.join(DATA, "leningrad_units.csv")
    if not os.path.exists(path):
        return {}
    out = {}
    by_name = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            stats = {}
            for k in ("attack", "defense", "movement", "reduced_attack", "reduced_defense", "reduced_movement"):
                v = (row.get(k) or "").strip()
                stats[k] = int(v) if v.lstrip("-").isdigit() else None
            stats["mechanized"] = (row.get("mechanized") or "").strip().upper() in ("Y", "YES", "1", "TRUE")
            stats["has_reduced_side"] = (row.get("has_reduced_side") or "Y").strip().upper() not in ("N", "NO", "0", "FALSE")
            if all(stats[k] is None for k in ("attack", "defense", "movement")):
                continue                      # row not filled in yet
            out[(row.get("side") or "", row["name"])] = stats
            by_name.setdefault(row["name"], []).append(stats)
    # fallback by bare name, but only when it cannot be ambiguous: 254 and 281 exist on
    # both sides, and a silent wrong lookup is worse than no lookup
    for name, entries in by_name.items():
        if all(e == entries[0] for e in entries):
            out[name] = entries[0]
    return out


# --------------------------------------------------------------------------- game objects
_HEX_MOVES = [0]      # bumped whenever any piece's hex changes (see View.at)


@dataclass
class Piece:
    id: str
    name: str
    kind: str              # unit, hq, fort, chit, control, standfast, ooc, turn, other
    side: str = None       # Axis / Soviet / None
    map: str = None
    hex: str = None        # hex name when on the main map board, else None
    box: str = None        # zone name when in a box (Available, Eliminated, chit boxes, ...)
    flipped: bool = None   # reduced side showing (units) / other face (markers)
    moved: bool = False
    movable: bool = False
    stack_index: int = None
    raw: dict = field(default=None, repr=False)
    stats: dict = field(default=None, repr=False)

    def __setattr__(self, name, value):
        if name == "hex":
            _HEX_MOVES[0] += 1
        object.__setattr__(self, name, value)

    @property
    def label(self):
        """Short unit id: '4Pz1Pz' -> '4Pz1Pz', 'Sov 8A23T' -> '8A23T', 'Sov 8A HQ' -> '8A HQ'."""
        return self.name[4:] if self.name.startswith("Sov ") else self.name

    @property
    def code(self):
        """Formation code for HQs ('8A', '4PzG') and chits ('8A', 'Manstein', 'Supply Check')."""
        if self.kind == "hq":
            return self.label[:-3].strip()
        if self.kind == "chit":
            n = re.sub(r"\(.*\)$", "", self.name).strip()
            return re.sub(r"\s*[Cc]hit$", "", n).strip()
        return None

    @property
    def attack(self):
        return self._stat("attack")

    @property
    def defense(self):
        return self._stat("defense")

    @property
    def movement(self):
        return self._stat("movement")

    def _stat(self, k):
        if not self.stats:
            return None
        if self.flipped and self.stats.get("reduced_" + k) is not None:
            return self.stats["reduced_" + k]
        return self.stats.get(k)


@dataclass
class Chit(Piece):
    masked: bool = False   # masked (hidden) – may still be known to its owner
    hidden: bool = False   # its identity is hidden from you


class View:
    """A snapshot of the game from your seat. Build with Leningrad.view()."""

    def __init__(self, game, raw_pieces, raw_decks, info):
        self.game = game
        self.info = info
        self.me = info.get("mySide")
        self.pieces = [self._wrap(p) for p in raw_pieces]
        self.decks = raw_decks
        self.by_id = {p.id: p for p in self.pieces}

    # ---- classification
    def _wrap(self, p):
        props = p.get("properties", {})
        name = p.get("name") or ""
        lvl = props.get("_Level")
        flipped = None if lvl is None else (lvl.lstrip("-").isdigit() and int(lvl) > 0)
        on_main = p.get("map") == MAP and p.get("board") == BOARD
        hexname = p.get("location") if on_main and p.get("zone") is None else None
        box = p.get("zone")
        common = dict(id=p["id"], name=name, map=p.get("map"), hex=hexname, box=box, flipped=flipped,
                      moved=props.get("Moved") == "true", movable=bool(p.get("movable")),
                      stack_index=p.get("stackIndex"), raw=p)
        typ = props.get("Type")
        side = props.get("Side")
        low = name.lower()
        if p.get("deck") or low.endswith("chit") or low.endswith("chit)") or "chit(" in low:
            masked = "(" in name or bool(p.get("obscured"))
            hidden = bool(p.get("obscured")) or name in ("?", "Axis Chit", "Soviet Chit")
            c = Chit(kind="chit", side=None, **common, masked=masked, hidden=hidden)
            code = c.code
            c.side = ("Axis" if code in AXIS_CHITS or name.startswith("Axis") else
                      "Soviet" if code in SOVIET_CHITS or name.startswith("Soviet") else None)
            return c
        if typ == "HQ":
            kind = "hq"
        elif typ == "Unit" or (side in SIDES and "Fort" not in name):
            kind = "unit"
        elif "Fort" in name:
            kind, side = "fort", "Soviet"
        elif "Control" in name:
            kind, side = "control", None
        elif "Stand Fast" in name:
            kind, side = "standfast", "Soviet"
        elif "OoC" in name or "Out of Command" in name:
            kind = "ooc"
        elif name == "Turn Marker":
            kind = "turn"
        else:
            kind = "other"
        if side not in SIDES:
            side = None if kind != "fort" else "Soviet"
        pc = Piece(kind=kind, side=side, **common)
        if kind in ("unit", "hq"):
            pc.stats = self.game.unit_stats.get((side or "", name)) or self.game.unit_stats.get(name)
        return pc

    # ---- queries
    def units(self, side=None, where="map", kinds=("unit", "hq")):
        """where: 'map' (on a hex), 'available', 'eliminated', 'any'."""
        out = []
        for p in self.pieces:
            if p.kind not in kinds or (side and p.side != side):
                continue
            if where == "map" and not p.hex:
                continue
            if where == "available" and p.box != AVAILABLE_BOX.get(p.side):
                continue
            if where == "eliminated" and p.box != ELIMINATED_BOX:
                continue
            out.append(p)
        return out

    def at(self, hexname, kinds=("unit", "hq")):
        # the pieces in each hex, in piece-list order, rebuilt only when a piece has moved
        # (any piece's hex changed) or the piece list has grown since the last call
        key = (_HEX_MOVES[0], len(self.pieces))
        idx = self.__dict__.get("_at_index")
        if idx is None or idx[0] != key:
            by_hex = {}
            for p in self.pieces:
                by_hex.setdefault(p.hex, []).append(p)
            idx = self._at_index = (key, by_hex)
        return [p for p in idx[1].get(hexname, ()) if p.kind in kinds]

    def occupant_side(self, hexname):
        s = {p.side for p in self.at(hexname)}
        return s.pop() if len(s) == 1 else (None if not s else "mixed")

    def hq(self, code):
        for p in self.pieces:
            if p.kind == "hq" and p.code == code:
                return p
        return None

    def hqs(self, side=None, where="map"):
        return [p for p in self.units(side, where) if p.kind == "hq"]

    def chits(self, side=None):
        return [p for p in self.pieces if isinstance(p, Chit) and (side is None or p.side == side)]

    def chits_in(self, box):
        return [p for p in self.chits() if p.box == box]

    def current_chit(self):
        cur = self.chits_in(CURRENT_CHIT)
        return cur[-1] if cur else None

    def cup(self):
        return next((d for d in self.decks if d["name"] == CUP), None)

    def turn(self):
        t = next((p for p in self.pieces if p.kind == "turn" and p.map == DISPLAY), None)
        if t is None:
            return None
        # plain rounding, not Python's banker's rounding, so a half-row lands on a turn
        row = math.floor((t.raw["y"] - TURN_MARKER_Y0) / TURN_ROW_HEIGHT + 0.5)
        return max(1, min(LAST_TURN, row + 1))

    def control(self):
        """Major-city control markers: {hex: piece}. Check which face means which side in your module."""
        return {p.hex: p for p in self.pieces if p.kind == "control" and p.hex}

    def major_city_hexes(self):
        return set(self.control())

    def enemy_zoc(self, side):
        """3.2: hexes adjacent to enemy units/HQs (not into water when terrain data is loaded)."""
        cache = getattr(self, "_ezoc_cache", None)
        if cache is None:
            cache = self._ezoc_cache = {}
        if side in cache:
            return cache[side]
        hm = self.game.hexmap
        enemy = "Soviet" if side == "Axis" else "Axis"
        z = set()
        for u in self.units(enemy, "map"):
            for n in hm.neighbours(u.hex):
                if not hm.is_water(n):
                    z.add(n)
        # 14.2: enemy zones of control have no effect on a hex with a fortress marker
        z -= {q.hex for q in self.pieces if q.kind == "fort" and q.side == side and q.hex}
        cache[side] = z
        return z

    def stack_room(self, hexname, side):
        """How many more of `side`'s units fit in a hex (0 if enemy occupied)."""
        occ = self.at(hexname)
        if any(p.side != side for p in occ):
            return 0
        return max(0, STACK_LIMIT - len(occ))

    def reachable(self, unit, mp=None, ignore_stacking=False):
        """
        Hexes `unit` can reach with normal movement this segment (9.2), as {hex: MP spent}.
        Uses TEC costs (mechanized vs foot), +2 MP to enter and +2 to leave an enemy ZOC,
        +1 MP for minor rivers, the major-river rule, roads at 1 MP, no entry into water
        or enemy-occupied hexes, Soviets never crossing the start line, and stacking at the end.
        River/road data come from data/leningrad_hexsides.csv; without it they are ignored.
        """
        hm = self.game.hexmap
        if not unit.hex:
            return {}
        mp = mp if mp is not None else (unit.movement if unit.movement is not None else 4)
        mech = bool(unit.stats and unit.stats.get("mechanized"))
        ezoc = self.enemy_zoc(unit.side)
        enemy = {p.hex for p in self.units("Soviet" if unit.side == "Axis" else "Axis", "map")}
        best = {unit.hex: 0}
        frontier = [(0, unit.hex)]
        soviet = unit.side == "Soviet"
        col = 0 if mech else 1
        edges, no_edge = hm._edge, hm.NO_EDGE
        nbs, open_land, tec_mp = hm._nb, hm.open_land, hm.tec_mp
        while frontier:
            spent, h = heapq.heappop(frontier)
            if spent > best.get(h, 1e9):
                continue
            for n in nbs[h]:
                if n in enemy or n not in open_land:
                    continue
                river, road, rail, start_line = edges.get((h, n), no_edge)
                if soviet and start_line:
                    continue
                mpc = tec_mp[n]
                if mpc is None:
                    continue
                cost = 1 if road else mpc[col]
                bridged = road or rail
                if river == "minor" and not bridged:
                    cost += MINOR_RIVER_MP
                if river == "major" and not bridged:
                    # must start adjacent and spend the whole allowance; not from/into enemy ZOC
                    if h != unit.hex or h in ezoc or n in ezoc:
                        continue
                    cost = mp
                if n in ezoc:
                    cost += ZOC_MP
                if h in ezoc:
                    cost += ZOC_MP
                total = spent + cost
                if total <= mp and total < best.get(n, 1e9):
                    best[n] = total
                    heapq.heappush(frontier, (total, n))
        # 3.1: the stacking limit applies at the end of movement
        if ignore_stacking:
            return dict(best)
        return {h: c for h, c in best.items() if h == unit.hex or self.stack_room(h, unit.side) > 0}

    def activated_by(self, hq):
        """
        8.1/8.2: own combat units within command range of the HQ (the HQ itself is active
        too; other HQs never are). Command range is a path blocked by impassable terrain,
        not a radius - see HexMap.command_range().
        """
        if not hq or not hq.hex:
            return []
        reach = self.game.hexmap.command_range(hq.hex, COMMAND_RANGE)
        return [u for u in self.units(hq.side, "map", kinds=("unit",)) if u.hex in reach]


# --------------------------------------------------------------------------- the game
class Leningrad:
    def __init__(self, bridge=None, side=None, units_csv=None, terrain_csv=None):
        self.b = bridge or find_bridge(side)
        self.unit_stats = load_unit_stats(units_csv)
        self.deployment = load_deployment()     # formation -> set-up hexes and HQ hex (rule 4.0)
        self._terrain_csv = terrain_csv
        self._hexmap = None

    @property
    def hexmap(self):
        if self._hexmap is None:
            self._hexmap = HexMap.from_bridge(self.b, terrain_csv=self._terrain_csv)
        return self._hexmap

    # ---- setup
    def start(self, side, discard_current=False):
        """Start the Leningrad scenario (Leningrad board) seated as `side`."""
        r = self.b.new_game(boards={MAP: BOARD}, side=side, discard_current=discard_current)
        self._hexmap = None
        return r

    def view(self):
        """Snapshot of everything in the Leningrad scenario (main map, Leningrad Display, chit cup)."""
        pieces = [p for p in self.b.pieces() if p.get("map") in (MAP, DISPLAY, ACTIVATIONS)]
        pieces = [p for p in pieces if p.get("map") != MAP or p.get("board") == BOARD]
        return View(self, pieces, self.b.decks(), self.b.info())

    # ---- unit actions (each one is logged and sent to the opponent like a human action)
    def move(self, unit, hexname, why=None, force=False):
        """
        Move a piece to a hex (or to a box, when called with a box name on the main map).
        `why` is a free-text note ("move", "advance", "retreat") - the AI policy passes it
        positionally, so it must never land in `force` (it used to, and every AI move then
        skipped the stacking check below).
        VASSAL does not enforce stacking and rule 3.1 applies at the conclusion of movement,
        so unless force=True this refuses a destination held by the enemy or already at the
        stacking limit. It re-reads the board first: a stale View is the easy way to overstack
        without noticing.
        """
        if not force and hexname in self.hexmap.pos:
            view = self.view()
            current = view.by_id.get(unit.id, unit)
            if current.hex and current.hex != hexname:
                if any(p.side != current.side for p in view.at(hexname)):
                    raise ValueError(f"{hexname} is occupied by the other side (3.1)")
                if current.kind in ("unit", "hq") and view.stack_room(hexname, current.side) <= 0:
                    raise ValueError(f"{hexname} already holds {STACK_LIMIT} units (3.1)")
        hook = getattr(self, "on_move", None)       # the sidecar: cities and Leningrad (3.4, 18.1)
        if hook is not None and hexname in self.hexmap.pos:
            hook(unit, hexname, why)
        return self.b.move(unit.id, location=hexname, map=MAP, board=BOARD)

    def flip(self, unit):
        """Take a step loss / restore: toggles the reduced side (10.5)."""
        return self.b.command(unit.id, "Flip")

    def eliminate(self, unit):
        return self.b.command(unit.id, "Eliminated")

    def to_available(self, unit):
        return self.b.command(unit.id, "Send to Available Box")

    def restore_available(self, side=None):
        """
        Units enter from the Available box at full strength, whatever state they left the map in
        (4.0: units start at full strength; 12.3 and 11.2 bring them back as "normal
        reinforcements"; the user's ruling). Flips every reduced unit waiting in the box(es)
        back to its full-strength side and returns them. Reads the board afresh: a unit that
        took two steps at once is reduced on the board but not yet in the caller's view.
        """
        reduced = [u for u in self.view().units(side, "available") if u.flipped]
        for u in reduced:
            self.flip(u)
        return reduced

    def place_reinforcement(self, unit, hexname):
        return self.move(unit, hexname)

    # ---- chit actions
    def chit_to_cup(self, chit):
        """Selection Phase (6.0): put one of your chits in the cup. The cup is face down, so
        its name is remembered here (by piece id) for the AI's look-ahead."""
        if chit.code and chit.code != "?":
            self.__dict__.setdefault("chit_codes", {})[chit.id] = chit.code
        return self.b.move(chit.id, map=ACTIVATIONS, location=CUP)

    def draw_chit(self):
        """
        Command Phase (5.0 #2): draw one chit at random from the cup into 'Current Chit'.
        Returns its id. Taking the deck's top piece is NOT random: chits sit in the order they
        were put in, so every game drew the same sequence. The bridge lists the cup's contents
        and we pick one with the system RNG.
        """
        cup = next((d for d in self.b.decks() if d["name"] == CUP), None)
        if not cup or not cup.get("count"):
            return None
        contents = [c for c in (cup.get("pieces") or []) if c]
        pick = _RNG.choice(contents) if contents else cup.get("top")
        if not pick:
            return None
        self.b.move(pick, map=ACTIVATIONS, location=CURRENT_CHIT)
        return pick

    def finish_chit(self, chit, side):
        """After resolving (7.1 #4): place the chit face up in the used-chits box."""
        return self.b.move(chit.id, map=ACTIVATIONS, location=USED_CHITS[side])

    # ---- misc
    def roll(self):
        """Roll the module's 1d6 button; returns the number."""
        text = self.b.roll("1d6")
        m = re.search(r"=\s*(\d+)", text)
        return int(m.group(1)) if m else None

    def say(self, text):
        return self.b.chat(text)
