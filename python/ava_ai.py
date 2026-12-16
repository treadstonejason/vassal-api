"""
ava_ai.py - a parameterised AVA policy, trained by self-play.

The policy knows nothing the engine does not tell it. All of its judgement is a weighted sum
of a handful of rulebook features (objective distance, terrain cover, stacking, enemy ZOC,
supply, threat, and the expected value of a CRT roll). `train.py` evolves those weights.
"""
import json
import os
from collections import deque
from heapq import heappop, heappush

import ava_leningrad as A
import ava_engine as E

# the weights that get evolved, with the hand-set starting point
DEFAULT_WEIGHTS = {
    "objective": 1.6,      # reward for closing on the cities that score
    "terrain": 0.5,        # reward for standing where the TEC shifts the CRT
    "stack": 0.6,          # reward for pairing up (both fight, both defend)
    "zoc_penalty": 0.6,    # cost of ending in an enemy ZOC
    "threat": 0.25,        # reward for being near the enemy (aggression)
    "supply": 0.3,         # reward for staying able to trace an LOC
    "stay": 0.05,          # reward for not shuffling pointlessly
    "attack_threshold": 0.0,   # expected-value gate before attacking at all
    "loss_weight": 1.0,    # how much a friendly step is worth
    "retreat_value": 0.6,  # how much forcing a retreat is worth
    "def_step_value": 1.0,  # how much an enemy step is worth
    "advance_bias": 0.5,    # reward for taking ground after a win
    "oos_penalty": 8.0,     # cost of ending where no LOC can be traced (11.1: a step per check)
    "hq_cover": 0.8,        # HQs: reward per friendly unit kept within command range (8.2)
    "reinf_hq": 12.0,       # reinforcements: arrive within an HQ's command range (8.2/12.1)
    "hq_rescue": 0.6,       # HQs: close on strong units no HQ commands
    "manstein_at": 1.0,     # Axis plays Manstein on a Soviet draw once this share of the cup is left or less
    "zhukov_at": 1.0,       # Soviet plays held Reinforcements on an Axis draw likewise
    "hq_abandon": 2.0,      # HQs: cost per unit left behind that no other HQ commands
    "hq_exposed": 3.0,      # HQs: cost of standing next to an enemy unit
    "leash": 1.0,           # units: cost per hex beyond leash_range from their own HQ
    "leash_range": 6,       # ... so the HQ, moving last, can still keep them in range
    "loc_clear": 1.5,       # Axis: bonus for attacking a unit that blocks the railroad LOC (3.3)
    "capture": 5.0,         # value of emptying an enemy-held major city (16.1: 10 VP)
    "trap": 1.0,            # a defender with no retreat is destroyed by R/RR (10.6(7))
    "rear": 1.5,            # enemy units left behind your front: mop them up
    "plan_targets": 4,      # attacks planned (and moved into place) per activation
    "hunt": 1.8,            # rear units: reward for closing on enemy units behind the front
    "loc_cut": 1.0,         # attacking an enemy unit that cuts our LOC: per unit it reconnects (3.3)
    "rail_guard": 1.0,      # Axis: per unit kept in supply by guarding a hex where one enemy unit
                            # within reach would cut the railroad LOC (3.3)
    "raid": 0.15,           # Soviet: per Axis unit cut off, for heading to a hex that cuts its
                            # railroad LOC (3.3)
    "swap_in": 0.3,         # attacks: pull weaker units of ours out of the hexes next to the target
                            # to make room for stronger ones (3.1) when that makes the attack
                            # worth at least this much more; negative = never
    "river_cross": 2.0,     # 9.2: how many hexes longer a way is for having to cross the major
                            # river where there is no bridge (a whole move)
    "river_block": 6.0,     # ... and where an enemy ZOC on either bank forbids it altogether
    "river_hold": 0.0,      # defending behind the river: per crossing our ZOC closes
    "bridge_hold": 0.0,     # ... and for standing in the hex a bridge leads to
    "bridgehead": 3.0,      # attacks: throwing the enemy out of the hex a bridge leads to, or off
                            # a bridgehead on our side of the river
    "bridge_race": 0.0,     # Axis: mechanized units, per hex closer to the weakest bridge over the
                            # river, until enough of the army is across
    "bridge_race_foot": 0.0,  # ... and the infantry
    "oos_early": 1.0,       # Axis: share of oos_penalty that counts on turns 1-2 (15.1: it does not
                            # check supply before turn 4, so it can outrun its railroad for a while)
    "attack_leash": 6,      # attacks: no unit goes further than this from every HQ of ours to make
                            # one (8.2) unless the target is a major city; 0 = no limit
    "advance_loose": 8.0,   # 10.7: cost of advancing out of every HQ's command range (8.2) - the
                            # next activation would leave the unit behind
}

# weights that are structural switches rather than preferences: never mutated or jittered
FIXED_KEYS = {"plan_targets", "leash_range", "swap_in", "attack_leash", "advance_loose"}

WEIGHTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weights_trained.json")


def code_fingerprint():
    """
    A fingerprint of everything a trained weight depends on: the rules engine, the simulator,
    the policy code and the map/unit data. Comment lines, blank lines, trailing spaces and
    Windows/Unix line endings do not count; any other change to the code or the data does,
    and weights trained before it are then ignored. It is the same on every Python version
    and operating system (it used to hash Python's own parse tree, which differs between
    Python versions - so trained weights were silently ignored on another Python).
    """
    import hashlib
    here = os.path.dirname(os.path.abspath(__file__))
    h = hashlib.sha256()

    def text_lines(path, comments=True):
        with open(path, encoding="utf-8-sig", newline="") as f:
            for line in f.read().replace("\r\n", "\n").replace("\r", "\n").split("\n"):
                line = line.rstrip()
                if not line or (comments and line.lstrip().startswith("#")):
                    continue
                yield line + "\n"

    for name in ("ava_engine.py", "ava_sim.py", "ava_ai.py", "ava_leningrad.py"):
        for line in text_lines(os.path.join(here, name)):
            h.update(line.encode("utf-8"))
    data = os.path.join(os.path.dirname(here), "data")
    for name in sorted(os.listdir(data)) if os.path.isdir(data) else []:
        if name.endswith(".csv"):
            h.update(name.encode("utf-8"))
            for line in text_lines(os.path.join(data, name), comments=False):
                h.update(line.encode("utf-8"))
    return h.hexdigest()[:16]


