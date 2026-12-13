"""
autoplay.py - play a complete Leningrad game on the live VASSAL module, both sides, move by move.

Every action is issued through the same controller a human uses: chit selection, draws, HQ
activations, moves, attacks (with the module's own d6), step losses, retreats, advances, supply
checks, fortresses, reinforcements and the End Phase. Each step is written to the sidecar log
and appears in VASSAL's chat, so a watcher sees the game develop.

    python autoplay.py --delay 0.15 --log autoplay.log
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_actions as AC          # noqa: E402
import ava_engine as E            # noqa: E402
import ava_leningrad as A         # noqa: E402
from ava_ai import DEFAULT_WEIGHTS, Policy     # noqa: E402
from ava_control import Controller             # noqa: E402


class AutoPlayer:
    def __init__(self, delay=0.1, max_steps=4000):
        self.ctl = Controller({"Axis", "Soviet"}, None)
        self.ctl.ai = {"Axis", "Soviet"}      # saved config must not make a side "human"
        self.ctl.human = None
        self.ctl.human = None
        self.policy = Policy(DEFAULT_WEIGHTS)
        self.policy.resolver = lambda view, attackers, target: self.ctl._execute_attack(
            view, [u.id for u in attackers], target)
        self.delay = delay
        self.max_steps = max_steps
        self.steps = 0

    # ------------------------------------------------------------------ helpers
    def say(self, text):
        self.ctl.say(text)

    def sleep(self):
        time.sleep(self.delay)

    def view(self):
        return self.ctl.view()

    def setup(self):
        """4.0(2): the Soviet sets up first, then the Axis."""
        if not self.ctl.setup_needed():
            self.ctl.setup_done = True
            return False
        for side in ("Soviet", "Axis"):
            with self.ctl.suspended():
                self.ctl._deploy_side(side)
            self.sleep()
        self.ctl.setup_done = True
        return True

    def supply_phase(self):
        """11.0 for both sides, Soviet first; then one Soviet fortress step (14.1 / 18.1)."""
        view = self.view()
        checks = E.supply_check(view)
        for side in ("Soviet", "Axis"):
            unsupplied = checks.get(side, [])
            if unsupplied:
                self.say(f"11.1 supply check: {side} has {len(unsupplied)} units out of supply")
            for u in unsupplied:
                if not u.hex:
                    continue
                how = "flip" if not u.flipped else "eliminate"
                with self.ctl.suspended():
                    self.ctl.apply_loss(u, how)
                self.sleep()
        if (self.ctl.turn() or 1) >= 4:
            self.build_fortress()

    def build_fortress(self):
        with self.ctl.suspended():
            view = self.view()
            options = E.fortress_build_options(view)
            fort = next((p for p in view.pieces
                         if p.kind == "fort" and p.box == A.AVAILABLE_BOX["Soviet"]), None)
            if not options or fort is None:
                return
            hexname = sorted(options)[0]
            try:
                self.ctl.game.move(fort, hexname)
                self.say(f"14.1 Soviet builds a fortress step in {hexname}")
            except Exception as exc:
                self.say(f"14.1 fortress build failed: {exc}")
        self.sleep()

    def reinforcements(self, side):
        with self.ctl.suspended():
            view = self.view()
            due = E.reinforcements_due(self.ctl.turn(), side)
            boxes = A.AVAILABLE_BOX[side]
            waiting = [p for p in view.pieces
                       if p.kind in ("unit", "hq") and p.box == boxes]
            hexes = E.reinforcement_hexes(view, side)
            placed = 0
            for unit in waiting[:due]:
                for h in hexes:
                    if self.view().stack_room(h, side) <= 0:
                        continue
                    try:
                        self.ctl.game.move(unit, h)
                        placed += 1
                        break
                    except Exception:
                        continue
            if placed:
                self.say(f"12.0 {side} places {placed} reinforcement(s)")
        self.sleep()

    def consume_advances(self):
        """10.7: advance the units the engine has offered a vacated hex."""
        guard = 0
        while self.ctl.pending_advance and guard < 12:
            guard += 1
            pend = self.ctl.pending_advance[0]
            view = self.ctl.view()
            unit = view.by_id.get(pend["unit"])
            target = sorted(pend["candidates"])[0] if (pend.get("stage") == 2
                                                       and pend.get("candidates")) else pend.get("to")
            if unit is None or not unit.hex or (target and view.stack_room(target, unit.side) <= 0):
                # 10.7 / 3.1: the hex is full (or the unit is gone) - this advance is skipped
                self.ctl.pending_advance = self.ctl.pending_advance[1:]
                continue
            action = {"type": "advance_pick", "unit": pend["unit"]}
            if target:
                action["to"] = target
            try:
                with self.ctl.suspended():
                    result = self.ctl.execute_action(action)
            except Exception as exc:
                self.say(f"10.7 advance skipped: {exc}")
                self.ctl.pending_advance = self.ctl.pending_advance[1:]
                continue
            if not result.get("ok"):
                self.ctl.pending_advance = self.ctl.pending_advance[1:]
                continue
            if not result.get("ok"):
                self.say(f"10.7 advance failed: {result.get('error')}")
                self.ctl.pending_advance = self.ctl.pending_advance[1:]
            self.sleep()
            if not result.get("second"):
                continue
            # a mechanized unit may have a second hex, handled on the next pass

    # ------------------------------------------------------------------ the game
    def run(self):
        self.say("=== autoplay: I am playing both sides; watch the board ===")
        while self.steps < self.max_steps:
            self.steps += 1
            turn = self.ctl.turn() or 1
            if turn > A.LAST_TURN:
                break
            if self.setup():
                continue
            if turn == 1 and not self.ctl.surprise_done:
                with self.ctl.suspended():
                    self.ctl.run_surprise_attack()
                self.sleep()
                self.consume_advances()
                continue

            chit = self.ctl.current_chit()
            if chit is None:
                cup = self.view().cup()
                empty = not cup or not cup.get("count")
                if empty and self.ctl.manstein_held():
                    with self.ctl.suspended():
                        self.ctl.execute_action({"type": "play_interrupt"})
                    self.sleep()
                    continue
                if getattr(self.ctl, "selection_turn", None) != turn:
                    self.ctl.selection_turn = turn
                    with self.ctl.suspended():
                        self.ctl.do_selection()
                    self.sleep()
                    continue
                if empty:
                    if turn >= A.LAST_TURN:
                        self._victory()
                        break
                    with self.ctl.suspended():
                        self.ctl.end_turn()
                    self.say(f"--- end phase: now turn {self.ctl.turn()} ---")
                    self.sleep()
                    continue
                with self.ctl.suspended():
                    self.ctl.draw_chit()
                self.sleep()
                continue

            name = (chit.name or "")
            side = self.ctl.chit_side(chit)
            if "Supply" in name:
                self.say("11.0 Supply Check chit drawn - both sides check supply")
                self.supply_phase()
                self.finish_chit()
                continue
            if "Reinforcement" in name:
                for s in (["Axis"] if side in ("Axis", None) else [side]):
                    self.reinforcements(s)
                self.finish_chit()
                continue

            # HQ activation for whichever side owns the chit
            with self.ctl.suspended():
                result = self.ctl.ai_step(side)
            if not result.get("ok"):
                self.say(f"activation for {side} failed: {result.get('error')}")
            self.sleep()
            self.consume_advances()
            self.finish_chit()

    def finish_chit(self):
        with self.ctl.suspended():
            self.ctl.end_activation()
        self.sleep()

    def _victory(self):
        score = E.vp_score(self.view(), breakthrough_hexes=self.ctl.game.breakthrough
                           if hasattr(self.ctl.game, "breakthrough") else ())
        self.say(f"=== game over: Axis {score['total']} VP (target {E.vp_target('Leningrad')}) "
                 f"-> {'AXIS WINS' if score['total'] >= E.vp_target('Leningrad') else 'SOVIET WINS'} ===")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=0.12)
    ap.add_argument("--max-steps", type=int, default=4000)
    ap.add_argument("--log", default="autoplay.log")
    args = ap.parse_args()
    player = AutoPlayer(delay=args.delay, max_steps=args.max_steps)
    try:
        player.run()
    except Exception as exc:
        import traceback
        player.say(f"autoplay stopped: {exc}")
        with open(args.log, "a", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        raise
    finally:
        player._victory()


if __name__ == "__main__":
    main()
