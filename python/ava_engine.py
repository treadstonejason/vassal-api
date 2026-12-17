"""
ava_engine.py - the AVA rules engine on top of ava_leningrad.py.

Everything here is a rules fact or a plan: what the rulebook allows, and what would
happen if a decision were made. Deliberately no strategy - choosing which unit takes a
step loss, or which hex to advance into, is left to the caller (or a future AI), but the
*legality* of every answer is checked here.

Rule numbers refer to the AVA rulebook (AVA_Rules_080322.pdf). Everything implemented in
this file was read out of that rulebook, not inferred from the module.

    from ava_leningrad import Leningrad
    import ava_engine as E
    g = Leningrad(); v = g.view()

    d = E.Deployment()
    d.violations(v)                 # [] when the setup is legal
    plan = d.solve(v)               # {piece id: hex}
    d.apply(g, plan)                # actually move the pieces

    E.command_range_hexes(v, "0724")            # 8.2, a path not a radius
    E.reachable_strategic(v, unit)              # 9.3
    E.supply_check(v)                           # 11.0
    E.plan_combat(v, attackers, "0725")         # 10.2-10.4
    E.vp_score(v)                               # 16.1-16.3
"""
import copy
import heapq
from collections import deque
from dataclasses import dataclass, field

from ava_leningrad import (COMMAND_RANGE, CRT, CRT_COLUMNS, ELIMINATED_BOX, AVAILABLE_BOX,
                           SIDES, STACK_LIMIT, TEC, TURN_TRACK, _yes, load_deployment)

# ------------------------------------------------------------------ rulebook constants
MAX_MECH_ACTIVATION = None      # 17.5 (OPTIONAL rule, "favors the Soviets"): set to 10 to
                                # limit a German HQ to 10 mechanized units per activation
AXIS_SUPPLY_FROM_TURN = 4       # 15.1 Axis units do not check supply on turns 1-3
AXIS_LOC_FROM_RAIL = 6          # 3.3 Axis LOC may run 6 hexes past an eligible railroad hex
COMMAND_RANGE_HEXES = COMMAND_RANGE   # 8.2 = 4 hexes (3 intervening)

LENINGRAD_CITIES = ("3602", "3603", "3702")   # 16.2 the Leningrad major city hexes

VP_MAJOR_CITY = 10              # 16.1
VP_MAJOR_CITY_NO_LOC = 5
VP_GERMAN_MECH_ON_BOARD = 1     # 16.1
VP_SOVIET_MECH_DEAD = 1         # 16.1
VP_STAND_FAST = 5               # 16.2
VP_STAND_FAST_NO_LOC = 2
VP_BREAKTHROUGH = 10            # 16.3
VP_BREAKTHROUGH_NO_LOC = 5
AXIS_VP_TO_WIN_LENINGRAD = 54   # 18.1

# Which face of a control marker means which side. Verified against rule 3.4: at the start
# of play the hexes east of the red start line are Soviet-controlled and those west are
# Axis-controlled, so the initial level of the Konigsberg/Kaunas/Tallinn/Riga markers gives
# the Axis face. See check_control_levels().


# ------------------------------------------------------------------ small helpers
def load_ai_deployment(path=None):
    """
    data/leningrad_ai_deployment.csv (written by optimize_deployment.py): side, unit, hex -
    the start hex found best for each unit, as {(side, unit name): hex}. {} when missing.
    """
    import csv
    import os
    from ava_leningrad import DATA
    path = path or os.path.join(DATA, "leningrad_ai_deployment.csv")
    if not os.path.exists(path):
        return {}
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("side") and row.get("unit") and row.get("hex"):
                out[(row["side"], row["unit"])] = row["hex"].strip().zfill(4)
    return out


def enemy_of(side):
    return "Soviet" if side == "Axis" else "Axis"


def _river(hm, a, b):
    return hm.edge(a, b)[0]


def _road(hm, a, b):
    return hm.edge(a, b)[1]


def _rail(hm, a, b):
    return hm.edge(a, b)[2]


def _start_line(hm, a, b):
    return hm.edge(a, b)[3]


def _formations():
    return load_deployment()


def formation_of(name, side, start_hex=None, zones=None):
    """
    Which deployment formation a piece belongs to (rule 4.0).
    Soviet unit names carry their army ('Sov 8A23T'), German ones their formation
    ('16A12'), and a Panzergruppe prints as '4PzG' on its HQ but '4Pz' on its units.
    Anything left over is matched by where the module sets it up.
    """
    zones = zones if zones is not None else _formations()
    label = name[4:] if name.startswith("Sov ") else name
    prefixes = []
    for f in zones:
        prefixes.append((f[:-1] if f.endswith("G") else f, f))
    for prefix, f in sorted(prefixes, key=lambda t: -len(t[0])):
        if label.startswith(prefix):
            return f
    if start_hex:
        for f, z in zones.items():
            if start_hex in set(z["area"]) | set(z["range"]) | set(z["hex"]) | {z["hq"]}:
                return f
    return None


# ------------------------------------------------------------------ 8.2 command range
def command_range_hexes(view, hq_hex, n=COMMAND_RANGE_HEXES):
    """
    Rule 8.2: command range is a *path* of at most n hexes that cannot cross impassable
    terrain or all-sea hexsides. Enemy units, ZOC, supply and rivers do not block it.
    The path stays on land inside the play area: the hexes outside it on this map are the
    open sea, the Gulf of Riga and the open lakes (it used to cross them), and land the
    scenario does not use. Returns {hex: distance}.
    """
    hm = view.game.hexmap
    dist = {hq_hex: 0}
    q = deque([hq_hex])
    land = hm.open_land
    while q:
        h = q.popleft()
        if dist[h] >= n:
            continue
        for nb in hm.neighbours(h):
            if nb in dist or nb not in land:
                continue
            dist[nb] = dist[h] + 1
            q.append(nb)
    return dist


def activated_units(view, hq, mech_limit=None):
    """
    Rule 8.1/8.2: every non-HQ unit inside the HQ's command range. Rule 17.5 caps a German
    HQ at 10 mechanized units; when that bites, the mechanized units are returned
    separately so the caller can choose which ten to activate (None = no cap).
    Returns (units, spare_mechanized).
    """
    if hq is None or not hq.hex:
        return [], []
    reach = command_range_hexes(view, hq.hex)
    inside = [u for u in view.units(hq.side, "map", kinds=("unit",))
              if u.hex in reach]
    mech = [u for u in inside if _is_mech(u)]
    if mech_limit is None or len(mech) <= mech_limit:
        return inside, []
    keep = mech[:mech_limit]
    spare = mech[mech_limit:]
    return [u for u in inside if u not in spare], spare


def _is_mech(unit):
    return bool(unit.stats and unit.stats.get("mechanized"))


# ------------------------------------------------------------------ 9.3 strategic movement
def reachable_strategic(view, unit, ignore_stacking=False):
    """
    Rule 9.3: along roads only, 1/2 MP per hex, the unit must start on a road, must stay on
    it the whole way, and neither its starting hex nor any hex it enters may be in an enemy
    ZOC. Railroads cannot be used. Returns {hex: MP spent} (MP in whole/half units).
    ignore_stacking: leave out the 3.1 check on the destination (the move checker tests
    stacking against the board after the move instead - with the unit itself already in its
    new hex, testing it here would make that hex look full).
    """
    hm = view.game.hexmap
    if not unit.hex or not unit.movement:
        return {}
    ezoc = view.enemy_zoc(unit.side)
    if unit.hex in ezoc:
        return {}
    enemy = {p.hex for p in view.units(enemy_of(unit.side), "map")}
    allow = 2 * unit.movement                 # half-MP units
    best = {unit.hex: 0}
    q = deque([unit.hex])
    nbs, edges, no_edge, open_land = hm._nb, hm._edge, hm.NO_EDGE, hm.open_land
    soviet = unit.side == "Soviet"
    while q:
        h = q.popleft()
        for n in nbs[h]:
            if n in best:
                continue
            e = edges.get((h, n), no_edge)
            if not e[1]:
                continue
            if n in enemy or n not in open_land:
                continue
            if n in ezoc:
                continue
            if soviet and e[3]:
                continue
            total = best[h] + 1
            if total > allow:
                continue
            best[n] = total
            q.append(n)
    if ignore_stacking:
        return {h: c / 2.0 for h, c in best.items()}
    return {h: c / 2.0 for h, c in best.items()
            if h == unit.hex or view.stack_room(h, unit.side) > 0}


