"""
reds_ai.py - an AI player for Reds!, for either side.

    from reds_game import Game
    from reds_turn import play_game
    from reds_ai import AI
    g = Game(seed=1)
    play_game(g, {"Red": AI("Red"), "White": AI("White")})

It plays from the board, with no look-ahead yet:
  * every attack it could make this activation is worked out exactly (all 36 rolls of the
    two dice) as expected losses, captures and retreats, and the best ones are made;
  * the other units move by a value map: objectives (resource cities above all, the cities
    that decide the Allied withdrawal, the Gold) pull them, their own threatened cities
    hold them, danger next to stronger enemies pushes the weak away;
  * strategic movement sends reserves where the map says they are needed; the Red Train
    goes where the most disordered Red units can rally.

Every number it uses is in W (the weights). The C++ general (../general) has this AI in C++,
move for move the same, and its trainer (tune) writes the trained weights as plan files,
python/general/red.txt and white.txt, which this AI then uses on its own (AI(side, weights=W)
plays the original ones). The rules engine checks every move, so the AI can only play legal moves.
Only the Python standard library is used.
"""
import os
import random
from collections import deque

from reds_game import CRT, CRT_ROWS, FRONT_BOXES, Game, other
import reds_turn as T

W = {
    # values of things, in "manpower points"
    "unit_mp": 1.0,              # one manpower point of an ordered unit
    "no_replace": 1.5,           # a non-replaceable unit is worth this much more
    "elim_extra": 0.5,           # eliminating (rather than flipping) costs this x value extra
    "city": 1.5,                 # any city
    "resource": 6.0,             # a resource city (or the Gold)
    "red_city_red": 1.0,         # extra for Reds holding a Red city
    "moscow": 25.0,              # Red: losing Moscow loses the game (4.3)
    "supply_source": 2.0,
    "withdrawal_urgency": 1.5,   # White: x resource value while short of the next number
    # behaviour
    "attack_threshold": 0.4,     # attack when expected value is above this
    "attacker_risk": 1.0,        # weight of own losses in an attack
    "pull": 0.35,                # objective pull: value / (1 + pull x distance in hexes)
    "danger": 1.0,               # weight of the expected loss from the enemy's best attack
    "hold_city": 1.0,            # staying as the last defender of a threatened city
    "rally_train": 1.5,          # disordered Red unit next to the Red Train
    "move_margin": 0.05,         # move only when the new hex is this much better
    "red_risk": 0.7,             # Reds weigh their own losses less (replaceable armies) ...
    "red_late_risk": 0.5,        # ... and less again from turn 13 on (24 turns to win)
    "red_late_city": 1.5,        # x city values for Reds from turn 13 on
    "front_idle": 3.0,           # Red chit choice: bonus per turn a front has waited
}

PLANS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "general")
_plans = {}


def trained_weights(side, folder=PLANS):
    """The trained weights for `side` from its plan file (general/red.txt or white.txt: one
    "name value" a line, as the C++ general writes them); {} if there is none."""
    path = os.path.join(folder, side.lower() + ".txt")
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return {}
    if _plans.get(path, (None,))[0] != stamp:
        w = {}
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and not parts[0].startswith("#") and parts[0] in W:
                    w[parts[0]] = float(parts[1])
        _plans[path] = (stamp, w)
    return dict(_plans[path][1])


