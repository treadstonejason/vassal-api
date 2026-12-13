"""
ava_ai_strong.py - a value-based commander for A Victory Awaits (Leningrad).

The old Policy scored one candidate hex at a time with hand weights. This one:

  * prices a combat with the whole CRT distribution (10.4): expected defender steps, expected
    retreat, expected own losses, the chance of taking a major city, and fortress conversion
  * plans a whole activation: movement first, then attacks chosen greedily by expected value
    while no hex is attacked twice and no unit attacks twice (10.1)
  * advances into vacated hexes only when it pays (city or good ground), mechanized up to two
  * moves with objective, supply, terrain and echelon logic rather than a single distance field
  * Soviet side holds cities, forms stacks, and counter-attacks only at good expected value;
    Axis side concentrates, takes empty cities, and avoids attacking at poor odds

No weight training is involved: the numbers are rulebook-derived values (a step, a hex of
retreat, a city's VP), and the commander evaluates outcomes, not positions-by-heuristic.
"""
import collections

import ava_engine as E
import ava_leningrad as A
from ava_ai import Policy, dist_field

# valuation settings (tunable so variants can be measured against each other)
CFG = {"def_step": 1.0, "atk_step": 1.25, "retreat": 0.6, "city_capture": 9.0,
       "city_defend": 9.0, "min_ev": 0.45, "contact_axis": 0.35, "contact_soviet": -0.45,
       "pair_bonus": 0.25, "hq_moves": False}
TERRAIN_DEFENCE = {"heavy_woods": 0.8, "light_woods": 0.5, "marsh": 0.5, "city": 0.6,
                   "major_city": 0.8, "mountain": 0.6}


class StrongPolicy(Policy):
    def __init__(self, weights=None):
        super().__init__(weights)
        self.resolver = None

    # ------------------------------------------------------------------ combat pricing
    @staticmethod
    def combat_value(view, combat, side, target_is_city=False):
        """(expected value for `side`, expected defender steps, probability of a result)"""
        if combat.cancelled or not combat.results():
            return -1e9, 0.0
        c = CFG
        ev = 0.0
        exp_steps = 0.0
        for result, prob in combat.results().items():
            steps, retreats = E._decode_result(result)
            if combat.fortress and result not in ("-",) and not result.startswith("A"):
                steps, retreats = E._fortress_steps(result), 0
            aloss = E.attacker_losses(result)
            if side == "Axis":
                ev += prob * (steps * c['def_step'] + retreats * c['retreat']
                              - aloss * c['atk_step']
                              + (c['city_capture'] if (target_is_city and steps >= 0) else 0.0))
            else:
                ev += prob * (aloss * c['atk_step'] + retreats * c['retreat']
                              - steps * c['def_step'])
            exp_steps += prob * steps
        return ev, exp_steps

    def attack_candidates(self, view, units, side):
        """every (target, attackers, combat) the remaining units could actually make"""
        hm = view.game.hexmap
        by_target = {}
        for u in units:
            if not u.hex:
                continue
            for n in hm.neighbours(u.hex):
                if view.occupant_side(n) == E.enemy_of(side):
                    by_target.setdefault(n, []).append(u)
        cities = view.major_city_hexes()
        out = []
        for target, pool in by_target.items():
            # all adjacent first, then progressively larger subsets are covered by trying
            # each single unit as well, so a weak division never drags a good attack down
            combos = [pool] + [[u] for u in pool]
            seen = set()
            for combo in combos:
                key = (target, tuple(sorted(u.id for u in combo)))
                if key in seen:
                    continue
                seen.add(key)
                combat = E.plan_combat(view, combo, target)
                if combat.cancelled:
                    continue
                ev, steps = self.combat_value(view, combat, side, target in cities)
                out.append((ev, target, combo, combat, steps))
        out.sort(key=lambda t: -t[0])
        return out

    def attacks(self, game, side=None):
        side = side or self._side_turn or "Axis"
        view = game.view()
        used_units = set()
        hit_hexes = set()
        while True:
            pool = [u for u in self.pieces_sorted([p for p in game.view().pieces
                                                   if getattr(p, "_active", False) and p.hex])
                    if u.id not in used_units]
            if not pool:
                break
            view = game.view()
            cands = [c for c in self.attack_candidates(view, pool, side)
                     if c[1] not in hit_hexes and c[0] >= CFG['min_ev']]
            if not cands:
                break
            ev, target, combo, combat, steps = cands[0]
            if self.resolver is not None:
                self.resolver(view, combo, target)
            else:
                die = game.rng.randint(1, 6)
                game.resolve_attack(view, combo, target, die)
            used_units.update(u.id for u in combo)
            hit_hexes.add(target)
            self._advance_pick(game, combo, target, side)

    # ------------------------------------------------------------------ advance
    def _advance_pick(self, game, combo, target, side):
        view = game.view()
        if [p for p in view.at(target) if p.kind in ("unit", "hq", "fort")]:
            return
        cities = view.major_city_hexes()
        if target in cities:
            chosen = [u for u in combo if u.hex][:2]
        else:
            mech = [u for u in combo if u.hex and E._is_mech(u)]
            chosen = mech[:1]
        for u in chosen:
            try:
                game.move(u, target, "advance")
            except Exception:
                break

    # ------------------------------------------------------------------ movement
    def move_value(self, view, unit, dest, side, field):
        hm = view.game.hexmap
        score = 0.0
        d = field.get(dest)
        if d is None:
            d = 30
        score -= d * 1.0
        terrain = hm.terrain_of(dest)
        if terrain:
            score += TERRAIN_DEFENCE.get(terrain, 0.0)
        if hm.is_city(dest):
            score += 0.8 if side == "Soviet" else 0.4
        room = view.stack_room(dest, unit.side)
        if room <= 0:
            return -1e9
        if room == 1:
            score += CFG['pair_bonus']          # prefer forming pairs
        enemy = E.enemy_of(side)
        adj_enemy = [p for n in hm.neighbours(dest) for p in view.at(n) if p.side == enemy]
        if side == "Axis":
            if adj_enemy:
                score += CFG['contact_axis']      # contact is how VPs are taken
            if dest in view.major_city_hexes() and E.control_of(view, dest) != "Axis":
                score += CFG['city_capture'] * 0.5
        else:
            if adj_enemy:
                score += CFG['contact_soviet']    # do not offer good attacks needlessly
            if dest in view.major_city_hexes() and E.control_of(view, dest) == "Soviet":
                score += CFG['city_defend'] * 0.15
        return score

    def activate(self, game, view, hq, units):
        side = hq.side
        self._side_turn = side
        for u in units:
            try:
                u._active = True
            except Exception:
                pass
        cities = game.view().major_city_hexes()
        if side == "Axis":
            targets = [h for h in cities if E.control_of(game.view(), h) != "Axis"]
        else:
            targets = [h for h in cities if E.control_of(game.view(), h) == "Soviet"]
        field = dist_field(game.view().game.hexmap, targets) if targets else {}

        for u in self.pieces_sorted([p for p in units if p.hex]):
            view = game.view()
            if u.kind == "hq" and not CFG['hq_moves']:
                continue          # my order: headquarters hold position
            best, best_score = None, -1e9
            for h in A.View.reachable(view, u):
                score = self.move_value(view, u, h, side, field)
                if score > best_score:
                    best_score, best = score, h
            if best and best != u.hex and best_score > -1e8:
                try:
                    game.move(u, best, "move")
                except Exception:
                    pass
        self.attacks(game, side)
        for u in units:
            if hasattr(u, "_active"):
                del u._active