# ------------------------------------------------------------------ 3.3 line of communications
def _supply_sources(hm, side):
    """The side's supply source hexes (map geography: computed once per map)."""
    cache = hm.__dict__.setdefault("_ava_sources", {})
    if side not in cache:
        want = "axis" if side == "Axis" else "soviet"
        cache[side] = [h for h in hm.pos if hm.supply(h) == want]
    return cache[side]


class Supply:
    """
    Rule 3.3 lines of communications, and 11.0 supply checks.

    Soviet: any length of contiguous hexes from a Soviet supply source, never across the red
    start line. Axis: uninterrupted railroad from an Axis supply source, then up to 6 further
    hexes. Both: may not enter an enemy-occupied hex, may not pass through a hex in an enemy
    ZOC unless a friendly unit is in it, may not enter lake/sea.
    """

    def __init__(self, view, side, reinforcement=False, soviet_road=False):
        self.view = view
        self.side = side
        self.reinforcement = reinforcement      # 12.1: EZOC blocks even with friends in it
        self.soviet_road = soviet_road          # optional 17.4
        self.hm = view.game.hexmap
        self.enemy_hexes = {p.hex for p in view.units(enemy_of(side), "map")}
        self.friendly_hexes = {p.hex for p in view.units(side, "map")}
        self.ezoc = view.enemy_zoc(side)
        self.sources = _supply_sources(self.hm, side)
        # passable() as one set: water, enemy-occupied hexes, and enemy-ZOC hexes an LOC may
        # not pass through (any EZOC for a 12.1 reinforcement trace, else EZOC without friends)
        blocked = set(self.enemy_hexes)
        blocked.update(h for h in self.ezoc if reinforcement or h not in self.friendly_hexes)
        self._blocked = blocked
        self._open = self.hm.open_land          # land inside the play area (2.1)
        self.reach = set()
        if self.sources:
            self.reach = self._axis_reach() if side == "Axis" else self._soviet_reach()
        self._dist = None
        # 3.3: an LOC may ENTER a hex in an enemy ZOC (it may not be passed *through* unless a
        # friendly unit holds it). So a hex in an EZOC can still be the destination of a trace.
        self.terminal = set()
        if self.reach:
            for h in self.ezoc:
                if (h in self.reach or h in self.enemy_hexes or self.hm.is_water(h)
                        or not self.hm.in_play(h)):
                    continue
                if any(n in self.reach for n in self.hm.neighbours(h)):
                    self.terminal.add(h)

    def passable(self, h):
        # inside the play area (2.1: hexes outside the scenario's thick black border are "off
        # the map", so an LOC cannot run round the outside of it), not water, not
        # enemy-occupied, and not an EZOC hex unless a friendly unit is in it (12.1: a
        # reinforcement LOC never enters an EZOC at all) - see self._blocked
        return h in self._open and h not in self._blocked

    @property
    def dist(self):
        """Hex distance back to the nearest supply source (computed on first use)."""
        if self._dist is None:
            self._dist = self._dist_field() if self.sources else {}
        return self._dist

    def _dist_field(self):
        """Hex distance back to the nearest supply source, for retreat direction (10.6 #6)."""
        open_land, blocked = self._open, self._blocked
        nbs, edges, no_edge = self.hm._nb, self.hm._edge, self.hm.NO_EDGE
        soviet = self.side == "Soviet"
        dist = {s: 0 for s in self.sources if s in open_land and s not in blocked}
        q = deque(dist)
        while q:
            h = q.popleft()
            for n in nbs[h]:
                if n in dist or n not in open_land or n in blocked:
                    continue
                if soviet and edges.get((h, n), no_edge)[3]:
                    continue
                dist[n] = dist[h] + 1
                q.append(n)
        return dist

    def _soviet_reach(self):
        hm = self.hm
        open_land, blocked = self._open, self._blocked
        nbs, edges, no_edge = hm._nb, hm._edge, hm.NO_EDGE
        seen = {h for h in self.sources if h in open_land and h not in blocked}
        q = deque(seen)
        while q:
            h = q.popleft()
            for n in nbs[h]:
                if n in seen or n not in open_land or n in blocked:
                    continue
                if edges.get((h, n), no_edge)[3]:     # 3.3 Soviet LOC may not cross the start line
                    continue
                seen.add(n)
                q.append(n)
        return seen

    def _axis_rail_set(self):
        """Hexes reachable from an Axis supply source along uninterrupted railroad."""
        open_land, blocked = self._open, self._blocked
        nbs, edges, no_edge = self.hm._nb, self.hm._edge, self.hm.NO_EDGE
        seen = set()
        q = deque()
        for s in self.sources:
            if s in open_land and s not in blocked:
                seen.add(s)
                q.append(s)
        while q:
            h = q.popleft()
            for n in nbs[h]:
                if (n in seen or n not in open_land or n in blocked
                        or not edges.get((h, n), no_edge)[2]):
                    continue
                seen.add(n)
                q.append(n)
        return seen

    def _axis_reach(self):
        rail = self._axis_rail_set()
        if not rail:
            return set()
        open_land, blocked, nbs = self._open, self._blocked, self.hm._nb
        seen = dict((h, 0) for h in rail)
        q = deque(rail)
        while q:
            h = q.popleft()
            if seen[h] >= AXIS_LOC_FROM_RAIL:
                continue
            for n in nbs[h]:
                if n in seen or n not in open_land or n in blocked:
                    continue
                seen[n] = seen[h] + 1
                q.append(n)
        return set(seen)

    def traced(self, hexname):
        return hexname in self.reach or hexname in self.terminal

    def in_supply(self, unit):
        return bool(unit.hex) and self.traced(unit.hex)


def supply_losses(view, side):
    """Rule 11.1 for one side: its units that cannot trace an LOC (each takes a step loss).
    Axis units do not check on turns 1-3 (15.1). Callers check the Soviet side, APPLY its
    losses, and only then check the Axis on the board as it is now (11.1 #2: Soviet units
    check supply first - an eliminated Soviet unit can reopen an Axis line)."""
    if side == "Axis" and (view.turn() or 1) < AXIS_SUPPLY_FROM_TURN:
        return []
    s = Supply(view, side)
    return [u for u in view.units(side, "map") if not s.in_supply(u)]


def supply_check(view):
    """
    Rule 11.0: every unit that cannot trace an LOC when the Supply Check chit is drawn takes
    a step loss. Soviet units check first (11.1 #2). Axis units do not check on turns 1-3
    (15.1). Returns {"Soviet": [...], "Axis": [...]} of units that will take a loss.
    """
    turn = view.turn() or 1
    out = {"Axis": [], "Soviet": []}
    for side in ("Soviet", "Axis"):                  # Soviet first, per 11.1
        if side == "Axis" and turn < AXIS_SUPPLY_FROM_TURN:
            continue
        s = Supply(view, side)
        out[side] = [u for u in view.units(side, "map") if not s.in_supply(u)]
    return out


# ------------------------------------------------------------------ 3.3 where an LOC can be cut
# Not a rule, a plan (for the AI): which hexes matter to a line of communications.