def trained_status():
    """'trained' when weights_trained.json was made from exactly this rules/AI code,
    'stale' when it exists but the code has changed since, 'none' when there is no file."""
    try:
        with open(WEIGHTS_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return "none"
    return "trained" if data.get("fingerprint") == code_fingerprint() else "stale"


def side_weights(side):
    """The weights the AI plays `side` with: trained ones when weights_trained.json holds
    weights for that side made from exactly this code, otherwise the hand-set ones."""
    w = dict(DEFAULT_WEIGHTS)
    try:
        with open(WEIGHTS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("fingerprint") == code_fingerprint() and isinstance(data.get(side), dict):
            w.update({k: v for k, v in data[side].items() if k in w})
    except (OSError, ValueError):
        pass
    return w


def _nb(hm):
    """Memoised neighbour lists - this is the hottest loop in the whole trainer."""
    cache = getattr(hm, "_ava_nb", None)
    if cache is None:
        cache = {h: hm.neighbours(h) for h in hm.pos}
        hm._ava_nb = cache
    return cache


def dist_field(hm, sources):
    """Hex distance from a set of source hexes over land inside the play area (2.1). It used to
    run through the land outside the black border too, so with Riga taken the Axis thought the
    north-west coast was close to Tallinn and marched its infantry there."""
    land_nb, open_land = hm.land_nb, hm.open_land
    dist = {s: 0 for s in sources if s in hm.pos}
    q = deque(dist)
    while q:
        h = q.popleft()
        d = dist[h] + 1
        for n in land_nb[h]:
            if n in dist or n not in open_land:
                continue
            dist[n] = d
            q.append(n)
    return dist


class RiverMap:
    """
    The major river as the AI sees it, worked out once per map. A major river hexside without a
    bridge can only be crossed from bank to bank with a whole move, and not at all while either
    bank is in an enemy ZOC (9.2) - so a side behind the river can close it with a few units
    standing one hex back, where they cannot even be attacked, and hold the bridges in strength.

      crossings   [(a, b, bridged)] every major river hexside between two land hexes
      part        {hex: n} which piece of land it is on once the river cuts the map
    """

    def __init__(self, hm):
        self.crossings, self.edge = [], {}
        land = hm.open_land
        for a in sorted(land):
            for b in hm._nb[a]:
                if b in land and a < b:
                    river, road, rail, _ = hm._edge.get((a, b), hm.NO_EDGE)
                    if river == "major":
                        bridged = bool(road or rail)
                        self.crossings.append((a, b, bridged))
                        self.edge[(a, b)] = self.edge[(b, a)] = bridged
        self.part = {}
        for s in sorted(land):
            if s in self.part:
                continue
            n = len(set(self.part.values()))
            self.part[s] = n
            q = deque([s])
            while q:
                h = q.popleft()
                for m in hm._nb[h]:
                    if m in land and m not in self.part and (h, m) not in self.edge:
                        self.part[m] = n
                        q.append(m)
        # each side's home ground: the land its supply sources are on
        self.home = {side: {self.part[h] for h in land if hm.supply(h) == side.lower()}
                     for side in ("Axis", "Soviet")}

    def banks(self, side):
        """[(our bank, their bank, bridged)] for a side whose home ground ends at the river."""
        out = []
        for a, b, bridged in self.crossings:
            mine = [h for h in (a, b) if self.part[h] in self.home[side]]
            if len(mine) == 1:
                out.append((mine[0], b if mine[0] == a else a, bridged))
        return out


def river_map(hm):
    r = getattr(hm, "_ava_river", None)
    if r is None:
        r = hm._ava_river = RiverMap(hm)
    return r


def route_field(hm, sources, ezoc, enemy_set, cross, block):
    """dist_field, but the major river costs what it costs to cross (9.2): nothing extra at a
    bridge, `cross` hexes more elsewhere, `block` where an enemy ZOC closes the crossing."""
    edge = river_map(hm).edge
    nb, land = hm.land_nb, hm.open_land
    start = sources if isinstance(sources, dict) else dict.fromkeys(sources, 0.0)
    dist = {s: d for s, d in start.items() if s in hm.pos}
    q = sorted((d, s) for s, d in dist.items())
    while q:
        d, h = heappop(q)
        if d > dist[h]:
            continue
        for n in nb[h]:
            if n not in land:
                continue
            c = d + 1.0
            bridged = edge.get((h, n))
            if bridged is False:
                c += block if (h in ezoc or n in ezoc or h in enemy_set or n in enemy_set) else cross
            if c < dist.get(n, 1e9):
                dist[n] = c
                heappush(q, (c, n))
    return dist


class _Arrival:
    """A reinforcement not yet on the map, for scoring where it should arrive."""
    kind = "unit"
    hex = None

    def __init__(self, side):
        self.side = side


class Policy:
    def __init__(self, weights=None):
        self.w = dict(DEFAULT_WEIGHTS)
        if weights:
            self.w.update(weights)

    # ------------------------------------------------------------ fields
    def _fields(self, game, view, side):
        """Distance fields the scorer needs. Works against the simulator (game.control) and
        against the live module (control derived from rules 3.4 and the control markers)."""
        hm = view.game.hexmap
        ctrl = getattr(game, "control", None)
        if not isinstance(ctrl, dict) or not ctrl:
            ctrl = E.initial_control(view)
        key = (side, tuple(sorted(ctrl.items())))
        cache = getattr(game, "_field_cache", None)
        if cache is None:
            try:
                game._field_cache = {}
                cache = game._field_cache
            except AttributeError:
                cache = {}
        base = cache.get(key)
        if base is None:
            targets = [h for h in view.major_city_hexes()
                       if (ctrl.get(h) != "Axis") if side == "Axis"] if side == "Axis" else \
                      [h for h in view.major_city_hexes() if ctrl.get(h) == "Soviet"]
            own_sources = [h for h in hm.pos
                           if hm.supply(h) == ("axis" if side == "Axis" else "soviet")]
            base = {"objective": dist_field(hm, targets) if targets else {}, "targets": targets,
                    "supply": dist_field(hm, own_sources) if own_sources else {}}
            cache[key] = base
        enemy = E.enemy_of(side)
        enemy_hexes = [p.hex for p in view.units(enemy, "map") if p.hex]
        # 3.3 / 11.1: where an LOC can be traced right now. The Axis only checks supply from
        # turn 4 (15.1), so from turn 3 on it must not outrun its railroad + 6 hexes.
        try:
            turn = view.turn() or 1
        except Exception:
            turn = 1
        check = True   # the Axis too, from turn 1: what outruns the railroad early is stranded by turn 4
        sup = E.Supply(view, side) if check else None
        # units an HQ should keep within its 4-hex command range (8.2)
        friends = [p.hex for p in view.units(side, "map", kinds=("unit",)) if p.hex]
        # what each hex holds in attack strength: an HQ should stay with its striking power
        punch = {}
        for p in view.units(side, "map", kinds=("unit",)):
            if p.hex:
                punch[p.hex] = punch.get(p.hex, 0) + (p.attack or 0)
        # 3.3: enemy units whose ZOC stops the Axis railroad trace - where it ends and why
        blockers = set()
        if side == "Axis":
            try:
                s2 = sup or E.Supply(view, side)
                rail = s2._axis_rail_set()
                front = {n for r in rail for n in hm.neighbours(r)
                         if n not in rail and E._rail(hm, r, n)}
                enemy_at = {p.hex for p in view.units(enemy, "map") if p.hex}
                for n in front:
                    for m in [n] + list(hm.neighbours(n)):
                        if m in enemy_at:
                            blockers.add(m)
            except Exception:
                blockers = set()
        # units in contact with the enemy - the ones an HQ most needs to be able to activate
        enemy_set = set(enemy_hexes)
        engaged = {h for h in friends if any(n in enemy_set for n in hm.neighbours(h))}
        hq_hexes = {p.id: p.hex for p in view.hqs(side, "map") if p.hex}
        enemy_set = set(enemy_hexes)
        # strong units no HQ reaches: an HQ should go and pick them up
        lost = [p.hex for p in view.units(side, "map", kinds=("unit",))
                if p.hex and (p.attack or 0) >= 5
                and not any(hm.distance(q, p.hex) <= E.COMMAND_RANGE_HEXES for q in hq_hexes.values())]
        lost_field = dist_field(hm, lost) if lost else {}
        # 3.3: enemy units that cut our LOC right now, and how many of ours each cuts off
        try:
            openers = E.loc_openers(view, side, sup) if sup is not None else {}
        except Exception:
            openers = {}
        # enemy units behind the middle of our army: the rear half of the army hunts them,
        # and those cutting our LOC above all
        sd = base["supply"]
        mine = sorted(sd.get(h, 99) for h in friends)
        median = mine[len(mine) // 2] if mine else 0
        stragglers = [h for h in enemy_hexes if sd.get(h, 99) < median or h in openers]
        hunt = dist_field(hm, stragglers) if stragglers else {}
        ezoc = view.enemy_zoc(side)
        # 9.2: the way to the cities, with the major river and the bridges in it
        objective = base["objective"]
        if base["targets"] and river_map(hm).crossings and \
                (self.w.get("river_cross", 0) or self.w.get("river_block", 0)):
            objective = route_field(hm, base["targets"], ezoc, enemy_set,
                                    self.w.get("river_cross", 0), self.w.get("river_block", 0))
        f = {"enemy": dist_field(hm, enemy_hexes) if enemy_hexes else {},
             "objective": objective, "supply": base["supply"],
             "ezoc": ezoc, "loc": sup, "friends": friends,
             "blockers": blockers, "engaged": engaged, "hqs": hq_hexes,
             "hunt": hunt, "median": median, "punch": punch, "lost": lost_field,
             "enemy_set": enemy_set, "openers": openers}
        if self.w.get("river_hold", 0) or self.w.get("bridge_hold", 0):
            self._river_fields(hm, side, f)
        if side == "Axis":
            f["oos"] = self.w.get("oos_early", 1.0) if turn <= 2 else 1.0
            if self.w.get("bridge_race", 0) or self.w.get("bridge_race_foot", 0):
                self._race_field(view, hm, f)
        return f

    def _race_field(self, view, hm, f):
        """f["race"]: how far each hex is from a way over the river - the hexes the bridges lead
        to on the Soviet side, the strongly held ones counting as further off. Off once five of
        our units are across: the bridgehead is won and the cities are the goal again."""
        rm = river_map(hm)
        soviet = rm.home["Soviet"]
        if sum(1 for h in f["friends"] if rm.part.get(h) in soviet) >= 5:
            return
        ends = {}
        for a, b, bridged in rm.crossings:
            if bridged:
                h = a if rm.part[a] in soviet else b
                guard = sum(p.defense or 0 for p in view.at(h) if p.side == "Soviet")
                ends[h] = 0.5 * guard * (1 + hm.defense_shifts(h))
        if ends:
            f["race"] = route_field(hm, ends, f["ezoc"], f["enemy_set"], 4.0, 8.0)

    def _river_fields(self, hm, side, f):
        """
        Where a unit of `side` helps to close the river in front of its home ground (9.2).
        f["river"]: {hex: [(what, value)]} - `what` is an unbridged crossing that our ZOC closes
        from there, or the hex a bridge leads to, which has to be stood on. Crossings the enemy
        is near count most. f["river_held"]: {what: units of ours doing it already}.
        """
        near = f["enemy"]
        spots, done = {}, set()
        for mine, theirs, bridged in river_map(hm).banks(side):
            d = min(near.get(theirs, 99), near.get(mine, 99))
            v = 1.0 if d <= 3 else 0.7 if d <= 6 else 0.4 if d <= 10 else 0.15
            if bridged:
                if ("bridge", mine) in done:
                    continue
                done.add(("bridge", mine))
                spots.setdefault(mine, []).append((("bridge", mine), v))
                continue
            what = ("crossing", mine, theirs)
            # on the bank itself the unit can be attacked across the river; one hex back not
            spots.setdefault(mine, []).append((what, 0.7 * v))
            for n in hm.land_nb[mine]:
                if n in hm.open_land and river_map(hm).part[n] == river_map(hm).part[mine]:
                    spots.setdefault(n, []).append((what, v))
        held = {}
        for h in f["friends"]:
            for what, _ in spots.get(h, ()):
                held[what] = held.get(what, 0) + 1
        f["river"], f["river_held"] = spots, held

    def _river_value(self, unit, hexname, f):
        """What standing at `hexname` adds to the river line; what others do already counts
        for much less (a bridge is worth a second unit, though)."""
        spots = f["river"]
        if hexname not in spots:
            return 0.0
        mine = {what for what, _ in spots.get(unit.hex, ())} if unit.hex else ()
        total = 0.0
        for what, v in spots[hexname]:
            others = max(0, f["river_held"].get(what, 0) - (what in mine))
            if what[0] == "bridge":
                total += self.w.get("bridge_hold", 0) * v / (1.0 + others)
            else:
                total += self.w.get("river_hold", 0) * v / (1.0 + 2.0 * others)
        return total

    @staticmethod
    def _river_moved(f, src, dest):
        """A unit has moved: the units still to move see the river line as it is now."""
        if f.get("river"):
            for h, step in ((src, -1), (dest, 1)):
                for what, _ in f["river"].get(h, ()):
                    f["river_held"][what] = f["river_held"].get(what, 0) + step

    def _loc_fields(self, view, side, f):
        """
        3.3 for the movement phase (and reinforcements): where one enemy unit would cut our
        line of communications, and how badly.

        Axis: its LOC runs along the railroad, and a single Soviet unit standing on it, or next
        to an empty stretch of it, cuts off everything beyond - often most of the army. Each
        such hex is a danger of (units cut off) x (1 if a Soviet unit can reach it with its
        next move - 9.2 or 9.3 strategic - else 0.3 within 5 hexes of one, else 0.1), and
        units are rewarded for standing on or next to it (f["guard"]). Aiming at the hexes
        really in reach lets the Axis guard harder without holding back units it needs.
        Soviet: the same hexes are where it should send units to cut the Axis off (f["raid"]).
        """
        hm = view.game.hexmap
        w = self.w
        if side == "Axis" and w.get("rail_guard", 0):
            near = f.get("enemy") or {}
            try:
                spots = E.loc_cut_values(view, "Axis", f.get("loc"),
                                         within=lambda h: near.get(h, 99) <= 9)
            except Exception:
                spots = {}
            spots = {h: n for h, n in spots.items() if n >= 2 and near.get(h, 99) <= 9}
            # which of them a Soviet unit can actually reach with its next move (9.2 with
            # the +2 MP into and out of our ZOC, and 9.3 strategic movement) - full danger;
            # the rest only matter later
            threat = set()
            if spots:
                for u in view.units("Soviet", "map", kinds=("unit",)):
                    if not u.hex or not u.movement:
                        continue
                    if min(hm.distance(u.hex, s) for s in spots) > 2 * u.movement:
                        continue
                    threat.update(h for h in view.reachable(u, ignore_stacking=True) if h in spots)
                    threat.update(h for h in E.reachable_strategic(view, u, ignore_stacking=True)
                                  if h in spots)
            danger = {}
            for h, n in spots.items():
                d = near.get(h, 99)
                danger[h] = n * (1.0 if h in threat else 0.3 if d <= 5 else 0.1)
            # where a unit would guard which danger hexes: in it, or next to it
            guard = {}
            for h, v in danger.items():
                guard.setdefault(h, []).append((h, v, 1.0))
                for n in hm.neighbours(h):
                    if n in hm.pos and not hm.is_water(n):
                        guard.setdefault(n, []).append((h, v, 0.6))
            friends = f.get("friends") or []
            f["guard"] = guard
            f["guards"] = {h: sum(1 for x in friends if hm.distance(x, h) <= 1) for h in danger}
        if side == "Soviet" and w.get("raid", 0):
            mine = f.get("friends") or []
            near = dist_field(hm, mine) if mine else {}
            try:
                spots = E.loc_cut_values(view, "Axis", None, within=lambda h: near.get(h, 99) <= 8)
            except Exception:
                spots = {}
            pot = {}
            for s, n in spots.items():
                if n < 2:
                    continue
                for h, d in self._cone(hm, s, 6).items():
                    v = n * (1.0 - d / 7.0)
                    if v > pot.get(h, 0):
                        pot[h] = v
            f["raid"] = pot
        return f

    @staticmethod
    def _cone(hm, centre, radius):
        """Hexes within `radius` of `centre` over land, with their distance."""
        out = {centre: 0}
        q = deque([centre])
        while q:
            h = q.popleft()
            if out[h] >= radius:
                continue
            for n in hm.neighbours(h):
                if n in out or n not in hm.pos or hm.is_water(n):
                    continue
                out[n] = out[h] + 1
                q.append(n)
        return out

    def _guard_value(self, view, unit, hexname, f):
        """How much standing at `hexname` guards the railroad LOC (see _loc_fields): a danger
        hex already guarded by another unit counts for much less."""
        guard = f.get("guard")
        if not guard or hexname not in guard:
            return 0.0
        hm = view.game.hexmap
        total = 0.0
        for h, v, share in guard[hexname]:
            others = f["guards"].get(h, 0)
            if unit.hex and hm.distance(unit.hex, h) <= 1:
                others -= 1                     # it is one of them already
            total += v * share / (1.0 + 2.0 * max(0, others))
        return total

    # ------------------------------------------------------------ move score
    def hq_score(self, game, view, unit, hexname, f):
        """
        Where an HQ should stand (8.1-8.2): with its army. It counts the units it would keep
        in command range (stronger units count more), pays heavily for every unit it would
        leave that no other HQ reaches - a unit nobody commands never moves again - stays
        out of enemy contact and in supply, and only then drifts toward the objective.
        """
        w = self.w
        hm = view.game.hexmap
        rng = E.COMMAND_RANGE_HEXES
        others = [h for i, h in (f.get("hqs") or {}).items() if i != unit.id]
        punch = f.get("punch") or {}
        engaged = f.get("engaged") or set()
        cover = abandon = 0.0
        # per unit hex: how many units, and whether another HQ has it in range - both come from
        # f alone (its unit and HQ lists never change once built), so the same for every hex
        # this HQ considers: worked out once per HQ and set of fields
        memo = f.setdefault("_hq_memo", {})
        if unit.id not in memo:
            count = {}
            for h in f.get("friends") or []:
                count[h] = count.get(h, 0) + 1
            memo[unit.id] = (count, {h: any(hm.distance(o, h) <= rng for o in others)
                                     for h in count})
        count, covered = memo[unit.id]
        for h in set(f.get("friends") or []):
            n = count[h]
            val = n + punch.get(h, 0) / 3.0
            covered_by_other = covered[h]
            if hm.distance(h, hexname) <= rng:
                cover += val * (0.4 if covered_by_other else 1.0) * (1.5 if h in engaged else 1.0)
            elif unit.hex and hm.distance(h, unit.hex) <= rng and not covered_by_other:
                abandon += val
        score = w.get("hq_cover", 0) * cover - w.get("hq_abandon", 0) * abandon
        if f.get("lost"):
            score += w.get("hq_rescue", 0) * -f["lost"].get(hexname, 40)
        if hexname in f["ezoc"]:
            score -= w["zoc_penalty"] * 2
        if any(n in (f.get("enemy_set") or ()) for n in hm.neighbours(hexname)):
            score -= w.get("hq_exposed", 0)
        loc = f.get("loc")
        if loc is not None and not loc.traced(hexname):
            score -= w.get("oos_penalty", 0)
        score += 0.15 * w["objective"] * -f["objective"].get(hexname, 40)
        if hexname == unit.hex:
            score += w["stay"]
        return score

    def move_score(self, game, view, unit, hexname, f):
        w = self.w
        hm = view.game.hexmap
        if unit.kind == "hq":
            return self.hq_score(game, view, unit, hexname, f)
        score = 0.0
        score += w["objective"] * -f["objective"].get(hexname, 40)
        score += w["terrain"] * hm.defense_shifts(hexname)
        here = view.at(hexname)
        if here and all(p.side == unit.side for p in here):
            score += w["stack"] * min(len(here), 1)
        if hexname in f["ezoc"]:
            score -= w["zoc_penalty"]
        score += w["threat"] * -f["enemy"].get(hexname, 40)
        score += w["supply"] * -f["supply"].get(hexname, 40)
        loc = f.get("loc")
        if loc is not None and not loc.traced(hexname):
            score -= w.get("oos_penalty", 0) * f.get("oos", 1.0)
        if f.get("race"):
            mech = bool(unit.stats and unit.stats.get("mechanized"))
            score -= w.get("bridge_race" if mech else "bridge_race_foot", 0) * f["race"].get(hexname, 40)
        act = getattr(self, "_act_hq_hex", None)
        if act and unit.kind == "unit" and w.get("leash", 0):
            d = hm.distance(hexname, act)
            over = d - int(w.get("leash_range", 6))
            if over > 0:
                score -= w["leash"] * over
        if f.get("hunt") and unit.kind == "unit" and unit.hex \
                and f["supply"].get(unit.hex, 99) <= f.get("median", 0):
            # a unit in the rear half of the army closes on the enemy left behind the front
            score += w.get("hunt", 0) * -f["hunt"].get(hexname, 40)
        if f.get("guard"):
            score += w.get("rail_guard", 0) * self._guard_value(view, unit, hexname, f)
        if f.get("raid"):
            score += w.get("raid", 0) * f["raid"].get(hexname, 0.0)
        if f.get("river") and unit.kind == "unit":
            score += self._river_value(unit, hexname, f)
        if hexname == unit.hex:
            score += w["stay"]
        return score

    def choose_move(self, game, view, unit, f=None):
        f = f or self._fields(game, view, unit.side)
        options = dict(A.View.reachable(view, unit))
        # 9.3: strategic movement along roads is a legal alternative, and often the only way
        # to cross the map in one activation
        for h, mp in E.reachable_strategic(view, unit).items():
            options.setdefault(h, mp)
        if not options:
            return None
        best, best_score = None, float("-inf")
        for h in options:
            s = self.move_score(game, view, unit, h, f)
            if s > best_score:
                best, best_score = h, s
        return best if best != unit.hex else None

    # ------------------------------------------------------------ attacks
    def attack_value(self, combat):
        """Expected value of one CRT roll, in friendly/enemy step and retreat units."""
        w = self.w
        total = 0.0
        for result, p in combat.results().items():
            steps, retreats = E._decode_result(result)
            atk_loss = E.attacker_losses(result)
            total += p * (w["def_step_value"] * steps + w["retreat_value"] * retreats
                          - w["loss_weight"] * atk_loss)
        return total

    # ------------------------------------------------------------ what a target is worth
    def _escape_hexes(self, view, target, attacker_side, extra_zoc=()):
        """Hexes a defender in `target` could retreat into (10.6): land, in play, not held by
        the attacker and not in the attacker's ZOC."""
        hm = view.game.hexmap
        att_hexes = {p.hex for p in view.units(attacker_side, "map") if p.hex}
        zoc = set(extra_zoc)
        for h in att_hexes:
            zoc.update(n for n in hm.neighbours(h) if not hm.is_water(n))
        out = []
        for n in hm.neighbours(target):
            if n not in hm.pos or hm.is_water(n) or not hm.in_play(n):
                continue
            if n in att_hexes or n in zoc:
                continue
            out.append(n)
        return out

    def target_value(self, view, f, combat, target, side, ghost_hexes=()):
        """Expected value of one attack: the CRT roll itself, plus what emptying the hex is
        worth - a city taken, a supply line reopened, a trapped unit destroyed, a straggler
        cleared from behind the front."""
        w = self.w
        ev = self.attack_value(combat)
        res = combat.results()
        if not res:
            return ev
        if combat.fortress:
            # 14.2: R/RR/xRR become step losses (fortress steps first, then the defenders) and
            # nobody retreats; the hex empties only when every step is gone
            try:
                fsteps = E.fortress_steps_at(view, target)
            except Exception:
                fsteps = 1
            total = fsteps + sum(1 if getattr(d, "flipped", False) else 2 for d in combat.defenders)
            ev = 0.0
            p_vacate = 0.0
            for r, p in res.items():
                st = E._fortress_steps(r)
                ev += p * (w["def_step_value"] * min(st, total) - w["loss_weight"] * E.attacker_losses(r))
                if st >= total:
                    p_vacate += p
        else:
            p_vacate = sum(p for r, p in res.items() if E._decode_result(r)[1] > 0)
        hm = view.game.hexmap
        ctrl = getattr(view.game, "control", None) or {}
        if target in view.major_city_hexes() and E.control_of(view, target) != side:
            ev += w.get("capture", 0) * p_vacate
        # 9.2: the hex a bridge leads to on the Soviet side of the river. While the Soviet holds
        # it the way over is barred; once the Axis does, it is a bridgehead
        rm = river_map(hm)
        if w.get("bridgehead", 0) and rm.part.get(target) in rm.home["Soviet"] \
                and any(rm.edge.get((target, n)) for n in hm._nb[target]):
            ev += w["bridgehead"] * p_vacate
        if target in f.get("blockers", ()):
            ev += w.get("loc_clear", 0) * p_vacate
        # 3.3: the unit cuts our LOC - emptying its hex reconnects this many of ours
        ev += w.get("loc_cut", 0) * p_vacate * (f.get("openers") or {}).get(target, 0)
        # 10.6(7): nowhere to retreat - a retreat result destroys the whole stack
        extra = set()
        for g in ghost_hexes:
            extra.update(n for n in hm.neighbours(g) if not hm.is_water(n))
        if not self._escape_hexes(view, target, side, extra):
            steps = sum(1 if getattr(d, "flipped", False) else 2 for d in combat.defenders)
            ev += w.get("trap", 0) * p_vacate * steps
        # a unit behind our own front (closer to our supply than our nearest units are)
        sup = f.get("supply") or {}
        mine = [sup.get(h, 99) for h in f.get("friends", [])]
        if mine and sup.get(target, 99) < sorted(mine)[len(mine) // 2]:
            ev += w.get("rear", 0) * p_vacate
        return ev

    # ------------------------------------------------------------ attack planning
    def plan_attacks(self, game, view, units, f, max_targets=None):
        """
        Before moving, decide what to attack and bring the units into position for it:
        for each enemy hex within reach, which activated units can get next to it, from
        which hexes (no river in between when possible - 10.3 halves attacks across one),
        within stacking (3.1), and what the attack would be worth. The best plans are moved
        into place; the combat segment then fights them. Returns the ids that were moved.
        """
        import copy
        if max_targets is None:
            max_targets = int(self.w.get("plan_targets", 4))
        hm = view.game.hexmap
        side = self._side_turn
        enemy = E.enemy_of(side)
        reach = {}
        for u in units:
            if not u.hex or u.kind != "unit":
                continue
            r = dict(A.View.reachable(view, u))
            for h, mp in E.reachable_strategic(view, u).items():
                r.setdefault(h, mp)
            loc = f.get("loc")
            if loc is not None:
                r = {h: c for h, c in r.items() if loc.traced(h) or h == u.hex}
            reach[u.id] = r
        enemy_hexes = sorted({p.hex for p in view.units(enemy, "map") if p.hex})
        used, committed = set(), []
        majors = view.major_city_hexes()
        swap_in = self.w.get("swap_in", -1)
        wide = {}                 # unit -> hexes it could end in if our own units made room
        for _ in range(max_targets):
            best = None
            for t in enemy_hexes:
                if t in committed:
                    continue
                spots = [n for n in hm.neighbours(t) if n in hm.pos and not hm.is_water(n)
                         and hm.in_play(n) and view.occupant_side(n) != enemy]
                if not spots:
                    continue
                room = {n: view.stack_room(n, side) for n in spots}
                ghosts, gh = [], []
                cands = [u for u in units if u.id in reach and u.id not in used]
                cands.sort(key=lambda u: -(u.attack or 0))
                for u in cands:
                    opts = [n for n in spots if (n in reach[u.id] or n == u.hex)
                            and (room[n] > 0 or n == u.hex)
                            and (t in majors or self._on_leash(hm, u, n, f))
                            and not (u.side == "Soviet" and E._start_line(hm, n, t))]   # 10.1
                    if not opts:
                        continue
                    # full strength first (no river), then the cheaper move
                    n = min(opts, key=lambda n: (bool(E._river(hm, n, t)), reach[u.id].get(n, 0)))
                    if n != u.hex:
                        room[n] -= 1
                    g = copy.copy(u)
                    g.hex = n
                    ghosts.append(g)
                    gh.append(n)
                val, out = None, []
                if ghosts:
                    combat = E.plan_combat(view, ghosts, t)
                    if not combat.cancelled:
                        val = self.target_value(view, f, combat, t, side, gh)
                if swap_in >= 0:
                    sw = self._swap_plan(view, f, units, reach, wide, used, spots, t, side)
                    if sw is not None and (val is None or sw[0] > val + swap_in):
                        val, ghosts, out = sw
                if val is None or val <= self.w["attack_threshold"] + 0.3:
                    continue
                if best is None or val > best[0]:
                    best = (val, t, ghosts, out)
            if best is None:
                break
            val, t, ghosts, out = best
            committed.append(t)
            if out:
                view = self._make_room(game, view, f, ghosts, out, used)
            for g in ghosts:
                used.add(g.id)
                cur = view.by_id.get(g.id)
                if cur is not None and cur.hex != g.hex:
                    try:
                        game.move(cur, g.hex, "move")
                    except Exception:
                        continue
                    view = game.view()
        return used

    def _on_leash(self, hm, unit, dest, f):
        """Whether `dest` is near enough to one of our HQs to send a unit there for an attack.
        The HQ moves last and can follow a little way, but a unit further out than that is left
        there alone, out of command (8.2). One already out there is free to act."""
        limit = self.w.get("attack_leash", 0)
        hqs = (f.get("hqs") or {}).values()
        if not limit or not hqs or dest == unit.hex:
            return True

        def near(h):
            return any(hm.distance(q, h) <= limit for q in hqs)
        return near(dest) or not near(unit.hex)

    def _swap_plan(self, view, f, units, reach, wide, used, spots, target, side):
        """
        The same attack with the hexes next to the target cleared for our strongest units:
        weaker activated units of ours standing there move out first (3.1: two units a hex, so
        infantry parked beside a city keeps the panzers out of the attack). Returns
        (value, attackers placed, units that must leave) or None when nobody would change
        places. Every unit still makes one legal move of its own (9.1, 9.2).
        """
        import copy
        hm = view.game.hexmap
        free = [u for u in units if u.id in reach and u.id not in used and u.hex]
        parked = [u for u in free if u.hex in spots]
        if not parked:
            return None
        loc = f.get("loc")
        ids = {u.id for u in parked}
        room = {n: A.STACK_LIMIT - sum(1 for p in view.at(n) if p.id not in ids) for n in spots}
        placed, changed = [], False
        for u in sorted(free, key=lambda u: (-(u.attack or 0), u.id not in ids)):
            if not u.attack:
                continue
            if u.id not in wide:
                r = dict(A.View.reachable(view, u, ignore_stacking=True))
                for h, mp in E.reachable_strategic(view, u, ignore_stacking=True).items():
                    r.setdefault(h, mp)
                wide[u.id] = {h: c for h, c in r.items()
                              if loc is None or loc.traced(h) or h == u.hex}
            opts = [n for n in spots if room[n] > 0 and (n == u.hex or n in wide[u.id])
                    and (target in view.major_city_hexes() or self._on_leash(hm, u, n, f))
                    and not (u.side == "Soviet" and E._start_line(hm, n, target))]   # 10.1
            if not opts:
                continue
            # full strength first (no river), then staying put, then the cheaper move
            n = min(opts, key=lambda n: (bool(E._river(hm, n, target)), n != u.hex,
                                         wide[u.id].get(n, 0)))
            room[n] -= 1
            g = copy.copy(u)
            g.hex = n
            placed.append(g)
        here = {g.id: g.hex for g in placed}
        out = [u for u in parked if u.id not in here]
        if not out:
            return None
        # each unit that leaves needs somewhere of its own to go
        for u in out:
            if not any(h not in spots and h != u.hex for h in reach[u.id]):
                return None
        combat = E.plan_combat(view, placed, target)
        if combat.cancelled:
            return None
        return self.target_value(view, f, combat, target, side, [g.hex for g in placed]), placed, out

    def _make_room(self, game, view, f, ghosts, out, used):
        """Carry out the first half of a _swap_plan: the units that give up their place move to
        the best hex they can reach, and the attackers are put in an order in which each finds
        room. Returns the new view."""
        keep = {g.hex for g in ghosts}
        for u in sorted(out, key=lambda u: (u.attack or 0)):
            cur = view.by_id.get(u.id)
            if cur is None or not cur.hex:
                continue
            loc = f.get("loc")
            opts = [h for h in A.View.reachable(view, cur) if h != cur.hex and h not in keep
                    and (loc is None or loc.traced(h))]
            if not opts:
                continue
            dest = max(opts, key=lambda h: (self.move_score(game, view, cur, h, f), h))
            try:
                game.move(cur, dest, "move")
            except Exception:
                continue
            used.add(u.id)
            view = game.view()
        # a unit moving from one of these hexes to another may have to wait for its room
        waiting = list(ghosts)
        while waiting:
            for g in waiting:
                cur = view.by_id.get(g.id)
                if cur is None or cur.hex == g.hex or view.stack_room(g.hex, g.side) > 0:
                    break
            else:
                break                       # no room for the rest: they stay where they are
            waiting.remove(g)
            used.add(g.id)
            if cur is not None and cur.hex != g.hex:
                try:
                    game.move(cur, g.hex, "move")
                except Exception:
                    continue
                view = game.view()
        for g in waiting:
            cur = view.by_id.get(g.id)
            if cur is not None:
                g.hex = cur.hex
        return view

    def attacks(self, game):
        """Pick legal attacks: one hex per unit, one attack per hex (10.1)."""
        view = game.view()
        side = self._side_turn
        f = self._fields(game, view, side)
        enemies = E.enemy_of(side)
        # The activated units are remembered by id: on the live module every view() builds new
        # piece objects, so a flag set on the old objects was gone by the combat segment and
        # the AI never attacked at all. HQs are combat units too (13.0) and may join attacks.
        active_ids = getattr(self, "_active_ids", set())
        mine = [u for u in view.units(side, "map", kinds=("unit", "hq"))
                if u.id in active_ids]
        used_units, attacked = set(), set()
        plans = []
        for target in sorted({n for u in mine for n in view.game.hexmap.neighbours(u.hex)
                              if view.occupant_side(n) == enemies}):
            attackers = [u for u in mine if u.id not in used_units
                         and view.occupant_side(target) == enemies
                         and target in view.game.hexmap.neighbours(u.hex)
                         and E.may_attack(view.game.hexmap, u, target)]
            if not attackers:
                continue
            combat = E.plan_combat(view, attackers, target)
            if combat.cancelled:
                continue
            ev = self.target_value(view, f, combat, target, side)
            if ev <= self.w["attack_threshold"]:
                continue
            plans.append((ev, target, attackers))
        plans.sort(key=lambda t: -t[0])
        for ev, target, attackers in plans:
            if target in attacked or not attackers:
                continue
            # re-check against the board as it is now: earlier combats may have killed or
            # used some attackers, or emptied / refilled the target hex
            view = game.view()
            if view.occupant_side(target) != enemies:
                continue
            nb = view.game.hexmap.neighbours(target)
            attackers = [view.by_id.get(u.id) for u in attackers]
            attackers = [u for u in attackers if u is not None and u.hex and u.hex in nb
                         and u.id not in used_units and E.may_attack(view.game.hexmap, u, target)]
            if not attackers:
                continue
            combat = E.plan_combat(view, attackers, target)
            if combat.cancelled or self.target_value(view, f, combat, target, side) <= self.w["attack_threshold"]:
                continue
            if getattr(self, "resolver", None) is not None:
                self.resolver(view, attackers, target)      # live module: controller rolls and applies
            else:
                die = game.rng.randint(1, 6)
                game.resolve_attack(view, attackers, target, die)
            used_units.update(u.id for u in attackers)
            attacked.add(target)
            view = game.view()
            # the fields (supply trace above all) must see the board after this combat: the
            # vacated hex was enemy-held a moment ago and could never look supplied
            self._advance(game, view, attackers, target, self._fields(game, view, side))
        return plans

    def _loose(self, view, unit, dest, src, f):
        """Cost of an advance (10.7) from `src` to `dest` that leaves every HQ's command range
        (8.2). The HQ has already moved, so nobody could order the unit on, or back, in the
        next activation: it stays out there alone and is cut off. A major city is worth it."""
        cost = self.w.get("advance_loose", 0)
        hqs = (f.get("hqs") or {}).values()
        if not cost or unit.kind != "unit" or dest in view.major_city_hexes():
            return 0.0
        hm = view.game.hexmap
        rng = E.COMMAND_RANGE_HEXES

        def commanded(h):
            return any(hm.distance(q, h) <= rng for q in hqs)
        return cost if commanded(src) and not commanded(dest) else 0.0

    def _advance(self, game, view, attackers, target, f):
        """Rule 10.7. Take the ground if the policy thinks the ground is worth having."""
        for u in attackers:
            if not u.hex or u.hex == target:
                continue
            if view.at(target):                      # defenders still there
                continue
            if view.stack_room(target, u.side) <= 0:
                continue
            limit = E.max_advance(view.game.hexmap, u, u.hex, target)
            if not limit:
                continue
            gain = self.move_score(game, view, u, target, f) - \
                self.move_score(game, view, u, u.hex, f) - \
                self._loose(view, u, target, u.hex, f)
            if gain + self.w["advance_bias"] > 0:
                try:
                    game.move(u, target, "advance")
                except Exception:
                    continue
                view = game.view()
                u = view.by_id.get(u.id, u)
                if limit >= 2:
                    # 10.7: mechanized units may advance a second hex (never across a
                    # prohibited hexside or an unbridged major river, never overstacked)
                    best = None
                    for n in E.second_advance_hexes(view, u, target):
                        g2 = self.move_score(game, view, u, n, f) - \
                            self.move_score(game, view, u, target, f) - \
                            self._loose(view, u, n, target, f)
                        if best is None or g2 > best[0]:
                            best = (g2, n)
                    if best and best[0] + self.w["advance_bias"] > 0:
                        try:
                            game.move(u, best[1], "advance")
                        except Exception:
                            pass
                        view = game.view()

    # ------------------------------------------------------------ the activation
    def activate(self, game, view, hq, units):
        self._side_turn = hq.side
        self._active_ids = {u.id for u in units}
        self._act_hq_hex = hq.hex
        view = game.view()
        f = self._fields(game, view, hq.side)
        live = [view.by_id.get(u.id, u) for u in units if u.hex]
        planned = self.plan_attacks(game, view, live, f)
        view = game.view()
        f = self._loc_fields(view, hq.side, self._fields(game, view, hq.side))
        hm = view.game.hexmap
        for u in self.pieces_sorted([p for p in units if p.hex and p.id not in planned]):
            cur = view.by_id.get(u.id, u)
            if not cur.hex:
                continue
            dest = self.choose_move(game, view, cur, f)
            if dest:
                src = cur.hex           # game.move puts the piece itself in its new hex
                try:
                    game.move(cur, dest, "move")
                except Exception:
                    continue            # e.g. the hex filled up meanwhile (3.1): stay put
                view = game.view()
                if cur.kind == "unit":
                    self._river_moved(f, src, dest)
                if f.get("guards") and cur.kind == "unit":
                    # the danger hexes it left and the ones it now guards, so the units still
                    # to move see which are covered (HQs are not counted as guards)
                    for h in f["guards"]:
                        f["guards"][h] += (hm.distance(dest, h) <= 1) - (hm.distance(src, h) <= 1)
        self.attacks(game)
        self._active_ids = set()
        self._act_hq_hex = None

    @staticmethod
    def pieces_sorted(units):
        """HQs last, then the strongest movers first so the line forms in order."""
        return sorted(units, key=lambda p: (p.kind == "hq", -(p.attack or 0), -(p.movement or 0)))

    # ------------------------------------------------------------ reinforcements
    def choose_reinforcement_hex(self, game, view, side, hexes, f=None):
        if f is None:
            f = self._fields(game, view, side)
            if side == "Axis":
                f = self._loc_fields(view, side, f)
        hm = view.game.hexmap
        hqs = list((f.get("hqs") or {}).values())
        rng = E.COMMAND_RANGE_HEXES
        best = None
        for h in hexes:
            if view.stack_room(h, side) <= 0:
                continue
            s = (self.w["objective"] * -f["objective"].get(h, 40)
                 + self.w["supply"] * -f["supply"].get(h, 40))
            # 3.3: reinforcements arrive on the railroad - just where a guard is needed
            if f.get("guard"):
                s += self.w.get("rail_guard", 0) * self._guard_value(view, _Arrival(side), h, f)
            if f.get("river"):
                s += self._river_value(_Arrival(side), h, f)
            # 8.2 / 12.1: a reinforcement placed beyond every HQ's command range is never
            # activated - it just sits on the railroad for the rest of the game
            if hqs:
                d = min(hm.distance(q, h) for q in hqs)
                s += self.w.get("reinf_hq", 0) * (1.0 if d <= rng else -0.25 * (d - rng))
            if best is None or s > best[0]:
                best = (s, h)
        return best[1] if best else None

    # ------------------------------------------------------------ 7.3 / 18.1 interrupts
    def wants_interrupt(self, side, drawn_owner, cup_left, cup_total, game=None, chit=None):
        """Play a held interrupt (Manstein for the Axis, Zhukov's Reinforcements for the
        Soviet) on this draw? Only ever on an enemy chit, and only once the share of the cup
        still to come is at most manstein_at / zhukov_at (1.0 = at the first enemy draw)."""
        if drawn_owner != E.enemy_of(side):
            return False
        share = min(1.0, cup_left / cup_total) if cup_total else 0.0
        at = self.w.get("manstein_at" if side == "Axis" else "zhukov_at", 1.0)
        return share <= at + 1e-9

    # ------------------------------------------------------------ 15.1 surprise attack
    def surprise_attacks(self, game, resolve):
        """15.1: the Panzergruppe's single combat segment - no movement, only its formation's
        units, rivers ignored. Attacks are chosen by the same valuation as any other combat,
        best first, each unit attacking once (10.1); then the ground is taken (10.7).
        `resolve(view, attackers, target)` rolls and applies one combat."""
        self._side_turn = "Axis"
        view = game.view()
        sa = E.surprise_attack(view)
        ids = {u.id for d in sa.values() for u in d["units"] if u.hex}
        f = self._fields(game, view, "Axis")
        plans = []
        for d in sa.values():
            for t in d["targets"]:
                att = [view.by_id[i] for i in ids if view.by_id[i].hex in view.game.hexmap.neighbours(t)]
                if not att:
                    continue
                c = E.plan_combat(view, att, t, ignore_rivers=True)
                if not c.cancelled:
                    plans.append((self.target_value(view, f, c, t, "Axis"), t))
        plans.sort(key=lambda x: -x[0])
        used, made = set(), 0
        for ev, t in plans:
            if ev <= self.w["attack_threshold"]:
                continue
            view = game.view()
            if view.occupant_side(t) != "Soviet":
                continue
            att = [view.by_id[i] for i in ids if i in view.by_id and view.by_id[i].hex
                   and i not in used and t in view.game.hexmap.neighbours(view.by_id[i].hex)]
            if not att:
                continue
            c = E.plan_combat(view, att, t, ignore_rivers=True)
            if c.cancelled or self.target_value(view, f, c, t, "Axis") <= self.w["attack_threshold"]:
                continue
            resolve(view, att, t)
            used.update(u.id for u in att)
            made += 1
            view = game.view()
            self._advance(game, view, att, t, self._fields(game, view, "Axis"))
        return made

    # ------------------------------------------------------------ 12.0 which units enter
    @staticmethod
    def reinforcement_order(waiting, first_ids=()):
        """The units to bring in first: any that must enter now (18.1 3PzG), then the
        strongest."""
        first = set(first_ids)
        return sorted(waiting, key=lambda p: (p.id not in first,
                                             -((p.attack or 0) + (p.defense or 0)), p.id))

    # ------------------------------------------------------------ 6.2 chit selection
    def choose_chits(self, game, side, pool, limit):
        """
        Rule 6.2: the Reinforcement chit is mandatory once available, Manstein is held in hand
        rather than put in the cup (6.3). The rest go by how many units the HQ can actually
        activate (13.0: a chit whose HQ is not on the map activates nobody).
        """
        mandatory = [c for c in pool if c.endswith("Reinforcement")][:1]
        view = game.view()

        def reach(code):
            hq = view.hq(E.INTERRUPT_HQ.get(code, code))
            if hq is None or not hq.hex or hq.side != side:
                return -1
            return len(E.activated_units(view, hq)[0])

        picks = list(mandatory)
        rest = [c for c in pool if c not in picks and c != "Manstein"
                and not c.endswith("Reinforcement")]
        rest.sort(key=lambda c: -reach(c))
        for c in rest:
            if len(picks) >= limit:
                break
            if c not in picks:
                picks.append(c)
        if side == "Axis" and "Manstein" in pool and len(picks) < limit:
            picks.append("Manstein")      # counts against GER, held in hand (6.3)
        return picks[:limit]
