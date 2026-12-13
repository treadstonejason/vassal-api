"""
ava_control.py - the AI sidecar and turn controller for A Victory Awaits (Leningrad).

It drives the live VASSAL module through the bridge, keeps the sequence of play (5.0), offers
the legal actions from ava_actions, executes an action for either side, and lets a human and the
AI take turns chit by chit.

    python ava_control.py --ai Axis              # you play Soviet, the AI plays Axis
    python ava_control.py --ai Soviet --port 8770
    python ava_control.py --ai both              # AI vs AI, useful to watch

Then open http://127.0.0.1:8770/ for the control panel:

    [AI ON/OFF] [Draw chit / Next] [AI takes its activation] [End turn] [Show my options]

Endpoints (JSON):
    GET  /state                 phase, turn, current chit, whose decision it is
    GET  /options?side=Axis     the legal actions for that side right now
    POST /act                   {"action": {...}} execute a human action (validated)
    POST /next                  advance the sequence (draw chit / end activation / end turn)
    POST /ai/step               let the AI take one action
    POST /ai/activation         let the AI play out the whole current activation
    POST /ai/toggle             {"side": "Axis", "on": true}

Rules of engagement (from the rulebook, not invented here):
  * 4.0(2) the Soviet sets up first
  * 15.1 the Axis surprise attack happens before turn 1, combat only, rivers ignored
  * 5.0   draw a chit, its owner acts, repeat, then the End Phase advances the turn
  * 18.1  Leningrad: 54 VP, ends after the Turn 9 Supply Check
"""
import argparse
import json
import os
import sys
import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_actions as AC          # noqa: E402
import ava_engine as E            # noqa: E402
import ava_leningrad as A         # noqa: E402
from ava_ai import DEFAULT_WEIGHTS, Policy   # noqa: E402

DISPLAY = A.DISPLAY
TURN_MARKER = "Turn Marker"


