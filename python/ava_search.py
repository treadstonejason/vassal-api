"""
The AI's look-ahead (see README, "How the AI decides").

SearchPolicy is the trained policy (ava_ai.Policy) plus a look-ahead for its activations and for
the timing of Manstein / Zhukov's Command: it tries the alternatives on simulator copies of
the game (ava_sim.SimGame.clone, or SimGame.from_live for the live module), plays each copy on
to the end of the turn and scores the result with the end-of-game VP model in ava_value.

This lives apart from ava_ai on purpose: the trained weights are tied to a fingerprint of the
rules and of the policy they were trained with (ava_ai.code_fingerprint), and the look-ahead
is not part of that - changing it must not throw the trained weights away.
"""
import os

import ava_engine as E
from ava_ai import Policy, side_weights

# How hard the Soviet in the Axis look-ahead's trials goes for the Axis railroad (the `raid`
# weight, see ava_ai._loc_fields): at least this much, whatever its own weights say.
# AVA_ROLLOUT_RAID=0 turns it off.
ROLLOUT_RAID = float(os.environ.get("AVA_ROLLOUT_RAID", "0.6"))

# Plans an activation can follow. Each is the ordinary policy with a few preferences changed:
# ("mul", x) multiplies a weight, ("add", x) adds to it, ("set", x) replaces it.
SEARCH_VARIANTS = [
    ("normal", {}),
    ("all-out attack", {"attack_threshold": ("add", -0.6), "objective": ("mul", 1.3)}),
    ("cautious", {"attack_threshold": ("add", 1.0), "oos_penalty": ("mul", 1.5),
                  "zoc_penalty": ("mul", 1.5)}),
    ("push for the cities", {"objective": ("mul", 1.8), "capture": ("mul", 1.5)}),
    ("hold the line", {"objective": ("mul", 0.4), "stay": ("mul", 5.0), "terrain": ("mul", 2.0)}),
    ("one big attack", {"plan_targets": ("set", 1)}),
    ("many attacks", {"plan_targets": ("set", 7), "attack_threshold": ("add", -0.3)}),
    ("maneuver only", {"attack_threshold": ("set", 99.0)}),
    # 3.3: hold the railroad behind the front against units slipping through to cut it, and
    # go after any that already have (for the Soviet, with no railroad LOC to guard, this is
    # just a slightly more careful plan that values reopening its own LOC more)
    ("guard the railroad", {"rail_guard": ("mul", 3.0), "loc_cut": ("mul", 2.0),
                            "attack_threshold": ("add", 0.3)}),
]

# 9.2: plans for the major river. Only for the side they mean something to.
RIVER_VARIANTS = {
    # get over it before the Soviet can close it: everything that moves heads for the weakest
    # bridge, and throwing the Soviet out of the hex behind one is worth more
    "Axis": [("race for a bridge", {"bridge_race": ("set", 8.0), "bridge_race_foot": ("set", 3.0),
                                    "bridgehead": ("set", 10.0)})],
    # close it: the bridges held in strength, single units one hex back from the other crossings
    # (more than the trained Soviet does anyway: it has 59 and 60)
    "Soviet": [("hold the river", {"river_hold": ("set", 120.0), "bridge_hold": ("set", 120.0)}),
               ("leave the river", {"river_hold": ("set", 0.0), "bridge_hold": ("set", 0.0)})],
}


def _board(g):
    """Everything that decides how a trial goes on: the pieces, control, the chits and the dice."""
    return (tuple((p.id, p.hex, p.flipped, p.box) for p in g.pieces), tuple(sorted(g.control.items())),
            tuple(str(getattr(p, "id", p)) for p in g.eliminated), tuple(g.cup), g.zhukov, tuple(sorted(g.just_retreated)), tuple(sorted(g.attacked_hexes)),
            tuple(sorted(g.attacked_unit_ids)), g.rng.getstate())


def variant_weights(weights, changes):
    out = dict(weights)
    for k, (op, v) in changes.items():
        if op == "mul":
            out[k] = out.get(k, 0.0) * v
        elif op == "add":
            out[k] = out.get(k, 0.0) + v
        else:
            out[k] = v
    return out


