"""
audit_game.py - play complete Leningrad games with the rules audited while they happen.

Every mutating step is wrapped, so violations surface the moment they occur:

  3.1  stacking: never more than two units (HQ included), never both sides
  5.0  the turn track drives the game length
  6.2  the Supply Check chit is always in the cup; reinforcement chits are always selected
  6.3  Manstein is held in hand, never in the cup
  8.1  a unit moves at most once per activation
  10.1 a hex is attacked at most once per combat segment; a unit attacks at most one hex
  10.6 Soviet units never retreat across the start line
  10.7 the first advance hex is always the vacated defending hex
  14.x fortress limits
  16.1 victory points recomputed independently and compared with the engine's total

Usage:
    python audit_game.py --games 40
    python audit_game.py --transcript 7 --file game_audit.md
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_engine as E          # noqa: E402
import ava_leningrad as A       # noqa: E402
from ava_ai import DEFAULT_WEIGHTS, Policy     # noqa: E402
from ava_sim import SimGame     # noqa: E402

STACK_LIMIT = A.STACK_LIMIT
TARGET = E.vp_target("Leningrad")
LAST_TURN = E.last_turn("Leningrad")


class AuditedGame(SimGame):
    def __init__(self, seed=1):
        super().__init__(seed=seed)
        self.violations = []
        self.turn_log = []
        self._moves = collections.Counter()
        self._attacks = collections.Counter()
        self._segment_hexes = set()
        self._advance_target = None
        self._advanced = set()

    # ------------------------------------------------------------- helpers
    def violation(self, rule, text):
        entry = f"[{rule}] turn {getattr(self, 'turn', '?')}: {text}"
        self.violations.append(entry)
        self.log.append("!! VIOLATION " + entry)

    def check_stack(self, hexname, why):
        at = self.view().at(hexname)
        if len(at) > STACK_LIMIT:
            self.violation("3.1", f"{len(at)} units in {hexname} after {why}")
        if len({p.side for p in at}) > 1:
            self.violation("3.1", f"both sides in {hexname} after {why}")

    # ------------------------------------------------------------- rules hooks
    def move(self, piece, dest, why=""):
        src = piece.hex
        if why == "advance" and self._advance_target:
            if piece.id not in self._advanced and dest != self._advance_target:
                self.violation("10.7", f"{piece.label} advanced to {dest}, not the vacated "
                                       f"{self._advance_target}")
            river, road, rail, _ = self.hm.edge(piece.hex, dest)
            if piece.id in self._advanced and river == "major" and not (road or rail):
                self.violation("10.7", f"{piece.label} advanced a second hex across a major river without a "
                                       f"bridge, {piece.hex} to {dest} (house rule)")
            self._advanced.add(piece.id)
        if why == "retreat" and piece.side == "Soviet" and E._start_line(self.hm, src, dest):
            self.violation("10.6", f"{piece.label} retreated across the Soviet start line")
        super().move(piece, dest, why)
        self.check_stack(piece.hex or dest, f"move {piece.label} {src}->{dest} ({why})")
        if why in ("move", "strategic"):
            self._moves[piece.id] += 1
            if self._moves[piece.id] > 1:
                self.violation("8.1", f"{piece.label} moved twice in one activation")
        if why in ("move", "strategic", "advance", "retreat"):
            self.turn_log.append(f"    {why:8s} {piece.label} {src}->{dest}")

    def resolve_attack(self, view, attackers, target, die, ignore_rivers=False):
        hm = view.game.hexmap
        for a in attackers:
            if a.hex and target not in hm.neighbours(a.hex):
                self.violation("10.0", f"{a.label} attacked {target} from {a.hex}, not adjacent")
            elif a.hex and not E.may_attack(hm, a, target):
                self.violation("10.1", f"{a.label} attacked {target} across a prohibited hexside")
        combat = super().resolve_attack(view, attackers, target, die, ignore_rivers)
        if combat is None:
            return None
        # only count what the engine actually resolved, so refusals are not misread as attacks
        if target in self._segment_hexes:
            self.violation("10.1", f"{target} attacked twice in one segment")
        for a in attackers:
            if self._attacks[a.id]:
                self.violation("10.1", f"{a.label} attacked twice in one segment")
            self._attacks[a.id] += 1
        self._segment_hexes.add(target)
        line = next((l for l in reversed(self.log) if f"combat {target}:" in l), None)
        if line:
            self.turn_log.append("  " + line.strip())
        defenders_left = [d for d in combat.defenders if d.hex]
        # 10.7: only the hex vacated by THIS combat may be entered by its attackers
        self._advance_target = target if not defenders_left else None
        self._advanced = set()
        self.check_stack(target, "combat")
        # the defenders' remaining steps must be non-negative and accounted
        for d in combat.defenders:
            if d.hex is None and d.box is None:
                self.violation("10.8", f"{d.label} left the board without a destination box")
        return combat

    def do_reinforcements(self, side, policies):
        # 12.1: every unit placed must stand on a hex its railroad line can reach (computed on
        # the board before placing; own placements only change stacking, checked separately)
        legal = set(E.reinforcement_hexes(self.view(), side))
        before = {p.id for p in self.pieces if p.hex}
        super().do_reinforcements(side, policies)
        for p in self.pieces:
            if p.hex and p.id not in before and p.side == side and p.kind in ("unit", "hq"):
                if p.hex not in legal:
                    self.violation("12.1", f"{p.label} entered at {p.hex}, which its railroad "
                                           f"line cannot reach")
                self.check_stack(p.hex, "reinforcement")

    def begin_turn(self, policies=None):
        super().begin_turn(policies)
        row = A.TURN_TRACK[self.turn]
        # an HQ chit whose HQ is off the map cannot be selected (8.1), so the real limit is
        # the smaller of the turn track number and the number of selectable chits
        axis_pool = len(self.selectable_pool("Axis"))
        soviet_pool = len(self.selectable_pool("Soviet"))
        expected = min(row["ger"], axis_pool) + min(row["su"], soviet_pool) + 1
        if self.held["Axis"]:
            expected -= 1
        if self.held["Soviet"]:          # 18.1 Zhukov's Command: Soviet Reinforcements held
            expected -= 1
        if len(self.cup) != expected:
            self.violation("6.2", f"turn {self.turn}: cup {len(self.cup)}, expected {expected}")
        if "Supply Check" not in self.cup:
            self.violation("6.2", f"turn {self.turn}: no Supply Check in the cup")
        if self.turn >= 4:
            for chit in ("Axis Reinforcement", "Soviet Reinforcement"):
                if chit not in self.cup and chit not in (self.held["Axis"], self.held["Soviet"]):
                    self.violation("6.2", f"turn {self.turn}: {chit} was not selected")
        if self.held["Axis"] and "Manstein" in self.cup:
            self.violation("6.3", "Manstein is both held and in the cup")
        self.turn_log.append(
            f"  --- turn {self.turn}: cup {len(self.cup)} {sorted(self.cup)} "
            f"| held {self.held['Axis']} ---")
        self._moves.clear()
        self._attacks.clear()
        self._segment_hexes.clear()
        self._advanced.clear()

    def _new_activation(self):
        self._moves.clear()
        self._attacks.clear()
        self._segment_hexes.clear()
        self._advanced.clear()

    def do_chit(self, chit, policies):
        self._new_activation()
        self.turn_log.append(f"  chit {chit}")
        super().do_chit(chit, policies)

    def activate_hq(self, side, hq_code, policies):
        # every activation is its own movement and combat segment (8.1, 10.1) - including a
        # Manstein interrupt, which does not go through do_chit
        self._new_activation()
        self.turn_log.append(f"  activation {side} {hq_code}")
        super().activate_hq(side, hq_code, policies)

    def apply_losses(self, view, units, steps, supply=False):
        self.turn_log.append(f"    losses  {steps} among {[u.label for u in units]}")
        super().apply_losses(view, units, steps, supply=supply)

    # ------------------------------------------------------------- independent VP audit
    def final_audit(self):
        v = self.view()
        for h in sorted({p.hex for p in v.pieces if p.hex}):
            self.check_stack(h, "final position")

        score = E.vp_score(v, breakthrough_hexes=self.breakthrough)
        expected = sum(vp for _, vp, _ in score["major_cities"])
        expected += sum(vp for _, vp, _ in score["stand_fast"])
        expected += score["german_mech"] * E.VP_GERMAN_MECH_ON_BOARD
        expected += score["soviet_mech_dead"] * E.VP_SOVIET_MECH_DEAD
        expected += sum(vp for _, vp, _ in score["breakthrough"])
        if expected != score["total"]:
            self.violation("16.1", f"VP total {score['total']} but components add to {expected}")

        # independent recount of the pieces that earn points
        ger_mech = sum(1 for u in v.units("Axis", "map") if E._is_mech(u) and not u.flipped)
        if ger_mech != score["german_mech"]:
            self.violation("16.1", f"german mech {score['german_mech']} vs recounted {ger_mech}")
        sov_dead = sum(1 for u in v.units("Soviet", "eliminated") if E._is_mech(u))
        if sov_dead != score["soviet_mech_dead"]:
            self.violation("16.1", f"soviet mech dead {score['soviet_mech_dead']} vs {sov_dead}")

        # every major city is listed exactly once, and its VP matches LOC status
        listed = {h for h, _, _ in score["major_cities"]}
        if not listed <= v.major_city_hexes():
            self.violation("16.1", "VP lists a hex that is not a major city")
        for h, vp, has_loc in score["major_cities"]:
            want = E.VP_MAJOR_CITY if has_loc else E.VP_MAJOR_CITY_NO_LOC
            if vp != want:
                self.violation("16.1", f"major city {h} scored {vp}, expected {want}")

        # 14.x fortress limits
        forts = [p for p in v.pieces if p.kind == "fort" and p.hex]
        if len(forts) > 3:
            self.violation("14.1", f"{len(forts)} fortress hexes on the map")
        if self.turn > LAST_TURN:
            self.violation("18.1", f"game ran to turn {self.turn}, last turn is {LAST_TURN}")
        return score["total"]


def run_game(seed, handset=False):
    """Each side plays with the weights the live game uses (trained when valid for this code)."""
    from ava_ai import side_weights
    game = AuditedGame(seed=seed)
    axis = Policy(DEFAULT_WEIGHTS if handset else side_weights("Axis"))
    soviet = Policy(DEFAULT_WEIGHTS if handset else side_weights("Soviet"))
    game.play(axis, soviet)
    return game, game.final_audit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=30)
    ap.add_argument("--transcript", type=int, default=0)
    ap.add_argument("--file", default="game_audit.md")
    args = ap.parse_args()

    bad = 0
    totals = []
    rules = collections.Counter()
    for seed in range(1, args.games + 1):
        game, total = run_game(seed)
        totals.append(total)
        if game.violations:
            bad += 1
            for v in game.violations:
                rules[v.split("]")[0].strip("[")] += 1
            print(f"seed {seed}: {len(game.violations)} violation(s)")
            for v in game.violations[:8]:
                print("   ", v)
    print(f"\n{args.games} games, {bad} with violations")
    if rules:
        print("violations by rule:", dict(rules))
    if totals:
        print(f"Axis VP: min {min(totals)} max {max(totals)} mean {sum(totals)/len(totals):.1f} "
              f"| target {TARGET}")

    if args.transcript:
        game, total = run_game(args.transcript)
        lines = [f"# Audited game - seed {args.transcript} (Leningrad)",
                 "",
                 f"Result: Axis {total} VP, target {TARGET}, turns played {game.turn}",
                 f"Violations detected: {len(game.violations)}"]
        lines += [f"- {v}" for v in game.violations]
        lines += ["", "## Turn by turn", ""]
        lines += game.turn_log
        lines += ["", "## Full engine log", ""]
        lines += ["    " + l for l in game.log]
        with open(args.file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"transcript written to {args.file}")


if __name__ == "__main__":
    main()
