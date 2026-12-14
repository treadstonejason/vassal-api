"""
ava_ai.py - a parameterised AVA policy, trained by self-play.

The policy knows nothing the engine does not tell it. All of its judgement is a weighted sum
of a handful of rulebook features (objective distance, terrain cover, stacking, enemy ZOC,
supply, threat, and the expected value of a CRT roll). `train.py` evolves those weights.
"""
from collections import deque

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
    "hq_punch": 1.0,        # HQs: weigh units by attack strength (stay with the panzers)
    "stray": 0.0,           # cost of a unit ending out of every HQ's command range (8.2)
    "reinf_hq": 12.0,       # reinforcements: arrive within an HQ's command range (8.2/12.1)
    "hq_rescue": 0.6,       # HQs: close on strong units no HQ commands
    "river_aware": 0,       # distances count an unbridged major river as a detour
    "manstein_at": 1.0,     # Axis plays Manstein on a Soviet draw once this share of the cup is left or less
    "zhukov_at": 1.0,       # Soviet plays held Reinforcements on an Axis draw likewise
    "hq_mode": 1,           # HQs use hq_score (stay with the army) instead of the unit score
    "hq_abandon": 2.0,      # HQs: cost per unit left behind that no other HQ commands
    "hq_exposed": 3.0,      # HQs: cost of standing next to an enemy unit
    "leash": 1.0,           # units: cost per hex beyond leash_range from their own HQ
    "leash_range": 6,       # ... so the HQ, moving last, can still keep them in range
    "hq_spread": 0.0,       # HQs: prefer units no other HQ reaches, and units in contact
    "loc_clear": 1.5,       # Axis: bonus for attacking a unit that blocks the railroad LOC (3.3)
    "capture": 5.0,         # value of emptying an enemy-held major city (16.1: 10 VP)
    "trap": 1.0,            # a defender with no retreat is destroyed by R/RR (10.6(7))
    "rear": 1.5,            # enemy units left behind your front: mop them up
    "plan_targets": 4,      # attacks planned (and moved into place) per activation
    "hunt": 1.8,            # rear units: reward for closing on enemy units behind the front
}
KEYS = sorted(DEFAULT_WEIGHTS)


def _nb(hm):
    """Memoised neighbour lists - this is the hottest loop in the whole trainer."""
    cache = getattr(hm, "_ava_nb", None)
    if cache is None:
        cache = {h: hm.neighbours(h) for h in hm.pos}
        hm._ava_nb = cache
    return cache


RIVER_DETOUR = 4      # an unbridged major river counts as this many extra hexes


def _major_cut(hm):
    """Hexsides across an unbridged major river (9.2: crossing takes a whole movement,
    never from or into an enemy ZOC; 10.3: attacks across it are halved). Memoised."""
    cache = getattr(hm, "_ava_cut", None)
    if cache is None:
        cache = set()
        for h in hm.pos:
            for n in hm.neighbours(h):
                try:
                    if E._river(hm, h, n) == "major" and not (E._road(hm, h, n) or E._rail(hm, h, n)):
                        cache.add((h, n))
                except Exception:
                    pass
        hm._ava_cut = cache
    return cache


def dist_field(hm, sources, rivers=True):
    """
    Distance from a set of source hexes across passable terrain. With rivers=True an
    unbridged major river costs RIVER_DETOUR extra, so a unit on the far bank of the Daugava
    no longer thinks it is next to Riga and looks for a bridge instead.
    """
    if rivers:
        import heapq
        nb = _nb(hm)
        cut = _major_cut(hm)
        dist = {s: 0 for s in sources if s in hm.pos}
        pq = [(0, s) for s in dist]
        heapq.heapify(pq)
        while pq:
            d, h = heapq.heappop(pq)
            if d > dist.get(h, 1e9):
                continue
            for n in nb[h]:
                if hm.is_water(n):
                    continue
                nd = d + 1 + (RIVER_DETOUR if (h, n) in cut else 0)
                if nd < dist.get(n, 1e9):
                    dist[n] = nd
                    heapq.heappush(pq, (nd, n))
        return dist
    nb = _nb(hm)
    dist = {s: 0 for s in sources if s in hm.pos}
    q = deque(dist)
    while q:
        h = q.popleft()
        d = dist[h] + 1
        for n in nb[h]:
            if n in dist or hm.is_water(n):
                continue
            dist[n] = d
            q.append(n)
    return dist