def loc_cut_values(view, side="Axis", sup=None, within=None):
    """
    {hex: how many of `side`'s units now in supply would lose their LOC (3.3) if one enemy
    unit stood in that hex} - for the empty hexes on or next to the railroad the Axis traces
    along. The enemy unit blocks its own hex and, by its ZOC, every hex around it without an
    Axis unit in it; a single one behind the front can cut off most of the army.

    Only the Axis: its LOC must run along a railroad, so it has places one unit can cut
    (the Soviet LOC may run any length over any land). `within(hex)` limits the hexes looked at.

    Fast: each unit's 6-hex trace back to the railroad is worked out once, and for each hex
    only the railroad is traced again - and the trace of any unit within 6 hexes of the
    blocked hexes.
    """
    if side != "Axis":
        return {}
    sup = sup or Supply(view, side)
    hm = sup.hm
    rail = sup._axis_rail_set()
    if not rail:
        return {}
    open_land, blocked, nbs = sup._open, sup._blocked, hm._nb
    # railroad links between the hexes the trace reaches now (it can only lose some)
    rail_nb = {h: [n for n in hm.neighbours(h) if n in rail and _rail(hm, h, n)] for h in rail}

    def trace_back(start, cut=(), limit=AXIS_LOC_FROM_RAIL):
        """The railroad hexes within `limit` passable hexes of `start`, and the trace's
        parent links (to find the path to each)."""
        parent = {start: None}
        depth = {start: 0}
        found = {start} if start in rail else set()
        q = deque([start])
        while q:
            h = q.popleft()
            d = depth[h]
            if d >= limit:
                continue
            for n in nbs[h]:
                if n in depth or n in cut or n not in open_land or n in blocked:
                    continue
                depth[n] = d + 1
                parent[n] = h
                if n in rail:
                    found.add(n)
                q.append(n)
        return found, parent

    def limit_for(start, ezoc):
        # 3.3: an LOC may end in an enemy ZOC hex next to the area it reaches - one hex more
        return AXIS_LOC_FROM_RAIL + (1 if start in ezoc else 0)

    # each supplied unit: the railroad hexes it can trace back to
    balls = []
    for u in view.units(side, "map"):
        if not u.hex or not sup.in_supply(u):
            continue
        found, parent = trace_back(u.hex, limit=limit_for(u.hex, sup.ezoc))
        if found:
            balls.append((u.hex, found, parent))
    if not balls:
        return {}

    def path_clear(parent, r, cut):
        while r is not None:
            if r in cut:
                return False
            r = parent[r]
        return True
    sources = [s for s in sup.sources if s in rail]
    friendly, enemy = sup.friendly_hexes, sup.enemy_hexes
    cands = set(rail)
    for r in rail:
        cands.update(hm.neighbours(r))
    out = {}
    for c in cands:
        if c not in open_land or c in enemy or c in friendly:
            continue
        if within is not None and not within(c):
            continue
        cut = {c} | {n for n in hm.land_nb[c] if n not in friendly}
        if cut & rail:
            seen = {s for s in sources if s not in cut}
            q = deque(seen)
            while q:
                h = q.popleft()
                for n in rail_nb[h]:
                    if n not in seen and n not in cut:
                        seen.add(n)
                        q.append(n)
        else:
            seen = rail          # the railroad is intact; the 6 hexes beyond it may not be
        ring = set(hm.neighbours(c))
        lost = 0
        for start, found, parent in balls:
            alive = found & seen
            if not alive:
                lost += 1
                continue
            if any(path_clear(parent, r, cut) for r in alive):
                continue
            # every known path runs through the cut: trace this unit again around it
            ezoc = sup.ezoc | ring
            again = trace_back(start, cut, limit_for(start, ezoc))[0]
            if again.isdisjoint(seen):
                lost += 1
        if lost:
            out[c] = lost
    return out


def loc_openers(view, side, sup=None):
    """
    {enemy-held hex: how many of `side`'s units now out of supply would trace an LOC (3.3)
    again if that hex were emptied} - the enemy units worth attacking to reopen a cut line.
    Looks at enemy units next to the area the LOC reaches and within 2 hexes of a cut-off
    unit, and for the Axis also those next to its railroad. When no single hex reopens the
    line but emptying all of them together would, each gets an equal share.
    """
    import copy
    sup = sup or Supply(view, side)
    hm = sup.hm
    cut = [u for u in view.units(side, "map") if u.hex and not sup.in_supply(u)]
    if not cut or not sup.sources:
        return {}
    area = sup.reach | sup.terminal
    near_rail = set()
    if side == "Axis":
        full = sup._axis_rail_set()
        for r in full:
            near_rail.add(r)
            near_rail.update(hm.neighbours(r))
    cut_hexes = {u.hex for u in cut}
    cands = set()
    for e in sup.enemy_hexes:
        nb = hm.neighbours(e)
        if not any(n in area for n in nb):
            continue
        if any(hm.distance(e, h) <= 2 for h in cut_hexes) or any(n in near_rail for n in nb) \
                or e in near_rail:
            cands.add(e)
    if not cands:
        return {}

    def regained(gone):
        others = sup.enemy_hexes - gone
        s = copy.copy(sup)
        s.enemy_hexes = others
        s.ezoc = {n for n in sup.ezoc if any(m in others for m in hm.neighbours(n))}
        s._blocked = set(others) | {h for h in s.ezoc if h not in sup.friendly_hexes}
        s.reach = s._axis_reach() if side == "Axis" else s._soviet_reach()
        s.terminal = {z for z in s.ezoc if z not in s.reach and z not in others
                      and not hm.is_water(z) and any(n in s.reach for n in hm.neighbours(z))}
        return sum(1 for u in cut if s.traced(u.hex))

    out = {}
    for e in cands:
        n = regained({e})
        if n:
            out[e] = n
    if not out and len(cands) > 1:
        n = regained(cands)
        if n:
            out = {e: n / len(cands) for e in cands}
    return out


# ------------------------------------------------------------------ 10.2-10.4 combat
@dataclass
class Attack:
    unit: object
    printed: int
    strength: float          # after the 10.3 river halving
    halved: bool
    across_river: str = ""


@dataclass
class Combat:
    target: str
    defenders: list
    attacks: list
    attack_total: float
    defense_total: int
    shifts: int
    column: int = None
    cancelled: bool = False
    fortress: bool = False
    note: str = ""

    @property
    def column_name(self):
        return None if self.column is None else CRT_COLUMNS[self.column]

    def results(self):
        """{result: probability} for one die, or {} when the attack is cancelled."""
        if self.cancelled or self.column is None:
            return {}
        out = {}
        for die in range(1, 7):
            r = CRT[die][self.column]
            out[r] = out.get(r, 0) + 1 / 6
        return out


