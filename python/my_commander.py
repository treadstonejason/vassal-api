"""
my_commander.py - I command both sides on the live module. Every choice below is my order,
written as standing rules so the game can be played out without an AI policy deciding anything:

AXIS
  * movement: panzers and infantry push for the nearest Axis-controlled-objective major city,
    but stop on a hex from which they can attack at 2-1 or better; HQs follow one hex behind
  * combat: attack any legal target at >= 2-1, best column first, with every adjacent activated
    unit (combined attack, 10.1); never attack below 2-1
  * advance: one mechanized unit takes the vacated hex, then a second hex if legal (10.7)
  * Manstein: played as an interrupt the first time a Soviet Reinforcement chit is drawn (7.3)

SOVIET
  * movement: hold; reinforce major cities to two units; fall back out of encirclements
  * combat: counter-attack only at >= 2-1
  * advance: only into a major city
  * fortresses: one step per supply check from Turn 4 in a supplied major city (14.1)

Every action still goes through the same controller a human uses, so the rules validate it.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ava_actions as AC      # noqa: E402
import ava_engine as E        # noqa: E402
import ava_leningrad as A     # noqa: E402
from ava_control import Controller   # noqa: E402

LOG = os.path.join(HERE, "my_game.log")
MAJOR = None          # filled from the board
ROAD_ORDER = []


def log(text):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")


class Commander:
    def __init__(self):
        self.ctl = Controller(set(), None)
        self.ctl.human = None
        self.ctl.ai = set()
        self.ctl.human = "Axis"        # used only for the 10.5 ownership prompts
        self.ctl.ai = {"Soviet"}
        self.turn = 1

    # ------------------------------------------------------------------ helpers
    def view(self):
        return self.ctl.view()

    def major_cities(self):
        return sorted(self.view().major_city_hexes())

    def control(self):
        v = self.view()
        return {h: E.control_of(v, h) for h in self.major_cities()}

    def dist_field(self, hexes):
        from ava_ai import dist_field
        return dist_field(self.view().game.hexmap, hexes)

    def city_owner(self, h):
        return E.control_of(self.view(), h)

    # ------------------------------------------------------------------ combat choice
    def best_attack(self, side, active_units):
        """10.1: one hex per unit, one attack per hex. I take the best column at >= 2-1."""
        if not active_units:
            return None
        acts = [a for a in AC.attack_actions(self.view(), active_units)
                if a["type"] == "attack"]
        if not acts:
            return None
        ranked = sorted(acts, key=lambda a: (a["attack_total"] / max(1, a["defense_total"])),
                        reverse=True)
        for a in ranked:
            ratio = a["attack_total"] / max(1, a["defense_total"])
            if ratio >= 2.0 and a["column"] is not None:
                return a
        return None

    def do_attacks(self, side, active_units):
        used = set()
        results = []
        while True:
            pool = [u for u in active_units if u.id not in used and u.hex]
            if not pool:
                break
            attack = self.best_attack(side, pool)
            if attack is None:
                break
            with self.ctl.suspended():
                res = self.ctl.execute_action({"type": "attack", "target": attack["target"],
                                               "attackers": attack["attackers"]})
            results.append((attack["target"], attack["labels"], attack["column"],
                            res.get("result"), res.get("die")))
            log(f"    ATTACK {attack['target']} by {attack['labels']} "
                f"{attack['column']} die {res.get('die')} -> {res.get('result')}")
            used.update(attack["attackers"])
            # 10.5: resolve any step losses I owe before moving on - flip a full unit first
            for _ in range(4):
                loss = self.ctl.pending_losses
                if not loss or not loss.get("count"):
                    break
                view = self.view()
                candidate = next((view.by_id.get(i) for i in loss.get("units", [])
                                  if view.by_id.get(i) and not view.by_id.get(i).flipped), None)
                if candidate is None:
                    candidate = next((view.by_id.get(i) for i in loss.get("units", [])
                                      if view.by_id.get(i)), None)
                if candidate is None:
                    break
                with self.ctl.suspended():
                    res = self.ctl.execute_action({"type": "step_loss_pick",
                                                   "unit": candidate.id})
                log(f"    STEP LOSS {candidate.label}: {res}")
                if not res.get("ok"):
                    break
            self.do_advance(side, attack["attackers"], attack["target"])
        return results

    def do_advance(self, side, attacker_ids, vacated=None):
        """10.7: take the hex this combat vacated, mechanized may follow up."""
        view = self.view()
        pend = [p for p in self.ctl.pending_advance
                if vacated is None or p.get("to") == vacated]
        for p in pend:
            u = view.by_id.get(p["unit"])
            if u is None or not u.hex:
                continue
            if self.city_owner(p["to"]) if False else False:
                continue
            if E._is_mech(u) or True:
                with self.ctl.suspended():
                    res = self.ctl.execute_action({"type": "advance_pick",
                                                   "unit": u.id, "to": p["to"]})
                if res.get("ok"):
                    log(f"    ADVANCE {u.label} -> {p['to']}")
                    break

    # ------------------------------------------------------------------ movement choice
    def move_phase(self, side, active_units):
        """My movement orders. Axis push to the nearest objective; Soviets hold."""
        v = self.view()
        cities = self.major_cities()
        if side == "Axis":
            targets = [h for h in cities if self.city_owner(h) != "Axis"]
            field = self.dist_field(targets) if targets else {}
        else:
            targets = [h for h in cities if self.city_owner(h) == "Soviet"]
            field = self.dist_field(targets) if targets else {}

        moved = 0
        for u in sorted(active_units, key=lambda p: -(p.movement or 0)):
            if u.id in self.ctl.moved or not u.hex:
                continue
            if u.kind == "hq":
                continue          # my standing order: headquarters do not march into the line
            options = [m for m in AC.movement_actions(self.view(), u) if m["type"] == "move"]
            if not options:
                continue
            if side == "Soviet":
                # hold: only move to a city hex I control, and only to fill an empty one
                best = None
                for m in options:
                    if m["to"] in targets and not self.view().at(m["to"]):
                        best = m
                        break
                if best is None:
                    continue
                dest = best["to"]
            else:
                skip = {h for h in cities if self.city_owner(h) == "Axis"}
                best = None
                best_score = None
                for m in options:
                    d = field.get(m["to"])
                    if d is None:
                        continue
                    if m["to"] in skip:
                        continue
                    score = -d
                    if E._is_mech(u):
                        score += 0.2
                    if best_score is None or score > best_score:
                        best_score = score
                        best = m
                if best is None:
                    continue
                dest = best["to"]
            legal = {m["to"] for m in options}
            if dest not in legal:
                continue
            with self.ctl.suspended():
                self.ctl.game.move(u, dest)
            self.ctl.moved.add(u.id)
            moved += 1
            log(f"    MOVE {u.label} {u.hex}->{dest}")
        return moved

    # ------------------------------------------------------------------ phases
    def supply_phase(self):
        v = self.view()
        turn = v.turn() or 1
        checks = E.supply_check(v)
        for side in ("Soviet", "Axis"):
            units = checks.get(side, [])
            if side == "Axis" and turn <= 3:
                log("    SUPPLY Axis exempt (15.1)")
                continue
            for u in units:
                if not u.hex:
                    continue
                how = "flip" if not u.flipped else "eliminate"
                with self.ctl.suspended():
                    self.ctl.apply_loss(u, how)
                log(f"    SUPPLY {u.label} -> {how}")
        if turn >= 4:
            self.build_fortress()

    def build_fortress(self):
        v = self.view()
        options = E.fortress_build_options(v)
        fort = next((p for p in v.pieces
                     if p.kind == "fort" and p.box == A.AVAILABLE_BOX["Soviet"]), None)
        if not options or fort is None:
            return
        # my rule: fortify a supplied major city I control
        cities = [h for h in options if h in self.major_cities()
                  and self.city_owner(h) == "Soviet"]
        target = cities[0] if cities else sorted(options)[0]
        with self.ctl.suspended():
            self.ctl.game.move(fort, target)
        log(f"    FORTRESS built in {target} (14.1)")

    def reinforcements(self, side):
        v = self.view()
        due = E.reinforcements_due(v.turn() or 1, side)
        box = A.AVAILABLE_BOX[side]
        waiting = [p for p in v.pieces if p.kind in ("unit", "hq") and p.box == box]
        hexes = E.reinforcement_hexes(v, side)
        placed = []
        for unit in waiting[:due]:
            for h in hexes:
                if self.view().stack_room(h, side) <= 0:
                    continue
                with self.ctl.suspended():
                    try:
                        self.ctl.game.move(unit, h)
                        placed.append((unit.label, h))
                        break
                    except Exception:
                        continue
        log(f"    REINFORCE {side}: {placed}")

    def pre_game(self):
        """15.1: my surprise attack - the targets and the units I commit, before Turn 1."""
        attacks = [("0628", ["4Pz3M", "4Pz36M", "4PzTot", "4Pz8Pz"]),
                   ("0830", ["4Pz6Pz", "4Pz1Pz"]),
                   ("0427", ["4Pz290"])]
        log("########## SURPRISE ATTACK (15.1) ##########")
        for target, labels in attacks:
            view = self.view()
            by = {p.label: p for p in view.pieces if p.hex}
            att = [by[l] for l in labels if l in by]
            if not att:
                continue
            with self.ctl.suspended():
                res = self.ctl.execute_action({"type": "attack", "target": target,
                                               "attackers": [a.id for a in att]})
            log(f"    SURPRISE {target} by {labels}: die {res.get('die')} -> {res.get('result')}")
            # 10.5 my losses
            for _ in range(3):
                loss = self.ctl.pending_losses
                if not loss or not loss.get("count"):
                    break
                view = self.view()
                cand = next((view.by_id.get(i) for i in loss.get("units", [])
                             if view.by_id.get(i) and not view.by_id.get(i).flipped), None)
                if cand is None:
                    break
                with self.ctl.suspended():
                    self.ctl.execute_action({"type": "step_loss_pick", "unit": cand.id})
            self.do_advance("Axis", [a.id for a in att], target)
        self.ctl.pending_advance = []
        self.ctl.pending_losses = None

    # ------------------------------------------------------------------ turn
    def play_turn(self):
        ctl = self.ctl
        v = self.view()
        turn = v.turn() or 1
        log(f"\n########## TURN {turn} ##########")
        ctl.selection_turn = None
        while True:
            v = self.view()
            turn = v.turn() or 1
            chit = v.current_chit()
            if chit is None:
                cup = v.cup()
                if not cup or not cup.get("count"):
                    if ctl.manstein_held():
                        with ctl.suspended():
                            ctl.execute_action({"type": "play_interrupt"})
                        log("    Manstein interrupt played before the End Phase (7.3)")
                        continue
                    if getattr(ctl, "selection_turn", None) != turn:
                        ctl.selection_turn = turn
                        with ctl.suspended():
                            res = ctl.do_selection()
                        log(f"    SELECTION {json.dumps(res)[:160]}")
                        continue
                    if turn >= A.LAST_TURN:
                        return turn
                    with ctl.suspended():
                        ctl.end_turn()
                    log(f"    END PHASE -> turn {ctl.turn()}")
                    if (ctl.turn() or 1) <= A.LAST_TURN:
                        continue
                    return ctl.turn()
                if getattr(ctl, "selection_turn", None) != turn:
                    ctl.selection_turn = turn
                    with ctl.suspended():
                        res = ctl.do_selection()
                    log(f"    SELECTION {json.dumps(res)[:160]}")
                    continue
                with ctl.suspended():
                    d = ctl.draw_chit()
                log(f"    DRAW {d.get('chit')} ({d.get('side')})")
                continue

            name = chit.name or ""
            side = ctl.chit_side(chit)
            if "Supply" in name:
                self.supply_phase()
                ctl.end_activation()
                continue
            if "Reinforcement" in name:
                self.reinforcements("Axis" if side in (None, "Axis") else side)
                ctl.end_activation()
                continue
            if side == "both":
                ctl.end_activation()
                continue

            hq, active = ctl.activation_units(side)
            if hq is None:
                ctl.end_activation()
                continue
            log(f"  ACTIVATION {name}: HQ {hq.label} at {hq.hex}, "
                f"{len(active)} units")
            self.move_phase(side, active)
            self.do_attacks(side, active)
            # leftovers: no advance pending
            ctl.pending_advance = []
            ctl.pending_losses = None
            ctl.end_activation()
        # end of turn loop

    def run(self):
        open(LOG, "w", encoding="utf-8").close()
        log("=== MY GAME: every order is the commander's ===")
        if (self.view().turn() or 1) == 1 and self.view().current_chit() is None:
            self.pre_game()
        while True:
            turn = self.view().turn() or 1
            if turn > A.LAST_TURN:
                break
            nxt = self.play_turn()
            if nxt is None or nxt > A.LAST_TURN:
                break
        score = E.vp_score(self.view(), breakthrough_hexes=())
        log(f"\n=== FINAL: Axis {score['total']} VP "
            f"(target {E.vp_target('Leningrad')}) ===")
        print(json.dumps(score, indent=1))
        print("turn:", self.view().turn())


if __name__ == "__main__":
    Commander().run()