class AI(T.Player):
    def __init__(self, side, weights=None, seed=0):
        """weights: None = the trained ones in general/<side>.txt (if any), else a dict of weights."""
        self.side = side
        self.w = dict(W)
        self.w.update(trained_weights(side) if weights is None else weights)
        self.rng = random.Random(seed)
        self._field = None

    # ================================================================== values
    def unit_value(self, g, uid):
        u = g.U[uid]
        mp = u["manpower"] or 0
        v = max(mp, 0.5) * self.w["unit_mp"]
        if u["type"] in ("armored_train", "tank", "river_flotilla"):
            v = 1.5
        if u["type"] == "aircraft":
            v = 1.0
        if u["no_replace"]:
            v *= self.w["no_replace"]
        return v

    def step_loss(self, g, uid, already_hit=False):
        """Value lost if this unit takes one disorder now."""
        u = g.U[uid]
        if u["type"] == "naval_flotilla":
            return 0.0
        v = self.unit_value(g, uid)
        flipped = g.dis[uid] or already_hit
        if u["steps"] == 2 and not flipped:
            return 0.45 * v
        return (0.55 if u["steps"] == 2 else 1.0) * v * (1 + self.w["elim_extra"])

    def city_value(self, g, h, side):
        v = g.M.hexes[h]
        if not v["city"] and h != "5421":
            return 0.0
        val = self.w["city"]
        if v["city"] in ("resource", "red_resource"):
            val += self.w["resource"]
            if side == "White" and g.resources("White") < self._next_withdrawal(g):
                val *= self.w["withdrawal_urgency"]
        if v["supply"]:
            val += self.w["supply_source"]
        if side == "Red" and g.is_red_city(h):
            val += self.w["red_city_red"]
        if h == "2313":
            val += self.w["moscow"]
        if h == g.gold["hex"]:
            val += self.w["resource"]
        if side == "Red" and g.turn_i >= 18:
            val *= self.w["red_late_city"]
        return val

    def _next_withdrawal(self, g):
        from reds_game import TURNS, WITHDRAWAL_NUMBER
        for t in TURNS[g.turn_i:]:
            if t in WITHDRAWAL_NUMBER:
                return WITHDRAWAL_NUMBER[t]
        return 0

    # ------------------------------------------------------------------ the value map
    _dist = {}

    def _land_dist(self, g, start):
        """Hexes from `start` over land, not across all-water hexsides (cached)."""
        if start in AI._dist:
            return AI._dist[start]
        d = {start: 0}
        q = deque([start])
        while q:
            h = q.popleft()
            if d[h] >= 40:
                continue
            for n in g.M.neighbours(h):
                if n not in d and g.M.is_land(n) and g.M.terrain(n) != "desert" and not g.M.water_side(h, n):
                    d[n] = d[h] + 1
                    q.append(n)
        AI._dist[start] = d
        return d

    def field(self, g, side):
        """Objective pull of each hex for `side`: max over objectives of value x decay^dist.
        Rebuilt only when the turn or the log (every attack, every event) moves on."""
        stamp = (id(g), g.poles_act, g.turn_i, len(g.log))
        cache = self.__dict__.setdefault("_fcache", {})
        if cache.get(side, (None,))[0] == stamp:
            return cache[side][1]
        targets = []
        for h, v in g.M.hexes.items():
            if (v["city"] or h == "5421") and not g.out_of_bounds(h):
                c = g.controller(h)
                if c != side:
                    val = self.city_value(g, h, side)
                    if side == "White" and g.is_red_city(h):
                        val *= 0.8                             # must be held by units
                    if v["region"] == "Poland" and side == "White":
                        continue
                    targets.append((h, val))
        # disordered enemy units are targets too
        for uid, h in g.loc.items():
            if h and h[0].isdigit() and g.side(uid) == other(side) and g.dis[uid] and g.is_type(uid, "infantry", "cavalry"):
                targets.append((h, 0.6 * self.unit_value(g, uid)))
        f = {}
        k = self.w["pull"]
        for t, val in targets:
            for h, dd in self._land_dist(g, t).items():
                x = val / (1 + k * dd)
                if x > f.get(h, 0):
                    f[h] = x
        cache[side] = (stamp, f)
        return f

    def threat(self, g, h, side):
        """Enemy attack potential next to hex h (manpower + attack modifiers)."""
        t = 0.0
        for n in g.M.neighbours(h):
            for u in g.at.get(n, ()):
                if g.side(u) == other(side) and g.is_type(u, "infantry", "cavalry"):
                    t += g.manpower(u) + max(0, g.mods(u)[0])
        return t

    # ================================================================== combat odds
    def column(self, g, side, attackers, approach, target, air=None):
        """The CRT column (-2 = 1-3 ... 3 = 4-1) if `attackers` attacked from `approach`."""
        M = g.M
        defenders = g.defenders(target, side)
        a_ids = list(attackers) + ([air] if air else [])
        att_mp = sum(g.manpower(x) for x in a_ids)
        def_mp = sum(g.manpower(x) for x in defenders)
        shifts = 0
        if M.terrain(target) == "mountain":
            shifts += 1
        if M.is_city(target):
            if g.is_red_city(target):
                shifts += 1 if any(g.side(d) == "Red" for d in defenders) else 0
            else:
                shifts += 1
        lines = M.river_links(target)
        if lines:
            along = {approach[a] for a in attackers if M.river_link(approach[a], target)}
            if len(along) < (2 if len(lines) >= 3 else 1):
                shifts += 1
        return max(-2, min(3, Game.odds_index(att_mp, def_mp) - shifts))

    def attack_ev(self, g, side, attackers, approach, target, air=None):
        """Expected value of attacking `target` with `attackers` standing in `approach`
        ({id: hex}), over all 36 rolls. Positive = good for the attacker."""
        defenders = g.defenders(target, side)
        if not defenders:
            return -99
        a_ids = list(attackers) + ([air] if air else [])
        att_mp = sum(g.manpower(x) for x in a_ids)
        col = self.column(g, side, attackers, approach, target, air)
        n_a, n_d = len(a_ids), len(defenders)
        m_a = sum(g.mods(x)[0] for x in a_ids)
        m_d = sum(g.mods(x)[1] for x in defenders)
        big_a = max(attackers, key=lambda x: (g.manpower(x), -self.step_loss(g, x)))
        cand_d = [d for d in defenders if not g.is_type(d, "garrison", "naval_flotilla")] or defenders
        big_d = max(cand_d, key=lambda x: (g.manpower(x), -self.step_loss(g, x)))
        # can the defenders retreat at all?
        hexes = set(approach.values())
        safe = {}
        for d in defenders:
            if g.is_type(d, "garrison"):
                safe[d] = False
                continue
            if g.ignores_retreat(d, {"attackers": list(attackers)}):
                safe[d] = True
                continue
            ends = g.retreat_ends(d, target, [], enemy_hexes=hexes)
            safe[d] = any(not v[2] and v[1] == 0 for v in ends.values())
        capture = self.city_value(g, target, side) + 0.5
        risk = self.w["attacker_risk"]
        if side == "Red":
            risk *= self.w["red_late_risk"] if g.turn_i >= 18 else self.w["red_risk"]
        total = 0.0
        for a in range(1, 7):
            A = max(n_a, a * n_a + m_a)
            for d in range(1, 7):
                D = max(n_d, d * n_d + m_d)
                diff = A - D
                row = next(i for i, (lo, hi) in enumerate(CRT_ROWS) if lo <= diff <= hi)
                r = CRT[row][col + 2]
                v = 0.0
                hit_d = set()
                if "a" in r:
                    v -= risk * self.step_loss(g, big_a)
                if "A" in r:
                    v -= risk * sum(self.step_loss(g, x) for x in a_ids)
                    if r.startswith("A") and r.endswith("R"):
                        v -= risk * 0.3 * att_mp
                if "d" in r:
                    v += self.step_loss(g, big_d)
                    hit_d.add(big_d)
                if "D" in r:
                    v += sum(self.step_loss(g, x) for x in defenders)
                    hit_d.update(defenders)
                if r.endswith("R") and not r.startswith("A"):
                    for x in defenders:
                        dead_already = x in hit_d and (g.dis[x] or g.U[x]["steps"] == 1)
                        if dead_already:
                            continue
                        if not safe[x] and not g.ignores_retreat(x, {"attackers": list(attackers)}):
                            v += self.step_loss(g, x, already_hit=x in hit_d) * 1.5
                    if not any(g.ignores_retreat(x, {"attackers": list(attackers)}) for x in defenders):
                        v += capture
                elif "D" in r and all(g.dis[x] or g.U[x]["steps"] == 1 for x in defenders):
                    v += capture                               # all eliminated
                total += v
        return total / 36.0

    # ================================================================== activation
    def _activate(self, g, act):
        side = act.side
        f = self.field(g, side)
        units = [u for u in act.units if g.on_map(u)]
        plans = self._plan_attacks(g, act, units, f)
        committed = set()
        for target, group, approach, ev in plans:
            for u in group:
                if g.loc[u] != approach[u]:
                    if not act.move(u, approach[u]):
                        break
                committed.add(u)
        # positional moves for everyone else (big units first), then the special units
        rest = sorted([u for u in units if u not in committed and g.on_map(u)
                       and g.is_type(u, "infantry", "cavalry", "partisan")],
                      key=lambda u: -g.manpower(u))
        for u in rest:
            self._position(g, act, u, f)
        self._relieve(g, act, f)
        for u in units:
            if g.on_map(u) and g.is_type(u, "armored_train", "river_flotilla", "tank") and u not in committed:
                self._follow(g, act, u)
        act.end_movement()
        # combat, best first, re-checked on the board as it now is
        for target, group, approach, ev in sorted(plans, key=lambda p: -p[3]):
            group = [u for u in group if g.on_map(u) and u not in act.attacked and g.may_attack(u, target)]
            if not group or not g.defenders(target, side):
                continue
            appr = {u: g.loc[u] for u in group}
            air = self._air(g, side, group)
            ev_now = self.attack_ev(g, side, group, appr, target, air)
            if ev_now < self.w["attack_threshold"]:
                continue
            naval = self._naval(g, side, target, group)
            act.attack(group, target, air=(air, None), naval=(naval, None))
        self._finish_off(g, act)

    def _relieve(self, g, act, f):
        """9.7, 9.1: a stack over the limit sends units on, the least first, to the best place they can go."""
        for h in list(g.at):
            if g.stacking_ok(h, act.side):
                continue
            for u in sorted(g.excess_units(h, act.side), key=lambda u: self.unit_value(g, u)):
                if g.stacking_ok(h, act.side):
                    break
                places = [x for x in act.destinations(u) if x != h]
                if places:
                    act.move(u, max(places, key=lambda x: self._pos_score(g, u, x, f)))

    def _finish_off(self, g, act):
        """11.6.8: units that fell back into an empty hex add nothing to its defence, and any success
        against it ends them."""
        for t in g.M.hexes:
            if not g.at.get(t) or t in act.hit or not g.stragglers(t, act.side) or g.defenders(t, act.side):
                continue
            can = [u for u in act.units if g.on_map(u) and u not in act.attacked and g.may_attack(u, t)]
            group = [u for u in can if not g.is_type(u, "partisan")] or can[:1]
            if group:
                act.attack(group, t)

    def excess(self, g, side, options):
        """9.1, 9.7: the least of ours, the best of theirs."""
        def value(u):
            return self.unit_value(g, u) * (0.55 if g.dis[u] else 1.0)
        return min(options, key=value) if side == self.side else max(options, key=value)

    def _air(self, g, side, group):
        for a in g.loc:
            if g.U[a]["type"] == "aircraft" and g.U[a]["side"] == side and g.air_ok(a, group):
                return a
        return None

    def _naval(self, g, side, target, group):
        if side != "White":
            return None
        for n in g.loc:
            if g.U[n]["type"] == "naval_flotilla" and g.naval_ok(n, target, group):
                return n
        return None

    def defend_support(self, g, plan):
        air = self._air(g, self.side, plan["defenders"])
        nav = self._naval(g, self.side, plan["target"], plan["defenders"]) if self.side == "White" else None
        return air, nav

    def _plan_attacks(self, g, act, units, f):
        """Greedy: the best attack anyone can set up, its units reserved, then the next."""
        side = act.side
        dests = {u: act.destinations(u) or {g.loc[u]: [g.loc[u]]} for u in units}
        targets = set()
        for u in units:
            for h in dests[u]:
                for n in g.M.neighbours(h):
                    if any(g.side(o) == other(side) or (g.side(o) == "Neutral" and side == "Red") for o in g.at.get(n, ())):
                        targets.add(n)
        free = [u for u in units if g.is_type(u, "infantry", "cavalry", "partisan", "armored_train", "tank", "river_flotilla")]
        load = {}                                              # planned extra manpower per approach hex
        plans = []
        while True:
            best = None
            for t in sorted(targets):
                if any(p[0] == t for p in plans):
                    continue
                cand = []
                for u in free:
                    for a in dests[u]:
                        if t in g.M.neighbours(a) and self._can_attack_from(g, u, a, t):
                            cand.append((u, a))
                if not cand:
                    continue
                pick = self._best_group(g, side, t, cand, load)
                if pick and (best is None or pick[2] > best[3]):
                    best = (t, pick[0], pick[1], pick[2])
            if not best or best[3] < self.w["attack_threshold"]:
                break
            plans.append(best)
            for u in best[1]:
                if u in free:
                    free.remove(u)
                a = best[2][u]
                if a != g.loc[u]:
                    load[a] = load.get(a, 0) + g.manpower(u)
        return plans

    def _can_attack_from(self, g, u, a, t):
        src = g.loc[u]
        if src == a:
            return g.may_attack(u, t)
        g.loc[u] = a                                           # hypothetical: no side effects
        try:
            return g.may_attack(u, t)
        finally:
            g.loc[u] = src

    def _best_group(self, g, side, t, cand, load):
        """Add units (best contribution first) while the expected value grows."""
        by_unit = {}
        for u, a in cand:
            cur = by_unit.get(u)
            score = (1 if g.M.river_link(a, t) else 0, a == g.loc[u])
            if cur is None or score > cur[1]:
                by_unit[u] = (a, score)
        order = sorted(by_unit, key=lambda u: -(g.manpower(u) + g.mods(u)[0]))
        partisans = [u for u in order if g.is_type(u, "partisan")]
        group, appr, best_ev = [], {}, -99.0
        room = {}
        for u in order:
            if g.is_type(u, "partisan"):
                continue
            a = by_unit[u][0]
            if a != g.loc[u]:
                used = room.get(a, load.get(a, 0) + g.stack_manpower(a, side))
                if used + g.manpower(u) > g.stack_limit(a, side):
                    continue
                if g.is_type(u, "armored_train", "river_flotilla", "tank") and not (
                        any(appr.get(x) == a and g.is_type(x, "infantry", "cavalry") for x in group)
                        or any(g.side(o) == side and g.is_type(o, "infantry", "cavalry") for o in g.at.get(a, ()))):
                    continue
            trial = group + [u]
            tappr = dict(appr, **{u: a})
            ev = self.attack_ev(g, side, trial, tappr, t)
            if ev > best_ev + 0.05:
                group, appr, best_ev = trial, tappr, ev
                if a != g.loc[u]:
                    room[a] = room.get(a, load.get(a, 0) + g.stack_manpower(a, side)) + g.manpower(u)
        for p in partisans:                                    # partisans attack alone
            a = by_unit[p][0]
            ev = self.attack_ev(g, side, [p], {p: a}, t)
            if ev > best_ev:
                group, appr, best_ev = [p], {p: a}, ev
        if not group:
            return None
        return group, appr, best_ev

    def _position(self, g, act, u, f):
        side = act.side
        dests = act.destinations(u)
        if not dests:
            return
        cur = g.loc[u]
        stay = self._pos_score(g, u, cur, f, staying=True)
        best_h, best_s = cur, stay
        for h in dests:
            if h == cur:
                continue
            s = self._pos_score(g, u, h, f)
            if s > best_s and s > stay + self.w["move_margin"] + 0.02 * abs(stay):
                best_h, best_s = h, s
        if best_h != cur:
            if self._should_garrison(g, u, cur):
                act.garrison(u, cur)
            act.move(u, best_h)

    def _pos_score(self, g, u, h, f, staying=False):
        side = g.side(u)
        s = f.get(h, 0.0)
        # holding a threatened city of our own: worth its value x how much this unit is needed
        s += self.w["hold_city"] * self.def_need(g, h, side, exclude=u)
        # what the enemy could do to it there next
        s -= self.w["danger"] * self.exposure(g, u, h, side)
        # Red: disordered units near the Red Train rally automatically
        if side == "Red" and g.dis[u] and g.red_train and (h == g.red_train or h in g.M.neighbours(g.red_train)):
            s += self.w["rally_train"]
        if not g.in_supply(u, at=h, nets=self._nets(g, side)):
            s -= 2.0
        return s

    def _nets(self, g, side):
        """Supply networks, rebuilt whenever anything they depend on has changed."""
        stamp = (id(g), g.poles_act, g.turn_i, g.withdrawal, g.makhno_side, g.poland, g.winter,
                 frozenset(g.loc.items()), frozenset(g.control.items()), frozenset(g.sea.items()),
                 frozenset(k for k, v in g.dis.items() if v), frozenset(g.red_terror), frozenset(g.raiding))
        cache = self.__dict__.setdefault("_ncache", {})
        if cache.get(side, (None,))[0] != stamp:
            cache[side] = (stamp, g.supply_nets(side))
        return cache[side][1]

    def exposure(self, g, uid, h, side):
        """Expected loss (in value) if the strongest enemy group within reach attacks this
        unit at hex h next: enemy infantry/cavalry within 4 hexes, the best 4 of them,
        against the stack the unit would be in, with h's terrain, over all 36 rolls."""
        enemies = []
        for n, d in self._land_dist(g, h).items():
            if d > 4:
                continue
            for o in g.at.get(n, ()):
                if g.side(o) == other(side) and g.is_type(o, "infantry", "cavalry") and g.manpower(o) > 0:
                    enemies.append(o)
        if not enemies:
            return 0.0
        enemies.sort(key=lambda o: -(g.manpower(o) + g.mods(o)[0]))
        att = enemies[:4]
        dfn = [o for o in g.at.get(h, ()) if g.side(o) == side and o != uid and not g.is_type(o, "garrison")] + [uid]
        shifts = 0
        if g.M.terrain(h) == "mountain":
            shifts += 1
        if g.M.is_city(h) and (not g.is_red_city(h) or side == "Red"):
            shifts += 1
        if g.M.is_river_hex(h):
            shifts += 1
        a_mp = sum(g.manpower(o) for o in att)
        d_mp = sum(g.manpower(o) for o in dfn)
        col = max(-2, min(3, Game.odds_index(a_mp, d_mp) - shifts))
        n_a, n_d = len(att), len(dfn)
        m_a = sum(g.mods(o)[0] for o in att)
        m_d = sum(g.mods(o)[1] for o in dfn)
        big = max(dfn, key=lambda o: g.manpower(o))
        total = 0.0
        for a in range(1, 7):
            A = max(n_a, a * n_a + m_a)
            for d in range(1, 7):
                D = max(n_d, d * n_d + m_d)
                diff = A - D
                row = next(i for i, (lo, hi) in enumerate(CRT_ROWS) if lo <= diff <= hi)
                r = CRT[row][col + 2]
                if r.startswith("A"):
                    continue
                if "D" in r:
                    total += sum(self.step_loss(g, o) for o in dfn)
                elif "d" in r:
                    total += self.step_loss(g, big)
                if r.endswith("R"):
                    total += 0.3 * sum(self.unit_value(g, o) for o in dfn)
        share = g.manpower(uid) / max(1, d_mp)
        return total / 36.0 * share

    def _enemy_near(self, g, h, side, r):
        for n, d in self._land_dist(g, h).items():
            if d > r:
                continue
            if any(g.side(o) == other(side) and g.is_type(o, "infantry", "cavalry") for o in g.at.get(n, ())):
                return True
        return False

    def _should_garrison(self, g, u, h):
        if not g.M.is_city(h) or not g.is_type(u, "infantry", "cavalry"):
            return False
        if any(o != u and g.side(o) == g.side(u) for o in g.at.get(h, ())):
            return False
        return self.city_value(g, h, g.side(u)) >= self.w["city"] + 1 and self._enemy_near(g, h, g.side(u), 4)

    def _follow(self, g, act, u):
        """A train, flotilla or tank joins the strongest friendly stack it can reach."""
        side = act.side
        here = g.loc[u]
        if any(g.side(o) == side and g.is_type(o, "infantry", "cavalry") for o in g.at[here]):
            return
        dests = act.destinations(u)
        if dests:
            best = max(dests, key=lambda h: g.stack_manpower(h, side) + self.field(g, side).get(h, 0) * 0.1)
            act.move(u, best)

    # ================================================================== strategic movement
    def strategic(self, g, side, sm):
        f = self.field(g, side)
        need = {}
        for h in g.M.hexes:
            if g.M.is_city(h) and g.controller(h) == side:
                need[h] = f.get(h, 0) + self.def_need(g, h, side) + 0.3 * self._danger_at(g, h, side)
        units = [u for u in g.loc if g.on_map(u) and g.side(u) == side and g.is_type(u, "infantry", "cavalry")]
        moves = []
        for u in units:
            here = g.loc[u]
            if self._danger_at(g, here, side) > 0 and self.threat(g, here, side):
                continue                                       # do not leave a threatened hex
            if self.def_need(g, here, side) > 1.0:
                continue                                       # nor a city that needs it
            base = need.get(here, f.get(here, 0)) + 1.0
            for mode in ("rail", "sea", "river"):
                for h in sorted(g.strat_reach(u, mode)):
                    gain = need.get(h, 0) - base
                    if gain > 0.5:
                        moves.append((gain * g.manpower(u), u, h, mode))
        moves.sort(key=lambda m: (-m[0], m[1], m[2]))
        done = set()
        for gain, u, h, mode in moves:
            if u in done:
                continue
            if getattr(sm, mode)(u, h):
                done.add(u)
        # the Gold: to the safest friendly city
        if g.gold["side"] == side:
            cities = [h for h in g.M.hexes if g.M.is_city(h) and g.controller(h) == side]
            safest = sorted(cities, key=lambda h: -min([g.M.distance(h, g.loc[x]) for x in g.loc
                                                        if g.on_map(x) and g.side(x) == other(side)] or [99]))
            for h in safest[:5]:
                if h != g.gold["hex"] and sm.gold(h):
                    break

    def def_need(self, g, h, side, exclude=None):
        """How much a city of ours needs one more defender: its value x the threat around
        it (Moscow, whose loss ends the game and its supply, watches 6 hexes out)."""
        if not g.M.is_city(h) or g.controller(h) not in (side, ""):
            return 0.0
        danger = self._danger_at(g, h, side, radius=6 if (side == "Red" and h == "2313") else 3)
        if danger <= 0:
            return 0.0
        mine = sum(g.manpower(o) for o in g.at.get(h, ()) if g.side(o) == side and o != exclude
                   and not g.is_type(o, "garrison"))
        return self.city_value(g, h, side) * min(1.0, danger / (2.0 + mine))

    def _danger_at(self, g, h, side, radius=3):
        n = 0.0
        for x, d in self._land_dist(g, h).items():
            if d > radius:
                continue
            for o in g.at.get(x, ()):
                if g.side(o) == other(side) and g.is_type(o, "infantry", "cavalry"):
                    n += g.manpower(o) / (1 + d)
        return n

    def red_train(self, g, options):
        best, bs = None, -1
        for h in options:
            s = sum(g.manpower(u) for n in [h] + g.M.neighbours(h) for u in g.at.get(n, ())
                    if g.side(u) == "Red" and g.dis[u] and g.is_type(u, "infantry", "cavalry"))
            s += 0.01 * self._danger_at(g, h, "Red")
            if s > bs:
                best, bs = h, s
        return best

    # ================================================================== chits
    def _activity(self, g, group):
        """What a group could do if activated: contact with the enemy, objectives within
        reach, disordered units to pull back."""
        s = 0.0
        for u in group:
            if not g.on_map(u) or not g.is_type(u, "infantry", "cavalry", "partisan"):
                continue
            h = g.loc[u]
            side = g.side(u)
            f = self.field(g, side)
            s += self._danger_at(g, h, side) + (2 if g.dis[u] else 0) + f.get(h, 0)
        return s

    def _front_score(self, g, fr):
        last = self.__dict__.setdefault("_last_active", {})
        idle = g.turn_i - last.get(fr, -4)
        return self._activity(g, T.group_of(g, fr)) + self.w["front_idle"] * idle

    def red_chits(self, g, fronts):
        scored = sorted(fronts, key=lambda fr: -self._front_score(g, fr))
        return scored[:2]

    def activate(self, g, act):
        if act.chit in FRONT_BOXES:
            self.__dict__.setdefault("_last_active", {})[act.chit] = g.turn_i
        return self._activate(g, act)

    def first_chit(self, g, side, chits):
        cand = [c for c in chits if c != "Field Staff"] or chits
        return max(cand, key=lambda c: self._activity(g, T.group_of(g, c)))

    def field_staff(self, g, fronts):
        if not fronts:
            return None
        return max(fronts, key=lambda fr: self._front_score(g, fr))

    def leader_box(self, g, leader):
        return "roll"

    # ================================================================== combat choices
    def loss(self, g, choices):
        return min(choices, key=lambda u: self.step_loss(g, u))

    def retreat(self, g, uid, ends):
        if not ends:
            return None
        f = self.field(g, g.side(uid))
        def score(item):
            h, (path, extra, dies) = item
            s = -100 * dies - 10 * extra + (5 if g.in_supply(uid, at=h) else 0) + f.get(h, 0) * 0.2
            s += sum(1 for o in g.at.get(h, ()) if g.side(o) == g.side(uid))
            if not g.stacking_ok(h, g.side(uid), [uid]):
                s -= 50                                        # 11.6.4: what is over the limit there is eliminated
            return s
        return max(ends.items(), key=score)[0]

    def advance(self, g, survivors, target):
        if not survivors:
            return []
        side = g.side(survivors[0])
        if not g.M.is_city(target) and self.field(g, side).get(target, 0) < 1.0:
            return []
        out, mp = [], 0
        for u in sorted(survivors, key=lambda u: -g.manpower(u)):
            if mp + g.manpower(u) <= 6 and g.is_type(u, "infantry", "cavalry"):
                out.append(u)
                mp += g.manpower(u)
                if mp >= 4:
                    break
        return out

    # ================================================================== other decisions
    def reinforce(self, g, uid, hexes):
        if not hexes:
            return None
        side = g.side(uid) if g.side(uid) in ("Red", "White") else "White"
        f = self.field(g, side)
        return max(hexes, key=lambda h: f.get(h, 0) + self.def_need(g, h, side) + self._danger_at(g, h, side) * 0.3)

    def replacements(self, g, side, options, n):
        return sorted(options, key=lambda u: -self.unit_value(g, u))[:n]

    def tsar_rally(self, g, options):
        return max(options, key=lambda u: g.manpower(u)) if options else None

    def remove_garrisons(self, g, side, garrisons):
        free = [x for x in g.loc if g.U[x]["type"] == "garrison" and g.loc[x] == "box" and g.U[x]["side"] == side]
        if free:
            return []
        return [x for x in garrisons if not self._enemy_near(g, g.loc[x], side, 8)][:2]

    def pick(self, g, what, options):
        if not options:
            return None
        side = self.side
        if what in ("red_partisan_hex", "red_terror_city"):
            return max(options, key=lambda h: self.city_value(g, h, "Red") + self._danger_at(g, h, "Red") * 0.2)
        if what in ("red_train_hex", "white_train_hex", "tank_hex", "flotilla_hex"):
            return max(options, key=lambda h: self._danger_at(g, h, side) + g.stack_manpower(h, side) * 0.3)
        if what == "typhus":
            return max(options, key=lambda u: (self.threat(g, g.loc[u], "Red") > 0, g.manpower(u)))
        if what == "white_partisan":
            def score(o):
                uid, h = o
                rail = sum(1 for n in [h] + g.M.neighbours(h) if g.M.is_rail_hex(n))
                return rail + 0.3 * sum(self.city_value(g, n, "White") for n in g.M.neighbours(h))
            return max(options, key=score)
        if what == "peace_army":
            return min(options, key=lambda u: (not g.dis[u], g.manpower(u)))
        return options[0]