class Controller:
    def __init__(self, ai_sides, human_side=None, live=True):
        self.ai = set(ai_sides)                    # subset of {"Axis", "Soviet"}
        self.human = human_side
        self.live = live
        self.game = A.Leningrad()
        self.policy = Policy(DEFAULT_WEIGHTS)      # untrained heuristic, per instruction
        # live play: attacks are resolved by this controller (module die, then losses/retreats)
        self.policy.resolver = lambda view, attackers, target: self.execute_attack(
            view, [u.id for u in attackers], target)
        self.surprise_done = False
        self.log = []
        self.guard = True
        self._suspend = 0          # controller-driven moves are not 'drags'
        self.moved = set()          # own registry: units that moved this activation
        self.attacked = set()       # own registry: units that attacked this activation
        self.attacked_hexes = set()      # 10.1: a hex may be attacked once per combat segment
        self.attacked_unit_ids = set()   # 10.1: a unit may attack one hex per segment
        self.just_retreated = set()      # 10.3: these units do not defend again this segment
        self.pending_advance = []        # 10.7: advance offered after a combat
        self.pending_losses = None       # 10.5: step losses the owning player must place
        self.setup_state = 0
        self.held_axis = False       # 6.3: Manstein selected but held in hand
        self.manstein_used = False
        self.config_path = os.path.join(HERE, "control_config.json")
        try:
            with open(self.config_path, encoding="utf-8") as f:
                saved = json.load(f)
            self.human = saved.get("human", self.human)
            self.ai = set(saved.get("ai", self.ai))
        except Exception:
            pass

    # ---------------------------------------------------------------- who plays what
    def configure(self, human_side=None, ai_sides=None):
        """Pick the human's side; the AI takes the other by default (or both if Solo)."""
        if human_side in ("Axis", "Soviet", "Solo"):
            self.human = human_side
            if ai_sides is None:
                self.ai = set() if human_side == "Solo" else {"Axis", "Soviet"} - {human_side}
        if ai_sides is not None:
            self.ai = set(ai_sides)
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump({"human": self.human, "ai": sorted(self.ai)}, f)
        except Exception:
            pass
        r = self.ensure_game()
        self.say(f"configured: human={self.human}, ai={sorted(self.ai)}")
        return {"ok": True, "state": r}

    def ensure_game(self):
        """
        One VASSAL window can only move pieces of its own seat. For hotseat play the controller
        therefore runs the window as Solo and keeps track of which side the human commands; the
        AI plays the other side through the same window. Strict two-seat play (a second window
        seated as the AI side) is what the in-module buttons and the plugin enforcement are for.
        """
        info = self.info()
        human = self.human if self.human in ("Axis", "Soviet") else "Solo"
        if not info.get("gameStarted"):
            self.game.b.new_game(boards={"Maps": "Leningrad"}, side="Solo")
            self.game = A.Leningrad()
            self.policy.resolver = lambda view, attackers, target: self.execute_attack(
                view, [u.id for u in attackers], target)
            self.human = human
            self.say(f"Leningrad game started (Solo seat so the AI can move its side); you are {human}")
        elif info.get("mySide") not in ("Solo", None):
            self.game.b.claim_side("Solo")
            self.human = human
            self.say(f"re-seated as Solo; you are {human}")
        else:
            self.human = human
        self.ai = set() if human == "Solo" else {"Axis", "Soviet"} - {human}
        return self.state()

    # ---------------------------------------------------------------- move guard
    def start_guard(self):
        """Watch the board and revert illegal hand-dragged moves (the plugin cannot block a
        drag yet, so the guard reverts it immediately and says why in the chat)."""
        if getattr(self, "_guard_started", False):
            return
        self._guard_started = True
        self.last_positions = self._positions()
        threading.Thread(target=self._guard_loop, daemon=True).start()

    def _positions(self):
        try:
            v = self.view()
        except Exception:
            return {}
        return {p.id: p.hex for p in v.pieces if p.hex}

    def _guard_loop(self):
        while True:
            try:
                if getattr(self, "guard", True):
                    self._check_drag()
            except Exception:
                pass
            time.sleep(1.0)

    def _revert(self, piece_id, hexname):
        try:
            self.game.b.move(piece_id, location=hexname, map=A.MAP, board=A.BOARD)
            return True
        except Exception as exc:
            self.say(f"guard: could not revert {piece_id}: {exc}")
            return False

    class _Suspended:
        def __init__(self, ctl):
            self.ctl = ctl

        def __enter__(self):
            self.ctl._suspend += 1
            return self.ctl

        def __exit__(self, *exc):
            self.ctl._suspend -= 1
            return False

    def suspended(self):
        return Controller._Suspended(self)

    def _check_drag(self):
        now = self._positions()
        prev = getattr(self, "last_positions", {})
        if not prev:
            self.last_positions = now
            return
        view = self.view()
        chit = self.current_chit()
        whose = self.side_to_act()
        for pid, dst in now.items():
            src = prev.get(pid)
            if src is None or src == dst:
                continue
            piece = view.by_id.get(pid)
            if piece is None or piece.kind not in ("unit", "hq"):
                continue
            if self.human not in ("Axis", "Soviet") or piece.side != self.human:
                continue
            # (a) you may only move your pieces during your own activation (8.1)
            if getattr(self, "_suspend", 0) > 0:
                return
            # 2.1: no Soviet unit may cross the red start line, by any means - including a drag
            if piece.side == "Soviet" and src and dst:
                try:
                    crossed = E._start_line(self.view().game.hexmap, src, dst)
                except Exception:
                    crossed = False
                if crossed:
                    if self._revert(pid, src):
                        self.say(f"2.1: {piece.label} may not cross the red start line - reverted")
                    continue
            if not getattr(self, "setup_done", False):
                # 4.0: during the Setup phase pieces are placed by the players - the guard has
                # nothing to enforce and must not fight the deployment (only 2.1 still applies)
                continue
            if chit is None:
                # 5.0: units only move during their own activation; outside one, nothing moves
                if self._revert(pid, src):
                    self.say(f"guard: reverted {piece.label} {src} -> {dst} "
                             f"(units may only move in their own activation, 9.0)")
                continue
            if whose not in (self.human, "both"):
                if self._revert(pid, src):
                    self.say(f"guard: reverted {piece.label} {src} -> {dst} (not your activation, 8.1)")
            else:
                # your own activation: that drag was legal, so it enters our registry
                if pid not in self.moved:
                    self.moved.add(pid)
        # (b) stacking 3.1 - never more than two, never both sides
        view = self.view()
        for h in list({p.hex for p in view.pieces if p.hex and p.kind in ("unit", "hq")}):
            at = view.at(h)
            if len(at) <= A.STACK_LIMIT and len({p.side for p in at}) <= 1:
                continue
            victim = next((p for p in at if p.side == self.human and p.id in prev), None)
            if victim is not None and prev[victim.id] != h:
                if self._revert(victim.id, prev[victim.id]):
                    self.say(f"guard: stacking violation at {h} reverted ({victim.label}, 3.1)")
        self.last_positions = self._positions()

    # ---------------------------------------------------------------- in-module buttons

    def poll_buttons(self):
        """The module's toolbar buttons push commands into /api/ai/command; act on them."""
        while True:
            try:
                r = self.game.b._get("/ai/command")
                cmd = (r or {}).get("command")
                if cmd:
                    self.dispatch_button(cmd)
            except Exception:
                pass
            time.sleep(1.0)

    def dispatch_button(self, cmd):
        cmd = str(cmd).upper()
        if cmd == "AI_ACT":
            self.ai_step()
        elif cmd == "NEXT":
            self.next_step()
        elif cmd == "END_TURN":
            self.end_turn()
        elif cmd == "OPTIONS":
            side = self.human if self.human in ("Axis", "Soviet") else (self.side_to_act() or "Soviet")
            opts = self.legal_options(side)
            lines = [f"legal options for {side}: {len(opts)}"]
            for a in opts[:14]:
                bits = [a["type"]]
                for k in ("label", "to", "target", "column", "mp"):
                    if k in a:
                        bits.append(f"{k}={a[k]}")
                lines.append("  " + ", ".join(bits))
            for line in lines:
                self.say(line)
        elif cmd == "SETUP":
            self.do_setup()
        elif cmd == "I_AXIS":
            self.configure("Axis")
        elif cmd == "I_SOVIET":
            self.configure("Soviet")
        elif cmd == "QUIT":
            self.say("quit requested from the module - stopping the AI sidecar")
            os._exit(0)

    # ---------------------------------------------------------------- helpers
    def say(self, text):
        self.log.append(text)
        try:
            with open(os.path.join(HERE, "ava_ai_sidecar.log"), "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:
            pass
        try:
            self.game.b.chat(text)
        except Exception:
            pass
        print(text, flush=True)

    def view(self):
        return self.game.view()

    def info(self):
        try:
            return self.game.b.info()
        except Exception:
            return {"gameStarted": False}

    def turn(self):
        return self.view().turn() or 1

    def current_chit(self):
        return self.view().current_chit()

    def chit_side(self, chit):
        if chit is None:
            return None
        if chit.side:
            return chit.side
        if chit.code == "Supply Check" or "Supply Check" in chit.name:
            return "both"
        return None

    def side_to_act(self):
        """Whose decision is it right now?"""
        if not self.info().get("gameStarted"):
            return None
        chit = self.current_chit()
        if chit is None:
            return "draw"
        if self.chit_side(chit) == "both" or "Supply" in chit.name:
            return "both"
        return self.chit_side(chit)

    def state(self):
        v = self.view() if self.info().get("gameStarted") else None
        chit = self.current_chit() if v else None
        return {
            "gameStarted": self.info().get("gameStarted"),
            "turn": self.turn() if v else None,
            "currentChit": (chit.name if chit else None),
            "currentChitSide": self.chit_side(chit) if chit else None,
            "nextDecision": self.side_to_act(),
            "aiSides": sorted(self.ai),
            "humanSide": self.human,
            "cup": (v.cup()["count"] if v and v.cup() else 0),
            "surpriseDone": self.surprise_done,
            "guard": getattr(self, "guard", True),
            "ruleset": E.rules_version(),
        }

    # ---------------------------------------------------------------- sequence of play
    def draw_chit(self):
        """5.0(2): draw the top chit of the cup."""
        if self.current_chit() is not None:
            return {"ok": False, "error": "a chit is already drawn - end that activation first"}
        cid = self.game.draw_chit()
        if cid is None:
            return {"ok": False, "error": "the cup is empty - end the turn"}
        self.reset_registry()
        v = self.view()
        chit = v.by_id.get(cid)
        self.say(f"chit drawn: {chit.name if chit else cid}")
        return {"ok": True, "chit": chit.name if chit else cid, "side": self.chit_side(chit)}

    def end_activation(self):
        """7.1(4): the used chit goes face up to its used box."""
        chit = self.current_chit()
        if chit is None:
            return {"ok": False, "error": "no current chit"}
        if "Manstein" in ((chit.code or "") + " " + chit.name):
            self.game.finish_chit(chit, "Axis")
            self.held_axis = False
            self.reset_registry()
            self.say("7.3: Manstein chit placed in the Used Axis Chits")
            return {"ok": True, "finished": chit.name}
        side = self.chit_side(chit) or self.human or "Soviet"
        if side == "both":
            self.game.finish_chit(chit, "Soviet")
        else:
            self.game.finish_chit(chit, side)
        self.just_retreated = set()
        self.reset_registry()
        return {"ok": True, "finished": chit.name}

    def end_turn(self):
        """5.0(5): advance the turn marker one space."""
        v = self.view()
        marker = next((p for p in v.pieces if p.kind == "turn"), None)
        if marker is None:
            return {"ok": False, "error": "no turn marker found"}
        turn = self.turn()
        if turn >= A.LAST_TURN:
            return {"ok": False, "error": "turn 9 is the last turn"}
        y = A.TURN_MARKER_Y0 + turn * A.TURN_ROW_HEIGHT
        self.game.b.move(marker.id, map=DISPLAY, x=marker.raw["x"], y=y)
        self.say(f"--- turn {turn + 1} ---")
        return {"ok": True, "turn": turn + 1}

    def available_chits(self, side):
        """Every chit of this side that is not already in the cup, drawn or used. In the module
        most chits sit loose on the Leningrad Display, only the reinforcement chits start in a
        box, so filtering by box alone found nothing."""
        v = self.view()
        skip = {A.CUP, A.CURRENT_CHIT, A.USED_CHITS.get(side)}
        return [c for c in v.chits() if c.side == side and c.box not in skip]

    def allowed_codes(self, side, turn):
        if side == "Axis":
            codes = ["4PzG", "16A", "18A", "Manstein"]
            if turn >= 4:
                codes.append("Axis Reinforcement")
        else:
            codes = ["8A", "11A"]
            if turn >= 2:
                codes.append("27A")
            if turn >= 3:
                codes.append("23A")
            if turn >= 4:
                codes.append("Sov Reinforcement")
                codes += ["34A", "3SA", "52A", "54A"]
        return codes

    def recycle_used_chits(self):
        """7.1: drawn chits cannot be used again until next turn's Selection Phase."""
        for side in ("Axis", "Soviet"):
            used = [c for c in self.view().chits()
                    if c.side == side and c.box == A.USED_CHITS.get(side)]
            for c in used:
                try:
                    self.game.b.move(c.id, map=A.ACTIVATIONS, location=A.CHIT_POOL[side])
                except Exception:
                    pass

    def do_selection(self):
        """6.2: each side puts the turn-track number of chits into the cup."""
        turn = self.turn()
        self.recycle_used_chits()
        placed = {}
        for side in ("Axis", "Soviet"):
            limit = A.TURN_TRACK[turn]["ger"] if side == "Axis" else A.TURN_TRACK[turn]["su"]
            haves = {c.code: c for c in self.available_chits(side)}
            order = [c for c in self.allowed_codes(side, turn) if c in haves]
            mandatory = [c for c in order if c.endswith("Reinforcement")][:1]
            rest = [c for c in order if c not in mandatory]
            picks = list(mandatory)
            if side == "Soviet" and turn >= 4:
                armies = [c for c in rest if c in ("34A", "3SA", "52A", "54A")]
                if armies and len(picks) < limit:
                    picks.append(armies[0])
            for c in rest:
                if len(picks) >= limit:
                    break
                if c not in picks:
                    picks.append(c)
            if side == "Axis" and "Manstein" in haves and "Manstein" not in picks and len(picks) < limit:
                picks.append("Manstein")
            n = 0
            held = 0
            for code in picks[:limit]:
                chit = haves.get(code)
                if chit is None:
                    continue
                if code == "Manstein":
                    # 6.3: an interrupt chit is held in hand instead of the cup,
                    # but it still counts against the German total
                    try:
                        self.game.b.move(chit.id, map=A.ACTIVATIONS, location=A.CHIT_POOL["Axis"])
                        self.held_axis = True
                        held += 1
                        self.say("6.3: Manstein selected - held in hand, not placed in the cup")
                    except Exception as exc:
                        self.say(f"could not hold Manstein: {exc}")
                    continue
                try:
                    self.game.chit_to_cup(chit)
                    n += 1
                except Exception as exc:
                    self.say(f"could not place {code}: {exc}")
            placed[side] = {"cup": n, "held": held}
        # 6.2: "The Supply Check command chit is always placed in the cup."
        supply = next((c for c in self.view().chits() if "Supply" in ((c.code or "") + " " + (c.name or ""))), None)
        if supply is not None and supply.box not in (A.CUP, A.CURRENT_CHIT):
            try:
                self.game.chit_to_cup(supply)
                self.say("6.2: Supply Check chit placed in the cup")
            except Exception as exc:
                self.say(f"could not place Supply Check: {exc}")
        cup = self.view().cup()
        self.say(f"selection (6.2): Axis {placed['Axis']}, Soviet {placed['Soviet']}, cup {cup['count'] if cup else 0}")
        return {"ok": True, "selection": placed, "cup": cup["count"] if cup else 0}

    def next_step(self):
        """Deploy (Soviet first), run the surprise attack, draw, or end an activation."""
        if not self.info().get("gameStarted"):
            return {"ok": False, "error": "no game open"}
        if getattr(self, "game_over", False):
            score = E.vp_score(self.view())
            return {"ok": True, "gameOver": True, "vp": score,
                    "note": "the game is over - see the chat log"}
        if not getattr(self, "setup_done", False):
            if self.setup_needed():
                return self.do_setup()
            self.setup_done = True          # already deployed: do not ask again after a restart
        turn = self.turn()
        if turn == 1 and not self.surprise_done:
            if "Axis" in self.ai:
                return self.run_surprise_attack()
            if not getattr(self, "surprise_prompted", False):
                self.surprise_prompted = True
                hints = {}
                for a in self.surprise_attack_options():
                    for h in (a.get("hexes") or []):
                        hints[h] = hints.get(h, 0) + 1
                listing = ", ".join(f"{h} ({n})" for h, n in sorted(hints.items())) if hints else "none"
                self.say("15.1: only Panzergruppe (4PzG) units may attack - right-click a Panzer "
                         "stack to pick its target yourself, OR press Next once more and the app "
                         f"will resolve the remaining surprise attacks for you. Attack hexes: {listing}")
                return {"ok": True, "surpriseAttack": "yours", "rule": "15.1",
                        "note": "right-click a Panzer stack to choose targets; press Next to auto-resolve the rest"}
            # Next here means: finish the surprise attack now (15.1), never skip it
            return self.run_surprise_attack()
        if self.current_chit() is not None:
            chit_now = self.current_chit()
            name_now = chit_now.name or ""
            if "Supply" in name_now:
                # 11.0: the Supply Check chit checks supply for BOTH players - and from turn 4
                # the Soviets may build one fortress step (14.1). This must happen when the chit
                # is resolved, not only when a script asks for it.
                applied = self.run_supply()
                self.say(f"11.0 supply check: {applied}")
                finished = self.end_activation()
                if self.turn() >= A.LAST_TURN:
                    score = E.vp_score(self.view())
                    winner = "AXIS WINS" if score["total"] >= E.vp_target("Leningrad") else "SOVIET WINS"
                    self.game_over = True
                    self.say(f"=== GAME OVER: Axis {score['total']} VP vs target "
                             f"{E.vp_target('Leningrad')} -> {winner} ===")
                    return {"ok": True, "supply": applied, "gameOver": True,
                            "victory": winner, "vp": score}
                return {"ok": True, "supply": applied, "finished": finished}
            return self.end_activation()
        cup = self.view().cup()
        if not cup or not cup.get("count"):
            if self.manstein_held():
                return self.execute_action({"type": "play_interrupt"})
            if getattr(self, "selection_turn", None) != turn:
                self.selection_turn = turn
                return self.do_selection()
            return {"ok": False, "error": "cup is empty - end the turn"}
        return self.draw_chit()

    # ---------------------------------------------------------------- 4.0 deployment
    def deploy_side(self, side, scenario="Leningrad"):
        with self.suspended():
            return self._deploy_side(side, scenario)

    def _deploy_side(self, side, scenario="Leningrad"):
        """4.0(2): put one side's units into their deployment zones. The module sets every
        formation up piled on its HQ hex and expects the players to spread them out."""
        dep = E.Deployment()
        v = self.view()
        units = [u for u in v.units(None, "map", kinds=("unit", "hq")) if u.side == side]
        if not units:
            return {"ok": True, "side": side, "moved": 0}
        vars = [E.UnitVar(u.id, u.name, u.side, u.kind, u.hex,
                          E.formation_of(u.name, u.side, u.hex, dep.zones), u) for u in units]
        plan = dep.solve(vars)
        moved = 0
        for uid, hexname in plan.items():
            v2 = self.view()
            piece = v2.by_id.get(uid)
            if piece is None or piece.hex == hexname:
                continue
            try:
                self.game.b.move(piece.id, location=hexname, map=A.MAP, board=A.BOARD)
                moved += 1
            except Exception as exc:
                self.say(f"deploy {piece.label} -> {hexname} failed: {exc}")
        self.say(f"setup (4.0 #2): {side} deployed, {moved} units placed")
        return {"ok": True, "side": side, "moved": moved, "rule": "4.0(2)"}

    def setup_needed(self):
        """
        Only run the deployment phase if a side still sits in its setup piles. The module sets
        every formation down stacked on its HQ hex; after deployment no hex may hold more than
        the stacking limit (3.1), so a pile is the signal that setup has not happened.
        """
        v = self.view()
        for side in ("Axis", "Soviet"):
            counts = {}
            for u in v.units(side, "map", kinds=("unit", "hq")):
                counts[u.hex] = counts.get(u.hex, 0) + 1
            if any(n > A.STACK_LIMIT for n in counts.values()):
                return True
        return False

    def do_setup(self):
        """
        4.0(2): the Soviet sets up first, then the Axis. The AI only places its OWN units;
        the human's setup is not automated - you place your side in VASSAL and press Next.
        """
        order = ["Soviet", "Axis"]
        i = getattr(self, "setup_state", 0)
        if i >= len(order):
            self.setup_done = True
            return {"ok": True, "setupDone": True, "rule": "4.0(2)"}
        side = order[i]
        self.setup_state = i + 1
        note = {"rule": "4.0(2) Soviet sets up first",
                "progress": f"{self.setup_state}/2"}
        if side in self.ai:
            out = self.deploy_side(side)
            out["rule"] = "4.0(2)"
            if self.setup_state >= len(order):
                self.setup_done = True
            return {"ok": True, "deployed": out, "progress": f"{self.setup_state}/2",
                    "rule": "4.0(2) Soviet sets up first"}
        self.say(f"setup (4.0 #2): {side} is YOUR side - place your units in VASSAL, then press Next")
        if self.setup_state >= len(order):
            self.setup_done = True
        note.update({"awaiting": side, "deployYourself": True})
        return note

    # ---------------------------------------------------------------- 15.1 surprise attack
    def run_surprise_attack(self):
        v = self.view()
        sa = E.surprise_attack(v)
        performed = 0
        for code, data in sa.items():
            for target in data["targets"]:
                view = self.view()
                attackers = [u for u in data["units"] if u.hex
                             and target in view.game.hexmap.neighbours(u.hex)
                             and view.by_id.get(u.id)]
                if not attackers:
                    continue
                self.execute_attack(view, [u.id for u in attackers], target, ignore_rivers=True)
                performed += 1
        self.surprise_done = True
        self.say(f"--- surprise attack (15.1): {performed} combats, no movement segment ---")
        return {"ok": True, "combats": performed}

    # ---------------------------------------------------------------- action execution
    def _advance_candidates(self, unit, dest):
        """10.7: hexes a mechanized unit may enter as its second advance hex."""
        hm = self.view().game.hexmap
        out = []
        for n in hm.neighbours(dest):
            if n not in hm.pos or hm.is_water(n):
                continue
            try:
                river = E._river(hm, dest, n)
                bridged = bool(E._road(hm, dest, n) or E._rail(hm, dest, n))
            except Exception:
                river, bridged = "", True
            if river == "major" and not bridged:
                continue
            if self.view().stack_room(n, unit.side) <= 0:
                continue
            out.append(n)
        return out

    def execute_attack(self, view, attacker_ids, target, ignore_rivers=False):
        with self.suspended():
            return self._execute_attack(view, attacker_ids, target, ignore_rivers)

    def _execute_attack(self, view, attacker_ids, target, ignore_rivers=False):
        """Resolve one attack on the live game with the full combat rules (10.1-10.7)."""
        attackers = [view.by_id[i] for i in attacker_ids if i in view.by_id]
        if not attackers:
            return {"ok": False, "error": "no attackers"}
        if target in self.attacked_hexes:
            return {"ok": False, "error": f"{target} was already attacked this combat segment (10.1)"}
        spent = [a for a in attackers if a.id in self.attacked_unit_ids]
        if spent:
            return {"ok": False, "error": "already attacked this segment: "
                                          + ", ".join(a.label for a in spent) + " (10.1)"}
        combat = E.plan_combat(view, attackers, target, ignore_rivers=ignore_rivers,
                               excluded_from_defense=self.just_retreated)
        if combat.cancelled:
            return {"ok": False, "error": "attack cancelled below 1:1 (10.3(4))"}
        die = self.game.roll()
        result, def_steps, def_retreat = E.resolve_combat(combat, die)
        self.say(f"combat {target}: {combat.attack_total:g} vs {combat.defense_total} "
                 f"on {combat.column_name}, die {die} -> {result}")
        self.attacked_hexes.add(target)
        self.attacked_unit_ids.update(a.id for a in attackers)

        defenders = [d for d in combat.defenders if d.hex]
        defender_side = defenders[0].side if defenders else (
            "Soviet" if self.human == "Axis" else "Axis")

        # 14.2: fortress steps absorb combat losses before the defenders do
        if def_steps:
            fort = next((p for p in view.at(target) if p.kind == "fort"), None)
            if fort is not None:
                try:
                    fsteps = int(E.fortress_steps(self.view(), target))
                except Exception:
                    fsteps = 1 if not getattr(fort, "flipped", False) else 0
                absorbed = min(def_steps, max(0, fsteps))
                for i in range(absorbed):
                    try:
                        if i == 0 and not getattr(fort, "flipped", False):
                            self.game.flip(fort)
                        elif getattr(fort, "flipped", False):
                            self.game.to_available(fort)
                        else:
                            self.game.eliminate(fort)
                    except Exception as exc:
                        self.say(f"14.2: fortress step failed: {exc}")
                def_steps -= absorbed
                if absorbed:
                    self.say(f"14.2: fortress in {target} absorbs {absorbed} step loss(es)")

        # 10.5: the owning player decides how to take step losses
        if def_steps:
            if defender_side == self.human:
                self.pending_losses = {"hex": target, "side": defender_side,
                                       "count": def_steps,
                                       "units": [d.id for d in defenders]}
                self.say(f"10.5: you must take {def_steps} step loss(es) in {target}. Right-click "
                         f"one of your units there and choose 'Take step loss' - flip a full unit "
                         f"or eliminate a reduced one.")
            else:
                for how, u in E.step_loss_plan(view, defenders, def_steps):
                    self.apply_loss(u, how)

        # 10.6: retreats, including the EZOC step loss
        if def_retreat:
            for d in list(defenders):
                if not d.hex:
                    continue
                rp = E.retreat_plan(self.view(), d, def_retreat)
                if rp["step_losses"]:
                    for how, u in E.step_loss_plan(self.view(), [d], rp["step_losses"]):
                        self.apply_loss(u, how)
                    self.say(f"10.6(4): {d.label} takes a step loss for retreating through an EZOC")
                if rp["eliminated"] or not d.hex:
                    self.apply_loss(d, "eliminate")
                    self.say(f"  {d.label} destroyed in the retreat")
                else:
                    self.game.move(d, rp["path"][-1])
                    self.just_retreated.add(d.id)
                    self.say(f"  {d.label} retreats to {rp['path'][-1]}")

        atk = E.attacker_losses(result)
        if atk:
            attacker_side = attackers[0].side if attackers else self.human
            alive = [a for a in attackers if a.hex]
            if attacker_side == self.human and alive:
                self.pending_losses = {"side": attacker_side, "count": atk, "hex": None,
                                       "units": [a.id for a in alive]}
                self.say(f"10.5: your attack cost {atk} step loss(es). Right-click one of the "
                         f"attacking units and choose 'Take step loss'.")
            else:
                for how, u in E.step_loss_plan(view, alive, atk):
                    self.apply_loss(u, how)

        # 10.7: advance after combat if the defending hex is vacated
        vacated = not [p for p in self.view().at(target) if p.kind in ("unit", "hq", "fort")]
        if vacated:
            pend = []
            for a in attackers:
                if not a.hex:
                    continue
                limit = E.max_advance(self.view().game.hexmap, a, a.hex, target)
                pend.append({"unit": a.id, "label": a.label, "to": target,
                             "extra": max(0, limit - 1)})
            if pend:
                # keep every combat's offer; the segment ends with one flat list
                self.pending_advance.extend(pend)
                names = ", ".join(p["label"] for p in pend)
                self.say(f"10.7: {target} is empty - you may advance ({names}). Right-click an "
                         f"attacking unit and choose 'Advance into {target}'.")
        return {"ok": True, "result": result, "die": die,
                "defSteps": def_steps, "defRetreat": def_retreat}

    def apply_loss(self, unit, how):
        """10.5/10.8: flip, or send the unit to the right box. The module's menu command can be
        disabled (e.g. a unit in an EZOC), so fall back to moving the counter into the box."""
        try:
            if how == "flip" and (not unit.stats or unit.stats.get("has_reduced_side", True)):
                self.game.flip(unit)
                return
            destination = E.broken_unit_goes_to(unit)
            try:
                if destination == "available":
                    self.game.to_available(unit)
                else:
                    self.game.eliminate(unit)
            except Exception:
                box = A.ELIMINATED_BOX if destination == "eliminated" else A.AVAILABLE_BOX[unit.side]
                self.game.b.move(unit.id, map=A.DISPLAY, location=box)
                self.say(f"  {unit.label} placed in {box} (10.8)")
        except Exception as exc:
            self.say(f"  loss on {unit.label} failed: {exc}")

    def execute_action(self, action):
        with self.suspended():
            return self._execute_action(action)

    def _execute_action(self, action):
        """Carry out one action dict from ava_actions on the live game."""
        kind = action.get("type")
        v = self.view()
        if kind in ("stay", "no_attack", "end_selection", "end_supply", "skip_reinforcements"):
            return {"ok": True, "noop": kind}
        if kind == "play_interrupt":
            man = None
            for c in v.chits():
                name = (c.code or "") + " " + (c.name or "")
                if "Manstein" in name:
                    man = c
                    break
            if man is None:
                return {"ok": False, "error": "Manstein chit not found"}
            drawn = self.current_chit()
            if drawn is not None:
                self.game.chit_to_cup(drawn)          # 7.3: the drawn chit returns to the cup
                self.say(f"7.3: {drawn.name} returned to the cup")
            self.game.b.move(man.id, map=A.ACTIVATIONS, location=A.CURRENT_CHIT)
            self.held_axis = False
            self.reset_registry()
            self.say("7.3: playing Manstein - activate the German 4PzG HQ")
            return {"ok": True, "interrupt": "Manstein", "activating": "4PzG"}
        if kind == "select_chit":
            chit = next((c for c in v.chits() if c.name == action["chit"] or c.code == action["chit"]), None)
            if chit is None:
                return {"ok": False, "error": "chit not found"}
            self.game.chit_to_cup(chit)
            return {"ok": True}
        if kind == "move":
            unit = v.by_id.get(action["unit"])
            if unit is None:
                return {"ok": False, "error": "unit not found"}
            if unit.id in self.moved or unit.id in self.attacked:
                return {"ok": False, "error": f"{unit.label} already acted in this activation (own registry)"}
            legal = {a["to"] for a in AC.movement_actions(v, unit) if a["type"] == "move"}
            if action["to"] not in legal:
                return {"ok": False, "error": f"{action['to']} is not a legal destination (9.2/9.3)"}
            self.game.move(unit, action["to"])
            self.moved.add(unit.id)
            return {"ok": True}
        if kind == "attack":
            if all(i in self.attacked for i in action["attackers"]):
                return {"ok": False, "error": "those units already attacked (own registry)"}
            r = self.execute_attack(v, action["attackers"], action["target"],
                                    ignore_rivers=bool(action.get("surprise")))
            if r.get("ok"):
                self.attacked.update(action["attackers"])
            return r
        if kind in ("advance", "advance_pick"):
            pend = None
            if action.get("unit"):
                pend = next((p for p in self.pending_advance if p["unit"] == action["unit"]), None)
            if pend is None and action.get("name"):
                u = self._unit_mark(action.get("name"), action.get("map") or "Maps",
                                    action.get("x"), action.get("y"))
                if u is not None:
                    pend = next((p for p in self.pending_advance if p["unit"] == u.id), None)
            if pend is None:
                return {"ok": False, "error": "no advance is pending for that unit (10.7)"}
            unit = v.by_id.get(pend["unit"])
            if unit is None or not unit.hex:
                return {"ok": False, "error": "that unit cannot advance"}
            dest = action.get("to") or pend.get("to")
            if pend.get("stage") == 2:
                if dest not in (pend.get("candidates") or []):
                    return {"ok": False, "error": f"{dest} is not a legal second advance hex"}
            elif dest != pend.get("to"):
                return {"ok": False, "error": f"the first advance hex must be {pend.get('to')}"}
            if unit.side == "Soviet":
                try:
                    if E._start_line(self.view().game.hexmap, unit.hex, dest):
                        return {"ok": False,
                                "error": "2.1: a Soviet unit may not cross the red start line"}
                except Exception:
                    pass
            if self.view().stack_room(dest, unit.side) <= 0:
                return {"ok": False, "error": f"{dest} is full for an advance (3.1)"}
            self.game.move(unit, dest)
            self.moved.add(unit.id)
            self.pending_advance = [p for p in self.pending_advance if p["unit"] != unit.id]
            self.say(f"10.7: {unit.label} advances into {dest}")
            # mechanized may enter one further hex unless the first hex capped it
            if pend.get("stage") != 2 and pend.get("extra"):
                cands = self._advance_candidates(unit, dest)
                if cands:
                    self.pending_advance.append({"unit": unit.id, "label": unit.label,
                                                 "to": None, "stage": 2, "candidates": cands})
                    self.say(f"10.7: mechanized - {unit.label} may advance one more hex: "
                             + ", ".join(sorted(cands)))
            return {"ok": True, "advanced": dest,
                    "second": [p.get("candidates") for p in self.pending_advance
                               if p["unit"] == unit.id]}
        if kind == "step_loss_pick":
            loss = self.pending_losses
            if not loss or not loss.get("count"):
                return {"ok": False, "error": "no step losses are pending (10.5)"}
            unit = None
            if action.get("unit"):
                unit = v.by_id.get(action["unit"])
            elif action.get("name"):
                unit = self._unit_mark(action.get("name"), action.get("map") or "Maps",
                                       action.get("x"), action.get("y"))
            if unit is None:
                return {"ok": False, "error": "that unit is not on the board"}
            if loss.get("units") and unit.id not in loss["units"]:
                return {"ok": False, "error": f"{unit.label} is not taking these losses"}
            if loss.get("hex") and unit.hex != loss["hex"]:
                return {"ok": False, "error": f"that unit is not in {loss['hex']}"}
            effect = "eliminate" if unit.flipped else "flip"
            self.apply_loss(unit, effect)
            loss["count"] -= 1
            if loss["count"] <= 0:
                self.pending_losses = None
                self.say("10.5: step losses taken")
            else:
                self.say(f"10.5: {unit.label} took a step loss - {loss['count']} still to place")
            return {"ok": True, "remaining": (self.pending_losses or {}).get("count", 0)}
        if kind == "end_activation":
            return self.end_activation()
        if kind == "step_loss":
            unit = v.by_id.get(action["unit"])
            if unit is None:
                return {"ok": False, "error": "unit not found"}
            self.apply_loss(unit, action.get("effect", "flip"))
            return {"ok": True}
        if kind == "place_reinforcement":
            unit = v.by_id.get(action["unit"])
            if unit is None:
                return {"ok": False, "error": "unit not found"}
            legal = set(E.reinforcement_hexes(v, unit.side))
            if action["to"] not in legal:
                return {"ok": False, "error": "not a legal railway deployment hex (12.1)"}
            if v.stack_room(action["to"], unit.side) <= 0:
                return {"ok": False, "error": f"{action['to']} is full (3.1)"}
            self.game.move(unit, action["to"])
            return {"ok": True}
        if kind == "build_fortress":
            fort = next((p for p in v.pieces if p.kind == "fort" and p.box == A.AVAILABLE_BOX["Soviet"]), None)
            if fort is None:
                return {"ok": False, "error": "no fortress marker available"}
            self.game.move(fort, action["hex"])
            return {"ok": True}
        if kind == "remove_stand_fast":
            marker = next((p for p in v.pieces if p.kind == "standfast" and p.hex == action["hex"]), None)
            if marker is None:
                return {"ok": False, "error": "no Stand Fast marker there"}
            self.game.to_available(marker)
            return {"ok": True}
        if kind == "end_turn":
            return self.end_turn()
        return {"ok": False, "error": f"cannot execute action type {kind!r} yet"}

    # ---------------------------------------------------------------- AI
    def ai_step(self, side=None):
        with self.suspended():
            return self._ai_step(side)

    def _ai_step(self, side=None):
        """Let the AI take one decision from the current action menu."""
        side = side or self.side_to_act()
        chit_now = self.current_chit()
        if (self.manstein_held() and "Axis" in self.ai
                and chit_now is not None and self.chit_side(chit_now) == "Soviet"
                and "Reinforcement" in (chit_now.name or "")):
            return self.execute_action({"type": "play_interrupt"})
        if side not in self.ai:
            return {"ok": False, "error": f"{side} is not AI-controlled"}
        v = self.view()
        chit = self.current_chit()
        # activation: move every activated unit, then attack
        if chit is not None and self.chit_side(chit) == side:
            code = chit.code or chit.name
            hq = v.hq(E.INTERRUPT_HQ.get(code, code))     # 7.3: Manstein activates 4PzG
            if hq is None:
                return {"ok": False, "error": f"no HQ for chit {code}"}
            units, spare = E.activated_units(v, hq, E.MAX_MECH_ACTIVATION if side == "Axis" else None)
            active = [hq] + units
            self.policy.activate(self.game, v, hq, active)
            self.moved.update(u.id for u in active)
            self.say(f"AI {side}: {code} activation done")
            return {"ok": True, "activation": code}
        if chit is not None and "Supply" in chit.name:
            return {"ok": True, "supply": self.run_supply()}
        if chit is not None and "Reinforcement" in chit.name:
            side2 = self.chit_side(chit)
            if side2 in self.ai:
                n = E.reinforcements_due(self.turn(), side2)
                choices = AC.reinforcement_actions(self.view(), side2, n)
                for c in choices[:n]:
                    if c["type"] == "place_reinforcement":
                        self.execute_action(c)
                self.say(f"AI {side2}: reinforcements placed")
                return {"ok": True, "reinforcements": n}
        return {"ok": False, "error": "no AI decision available in this state"}

    def reset_session(self):
        """Forget turn-scoped state (used when the game is replaced under the sidecar)."""
        self.setup_done = False
        self.setup_state = 0
        self.selection_turn = None
        self.surprise_done = False
        self.surprise_prompted = False
        self.held_axis = False
        self.game_over = False
        self.reset_registry()
        return {"ok": True}

    def run_supply(self):
        """11.0 for both sides (Axis exempt Turns 1-3), then one Soviet fortress step (14.1)."""
        v = self.view()
        turn = self.turn()
        checks = E.supply_check(v)
        applied = {}
        for side in ("Soviet", "Axis"):
            units = checks.get(side, [])
            if side == "Axis" and turn <= 3:
                applied["Axis"] = "exempt (15.1)"
                continue
            applied[side] = []
            for u in units:
                if u.hex:
                    how = "flip" if not u.flipped else "eliminate"
                    self.apply_loss(u, how)
                    applied[side].append(f"{u.label}:{how}")
        if turn >= 4:
            with self.suspended():
                v2 = self.view()
                options = E.fortress_build_options(v2)
                fort = next((p for p in v2.pieces
                             if p.kind == "fort" and p.box == A.AVAILABLE_BOX["Soviet"]), None)
                if options and fort is not None:
                    hexname = sorted(options)[0]
                    try:
                        self.game.move(fort, hexname)
                        applied["fortress"] = hexname
                    except Exception as exc:
                        applied["fortressError"] = str(exc)
        return applied

    def manstein_held(self):
        """6.3: Manstein is held only once he has been selected and sits in the Axis hand."""
        for c in self.view().chits():
            if "Manstein" in ((c.code or "") + " " + (c.name or "")):
                return c.box == A.CHIT_POOL["Axis"]
        return bool(getattr(self, "held_axis", False))

    def activation_units(self, side):
        """The HQ chit's activated units for this side, from the live board."""
        v = self.view()
        chit = self.current_chit()
        if chit is None:
            return None, []
        code = chit.code or chit.name
        hq = v.hq(E.INTERRUPT_HQ.get(code, code))       # 7.3: Manstein -> 4PzG
        if hq is None:
            return None, []
        units, spare = E.activated_units(v, hq, E.MAX_MECH_ACTIVATION if side == "Axis" else None)
        return hq, [hq] + units

    def reset_registry(self):
        self.moved.clear()
        self.attacked.clear()
        self.attacked_hexes.clear()
        self.attacked_unit_ids.clear()
        self.just_retreated.clear()
        self.pending_advance = []
        self.pending_losses = None

    def surprise_attack_options(self):
        """15.1: every legal surprise attack by the Panzergruppe HQs already on the map."""
        v = self.view()
        sa = E.surprise_attack(v)
        out = []
        for code, data in sa.items():
            for target in data["targets"]:
                attackers = [u for u in data["units"] if u.hex
                             and target in v.game.hexmap.neighbours(u.hex)]
                if not attackers:
                    continue
                combat = E.plan_combat(v, attackers, target, ignore_rivers=True)
                if combat.cancelled:
                    continue
                out.append({"type": "attack", "side": "Axis", "target": target,
                            "attackers": [u.id for u in attackers],
                            "labels": [u.label for u in attackers],
                            "hexes": sorted({u.hex for u in attackers}),
                            "attack_total": combat.attack_total,
                            "defense_total": combat.defense_total,
                            "column": combat.column_name, "surprise": True, "rule": "15.1"})
        return out

    def attacks_only(self, side):
        """Just the attacks - no movement enumeration, so a right-click answers fast."""
        v = self.view()
        chit = self.current_chit()
        if (chit is None and side == "Axis" and self.human == "Axis"
                and self.turn() == 1 and not self.surprise_done):
            # 10.1 applies during the surprise attack too: one attack per hex per segment
            return [a for a in self.surprise_attack_options()
                    if a.get("target") not in self.attacked_hexes]
        hq, active = self.activation_units(side)
        if hq is None:
            return []
        fresh = [u for u in active
                 if u.id not in self.attacked and u.id not in self.attacked_unit_ids]
        if not fresh:
            return []
        out = [a for a in AC.attack_actions(v, fresh) if a["type"] == "attack"]
        # 10.1: a hex may be attacked only once per combat segment
        return [a for a in out if a.get("target") not in self.attacked_hexes]

    def attacks_from_click(self, side, map_name, x, y):
        """
        Right-click support. The click is about the UNIT under the cursor, not a hex:
          your own unit  -> the attacks it can make
          an enemy unit  -> the attacks that can be made against it
        Falls back to the nearest hex only when the click missed every counter.
        """
        v = self.view()
        clicked = None
        for p in v.pieces:
            raw = p.raw or {}
            if raw.get("map") != map_name:
                continue
            try:
                px, py = float(raw.get("x")), float(raw.get("y"))
            except (TypeError, ValueError):
                continue
            if abs(px - x) < 2 and abs(py - y) < 2:
                clicked = p
                break

        acts = self.attacks_only(side)
        note = ""
        if clicked is not None and clicked.kind in ("unit", "hq"):
            hexname = clicked.hex
            if clicked.side == side:
                role = "attacker"
                mine = [a for a in acts if clicked.id in (a.get("attackers") or [])]
            else:
                role = "target"
                mine = [a for a in acts if a.get("target") == hexname]
            label = clicked.label
        else:
            grid = self.game.b.grid(map_name)
            if not grid:
                return {"error": "no grid for map"}
            best = min(grid, key=lambda h: (h["x"] - x) ** 2 + (h["y"] - y) ** 2)
            hexname = best["name"]
            role = "hex"
            label = f"hex {hexname}"
            mine = [a for a in acts if hexname in (a.get("hexes") or [])]
            if not mine:
                mine = [a for a in acts if a.get("target") == hexname]

        if not mine:
            if self.turn() == 1 and not self.surprise_done and self.human == "Axis":
                note = "15.1: only Panzergruppe (4PzG) units may attack in the surprise attack"
                hints = {}
                for a in self.surprise_attack_options():
                    for h in (a.get("hexes") or []):
                        hints[h] = hints.get(h, 0) + 1
                if hints:
                    listing = ", ".join(f"{h} ({n})" for h, n in sorted(hints.items()))
                    self.say(f"15.1: {label} cannot attack right now. "
                             f"Panzer stacks with attacks: {listing}")
            else:
                note = "this unit has no legal attack right now (8.1 / 10.1)"

        try:
            with open(os.path.join(HERE, "ava_ai_sidecar.log"), "a", encoding="utf-8") as f:
                f.write(f"click map={map_name} x={x} y={y} -> unit {label} ({role}), "
                        f"{len(mine)} attack(s)\n")
        except Exception:
            pass
        advance_to = None
        advance_options = []
        take_loss = 0
        if clicked is not None:
            for p in self.pending_advance:
                if p["unit"] == clicked.id:
                    if p.get("stage") == 2:
                        advance_options = sorted(p.get("candidates") or [])
                    else:
                        advance_to = p.get("to")
                    break
            loss = self.pending_losses
            if loss and loss.get("count") and clicked.id in (loss.get("units") or []):
                take_loss = loss["count"]
        return {"piece": label, "hex": hexname, "role": role, "own": role == "attacker",
                "attacks": mine, "note": note,
                "advanceTo": advance_to, "advanceOptions": advance_options,
                "takeLoss": take_loss}


    def _unit_at(self, map_name, x, y):
        """Resolve a clicked counter to the live piece by its own map position."""
        try:
            x = float(x)
            y = float(y)
        except (TypeError, ValueError):
            return None
        for p in self.view().pieces:
            raw = p.raw or {}
            if raw.get("map") != map_name:
                continue
            try:
                px, py = float(raw.get("x")), float(raw.get("y"))
            except (TypeError, ValueError):
                continue
            if abs(px - x) < 2 and abs(py - y) < 2:
                return p
        return None

    def _unit_mark(self, name, map_name, x, y):
        """Resolve a marked counter: name AND position, because stacked units share a position."""
        try:
            x = float(x)
            y = float(y)
        except (TypeError, ValueError):
            return None
        near = None
        for p in self.view().pieces:
            raw = p.raw or {}
            if raw.get("map") != map_name:
                continue
            try:
                px, py = float(raw.get("x")), float(raw.get("y"))
            except (TypeError, ValueError):
                continue
            if abs(px - x) > 2 or abs(py - y) > 2:
                continue
            if name and (p.label == name or p.name == name):
                return p
            if near is None:
                near = p
        return near

    def attacks_with_marks(self, side, map_name, x, y, marks):
        """
        Two-stage attack: the player marks the units that attack, then right-clicks the enemy
        unit. Build the combat from exactly those marked units (10.1: any activated units
        adjacent to the target may attack), and say precisely why if it is not legal.
        """
        v = self.view()
        target_unit = self._unit_at(map_name, x, y)
        if target_unit is None or target_unit.side == side:
            hexname = target_unit.hex if target_unit is not None else None
            return {"error": "right-click an enemy unit when attackers are marked",
                    "target": hexname}
        hexname = target_unit.hex
        marked = []
        bad = []
        for m in marks or []:
            if isinstance(m, dict):
                nm, mx, my = m.get("name"), m.get("x"), m.get("y")
            elif isinstance(m, (list, tuple)) and len(m) >= 3:
                nm, mx, my = m[0], m[1], m[2]
            elif isinstance(m, (list, tuple)) and len(m) == 2:
                nm, mx, my = None, m[0], m[1]
            else:
                continue
            u = self._unit_mark(nm, map_name, mx, my)
            if u is None:
                bad.append("a marked counter is not on the board")
                continue
            if u.side != side:
                bad.append(f"{u.label} is not yours")
                continue
            marked.append(u)
        seen_ids = set()
        seen_label = set()
        unique = []
        for u in marked:
            sig = (u.label, u.hex)
            if u.id in seen_ids or sig in seen_label:
                continue
            seen_ids.add(u.id)
            seen_label.add(sig)
            unique.append(u)
        marked = unique
        if not marked:
            return {"target": hexname, "options": [],
                    "note": "; ".join(bad) or "no units marked yet"}

        # who is allowed to fight right now?
        surprise = (self.turn() == 1 and not self.surprise_done and self.human == "Axis")
        if surprise:
            allowed = {}
            for code, data in E.surprise_attack(v).items():
                for u in data["units"]:
                    allowed[u.id] = u
        else:
            hq, active = self.activation_units(side)
            allowed = {u.id: u for u in active}

        legal = []
        for u in marked:
            if u.id not in allowed:
                bad.append(f"{u.label} is not activated right now")
            elif u.hex not in v.game.hexmap.neighbours(hexname):
                bad.append(f"{u.label} is not adjacent to {hexname}")
            else:
                legal.append(u)
        if not legal:
            return {"target": hexname, "options": [], "note": "; ".join(bad)}

        combat = E.plan_combat(v, legal, hexname, ignore_rivers=surprise)
        if combat.cancelled:
            return {"target": hexname, "options": [],
                    "note": f"{combat.attack_total:g} vs {combat.defense_total} would be below 1:1 (10.3)"}
        option = {"type": "attack", "side": side, "target": hexname,
                  "attackers": [u.id for u in legal], "labels": [u.label for u in legal],
                  "hexes": sorted({u.hex for u in legal}),
                  "attack_total": combat.attack_total, "defense_total": combat.defense_total,
                  "column": combat.column_name, "surprise": surprise,
                  "rule": "15.1" if surprise else "10.1-10.4"}
        return {"target": hexname, "options": [option], "note": "; ".join(bad)}

    def legal_options(self, side):
        """Every action still available to this side right now, honouring our own registry of
        what has already moved or attacked in this activation."""
        v = self.view()
        chit = self.current_chit()
        if (chit is None and side == "Axis" and self.human == "Axis"
                and self.turn() == 1 and not self.surprise_done):
            return self.surprise_attack_options()
        pre = []
        if side == "Axis" and self.manstein_held():
            cup = v.cup()
            end_phase = chit is None and (not cup or not cup.get("count"))
            if chit is not None or end_phase:
                pre.append({"type": "play_interrupt", "side": "Axis", "chit": "Manstein",
                            "rule": "7.3", "endPhase": end_phase})
        if chit is None:
            return pre + [{"type": "draw_chit", "side": side, "rule": "5.0(2)"}]
        if "Supply" in chit.name:
            return pre + AC.supply_actions(v, side)
        if "Reinforcement" in chit.name:
            return pre + AC.reinforcement_actions(v, side, E.reinforcements_due(self.turn(), side))
        hq, active = self.activation_units(side)
        if hq is None:
            return []
        out = [{"type": "activate", "side": side, "hq": hq.id, "rule": "8.1"}]
        for u in active:
            if u.id in self.moved or u.id in self.attacked:
                continue
            out += AC.movement_actions(v, u)
        fresh = [u for u in active if u.id not in self.attacked]
        if fresh:
            out += [a for a in AC.attack_actions(v, fresh) if a["type"] == "attack"]
        out.append({"type": "end_activation", "side": side, "rule": "5.0"})
        return out


# ---------------------------------------------------------------------- HTTP control panel
PAGE = """<!doctype html><html><head><title>AVA AI control</title>
<style>body{font:14px system-ui;margin:20px;max-width:980px}button,select{font-size:15px;padding:7px 10px;margin:3px}
pre{background:#f4f4f4;padding:10px;overflow:auto;max-height:420px}.box{border:1px solid #ccc;border-radius:8px;padding:10px;margin:8px 0}</style></head><body>
<h2>AVA - AI control</h2>
<div class="box"><b>1. Who am I?</b><br>
<select id="myside"><option>Axis</option><option>Soviet</option><option>Solo</option></select>
<button onclick="cfg()">This is me &mdash; AI takes the other side</button>
<span id="who"></span></div>
<div class="box"><b>2. Play</b><br>
<button onclick="post('/next',{})">Next: setup / draw / end activation</button>
<button onclick="post('/ai/activation',{})">AI takes its activation</button>
<button onclick="post('/act',{action:{type:'end_turn'}})">End turn</button>
<button onclick="opts()">Show my options</button><button onclick="post('/guard',{on:!st.guard})">Guard on/off</button></div>
<div class="box"><b>3. State</b><pre id="state">...</pre></div>
<pre id="out"></pre>
<script>
function cfg(){post('/config',{human:document.getElementById('myside').value});}
function opts(){const s=document.getElementById('myside').value;fetch('/options?side='+s).then(r=>r.json()).then(j=>document.getElementById('out').textContent=JSON.stringify(j,null,1));}
function load(){fetch('/state').then(r=>r.json()).then(s=>{document.getElementById('state').textContent=JSON.stringify(s,null,1);document.getElementById('who').textContent=' you are: '+(s.humanSide||'?')+', AI: '+(s.aiSides.join(',')||'none');});}
function post(u,b){fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json()).then(j=>{document.getElementById('out').textContent=JSON.stringify(j,null,1);load();});}
load();setInterval(load,4000);
</script></body></html>"""


def serve(ctl, port):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/reset"):
                return self._send(ctl.reset_session())
            if self.path.startswith("/supply"):
                return self._send(ctl.run_supply())
            if self.path.startswith("/pending"):
                return self._send({"advance": ctl.pending_advance,
                                   "losses": ctl.pending_losses})
            if self.path.startswith("/attacks"):
                from urllib.parse import urlparse, parse_qs
                q = parse_qs(urlparse(self.path).query)
                return self._send(ctl.attacks_from_click(
                    (q.get("side") or ["Axis"])[0], (q.get("map") or ["Maps"])[0],
                    float((q.get("x") or [0])[0]), float((q.get("y") or [0])[0])))
            if self.path.startswith("/state"):
                return self._send(ctl.state())
            if self.path.startswith("/options"):
                side = "Axis" if "Axis" in self.path else "Soviet"
                return self._send({"side": side, "options": ctl.legal_options(side)})
            if self.path == "/" or self.path.startswith("/index"):
                body = PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._send({"error": "unknown"}, 404)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            if self.path.startswith("/guard"):
                ctl.guard = bool(body.get("on", True))
                return self._send({"ok": True, "guard": ctl.guard})
            if self.path.startswith("/config"):
                return self._send(ctl.configure(body.get("human"), body.get("ai")))
            if self.path.startswith("/setup"):
                return self._send(ctl.do_setup())
            if self.path.startswith("/reset"):
                return self._send(ctl.reset_session())
            if self.path.startswith("/supply"):
                return self._send(ctl.run_supply())
            if self.path.startswith("/attack-targets"):
                return self._send(ctl.attacks_with_marks(
                    body.get("side") or "Axis", body.get("map") or "Maps",
                    body.get("x"), body.get("y"), body.get("marks") or []))
            if self.path.startswith("/next"):
                return self._send(ctl.next_step())
            if self.path.startswith("/act"):
                return self._send(ctl.execute_action(body.get("action", {})))
            if self.path.startswith("/ai/toggle"):
                side = body.get("side")
                if body.get("on"):
                    ctl.ai.add(side)
                else:
                    ctl.ai.discard(side)
                return self._send({"ok": True, "aiSides": sorted(ctl.ai)})
            if self.path.startswith("/ai/activation") or self.path.startswith("/ai/step"):
                return self._send(ctl.ai_step())
            self._send({"error": "unknown"}, 404)

    print(f"control panel: http://127.0.0.1:{port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", default="", help="Axis, Soviet or both")
    ap.add_argument("--human", default=None)
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    sides = set()
    if a.ai.strip():
        sides = {"Axis", "Soviet"} if a.ai.strip().lower() == "both" else {a.ai.strip().title()}
    ctl = Controller(sides, a.human)
    # a queued press left over from an earlier session must not fire by itself
    try:
        for _ in range(50):
            r = ctl.game.b._get("/ai/command")
            if not (r or {}).get("command"):
                break
        print("stale button presses drained", flush=True)
    except Exception:
        pass
    threading.Thread(target=ctl.poll_buttons, daemon=True).start()
    ctl.start_guard()
    print("ruleset", E.rules_version(), "| AI:", sorted(ctl.ai) or "none", flush=True)
    print(json.dumps(ctl.state(), indent=1), flush=True)
    serve(ctl, a.port)


if __name__ == "__main__":
    main()
