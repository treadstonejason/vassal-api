"""
steer.py - a persistent driver so the player (me) can make every single choice.

Run it in the background. It watches CMDS (one JSON object per line) and executes each command
against the live module, appending what happened to OUT. Nothing here decides anything: every
move, attack, advance, loss, chit choice and reinforcement placement is written by hand into
CMDS.

Commands (JSON per line):
  {"cmd": "state"}                                    whose turn, chit, cup, pending offers
  {"cmd": "units"}                                    activated units for the current chit
  {"cmd": "reach", "unit": "4Pz3M"}                   legal destinations for one unit
  {"cmd": "move", "unit": "4Pz3M", "to": "0628"}      chosen move
  {"cmd": "attack", "target": "0628", "with": ["4Pz3M", "4Pz36M"]}
  {"cmd": "advance", "unit": "4Pz3M"}                 take a pending 10.7 advance
  {"cmd": "second_hex", "unit": "4Pz3M", "to": "0629"}
  {"cmd": "step_loss", "unit": "4Pz290"}              place a pending 10.5 loss
  {"cmd": "select"}                                   selection phase (6.2)
  {"cmd": "draw"}                                     draw the top chit
  {"cmd": "end_activation"}                           finish the drawn chit
  {"cmd": "end_turn"}                                 End Phase
  {"cmd": "supply"}                                   supply checks + Soviet fortress step
  {"cmd": "reinforce", "side": "Axis"}
  {"cmd": "flush"}                                    if a command keeps failing
"""
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_actions as AC          # noqa: E402
import ava_engine as E            # noqa: E402
import ava_leningrad as A         # noqa: E402
from ava_control import Controller   # noqa: E402

CMDS = os.path.join(HERE, "steer_cmds.txt")
OUT = os.path.join(HERE, "steer_log.txt")
POS = os.path.join(HERE, "steer_pos.txt")


def log(text):
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")