class SearchPolicy(Policy):
    """
    The policy with a look-ahead for its activations.

    For each activation it tries every plan in SEARCH_VARIANTS on copies of the game
    (SimGame.clone - its own dice, and the rest of the cup reshuffled, since the order of the
    draws to come is unknown; the enemy chits in it are a guess, SimGame.hide_from, since the
    selection is secret, 6.1), plays each copy on to the end of the turn - the enemy's
    replies and the Supply Check included, both sides playing their ordinary policy - and
    scores the position reached with the fitted evaluator (ava_value). Every plan is tried on
    the same dice, so they are compared fairly. The plan with the best average is then played
    for real, with the real dice. A plan must beat "normal" by `margin` VP to be chosen, so
    the dice of a couple of trials do not pull it off its usual play for nothing.

    Everything else (chits, interrupts, reinforcements, the surprise attack) is the ordinary
    policy. Needs a game that can clone() itself; on anything else it plays like Policy.
    """

    def __init__(self, weights=None, value=None, rollouts=2, horizon="turn",
                 variants=None, opponent_weights=None, margin=0.5, seed=0, exact_from=8,
                 interrupts=True):
        super().__init__(weights)
        if value is None:
            import ava_value
            value = ava_value.ValueModel.load()
        self.value = value
        self.rollouts = rollouts
        self.horizon = horizon
        self.variants = variants          # None: SEARCH_VARIANTS and the side's river plans
        self.opponent_weights = opponent_weights
        self.margin = margin
        self.exact_from = exact_from      # from this turn on, trials run to the real end
        self.interrupts = interrupts      # look ahead for Manstein / Zhukov timing too
        self._n = seed * 100003
        self.choices = {}
        self.last_report = None

    def _rollout_policies(self, game, side):
        opp = E.enemy_of(side)
        if self.opponent_weights is not None:
            ow = self.opponent_weights
        else:
            p = (getattr(game, "policies", None) or {}).get(opp)
            ow = getattr(p, "w", None) or side_weights(opp)
        if opp == "Soviet" and ROLLOUT_RAID > ow.get("raid", 0.0):
            # 3.3: in the trials, expect the Soviet player to go for the railroad behind our
            # front (a human does; the trained Soviet policy rarely does), so plans that
            # leave it open to one unit slipping through score as badly as they would play
            ow = dict(ow, raid=ROLLOUT_RAID)
        return {side: Policy(self.w), opp: Policy(ow)}

    def _score(self, g, side):
        """Expected final Axis VP of a copy after the plan, from the searching side's turn.
        The copy is played to the end of this turn and scored by the VP model - or, from turn
        exact_from on, played to the end of the game and scored by its real result."""
        if self.horizon == "turn":
            stop = None if g.turn >= self.exact_from else g.turn + 1
            g.finish(self._rollout_policies(g, side), stop_before_turn=stop)
            if getattr(g, "over", False):
                return float(g.vp_score()["total"])
        if self.value is None:
            return float(g.vp_score()["total"])
        return self.value.value(g)

    def _sim_of(self, game):
        """A game the trials can copy: the simulator itself, or the sidecar's copy of the live
        board (self.snapshot, see ava_control)."""
        if game is not None and hasattr(game, "clone"):
            return game
        if getattr(self, "snapshot", None) is not None:
            try:
                return self.snapshot()
            except Exception:
                return None
        return None

    def wants_interrupt(self, side, drawn_owner, cup_left, cup_total, game=None, chit=None):
        """Manstein (7.3) / Zhukov's Command (18.1): play the held chit on this enemy draw or
        keep it? Both are tried on copies of the game, to the end of the turn, on the same dice;
        the usual rule (manstein_at / zhukov_at) decides unless the other choice is clearly
        better."""
        usual = super().wants_interrupt(side, drawn_owner, cup_left, cup_total)
        if drawn_owner != E.enemy_of(side) or not self.interrupts or chit is None:
            return usual
        sim = self._sim_of(game)
        if sim is None or (self.value is None and self.horizon != "turn"):
            return usual
        sign = 1.0 if side == "Axis" else -1.0
        self._n += 1
        score = {}
        for play in (True, False):
            total = 0.0
            for m in range(self.rollouts):
                g = sim.clone(seed=self._n * 1000 + m)
                g.hide_from(side, drawn=chit)
                pols = self._rollout_policies(g, side)
                g.just_retreated, g.attacked_hexes, g.attacked_unit_ids = set(), set(), set()
                if play:
                    g.held[side] = None
                    g.cup.insert(g.rng.randint(0, len(g.cup)), chit)
                    if side == "Axis":
                        g.activate_hq("Axis", E.INTERRUPT_HQ["Manstein"], pols)
                    else:
                        g.do_reinforcements("Soviet", pols)
                else:
                    g.do_chit(chit, pols)
                total += self._score(g, side)
            score[play] = sign * total / max(1, self.rollouts)
        choice = (not usual) if score[not usual] >= score[usual] + self.margin else usual
        self.interrupt_report = (round(sign * score[True], 1), round(sign * score[False], 1), choice)
        self.choices["interrupt now" if choice else "interrupt later"] = \
            self.choices.get("interrupt now" if choice else "interrupt later", 0) + 1
        return choice

    def activate(self, game, view, hq, units):
        sim = self._sim_of(game)
        if sim is None or (self.value is None and self.horizon != "turn"):
            return super().activate(game, view, hq, units)
        game_real, game = game, sim
        side = hq.side
        sign = 1.0 if side == "Axis" else -1.0
        ids = [u.id for u in units]
        self._n += 1
        results = []
        # plans that move the same units to the same hexes with the same dice are one plan: the
        # rest of the trial is played out only for the first of them
        seen = [{} for _ in range(self.rollouts)]
        for name, changes in self.variants or SEARCH_VARIANTS + RIVER_VARIANTS[side]:
            w = variant_weights(self.w, changes)
            if changes and w == self.w:
                continue                      # what it does anyway
            total = 0.0
            for m in range(self.rollouts):
                g = game.clone(seed=self._n * 1000 + m)
                g.hide_from(side)
                hq2 = g.by_id.get(hq.id)
                mine = [g.by_id[i] for i in ids if i in g.by_id]
                if hq2 is None:
                    continue
                Policy(w).activate(g, g.view(), hq2, mine)
                board = _board(g)
                if board not in seen[m]:
                    seen[m][board] = self._score(g, side)
                total += seen[m][board]
            results.append((sign * total / max(1, self.rollouts), name, w))
        base = results[0][0]
        best = max(results, key=lambda r: r[0])
        if best[0] < base + self.margin:
            best = results[0]
        self.choices[best[1]] = self.choices.get(best[1], 0) + 1
        self.last_report = [(n, round(sign * s, 1)) for s, n, _ in results]
        self.last_choice = best[1]
        self.last_gain = round(best[0] - base, 1)
        chosen = Policy(best[2])
        if getattr(self, "resolver", None) is not None:
            chosen.resolver = self.resolver
        chosen.activate(game_real, game_real.view(), hq, units)