class Policy:
    def __init__(self, weights=None):
        self.w = dict(DEFAULT_WEIGHTS)
        if weights:
            if isinstance(weights, dict):
                self.w.update(weights)
            else:
                self.w.update(dict(zip(KEYS, weights)))

    # ------------------------------------------------------------ weights as a vector
    def vector(self):
        return [self.w[k] for k in KEYS]

    @classmethod
    def from_vector(cls, vec):
        return cls(dict(zip(KEYS, vec)))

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
            ra = bool(self.w.get("river_aware", 1))
            base = {"objective": dist_field(hm, targets, ra) if targets else {},
                    "supply": dist_field(hm, own_sources, ra) if own_sources else {}}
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
        ra = bool(self.w.get("river_aware", 1))
        lost_field = dist_field(hm, lost, ra) if lost else {}
        # enemy units behind the middle of our army: the rear half of the army hunts them
        sd = base["supply"]
        mine = sorted(sd.get(h, 99) for h in friends)
        median = mine[len(mine) // 2] if mine else 0
        stragglers = [h for h in enemy_hexes if sd.get(h, 99) < median]
        hunt = dist_field(hm, stragglers, ra) if stragglers else {}
        return {"enemy": dist_field(hm, enemy_hexes, ra) if enemy_hexes else {},
                "objective": base["objective"], "supply": base["supply"],
                "ezoc": view.enemy_zoc(side), "loc": sup, "friends": friends,
                "blockers": blockers, "engaged": engaged, "hqs": hq_hexes,
                "hunt": hunt, "median": median, "punch": punch, "lost": lost_field,
                "enemy_set": enemy_set}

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
        for h in set(f.get("friends") or []):
            n = f["friends"].count(h)
            val = n + punch.get(h, 0) / 3.0
            covered_by_other = any(hm.distance(o, h) <= rng for o in others)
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
        if unit.kind == "hq" and w.get("hq_mode", 1):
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
            score -= w.get("oos_penalty", 0)
        if unit.kind == "unit" and f.get("hqs") and w.get("stray", 0):
            # 8.2: a unit that ends beyond every HQ's command range is never activated again
            rng = E.COMMAND_RANGE_HEXES
            if not any(hm.distance(h, hexname) <= rng for h in f["hqs"].values()):
                score -= w["stray"] * (1.0 + (unit.attack or 0) / 4.0)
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
        if unit.kind == "hq" and f.get("friends"):
            # 8.1-8.2: a unit no HQ can reach never acts again. Value the units this HQ would
            # be the only one to command, and those in contact with the enemy most of all, so
            # the HQs spread out and one stays with the units mopping up behind the front.
            rng = E.COMMAND_RANGE_HEXES
            others = [h for i, h in (f.get("hqs") or {}).items() if i != unit.id]
            engaged = f.get("engaged") or set()
            cover = 0.0
            punch = f.get("punch") or {}
            pw = w.get("hq_punch", 0.0)
            for h in set(f["friends"]):
                if hm.distance(h, hexname) > rng:
                    continue
                alone = not any(hm.distance(o, h) <= rng for o in others)
                spread = w.get("hq_spread", 1.0)
                n = f["friends"].count(h)
                # each unit counts once, plus its attack strength when hq_punch is on
                val = n * (1.0 - pw) + pw * punch.get(h, 0) / 3.0
                cover += val * (1.0 if alone else 1.0 - 0.65 * spread) * (1.0 + spread * (h in engaged))
            score += w.get("hq_cover", 0) * cover
            if f.get("lost"):
                score += w.get("hq_rescue", 0) * -f["lost"].get(hexname, 40)
            if w.get("stray", 0):
                # units only THIS HQ reaches now and would lose if it moved here
                lost = 0.0
                for h in set(f["friends"]):
                    if not unit.hex or hm.distance(unit.hex, h) > rng or hm.distance(hexname, h) <= rng:
                        continue
                    if not any(hm.distance(o, h) <= rng for o in others):
                        lost += f["friends"].count(h) + punch.get(h, 0) / 4.0
                score -= w["stray"] * lost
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
        if target in f.get("blockers", ()):
            ev += w.get("loc_clear", 0) * p_vacate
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
                            and (room[n] > 0 or n == u.hex)]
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
                if not ghosts:
                    continue
                combat = E.plan_combat(view, ghosts, t)
                if combat.cancelled:
                    continue
                val = self.target_value(view, f, combat, t, side, gh)
                if val <= self.w["attack_threshold"] + 0.3:
                    continue
                if best is None or val > best[0]:
                    best = (val, t, ghosts)
            if best is None:
                break
            val, t, ghosts = best
            committed.append(t)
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
                if u.id in active_ids or getattr(u, "_active", False)]
        used_units, attacked = set(), set()
        plans = []
        for target in sorted({n for u in mine for n in view.game.hexmap.neighbours(u.hex)
                              if view.occupant_side(n) == enemies}):
            attackers = [u for u in mine if u.id not in used_units
                         and view.occupant_side(target) == enemies
                         and target in view.game.hexmap.neighbours(u.hex)]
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
                         and u.id not in used_units]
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
                self.move_score(game, view, u, u.hex, f)
            if gain + self.w["advance_bias"] > 0:
                try:
                    game.move(u, target, "advance")
                except Exception:
                    continue
                view = game.view()
                u = view.by_id.get(u.id, u)
                if limit >= 2:
                    # 10.7: mechanized units may advance a second hex (never across a
                    # prohibited hexside, never into an all-sea hex, never overstacked)
                    best = None
                    for n in view.game.hexmap.neighbours(target):
                        if n not in view.game.hexmap.pos or view.game.hexmap.is_water(n) or not view.game.hexmap.in_play(n):
                            continue
                        if view.at(n) or view.stack_room(n, u.side) <= 0:
                            continue
                        g2 = self.move_score(game, view, u, n, f) - \
                            self.move_score(game, view, u, target, f)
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
        for u in self.pieces_sorted(units):
            u._active = True
        view = game.view()
        f = self._fields(game, view, hq.side)
        live = [view.by_id.get(u.id, u) for u in units if u.hex]
        planned = self.plan_attacks(game, view, live, f)
        view = game.view()
        f = self._fields(game, view, hq.side)
        for u in self.pieces_sorted([p for p in units if p.hex and p.id not in planned]):
            cur = view.by_id.get(u.id, u)
            if not cur.hex:
                continue
            dest = self.choose_move(game, view, cur, f)
            if dest:
                try:
                    game.move(cur, dest, "move")
                except Exception:
                    continue            # e.g. the hex filled up meanwhile (3.1): stay put
                view = game.view()
        self.attacks(game)
        self._active_ids = set()
        self._act_hq_hex = None
        for u in units:
            if hasattr(u, "_active"):
                del u._active

    @staticmethod
    def pieces_sorted(units):
        """HQs last, then the strongest movers first so the line forms in order."""
        return sorted(units, key=lambda p: (p.kind == "hq", -(p.attack or 0), -(p.movement or 0)))

    # ------------------------------------------------------------ reinforcements
    def choose_reinforcement_hex(self, game, view, side, hexes, f=None):
        f = f or self._fields(game, view, side)
        hm = view.game.hexmap
        hqs = list((f.get("hqs") or {}).values())
        rng = E.COMMAND_RANGE_HEXES
        best = None
        for h in hexes:
            if view.stack_room(h, side) <= 0:
                continue
            s = (self.w["objective"] * -f["objective"].get(h, 40)
                 + self.w["supply"] * -f["supply"].get(h, 40))
            # 8.2 / 12.1: a reinforcement placed beyond every HQ's command range is never
            # activated - it just sits on the railroad for the rest of the game
            if hqs:
                d = min(hm.distance(q, h) for q in hqs)
                s += self.w.get("reinf_hq", 0) * (1.0 if d <= rng else -0.25 * (d - rng))
            if best is None or s > best[0]:
                best = (s, h)
        return best[1] if best else None

    # ------------------------------------------------------------ 7.3 / 18.1 interrupts
    def wants_interrupt(self, side, drawn_owner, cup_left, cup_total):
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


class RandomPolicy(Policy):
    """A floor to train against: legal moves, no judgement."""

    def choose_move(self, game, view, unit, f=None):
        opts = list(A.View.reachable(view, unit))
        if len(opts) < 2:
            return None
        return game.rng.choice(opts)

    def attack_value(self, combat):
        return 0.5 if combat.results() else -1

    def choose_reinforcement_hex(self, game, view, side, hexes, f=None):
        return game.rng.choice(hexes) if hexes else None
