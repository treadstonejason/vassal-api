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
    "loc_clear": 1.5,       # Axis: bonus for attacking a unit that blocks the railroad LOC (3.3)
}
KEYS = sorted(DEFAULT_WEIGHTS)


def _nb(hm):
    """Memoised neighbour lists - this is the hottest loop in the whole trainer."""
    cache = getattr(hm, "_ava_nb", None)
    if cache is None:
        cache = {h: hm.neighbours(h) for h in hm.pos}
        hm._ava_nb = cache
    return cache


def dist_field(hm, sources):
    """Hex distance from a set of source hexes across passable terrain."""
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
            base = {"objective": dist_field(hm, targets) if targets else {},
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
        return {"enemy": dist_field(hm, enemy_hexes) if enemy_hexes else {},
                "objective": base["objective"], "supply": base["supply"],
                "ezoc": view.enemy_zoc(side), "loc": sup, "friends": friends,
                "blockers": blockers}

    # ------------------------------------------------------------ move score
    def move_score(self, game, view, unit, hexname, f):
        w = self.w
        hm = view.game.hexmap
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
        if unit.kind == "hq" and f.get("friends"):
            near = sum(1 for h in f["friends"] if hm.distance(h, hexname) <= E.COMMAND_RANGE_HEXES)
            score += w.get("hq_cover", 0) * near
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
            ev = self.attack_value(combat)
            if target in f.get("blockers", ()):
                ev += self.w.get("loc_clear", 0)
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
            if combat.cancelled or self.attack_value(combat) <= self.w["attack_threshold"]:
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
        for u in self.pieces_sorted(units):
            u._active = True
        view = game.view()
        f = self._fields(game, view, hq.side)
        for u in self.pieces_sorted([p for p in units if p.hex]):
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
        best = None
        for h in hexes:
            if view.stack_room(h, side) <= 0:
                continue
            s = (self.w["objective"] * -f["objective"].get(h, 40)
                 + self.w["supply"] * -f["supply"].get(h, 40))
            if best is None or s > best[0]:
                best = (s, h)
        return best[1] if best else None

    # ------------------------------------------------------------ 6.2 chit selection
    def choose_chits(self, game, side, pool, limit):
        """
        Rule 6.2 / 18.1: the Reinforcement chit is mandatory once available, Manstein is held
        in hand rather than put in the cup (6.3), and from turn 4 the Soviet includes one army
        chit of its own choice. The rest go by how many units the HQ can actually activate.
        """
        mandatory = [c for c in pool if c.endswith("Reinforcement")][:1]

        def reach(code):
            hq = game.hq_of(side, E.INTERRUPT_HQ.get(code, code))
            if hq is None:
                return -1
            return len(E.activated_units(game.view(), hq)[0])

        picks = list(mandatory)
        rest = [c for c in pool if c not in picks and c != "Manstein"
                and not c.endswith("Reinforcement")]
        if side == "Soviet" and game.turn >= 4:
            armies = [c for c in rest if c in ("34A", "3SA", "52A", "54A")]
            if armies and len(picks) < limit:
                picks.append(max(armies, key=reach))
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