class Steer:
    def __init__(self):
        self.ctl = Controller(set(), None)
        self.ctl.ai = set()
        self.ctl.human = None
        self.ctl.policy.resolver = lambda view, attackers, target: self.ctl._execute_attack(
            view, [u.id for u in attackers], target)

    # ------------------------------------------------------------------ helpers
    def view(self):
        return self.ctl.view()

    def unit(self, label):
        for p in self.view().pieces:
            if p.label == label and p.hex:
                return p
        return None

    def state(self):
        v = self.view()
        chit = v.current_chit()
        cup = v.cup()
        return {"turn": v.turn(), "chit": chit.name if chit else None,
                "chitSide": self.ctl.chit_side(chit) if chit else None,
                "cup": cup["count"] if cup else 0,
                "heldManstein": self.ctl.manstein_held(),
                "pendingAdvance": [p["label"] for p in self.ctl.pending_advance],
                "pendingLosses": (self.ctl.pending_losses or {}).get("count", 0)}

    def activated_units(self):
        chit = self.view().current_chit()
        if chit is None:
            return []
        side = self.ctl.chit_side(chit)
        hq, active = self.ctl.activation_units(side)
        if hq is None:
            return []
        return [{"label": u.label, "hex": u.hex, "kind": u.kind,
                 "attack": u.attack, "movement": u.movement,
                 "moved": u.id in self.ctl.moved} for u in active]

    # ------------------------------------------------------------------ commands
    def handle(self, c):
        name = c.get("cmd")
        if name == "state":
            return self.state()
        if name == "units":
            return self.activated_units()
        if name == "reach":
            u = self.unit(c["unit"])
            if u is None:
                return {"error": "no such unit"}
            moves = AC.movement_actions(self.view(), u)
            return {"unit": u.label, "hex": u.hex,
                    "count": len([m for m in moves if m["type"] == "move"]),
                    "best": [m["to"] for m in moves if m["type"] == "move"][:40]}
        if name == "move":
            u = self.unit(c["unit"])
            if u is None:
                return {"error": "no such unit"}
            legal = {m["to"] for m in AC.movement_actions(self.view(), u) if m["type"] == "move"}
            if c["to"] not in legal:
                return {"error": f"{c['to']} is not a legal move for {u.label}", "legal": sorted(legal)[:30]}
            with self.ctl.suspended():
                self.ctl.game.move(u, c["to"])
            self.ctl.moved.add(u.id)
            return {"moved": u.label, "to": c["to"]}
        if name == "attack":
            labels = c.get("with") or []
            view = self.view()
            by = {p.label: p for p in view.pieces if p.hex}
            attackers = [by[l] for l in labels if l in by]
            if not attackers:
                return {"error": "no attackers found"}
            with self.ctl.suspended():
                res = self.ctl.execute_action({"type": "attack",
                                               "attackers": [a.id for a in attackers],
                                               "target": c["target"]})
            return {"attack": c["target"], "with": labels, "result": res}
        if name == "advance":
            u = self.unit(c["unit"])
            if u is None:
                return {"error": "no such unit"}
            pend = next((p for p in self.ctl.pending_advance if p["unit"] == u.id), None)
            if pend is None:
                return {"error": "no advance pending for that unit"}
            with self.ctl.suspended():
                res = self.ctl.execute_action({"type": "advance_pick",
                                               "unit": u.id,
                                               "to": (sorted(pend["candidates"])[0]
                                                      if pend.get("stage") == 2 else pend["to"])})
            return {"advance": u.label, "result": res}
        if name == "second_hex":
            u = self.unit(c["unit"])
            pend = next((p for p in self.ctl.pending_advance if p["unit"] == u.id), None)
            if pend is None or pend.get("stage") != 2:
                return {"error": "no second-hex advance pending"}
            with self.ctl.suspended():
                res = self.ctl.execute_action({"type": "advance_pick", "unit": u.id, "to": c["to"]})
            return {"second": u.label, "to": c["to"], "result": res}
        if name == "step_loss":
            u = self.unit(c["unit"])
            if u is None:
                return {"error": "no such unit"}
            if self.ctl.pending_losses:
                with self.ctl.suspended():
                    return {"loss": self.ctl.execute_action({"type": "step_loss_pick", "unit": u.id})}
            with self.ctl.suspended():
                self.ctl.game.flip(u)
            return {"flipped": u.label}
        if name == "select":
            with self.ctl.suspended():
                return {"selection": self.ctl.do_selection()}
        if name == "draw":
            with self.ctl.suspended():
                return {"draw": self.ctl.draw_chit()}
        if name == "end_activation":
            with self.ctl.suspended():
                return {"end": self.ctl.end_activation()}
        if name == "end_turn":
            with self.ctl.suspended():
                return {"endTurn": self.ctl.end_turn()}
        if name == "supply":
            return self.supply()
        if name == "reinforce":
            return self.reinforce(c.get("side"))
        if name == "flush":
            self.ctl.pending_advance = []
            self.ctl.pending_losses = None
            return {"flushed": True}
        return {"error": f"unknown command {name}"}

    def supply(self):
        view = self.view()
        checks = E.supply_check(view)
        out = {}
        for side in ("Soviet", "Axis"):
            units = checks.get(side, [])
            out[side] = [u.label for u in units]
            for u in units:
                if u.hex:
                    with self.ctl.suspended():
                        self.ctl.apply_loss(u, "flip" if not u.flipped else "eliminate")
        # 14.1: one Soviet fortress step per supply check, in a hex with an LOC
        with self.ctl.suspended():
            v = self.view()
            options = E.fortress_build_options(v)
            fort = next((p for p in v.pieces
                         if p.kind == "fort" and p.box == A.AVAILABLE_BOX["Soviet"]), None)
            if options and fort is not None:
                hexname = sorted(options)[0]
                try:
                    self.ctl.game.move(fort, hexname)
                    out["fortress"] = hexname
                except Exception as exc:
                    out["fortressError"] = str(exc)
        return out

    def reinforce(self, side):
        with self.ctl.suspended():
            v = self.view()
            due = E.reinforcements_due(self.ctl.turn(), side)
            box = A.AVAILABLE_BOX[side]
            waiting = [p for p in v.pieces if p.kind in ("unit", "hq") and p.box == box]
            hexes = E.reinforcement_hexes(v, side)
            placed = []
            for unit in waiting[:due]:
                for h in hexes:
                    if self.view().stack_room(h, side) <= 0:
                        continue
                    try:
                        self.ctl.game.move(unit, h)
                        placed.append((unit.label, h))
                        break
                    except Exception:
                        continue
        return {"placed": placed, "due": due}


def main():
    open(OUT, "a", encoding="utf-8").close()
    steer = Steer()
    log("=== steer ready: I will make every choice from here ===")
    with open(POS, "w", encoding="utf-8") as f:
        f.write("0")
    seen = 0
    while True:
        try:
            if not os.path.exists(CMDS):
                time.sleep(0.4)
                continue
            with open(CMDS, encoding="utf-8") as f:
                lines = [l for l in f.read().splitlines() if l.strip()]
            while seen < len(lines):
                raw = lines[seen]
                seen += 1
                try:
                    cmd = json.loads(raw)
                except Exception as exc:
                    log(f">> bad json: {raw} ({exc})")
                    continue
                try:
                    result = steer.handle(cmd)
                except Exception as exc:
                    result = {"error": str(exc), "trace": traceback.format_exc()[-400:]}
                log(">> " + raw)
                log("   " + json.dumps(result)[:1500])
            with open(POS, "w", encoding="utf-8") as f:
                f.write(str(seen))
        except Exception:
            log("!! loop error " + traceback.format_exc()[-500:])
        time.sleep(0.3)


if __name__ == "__main__":
    main()