def odds_column_exact(attack_total, defense_total, shifts=0):
    """
    Rule 10.3: total attack strength / total defense strength, nearest ratio rounding down in
    the defender's favour, then shifted left by the terrain shifts; below 1:1 the attack is
    cancelled and above 10:1 it is resolved on the 10:1 column.
    Halves are kept exact (rule 10.3 example: 5 + 1.5 + 1.5 = 8).
    """
    att2 = int(round(attack_total * 2))          # attack strength in halves
    if defense_total <= 0:
        idx = len(CRT_COLUMNS) - 1
    else:
        if att2 < 2 * defense_total:             # worse than 1:1
            return None
        if att2 < 3 * defense_total:             # 1:1
            idx = 0
        elif att2 < 4 * defense_total:           # 1.5:1
            idx = 1
        else:
            idx = min(att2 // (2 * defense_total), 10)
    idx -= shifts
    return idx if idx >= 0 else None


def may_attack(hm, unit, target_hex):
    """10.1: an attack cannot be made across a hexside, or into a hex, prohibited to normal
    movement: not into sea/lake or out of play, and for Soviet units never across the red
    start line (9.1: Soviet units may never move across it). Major rivers are not prohibited
    to normal movement (9.2) - they halve the attack (10.3). The Leningrad map has no
    mountains."""
    if not unit.hex or target_hex not in hm.pos:
        return False
    if hm.is_water(target_hex) or not hm.in_play(target_hex):
        return False
    if frozenset((unit.hex, target_hex)) in getattr(hm, "lake_sides", ()):      # TEC: no crossing a lake
        return False
    if unit.side == "Soviet" and _start_line(hm, unit.hex, target_hex):
        return False
    return True


def plan_combat(view, attackers, target_hex, ignore_rivers=False,
                excluded_from_defense=(), defenders=None):
    """
    Rule 10.2-10.3: combine the attacking units (halving those attacking across a river
    hexside, bridge or no bridge), combine the defending stack's defense, apply the terrain
    shifts of the defending hex, and find the CRT column.
    `excluded_from_defense` holds ids of units that already retreated this segment (10.3).
    `ignore_rivers` is for the surprise attack (15.1), where rivers are ignored.
    """
    hm = view.game.hexmap
    # 10.1: a unit that may not attack across its hexside with the target adds nothing (the
    # callers leave such units out already; this is the safety net)
    attackers = [a for a in attackers if may_attack(hm, a, target_hex)]
    if defenders is None:
        defenders = view.at(target_hex)
    defense_total = sum((d.defense or 0) for d in defenders if d.id not in excluded_from_defense)
    defense_total += fortress_defense(view, target_hex)      # 14.2: one defence per step
    attacks = []
    for a in attackers:
        printed = a.attack or 0
        river = _river(hm, a.hex, target_hex) if a.hex else ""
        halved = bool(river) and not ignore_rivers
        attacks.append(Attack(a, printed, printed / 2.0 if halved else float(printed),
                              halved, river))
    attack_total = sum(x.strength for x in attacks)
    shifts = hm.defense_shifts(target_hex)
    column = odds_column_exact(attack_total, defense_total, shifts) if attacks else None
    fort = any(p.kind == "fort" for p in view.at(target_hex, kinds=("fort",)))
    c = Combat(target_hex, list(defenders), attacks, attack_total, defense_total,
               shifts, column, column is None, fort)
    if any(x.halved for x in attacks):
        c.note = "attack strength halved across a river hexside (10.3)"
    return c


def resolve_combat(combat, die):
    """
    Rule 10.4: cross-reference the die on the CRT. Returns (result, defender_step_losses,
    defender_retreat_hexes). Fortress hexes convert retreats into step losses (14.2).
    The attacker's own losses are returned separately by attacker_losses().
    """
    if combat.cancelled or combat.column is None:
        return "cancelled", 0, 0
    result = CRT[die][combat.column]
    if combat.fortress and result not in ("-",) and not result.startswith("A"):
        return result, _fortress_steps(result), 0
    steps, retreats = _decode_result(result)
    return result, steps, retreats


def _decode_result(result):
    """A2 / - / R / RR / xRR (10.4)."""
    if result == "-":
        return 0, 0
    if result.startswith("A"):
        return 0, 0
    if result == "R":
        return 0, 1
    if result.endswith("RR"):
        steps = int(result[:-2]) if result[:-2] else 0
        return steps, 2
    return 0, 0


def _fortress_steps(result):
    """Rule 14.2: R becomes one step loss, RR two, 1RR three. No retreat."""
    if result == "R":
        return 1
    if result.endswith("RR"):
        return 2 + (int(result[:-2]) if result[:-2] else 0)
    return 0


def attacker_losses(result):
    """Rule 10.4: 'Ax' means the attacker takes x step losses."""
    if result.startswith("A") and len(result) > 1 and result[1:].isdigit():
        return int(result[1:])
    return 0



# ------------------------------------------------------------------ 10.6 retreats
def retreat_plan(view, unit, hexes):
    """
    Rule 10.6, for one unit that must retreat `hexes` hexes.
    A retreat hex may not be off the map or outside the scenario's play area, all-sea,
    enemy-occupied, across a hexside prohibited to normal movement (the red start line for
    Soviet units), or - for the second hex - across an unbridged major river (3). Each hex
    entered in an enemy ZOC costs a step (4). A retreat that would end overstacked goes on,
    hex by hex, until it is not (5). Of all the possible paths the unit takes the one that
    best avoids elimination, then step losses, then overstacking, and among those the one
    that ends nearest a friendly supply source (6) - the order of the rulebook's retreat
    example, where a step loss is avoided before the shortest line of communications is
    sought. A unit that cannot retreat is eliminated (7).
    Where several end hexes are equally good by all of that, the rule leaves the choice to the
    owning player: "options" lists one path to each of them, the one in "path" first.
    Returns {"unit", "path", "step_losses", "eliminated", "options"}.
    """
    hm = view.game.hexmap
    supply = Supply(view, unit.side)
    ezoc = supply.ezoc
    dist = supply.dist
    out = {"unit": unit, "path": [], "step_losses": 0, "eliminated": False, "options": []}
    start = unit.hex
    if not start:
        out["eliminated"] = True
        return out

    def step_ok(cur, n, k):
        """May the k-th retreat hex (0-based) be n, coming from cur?"""
        if n not in hm.pos or hm.is_water(n) or not hm.in_play(n):
            return False
        if unit.side == "Soviet" and _start_line(hm, cur, n):
            return False
        if any(p.side != unit.side for p in view.at(n)):
            return False
        if k >= 1 and _river(hm, cur, n) == "major" and not _road(hm, cur, n) \
                and not _rail(hm, cur, n):
            return False
        return True

    def room_after(h):
        return view.stack_room(h, unit.side) - (0 if h == start else 0)

    # every path of the required length, without revisiting a hex
    paths = [[]]
    for k in range(hexes):
        nxt = []
        for path in paths:
            cur = path[-1] if path else start
            for n in hm.neighbours(cur):
                if n == start or n in path or not step_ok(cur, n, k):
                    continue
                nxt.append(path + [n])
        paths = nxt
        if not paths:
            out["eliminated"] = True
            return out

    def extend(path):
        """10.6(5): the ways on from an end hex that is full, hex by hex until there is room.
        {end hex: path}, each by the route that loses the fewest steps, then the shortest."""
        done, seen = {}, set(path) | {start}
        heap = [(sum(1 for h in path if h in ezoc), len(path), path)]
        while heap:
            lost, k, p = heapq.heappop(heap)
            end = p[-1]
            if room_after(end) > 0:
                done.setdefault(end, p)
                continue
            if end in seen and len(p) > len(path):
                continue
            seen.add(end)
            for n in hm.neighbours(end):
                if n not in seen and n not in p and step_ok(end, n, k):
                    heapq.heappush(heap, (lost + (n in ezoc), k + 1, p + [n]))
        return list(done.values())

    best, ends = None, {}
    for path in paths:
        for full in ([path] if room_after(path[-1]) > 0 else extend(path)):
            key = (sum(1 for h in full if h in ezoc), int(len(full) > len(path)),
                   dist.get(full[-1], 999))
            if best is None or key < best:
                best, ends = key, {}
            if key == best:
                ends.setdefault(full[-1], full)
    if best is None:
        out["eliminated"] = True
        return out
    out["options"] = list(ends.values())
    out["path"] = out["options"][0]
    out["step_losses"] = best[0]
    return out


# ------------------------------------------------------------------ 10.5 step losses
def step_loss_plan(view, units, steps, prefer=None):
    """
    Rule 10.5: the owning player decides. This returns a *legal* default plan - flip
    full-strength units first, then eliminate - and the caller may override it.
    Returns [("flip"|"eliminate", unit), ...].
    """
    order = list(units)
    if prefer:
        order.sort(key=prefer)
    plan = []
    left = steps
    # 10.5: a unit's flip state changes as the losses are assigned, so the plan must track
    # the *virtual* state - twice on one full unit flips it and then eliminates it.
    state = {id(u): bool(u.flipped) for u in order}
    for u in order:
        if left <= 0:
            break
        if not state[id(u)]:
            plan.append(("flip", u))
            state[id(u)] = True
            left -= 1
    for u in order:
        if left <= 0:
            break
        if state[id(u)]:
            plan.append(("eliminate", u))
            state[id(u)] = False
            left -= 1
    return plan


def broken_unit_goes_to(unit):
    """
    Rule 10.8: Soviet foot units and HQ units return to the Soviet Available box; every other
    unit, and anything lost to a supply check, goes to the Eliminated box.
    """
    if unit.side == "Soviet" and (unit.kind == "hq" or not _is_mech(unit)):
        return "available"
    return "eliminated"


# ------------------------------------------------------------------ 10.7 advance after combat
ADVANCE_CAPPING_TERRAIN = ("major_city", "city", "mountain", "light_woods", "heavy_woods", "marsh")


def max_advance(hm, unit, from_hex, first_hex):
    """
    Rule 10.7: foot one hex; mechanized up to two, but only one if the first hex entered is a
    major city, city, mountain, light or heavy woods, or marsh hex, or is entered across a
    minor or major river hexside.
    """
    base = 2 if _is_mech(unit) else 1
    if from_hex and first_hex:
        terrain = hm.terrain_of(first_hex)
        if terrain in ADVANCE_CAPPING_TERRAIN or hm.is_city(first_hex):
            return 1
        if _river(hm, from_hex, first_hex):
            return 1
    return base


def second_advance_hexes(view, unit, first_hex):
    """
    Rule 10.7: where a mechanized unit that advanced into `first_hex` may advance on to. Not
    off the map / out of the scenario's area, not all-sea, not across a hexside prohibited to
    normal movement (the red start line for Soviet units), not into an enemy-occupied hex,
    not where it would break the stacking limit. Enemy ZOCs are ignored.
    House rule (the user, 2026-12-16, both sides): not across a major river without a bridge
    either, as for the second hex of a retreat (10.6 #3). The rulebook does not forbid it. The
    first hex, the one just won, may still be entered across the river: 10.7 allows that.
    """
    hm = view.game.hexmap
    out = []
    for n in hm.neighbours(first_hex):
        if n not in hm.pos or hm.is_water(n) or not hm.in_play(n):
            continue
        if unit.side == "Soviet" and _start_line(hm, first_hex, n):
            continue
        if _river(hm, first_hex, n) == "major" and not (_road(hm, first_hex, n) or _rail(hm, first_hex, n)):
            continue
        if any(p.side != unit.side for p in view.at(n)):
            continue
        if view.stack_room(n, unit.side) <= 0:
            continue
        out.append(n)
    return out


# ------------------------------------------------------------------ 12.0 reinforcements
def reinforcement_hexes(view, side):
    """
    Rule 12.1: deploy to a railroad hex that is not in an enemy ZOC and can trace a line of
    communications solely along contiguous railroad hexes back to a friendly supply source.
    """
    hm = view.game.hexmap
    enemy = {p.hex for p in view.units(enemy_of(side), "map")}
    ezoc = view.enemy_zoc(side)
    supply = Supply(view, side)
    if not supply.sources:
        return []

    def open_hex(h):
        # 12.1 / 3.3: the line may not enter an enemy-occupied hex, nor enter or cross an
        # enemy ZOC "even if occupied by friendly units"
        return h in hm.pos and not hm.is_water(h) and h not in enemy and h not in ezoc

    rail = set()
    q = deque()
    for s in supply.sources:
        if open_hex(s):
            rail.add(s); q.append(s)
    while q:
        h = q.popleft()
        for n in hm.neighbours(h):
            if n in rail or not _rail(hm, h, n) or not open_hex(n):
                continue
            if side == "Soviet" and _start_line(hm, h, n):   # 3.3: never across the start line
                continue
            rail.add(n); q.append(n)
    return sorted(n for n in rail if hm.in_play(n))


def reinforcements_due(turn, side):
    """Rule 12.2 / the scenario turn track: how many units a Reinforcements chit brings."""
    row = TURN_TRACK.get(turn) or {}
    reinf = row.get("reinf")
    if not reinf:
        return 0
    return reinf.get("ger" if side == "Axis" else "su", 0)


# ------------------------------------------------------------------ 15.1 surprise attack
def surprise_attack(view):
    """
    Rule 15.1: before turn 1 the Axis activates every Panzergruppe HQ and fights one combat
    segment - no movement, only units of the matching formation, rivers ignored.
    Returns {hq_code: {"hq", "units", "targets", "combats"}}.
    """
    out = {}
    for hq in view.hqs("Axis", "map"):
        code = hq.code or ""
        if not code.endswith("G"):
            continue
        units = [u for u in view.units("Axis", "map")
                 if formation_of(u.name, u.side) == code]
        targets = []
        for u in units:
            for n in view.game.hexmap.neighbours(u.hex):
                if view.occupant_side(n) == "Soviet" and n not in targets:
                    targets.append(n)
        combats = {}
        for t in targets:
            attackers = [u for u in units if t in view.game.hexmap.neighbours(u.hex)]
            combats[t] = plan_combat(view, attackers, t, ignore_rivers=True)
        out[code] = {"hq": hq, "units": units, "targets": targets, "combats": combats}
    return out


# ------------------------------------------------------------------ 6.2 chit selection
ARMY_CHOICE = ("34A", "3SA", "52A", "54A")      # 18.1: the Soviet army chits that come later


def armies_available(turn):
    """18.1 / turn track: how many of ARMY_CHOICE the Soviet has by now (one more each turn 4-7)."""
    return max(0, min(len(ARMY_CHOICE), turn - 3))


def chit_pool(side, turn, armies=(), reinforcement="Soviet Reinforcement"):
    """
    6.2 / 18.1: the command chits a side may select from this turn (the Supply Check is always in
    the cup). Whether the chit's HQ is on the map makes no difference: such a chit may be
    selected, and activates nobody if it is drawn while the HQ is still away (13.0).
    """
    if side == "Axis":
        return ["4PzG", "16A", "18A", "Manstein"] + (["Axis Reinforcement"] if turn >= 4 else [])
    pool = ["8A", "11A"]
    if turn >= 2:
        pool.append("27A")
    if turn >= 3:
        pool.append("23A")
    if turn >= 4:
        pool.append(reinforcement)
        pool += list(armies)[:armies_available(turn)]
    return pool


# ------------------------------------------------------------------ 3.4 cities on the way
def control_hexes(hm):
    """The hexes whose control is tracked: cities, towns and supply sources (3.4, 16.3)."""
    out = getattr(hm, "_ava_control_hexes", None)
    if out is None:
        out = hm._ava_control_hexes = frozenset(
            h for h in hm.open_land
            if hm.is_city(h) or hm.terrain_of(h) == "major_city" or hm.supply(h))
    return out


def cities_passed(view, unit, src, dest, wanted):
    """
    3.4: "a major city or town hex is controlled by the player whose unit last entered it" - the
    hexes of `wanted` that `unit` can enter on its way from src to dest in one legal move (9.2,
    9.3). Passing through costs a moving unit nothing, so of all its legal routes it is taken
    to use the one that enters the most of them. `view` is the board with the rest of the units
    where they are; where the unit itself stands in it does not matter.
    """
    hm = view.game.hexmap
    if not src or not dest or src == dest or src not in hm.pos or dest not in hm.pos:
        return []
    mp = unit.movement if unit.movement is not None else 4
    spots = [h for h in wanted if h not in (src, dest)
             and hm.distance(src, h) + hm.distance(h, dest) <= 2 * mp]
    spots = [h for h in spots if not any(p.side != unit.side and p.kind in ("unit", "hq", "fort")
                                         for p in view.at(h))]
    if not spots:
        return []
    spots = sorted(spots, key=lambda h: (hm.distance(src, h) + hm.distance(h, dest), h))[:4]
    ghost = copy.copy(unit)

    def normal(cur, left, todo):
        ghost.hex = cur
        reach = view.reachable(ghost, mp=left, ignore_stacking=True) if left > 0 else {}
        if cur != src:                  # 9.2: an unbridged major river is a whole move by itself
            reach = {h: c for h, c in reach.items()
                     if not (_river(hm, cur, h) == "major" and not _road(hm, cur, h)
                             and not _rail(hm, cur, h))}
        best = [] if dest in reach else None
        for c in todo:
            if c in reach:
                on = normal(c, left - reach[c], [x for x in todo if x != c])
                if on is not None and (best is None or len(on) + 1 > len(best)):
                    best = [c] + on
        return best

    def strategic(cur, left, todo):
        ghost.hex = cur
        reach = {h: c for h, c in reachable_strategic(view, ghost, ignore_stacking=True).items() if c <= left}
        best = [] if dest in reach else None
        for c in todo:
            if c in reach:
                on = strategic(c, left - reach[c], [x for x in todo if x != c])
                if on is not None and (best is None or len(on) + 1 > len(best)):
                    best = [c] + on
        return best
    return max(normal(src, mp, spots) or [], strategic(src, mp, spots) or [], key=len)


# ------------------------------------------------------------------ 18.1 Zhukov's Command
def next_to_leningrad(hm):
    """The hexes of Leningrad and those adjacent to it."""
    out = getattr(hm, "_ava_near_leningrad", None)
    if out is None:
        out = set(LENINGRAD_CITIES)
        for c in LENINGRAD_CITIES:
            out.update(hm.neighbours(c))
        hm._ava_near_leningrad = out
    return out


def zhukov_available(view):
    """
    Rule 18.1: the Soviet may declare Zhukov's Command once an Axis unit is adjacent to
    Leningrad. While declared the Soviet may hold the Reinforcements chit in hand as an
    interrupt; the Manstein interrupt cannot cancel it.
    """
    near = next_to_leningrad(view.game.hexmap)
    return any(u.hex in near for u in view.units("Axis", "map"))


# ------------------------------------------------------------------ 7.3 interrupt commands
INTERRUPT_HQ = {"Manstein": "4PzG", "Guderian": "2PzG"}   # 7.3


def interrupt_cancellable(chit_code, zhukov=False):
    """
    Rule 7.3: Manstein may replace ANY chit drawn from the cup. 18.1 only adds that Zhukov's
    Command cannot cancel Manstein - which holds by itself, as both interrupts answer a chit
    drawn from the cup and neither is ever drawn. (This used to forbid Manstein to cancel a
    drawn Soviet Reinforcements chit under Zhukov's Command - the reverse of the rule.)
    """
    return True


# ------------------------------------------------------------------ 16.x victory points
def _land_components(view, cut_start_line=True):
    """Connected groups of in-play land hexes, optionally cut along the red start line."""
    hm = view.game.hexmap
    land = [h for h in hm.pos if hm.in_play(h) and not hm.is_water(h)]
    adj = {}
    for h in land:
        for n in hm.neighbours(h):
            if n not in hm.pos or hm.is_water(n) or not hm.in_play(n):
                continue
            if cut_start_line and _start_line(hm, h, n):
                continue
            adj.setdefault(h, set()).add(n)
    comps, seen = [], set()
    for h in land:
        if h in seen:
            continue
        comp = set()
        q = deque([h])
        seen.add(h)
        while q:
            c = q.popleft()
            comp.add(c)
            for n in adj.get(c, ()):
                if n not in seen:
                    seen.add(n)
                    q.append(n)
        comps.append(comp)
    return comps


def east_of_start_line(view):
    """
    Rule 3.4: at the start of play every major city and town hex east of the red start line
    is Soviet-controlled and every one west of it is Axis-controlled. The side of the line is
    found by cutting the land map along the start-line hexsides: the eastern component is the
    one containing the highest hex columns.
    """
    comps = _land_components(view)
    if len(comps) < 2:
        return set()
    return set(max(comps, key=lambda c: max(int(h[:2]) for h in c)))


def initial_control(view):
    """
    {major city hex: side} as it stands at the start of play (rule 3.4). Cached on the game
    because it never changes and computing it means a flood fill of the whole map.
    """
    game = view.game
    cached = getattr(game, "_initial_control_cache", None)
    if cached is None:
        if not hasattr(game, "_east_cache"):
            game._east_cache = east_of_start_line(view)
        east = game._east_cache
        cached = {h: ("Soviet" if h in east else "Axis") for h in view.major_city_hexes()}
        game._initial_control_cache = cached
    return cached


def control_of(view, hexname):
    """
    Rule 3.4 control of one hex, in order of authority: the simulator's live control map,
    then a control marker a player has actually set, then the start-of-game position.
    """
    ctrl = getattr(view.game, "control", None)
    if isinstance(ctrl, dict) and hexname in ctrl:
        return ctrl[hexname]
    return control_side(view, hexname) or initial_control(view).get(hexname)


def control_side(view, hexname):
    """
    Which side a city's control marker shows. Each marker's front face is the side that holds
    the city at the start (3.4: Kaunas, Riga ... a red Soviet star; Konigsberg a German cross)
    and its one "Flip" layer shows the other side. _Level < 0 is the front face, so this
    returns None there and callers fall back to initial_control(); a flipped marker shows the
    side opposite the start. (This used to read level 1 as "Soviet" for every marker.)
    """
    for p in view.pieces:
        if p.kind == "control" and p.hex == hexname:
            raw = (p.raw or {}).get("properties", {}).get("_Level")
            try:
                level = int(raw)
            except (TypeError, ValueError):
                return None
            if level < 0:
                return None
            start = initial_control(view).get(hexname)
            return enemy_of(start) if start else None
    return None


def marker_shows(view, piece):
    """The side a control marker piece currently shows (see control_side)."""
    raw = (piece.raw or {}).get("properties", {}).get("_Level")
    try:
        level = int(raw)
    except (TypeError, ValueError):
        level = -1
    start = initial_control(view).get(piece.hex)
    if start is None:
        return None
    return start if level < 0 else enemy_of(start)


def vp_score(view, control=None, breakthrough_hexes=()):
    """
    Rules 16.1-16.3, Axis points only:
      10 VP per major city controlled with an LOC to the Axis map edge, 5 without
      +5 / +2 per major city with a Stand Fast marker
      1 VP per full-strength German mechanized unit still on the board
      1 VP per Soviet mechanized unit in the Eliminated box
      10 / 5 per Soviet supply source hex controlled (breakthrough)
    Control comes from the control markers when a player has set them, otherwise from
    rule 3.4 via initial_control(); `control` overrides both, as {hex: "Axis"|"Soviet"}.
    """
    axis_supply = Supply(view, "Axis")
    control = dict(control or {})

    def side_of(h):
        if h in control:
            return control[h]
        return control_of(view, h)

    cities = view.major_city_hexes() | set(control)
    out = {"major_cities": [], "stand_fast": [], "german_mech": 0, "soviet_mech_dead": 0,
           "breakthrough": [], "total": 0}
    for h in sorted(cities):
        if side_of(h) != "Axis":
            continue
        has_loc = axis_supply.traced_to_edge(h)              # 16.1: to the friendly map edge
        vp = VP_MAJOR_CITY if has_loc else VP_MAJOR_CITY_NO_LOC
        out["major_cities"].append((h, vp, has_loc))
        out["total"] += vp
    for p in view.pieces:
        if p.kind == "standfast" and p.hex and side_of(p.hex) == "Axis":
            has_loc = axis_supply.traced_to_edge(p.hex)
            vp = VP_STAND_FAST if has_loc else VP_STAND_FAST_NO_LOC
            out["stand_fast"].append((p.hex, vp, has_loc))
            out["total"] += vp
    for u in view.units("Axis", "map"):
        if _is_mech(u) and not u.flipped:
            out["german_mech"] += 1
    out["total"] += out["german_mech"] * VP_GERMAN_MECH_ON_BOARD
    for u in view.units("Soviet", "eliminated"):
        if _is_mech(u):
            out["soviet_mech_dead"] += 1
    out["total"] += out["soviet_mech_dead"] * VP_SOVIET_MECH_DEAD
    controlled = [h for h in breakthrough_hexes if side_of(h) == "Axis"]
    if controlled:      # 16.3 scores controlling *at least one* Soviet supply source
        has_loc = any(axis_supply.traced(h) for h in controlled)
        vp = VP_BREAKTHROUGH if has_loc else VP_BREAKTHROUGH_NO_LOC
        out["breakthrough"].append((controlled[0], vp, has_loc))
        out["total"] += vp
    return out


def axis_wins(vp, scenario="Leningrad", target=None):
    """16.4 / 18.1: the Axis needs the win line or more; `target` covers optional rule 17.1
    (VP bidding), where the bid replaces the printed line."""
    return vp >= (target if target is not None else vp_target(scenario))


# ------------------------------------------------------------------ 4.0 deployment
@dataclass
class UnitVar:
    id: str
    name: str
    side: str
    kind: str
    hex: str
    formation: str = None
    piece: object = None


class Deployment:
    """
    Rule 4.0 setup. Three kinds of zone (verified against leningrad_deployment.csv):
      area  - every hex in the block must contain at least one unit of the formation
      range - units must set up in these hexes, but not every hex need be filled
      hex   - at least one and up to two units of the formation must be in the hex
      hq    - the formation's HQ sets up in this hex
    Plus: never more than two units in a hex (3.1), and never Axis and Soviet together.
    """

    def __init__(self, zones=None, preferred=None):
        self.zones = zones if zones is not None else load_deployment()
        # the setup optimize_deployment.py found best: {(side, unit name): hex}
        self.preferred = load_ai_deployment() if preferred is None else preferred

    # -- building the unit list from a live view or plain tuples
    def build(self, view):
        out = []
        for p in view.units(None, "map", kinds=("unit", "hq")):
            f = formation_of(p.name, p.side, p.hex, self.zones)
            out.append(UnitVar(p.id, p.name, p.side, p.kind, p.hex, f, p))
        return out

    def from_rows(self, rows, view=None):
        """rows: [(id, name, side, kind, hex)] - for testing without a bridge."""
        return [UnitVar(r[0], r[1], r[2], r[3], r[4],
                        formation_of(r[1], r[2], r[4], self.zones),
                        view.by_id.get(r[0]) if view else None) for r in rows]

    # -- zone queries
    def valid_hexes(self, formation):
        z = self.zones.get(formation)
        if not z:
            return set()
        out = set(z["area"]) | set(z["range"]) | set(z["hex"])
        if z.get("hq"):
            out.add(z["hq"])
        return out

    def required(self, formation):
        """{hex: min_units} for the area and single-hex zones."""
        z = self.zones.get(formation) or {}
        req = {h: 1 for h in z.get("area", [])}
        for h in z.get("hex", []):
            req[h] = max(req.get(h, 0), 1)
        return req

    # -- checking
    def violations(self, view_or_units):
        units = self.build(view_or_units) if hasattr(view_or_units, "pieces") else list(view_or_units)
        out = []
        by_hex = {}
        for u in units:
            by_hex.setdefault(u.hex, []).append(u)
        for h, us in by_hex.items():
            if len(us) > STACK_LIMIT:
                out.append(f"{h}: {len(us)} units, stacking limit is {STACK_LIMIT} (3.1)")
            sides = {u.side for u in us}
            if len(sides) > 1:
                out.append(f"{h}: both sides stacked ({', '.join(sorted(sides))}) - illegal (3.1)")
        seen_formations = set()
        for u in units:
            if u.formation is None:
                out.append(f"{u.name} at {u.hex}: no deployment zone for this unit (4.0)")
                continue
            seen_formations.add(u.formation)
            allowed = self.valid_hexes(u.formation)
            if u.hex not in allowed:
                out.append(f"{u.name} at {u.hex}: outside {u.formation}'s deployment zone "
                           f"(4.0): allowed {sorted(allowed)}"[:240])
        for f in seen_formations:
            z = self.zones.get(f) or {}
            here = [u for u in units if u.formation == f]
            for h, need in self.required(f).items():
                have = sum(1 for u in here if u.hex == h)
                if have < need:
                    kind = "area hex must contain at least one unit" if h in z.get("area", []) \
                        else "deployment hex needs 1-2 units"
                    out.append(f"{f}: {h} has {have} unit(s), {kind} (4.0)")
                if h in z.get("hex", []) and have > 2:
                    out.append(f"{f}: {h} has {have} units, a deployment hex takes at most 2 (4.0)")
            hq_hex = z.get("hq")
            hqs = [u for u in here if u.kind == "hq"]
            if hq_hex and hqs and hqs[0].hex != hq_hex:
                out.append(f"{f}: HQ is at {hqs[0].hex}, its deployment hex is {hq_hex} (4.0 #4)")
        return out

    # -- solving
    def solve(self, view_or_units):
        """
        Legal start position: satisfies every zone minimum, the 2-unit stacking limit, and
        keeps units on their own side. Returns {unit id: hex}. The optimised setup
        (data/leningrad_ai_deployment.csv, see optimize_deployment.py) when it covers these
        units and is legal; otherwise greedy: required hexes first (scarcest first), then fill
        remaining capacity, preferring hexes a unit already occupies so the fewest pieces move.
        """
        units = self.build(view_or_units) if hasattr(view_or_units, "pieces") else list(view_or_units)
        plan = self.preferred_plan(units)
        self.used_preferred = plan is not None
        if plan is not None:
            return plan
        return self.solve_greedy(units)

    def preferred_plan(self, units):
        """The optimised setup for these units, or None if it lacks any of them or is not
        legal (4.0) for them."""
        if not self.preferred or not units:
            return None
        plan = {}
        for u in units:
            h = self.preferred.get((u.side, u.name))
            if h is None:
                return None
            plan[u.id] = h
        placed = [UnitVar(u.id, u.name, u.side, u.kind, plan[u.id], u.formation, u.piece)
                  for u in units]
        if self.violations(placed):
            return None
        return plan

    def solve_greedy(self, view_or_units):
        """The legal fill-in described in solve(), ignoring the optimised setup."""
        units = self.build(view_or_units) if hasattr(view_or_units, "pieces") else list(view_or_units)
        plan = {}
        occupied = {}
        by_formation = {}
        for u in units:
            by_formation.setdefault(u.formation, []).append(u)

        for f in sorted(by_formation, key=lambda x: (x is None, x)):
            group = by_formation[f]
            if f is None:
                continue
            z = self.zones[f]
            # the HQ's deployment hex holds the HQ, not spare combat units, unless that hex
            # is also part of the formation's area/range/hex zones
            zone_hexes = set(z["area"]) | set(z["range"]) | set(z["hex"])
            capacity = {h: 2 for h in zone_hexes}
            req = self.required(f)
            hq_hex = z.get("hq")
            unplaced = []
            for u in group:
                if u.kind == "hq" and hq_hex:
                    plan[u.id] = hq_hex
                    occupied[hq_hex] = occupied.get(hq_hex, 0) + 1
                else:
                    unplaced.append(u)
            # required hexes, scarcest first (fewest legal units for them)
            for h in sorted(req, key=lambda x: (x == hq_hex, x)):
                need = req[h]
                here = [u for u in unplaced if u.hex == h]
                for u in here[:need]:
                    plan[u.id] = h
                    occupied[h] = occupied.get(h, 0) + 1
                    unplaced.remove(u)
                if req[h] - len([u for u in here[:need]]) > 0:
                    missing = req[h] - len([u for u in here[:need]])
                    for u in list(unplaced):
                        if missing <= 0 or occupied.get(h, 0) >= 2:
                            break
                        plan[u.id] = h
                        occupied[h] = occupied.get(h, 0) + 1
                        unplaced.remove(u)
                        missing -= 1
            # everything else: keep the current hex if legal, else any hex with room
            for u in list(unplaced):
                if u.hex in capacity and occupied.get(u.hex, 0) < 2:
                    plan[u.id] = u.hex
                    occupied[u.hex] = occupied.get(u.hex, 0) + 1
                    unplaced.remove(u)
            for u in list(unplaced):
                for h in sorted(capacity):
                    if occupied.get(h, 0) < 2:
                        plan[u.id] = h
                        occupied[h] = occupied.get(h, 0) + 1
                        unplaced.remove(u)
                        break
            if unplaced:
                raise ValueError(f"{f}: no legal deployment hex left for "
                                 f"{[u.name for u in unplaced]} (4.0)")
        return plan

    def moves(self, units, plan):
        """Only the moves that actually change a hex, as [(unit, from, to)]."""
        out = []
        for u in units:
            if u.id in plan and plan[u.id] != u.hex:
                out.append((u, u.hex, plan[u.id]))
        return out

    def apply(self, game, plan, force=False):
        """
        Execute a solved deployment. Refreshes the view between moves so the stacking guard
        in Leningrad.move() sees reality rather than a stale snapshot.
        """
        moved = []
        by_id = {p.id: p for p in game.view().pieces}
        for uid, hexname in plan.items():
            p = by_id.get(uid)
            if p is None or p.hex == hexname:
                continue
            game.move(p, hexname, force=force)
            moved.append((p.label, p.hex, hexname))
            by_id = {q.id: q for q in game.view().pieces}
        return moved


def check_control_levels(view):
    """
    The raw _Level of every control marker. The module ships them inactive (-1) and expects a
    player to flip them by hand, so they cannot be trusted as a control map until a game has
    been played into; rules 3.4 (initial_control) is the reliable starting point.
    """
    out = {}
    for p in view.pieces:
        if p.kind == "control" and p.hex:
            raw = (p.raw or {}).get("properties", {}).get("_Level")
            try:
                out[p.hex] = int(raw)
            except (TypeError, ValueError):
                out[p.hex] = None
    return out

# ================================================================== 3.4 / 16.1 map edge

def _traced_to_edge(self, hexname):
    """
    Rule 16.1: a valid LOC to the friendly map edge. Every Axis LOC begins at an Axis supply
    source, and those are printed on the map edge (selftest asserts it), so tracing to a
    source is tracing to the edge.
    """
    return self.traced(hexname)


Supply.traced_to_edge = _traced_to_edge


# ================================================================== 14.0 fortresses
FORTRESS_STEPS_PER_CHECK = {"Leningrad": 1, "Kiev": 1, "campaign": 2,   # 14.1(3)/18.1/18.3
                           "Smolensk": 0, "Smolensk-short": 0}
FORTRESS_MAX_HEXES = {"Leningrad": 3, "Kiev": 3, "campaign": 6,          # 14.0/18.1/18.3
                      "Smolensk": 0, "Smolensk-short": 0}
MAX_FORTRESS_STEPS_PER_HEX = 2                                 # 14.1(6)
MAX_FORTRESS_HEXES = 3                                         # 18.1: three hexes at most (Leningrad)
FORTRESS_MARKERS = 3                                           # 14.3: the Leningrad countermix


def fortress_steps(piece):
    """A marker on its +1 side is one step, on its +2 side two (14.1 #4/#5)."""
    return 2 if piece.flipped else 1


def fortress_steps_at(view, hexname):
    return sum(fortress_steps(p) for p in view.pieces
               if p.kind == "fort" and p.hex == hexname)


def fortress_choice(view, options):
    """
    Where the Soviet builds its fortress step (14.1 / 18.1): strengthen an existing +1
    marker first, else start one in the city the Axis is closest to. Used by both the live
    game and the simulator, so the simulator plays against the same defence.
    """
    if not options:
        return None
    forts = {p.hex: p for p in view.pieces if p.kind == "fort" and p.hex}
    plus_one = [h for h in options if h in forts and not forts[h].flipped]
    if plus_one:
        return sorted(plus_one)[0]
    hm = view.game.hexmap
    axis = [u.hex for u in view.units("Axis", "map") if u.hex]

    def dist(h):
        return min((hm.distance(h, a) for a in axis), default=0)
    return sorted(options, key=lambda h: (dist(h), h))[0]


def fortress_defense(view, hexname):
    """14.2: each step of a fortress marker has a defence strength of 1."""
    return fortress_steps_at(view, hexname)



def can_build_fortress(view, hexname, scenario="Leningrad"):
    """14.1: a friendly major city that can trace an LOC, never adjacent to an enemy unit."""
    hm = view.game.hexmap
    if control_of(view, hexname) != "Soviet":
        return False
    if hm.terrain_of(hexname) != "major_city":
        return False
    if any(p.hex in hm.neighbours(hexname) for p in view.units("Axis", "map")):
        return False
    if not Supply(view, "Soviet").traced(hexname):
        return False
    if fortress_steps_at(view, hexname) >= MAX_FORTRESS_STEPS_PER_HEX:
        return False
    # 18.1: "The maximum number of hexes that can contain a fortress is three" - a new hex
    # only while fewer than three hold one (an existing +1 may still be flipped to +2)
    if fortress_steps_at(view, hexname) == 0:
        fortified = {p.hex for p in view.pieces if p.kind == "fort" and p.hex}
        if len(fortified) >= MAX_FORTRESS_HEXES:
            return False
        # 14.3: a new fortress needs a marker still in the Soviet Available box - markers are
        # limited to the countermix and an eliminated one never returns
        if not any(p.kind == "fort" and not p.hex and p.box == AVAILABLE_BOX["Soviet"]
                   for p in view.pieces):
            return False
    return True


def fortress_build_options(view, scenario="Leningrad"):
    """Legal hexes for the next fortress step, hexes already fortified first."""
    return sorted((h for h in view.major_city_hexes() if can_build_fortress(view, h, scenario)),
                  key=lambda h: -fortress_steps_at(view, h))


# ================================================================== 16.2 Stand Fast
def stand_fast_hexes(view):
    return [p.hex for p in view.pieces if p.kind == "standfast" and p.hex]


def can_remove_stand_fast(view, hexname):
    """16.2: from turn 6, one marker per map per Supply Check, from a Soviet-controlled major
    city that can trace an LOC."""
    if (view.turn() or 1) < 6:
        return False
    if control_of(view, hexname) != "Soviet":
        return False
    return Supply(view, "Soviet").traced(hexname)


# ================================================================== 11.2 / 8.3 / 17.1
def can_voluntarily_remove(view, unit):
    """11.2: the Axis may pull a unit off the map into its Available box if it has an LOC."""
    return bool(unit.hex) and unit.side == "Axis" and Supply(view, "Axis").traced(unit.hex)


def unit_nationality(piece):
    """8.3: only Germans and Soviets are on the Leningrad map; Rumanians appear in the
    campaign and are recognised by their R / RUM unit-id prefix."""
    if piece.side == "Axis":
        label = (piece.label or "")
        if label.startswith("RUM") or (label.startswith("R") and label[1:2].isdigit()):
            return "Rumanian"
        return "German"
    return "Soviet"



SCENARIO_LINES = {
    # scenario: (Axis VP needed, last turn)   -- 18.1 / 18.2 / 18.3 / 16.4
    "Leningrad":      (54, 9),      # 18.1
    "Smolensk-short": (60, 6),      # 18.2 short game
    "Smolensk":       (85, 9),      # 18.2 full game
    "Kiev":           (52, 9),      # 18.3
    "campaign":       (191, 9),     # 16.4
}


def vp_target(scenario="Leningrad"):
    """18.1 / 18.2 / 18.3 / 16.4: every scenario has its own win line."""
    if scenario not in SCENARIO_LINES:
        raise KeyError(f"no VP line recorded for {scenario!r}; known: {sorted(SCENARIO_LINES)}")
    return SCENARIO_LINES[scenario][0]


def last_turn(scenario="Leningrad"):
    """The turn whose Supply Check ends the game."""
    return SCENARIO_LINES[scenario][1]


def rules_version():
    """
    Fingerprint of every rules-bearing file. Training records it and playoff refuses weights
    from a different fingerprint, because a weight vector learned under different rules is not
    comparable - and a rule fix mid-run silently invalidates the whole run.
    """
    import hashlib
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    files = [os.path.join(here, n) for n in
             ("ava_engine.py", "ava_leningrad.py", "ava_sim.py", "ava_ai.py")]
    data = os.path.join(os.path.dirname(here), "data")
    files += sorted(os.path.join(data, n) for n in os.listdir(data) if n.endswith(".csv"))
    h = hashlib.sha256()
    for path in files:
        with open(path, "rb") as f:
            h.update(os.path.basename(path).encode())
            h.update(f.read())
    return h.hexdigest()[:16]
