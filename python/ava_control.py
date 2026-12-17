"""
ava_control.py - the AI sidecar and game director for A Victory Awaits (Leningrad).

It drives the live VASSAL module through the AI bridge and runs the whole sequence of play
(rules 4.0 - 18.1) so that the human only ever has to do what a player really decides:

    * deploy (the app places your units legally; you may rearrange, then press Next)
    * the 15.1 surprise attack, if you are the Axis (right-click / Fight, then Next)
    * your own activations: drag your activated units, then attack, then press Next
    * your reinforcements (drag them, or press Next and the app places them)
    * whether to play a held Manstein / Zhukov interrupt (buttons) when one is possible

Everything else - chit selection, drawing, the AI's activations, supply checks, fortresses,
the End Phase, city control and victory points - happens by itself when you press Next.

    python ava_control.py                      # human side from the VASSAL seat / I=Axis button
    python ava_control.py --human Soviet       # you play the Soviet, the AI the Axis
    python ava_control.py --ai both            # AI vs AI: each Next plays one chit

A control panel is served on http://127.0.0.1:8770/ (the module's toolbar buttons and
right-click menus talk to the same endpoints).

Endpoints (JSON):
    GET  /state                 turn, chit, whose decision it is, what the app is waiting for
    GET  /vp                    the Axis points as they stand (the counter on the toolbar)
    GET  /options?side=Axis     the legal actions for that side right now
    GET  /attacks?side=&map=&x=&y=      right-click support
    GET  /reach?map=&x=&y=&name=        left-click: where an activated unit may move
    POST /act                   {"action": {...}} execute a human action (validated)
    POST /next                  continue the game until the human has a decision to make
    POST /config                {"human": "Axis"|"Soviet"|"Solo"|"AI"}
    POST /manstein, /zhukov     play a held interrupt chit
"""
import argparse
import contextlib
import json
import os
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_actions as AC          # noqa: E402
import ava_engine as E            # noqa: E402
import ava_leningrad as A         # noqa: E402
from ava_ai import Policy, side_weights, trained_status      # noqa: E402
from ava_search import SearchPolicy                         # noqa: E402
from ava_general import GeneralPolicy                       # noqa: E402

DISPLAY = A.DISPLAY
SIDES = ("Axis", "Soviet")
STATE_PROPERTY = "AiState"
ARMY_CHOICE = ("34A", "3SA", "52A", "54A")          # 18.1: one more each turn from turn 4
SOV_REINF = "Sov Reinforcement"
LOG_FILE = os.path.join(HERE, "ava_ai_sidecar.log")


def other(side):
    return "Soviet" if side == "Axis" else "Axis"


def ai_notes(general=()):
    """(weights, look-ahead) in the words of the ready line - read when the AI's policies are
    built, so the line says what the AI really plays with."""
    weights = {"trained": "trained weights",
               "stale": "HAND-SET weights - weights_trained.json was made for other code; "
                        "run train.py again",
               "none": "hand-set weights (no weights_trained.json)"}[trained_status()]
    look = "with look-ahead" if os.environ.get("AVA_LOOKAHEAD", "1") != "0" else "without look-ahead"
    led = " and ".join({"Axis": "the Germans", "Soviet": "the Soviets"}[s] for s in general)
    return weights, look + (f", {led} led by the C++ general" if led else "")


def fresh_state():
    return {
        "v": 2,
        "human": None,                              # Axis / Soviet / Solo / AI
        "setup": {"Soviet": False, "Axis": False},  # 4.0 done per side
        "review": None,                             # side whose setup the human is adjusting
        "surprise": "pending",                      # 15.1: pending / human / done
        "selTurn": 0,                               # turn whose Selection Phase was done
        "held": {"Axis": None, "Soviet": None},     # 6.3 Manstein / 18.1 Zhukov chits in hand
        "zhukov": 0,                                # turn Zhukov's Command was declared (0 = not)
        "armies": [],                               # 18.1 Soviet army chits made available
        "seen": [],                                 # chits drawn face up so far (7.1 #4)
        "returned": [],                             # ... and sent back to this turn's cup (7.3)
        "act": None,                                # the chit being resolved right now
        "control": {},                              # 3.4 city / supply-hex control changes
        "track": [],                                # units moved off the turn track (3PzG)
        "over": None,                               # final result once the game has ended
    }


class Controller:
    def __init__(self, ai_sides=None, human_side=None, live=True, load_config=False, dialogs=True):
        self.lock = threading.RLock()
        # the human's decisions are asked in dialogs inside VASSAL (AVA_NO_DIALOGS=1: take the
        # app's recommendation instead, e.g. for automated tests)
        self.dialogs = dialogs and os.environ.get("AVA_NO_DIALOGS") != "1"
        self._depth = 0
        self.live = live
        self.game = A.Leningrad()
        self.game.on_move = self._on_move
        self._watch_bridge()
        # one policy per side: trained weights when weights_trained.json matches this code,
        # with the look-ahead (ava_search.SearchPolicy) unless AVA_LOOKAHEAD=0: before each of its
        # activations the AI tries several plans on a simulator copy of the board, plays each
        # to the end of the turn, and plays the one that ends best.
        lookahead = os.environ.get("AVA_LOOKAHEAD", "1") != "0"
        self.log = []
        self.policies = {}
        for s in SIDES:
            if lookahead:
                p = SearchPolicy(side_weights(s), opponent_weights=side_weights(E.enemy_of(s)))
                p.snapshot = self._sim_snapshot
            else:
                p = Policy(side_weights(s))
            if lookahead and os.environ.get("AVA_GENERAL", "1") != "0":
                # a C++ general (ava_general.py, general/) leads each side where it can run;
                # it is a SearchPolicy itself and falls back to that
                general = GeneralPolicy(s, side_weights(s), side_weights(E.enemy_of(s)), say=self.say)
                if general.ready:
                    general.snapshot = self._sim_snapshot
                    p = general
            p.resolver = self._ai_resolver
            self.policies[s] = p
        self.notes = ai_notes([s for s in SIDES if getattr(self.policies[s], "general", False)])
        self._ready_said = False        # the open game has had its "AI sidecar ready" line
        self.st = fresh_state()
        self._raw_state = None
        self._has_prop = None
        self._explicit = ai_sides is not None or human_side is not None
        self.guard = True
        self.last_positions = {}
        self._legal_cache = {}
        self.reset_registry()
        self.config_path = os.path.join(HERE, "control_config.json")
        human = human_side
        if human is None and ai_sides is not None:
            ai = set(ai_sides)
            human = "AI" if ai == set(SIDES) else ("Solo" if not ai else other(next(iter(ai))))
        if human is None and load_config:
            try:
                with open(self.config_path, encoding="utf-8-sig") as f:
                    human = json.load(f).get("human")
            except Exception:
                human = None
        self._apply_sides(human)

    # ================================================================ sides
    def _apply_sides(self, human):
        if human in ("both", "none", None) and self._explicit and human is not None:
            human = "AI"
        if human not in ("Axis", "Soviet", "Solo", "AI"):
            human = None
        self.human = human
        if human in SIDES:
            self.ai = {other(human)}
        elif human == "Solo":
            self.ai = set()
        elif human == "AI":
            self.ai = set(SIDES)
        else:
            self.ai = {"Soviet"}          # until we know better: you play the Axis
        self.st["human"] = human

    def human_sides(self):
        if self.human in SIDES:
            return {self.human}
        if self.human == "Solo":
            return set(SIDES)
        if self.human is None:
            return {"Axis"}
        return set()

    def configure(self, human_side=None, ai_sides=None):
        """Pick the human's side; the AI takes the other (Solo: you play both, AI: none)."""
        with self._op():
            self.watching = False
            if ai_sides is not None and human_side is None:
                ai = set(ai_sides)
                human_side = "AI" if ai == set(SIDES) else ("Solo" if not ai else other(next(iter(ai))))
            self._apply_sides(human_side)
            try:
                with open(self.config_path, "w", encoding="utf-8") as f:
                    json.dump({"human": self.human, "ai": sorted(self.ai)}, f)
            except Exception:
                pass
            if self.info().get("gameStarted"):
                self._ensure_seat()
            who = {"AI": "nobody (AI plays both sides)", "Solo": "both sides"}.get(self.human, self.human)
            self.say(f"You play: {who}. AI plays: {', '.join(sorted(self.ai)) or 'nothing'}. "
                     f"Press Next to continue.")
            return {"ok": True, "human": self.human, "ai": sorted(self.ai)}

    # ---- "Watch AI": both sides play by themselves, slowly enough to follow
    WATCH_MOVE, WATCH_FIGHT, WATCH_CHIT = 0.4, 1.2, 2.5          # seconds before a move, after an attack, after a chit
    watching = False
    watch_at = 0.0

    def toggle_watch(self):
        """The Watch AI button: start, pause, go on. I=Axis or I=Soviet hands you a side again."""
        with self._op():
            if self.watching:
                self.watching = False
                self.say("Paused. Next plays one chit, Watch AI goes on, I=Axis or I=Soviet gives you that side.")
                return {"ok": True, "watching": False}
            if not self._ensure_seat():
                self.say("Watch AI: no game is open - start the Leningrad scenario first.")
                return {"ok": False, "error": "no game is open"}
            if self.st.get("over"):
                self.say(f"The game is over: {self.st['over'].get('text')} Start a new one to watch.")
                return {"ok": False, "error": "the game is over"}
            if self.human != "AI":
                # what you have begun ends first, as if you had pressed Next: units may not act twice
                if (self.st.get("act") or {}).get("stage") in ("human", "place") \
                        or self.st.get("surprise") == "human" or self.st.get("review"):
                    r = self._step()
                    if r.get("wait") or not r.get("ok", True):
                        return {"ok": False, "error": r.get("message") or r.get("error")}
                self._apply_sides("AI")          # this game only: control_config.json keeps your side
            self.watching, self.watch_at = True, 0.0
            self.say("The AI plays both sides now. The button pauses it after the chit in play; "
                     "I=Axis or I=Soviet gives you that side.")
            return {"ok": True, "watching": True}

    def watch_step(self):
        """One chit of a watched game; called by the button loop, so a button is heard after every chit."""
        r = self.next_step()
        if r.get("over") or r.get("wait") or not r.get("ok", True) or self.st.get("over"):
            self.watching = False
        self.watch_at = time.time() + self.WATCH_CHIT
        return r

    def _usual_side(self):
        """The side you chose last (a watched game does not count)."""
        try:
            with open(self.config_path, encoding="utf-8-sig") as f:
                return json.load(f).get("human")
        except Exception:
            return None

    # ================================================================ locking + state
    @contextlib.contextmanager
    def _op(self):
        """Every entry point runs under one lock: buttons, HTTP calls, right-clicks and the
        move guard used to change the board at the same time."""
        with self.lock:
            self._depth += 1
            try:
                if self._depth == 1:
                    self._sync_state()
                    self._check_drags()          # whatever you dragged comes first: Next may follow at once
                yield self
            finally:
                self._depth -= 1
                if self._depth == 0:
                    try:
                        self._update_control()
                    except Exception:
                        pass
                    try:
                        self._publish_attacked()
                    except Exception:
                        pass
                    self._save_state()
                    try:
                        self._remember_positions()
                    except Exception:
                        pass

    def _read_prop(self):
        try:
            for p in self.game.b.properties() or []:
                if p.get("name") == STATE_PROPERTY:
                    self._has_prop = True
                    return p.get("value") or ""
        except Exception:
            return None
        self._has_prop = False
        return None

    def _sync_state(self):
        """Pick up the game's own copy of the state: a loaded save, a new game, an undo. The
        first time a game is seen open - at start-up, after VASSAL's wizard, after a load - it
        gets the "AI sidecar ready" line."""
        if not self.info().get("gameStarted"):
            self._ready_said = False                     # the next game to open gets the line
            return
        self._pick_up_state()
        if not self._ready_said:
            self._ready_said = True
            self._announce_ready()

    def _announce_ready(self):
        """Which weights the AI plays with, who plays what, and what happens next."""
        self._ensure_seat()                  # the side you sat down as in the wizard counts
        weights, look = self.notes
        self.say(f"AI sidecar ready ({weights}, {look}). You play {self.human or 'Axis'}; the "
                 f"AI plays {', '.join(sorted(self.ai)) or 'nothing'}. "
                 f"{self._waiting_for() or 'Press Next to continue.'}")

    def _pick_up_state(self):
        raw = self._read_prop()
        if raw is None:                                   # module without the property
            if self._raw_state is None:
                self._raw_state = ""
                self._infer_state()
            return
        if raw == self._raw_state:
            return
        self._raw_state = raw
        self.last_positions = {}                          # another position on the board: nobody dragged it there
        self._points_held = self._points_key = self.points = None      # nor did a city change hands
        if raw:
            try:
                st = fresh_state()
                st.update(json.loads(raw))
                self.st = st
            except Exception:
                self._infer_state()
        else:
            self.watching = False
            if self.human == "AI" and not self._explicit:
                self._apply_sides(self._usual_side())     # the last game was watched: this one is yours again
            self._infer_state()                           # a new game: nothing stored yet
            self._ready_said = False                      # (even if no closed moment was seen)
        if not self._explicit and self.st.get("human"):
            self._apply_sides(self.st["human"])
        else:
            self.st["human"] = self.human
        self._publish_control()
        self.reset_registry()

    def _save_state(self):
        if not self.info().get("gameStarted"):
            return
        raw = json.dumps(self.st, separators=(",", ":"), sort_keys=True)
        if raw == self._raw_state:
            return
        if self._has_prop:
            try:
                self.game.b.set_property(STATE_PROPERTY, raw)
            except Exception:
                return
        self._raw_state = raw

    def _infer_state(self):
        """No stored state (a game from an older module): read what we can off the board."""
        human = self.st.get("human") or self.human
        st = fresh_state()
        st["human"] = human
        try:
            v = self.view()
        except Exception:
            self.st = st
            return
        for side in SIDES:
            st["setup"][side] = not self._piled(v, side)
        turn = v.turn() or 1
        cup = (v.cup() or {}).get("count", 0)
        cur = v.current_chit()
        used = [c for c in v.chits() if c.box in A.USED_CHITS.values()]
        started = turn > 1 or cup or cur is not None or used
        st["surprise"] = "done" if started else "pending"
        if cup or cur is not None or used:
            st["selTurn"] = turn
        man = self._chit(v, "Manstein")
        if man is not None and st["selTurn"] == turn and man.box == A.CHIT_POOL["Axis"]:
            st["held"]["Axis"] = "Manstein"
        st["armies"] = [c.code for c in v.chits("Soviet") if c.code in ARMY_CHOICE
                        and c.box != A.AVAILABLE_BOX["Soviet"]]
        self.st = st
        self.game.control = None

    # ================================================================ board helpers
    def _log_only(self, text):
        """A line for the log file only, not for the chat."""
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:
            pass

    def say(self, text):
        self.log.append(text)
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:
            pass
        try:
            self.game.b.chat(text)
        except Exception:
            pass
        print(text, flush=True)

    def view(self):
        v = self.game.view()
        return v

    def info(self):
        try:
            return self.game.b.info()
        except Exception:
            return {"gameStarted": False}

    def turn(self):
        return self.view().turn() or 1

    def current_chit(self):
        return self.view().current_chit()

    @staticmethod
    def _chit(v, code):
        for c in v.chits():
            if code in ((c.code or "") + " " + (c.name or "")):
                return c
        return None

    def chit_side(self, chit):
        if chit is None:
            return None
        if chit.code == "Manstein" or "Manstein" in (chit.name or ""):
            return "Axis"
        if chit.side:
            return chit.side
        if chit.code == "Supply Check" or "Supply Check" in (chit.name or ""):
            return "both"
        return None

    @staticmethod
    def _piled(v, side):
        """4.0: the module sets each formation down in one pile on its HQ hex; after a legal
        deployment no hex holds more than the stacking limit (3.1)."""
        counts = {}
        for u in v.units(side, "map", kinds=("unit", "hq")):
            counts[u.hex] = counts.get(u.hex, 0) + 1
        return any(n > A.STACK_LIMIT for n in counts.values())

    def _positions(self):
        v = self.view()
        out = {}
        for p in v.pieces:
            if p.kind in ("unit", "hq"):
                out[p.id] = (p.raw.get("map"), p.hex, p.box)
        return out

    def _ensure_seat(self):
        """One VASSAL window can only move its own seat's pieces, so the app plays from the
        Solo seat and remembers which side is yours. If you took Axis or Soviet in VASSAL's
        wizard, that is taken as your side."""
        info = self.info()
        if not info.get("gameStarted"):
            return False
        seat = info.get("mySide")
        if seat in SIDES and not self._explicit and seat != self.human:
            self._apply_sides(seat)                  # the side you sat down as in VASSAL
        if seat != "Solo":
            try:
                self.game.b.claim_side("Solo")
                self.say(f"(the app now sits in VASSAL's Solo seat so the AI can move its own "
                         f"pieces - you still play {self.human})")
            except Exception as exc:
                self.say(f"could not take the Solo seat: {exc}")
                return False
        return True

    def state(self):
        with self._op():
            started = self.info().get("gameStarted")
            v = self.view() if started else None
            chit = v.current_chit() if v else None
            act = self.st.get("act") or {}
            return {
                "gameStarted": started,
                "turn": (v.turn() or 1) if v else None,
                "currentChit": chit.name if chit else None,
                "currentChitSide": self.chit_side(chit) if chit else None,
                "nextDecision": self.side_to_act(),
                "waitingFor": self._waiting_for(),
                "aiSides": sorted(self.ai),
                "humanSide": self.human,
                "cup": ((v.cup() or {}).get("count", 0) if v else 0),
                "surprise": self.st.get("surprise"),
                "setup": self.st.get("setup"),
                "held": self.st.get("held"),
                "stage": act.get("stage"),
                "pendingLosses": (self.pending_losses or {}).get("count", 0),
                "pendingAdvance": [p.get("label") for p in self.pending_advance],
                "over": self.st.get("over"),
                "guard": self.guard,
                "ruleset": E.rules_version(),
            }

    def side_to_act(self):
        if not self.info().get("gameStarted"):
            return None
        chit = self.current_chit()
        if chit is None:
            return "draw"
        side = self.chit_side(chit)
        return "both" if side == "both" else side

    def _waiting_for(self):
        st = self.st
        if st.get("over"):
            return "game over"
        if st.get("review"):
            return f"{st['review']} setup - press Next when done"
        if st.get("surprise") == "human":
            return "your surprise attack - press Next when done"
        act = st.get("act") or {}
        return {"human": "your activation - move, attack, then Next",
                "place": "your reinforcements - drag them or press Next",
                "ask": "interrupt decision - Manstein/Zhukov button or Next"}.get(act.get("stage"))

    # ================================================================ the human's choices
    def _ask(self, title, message, options, multi=False, min=None, max=None, default=None,
             focus=None):
        """Ask the human in a VASSAL dialog; the recommendation is pre-selected and is also
        what happens if the dialog is closed or cannot be shown. `focus`: hexes to scroll the
        map to first, so the units the question is about are in view beside the dialog."""
        default = list(default or [])
        if focus and self.dialogs and options:
            self._center_on(focus)
        if not self.dialogs or not options:
            return default
        try:
            r = self.game.b.ask(title, message, options, multi=multi, min=min, max=max, default=default)
        except Exception as exc:
            self.say(f"(the dialog could not be shown: {exc} - the recommended choice is used)")
            return default
        return default if r is None else r

    def _city_name(self, v, h):
        for p in v.pieces:
            if p.kind == "control" and p.hex == h and " Control" in (p.name or ""):
                return p.name.split(" Control")[0]
        return ""

    def _human_takes_losses(self, ids, steps, why):
        """10.5: the owning player decides how to take step losses - one dialog per step, but
        only where there is a real choice (two or more units, and not every step is lost)."""
        v = self.view()
        units = [v.by_id[i] for i in ids if i in v.by_id and v.by_id[i].hex]

        def steps_left(us):
            return sum(1 if (u.flipped or (u.stats and not u.stats.get("has_reduced_side", True))) else 2
                       for u in us)
        if units and (len(units) == 1 or steps >= steps_left(units)):
            for how, u in E.step_loss_plan(v, units, steps):
                self.apply_loss(u, how)
            self.say(f"10.5: {why} " + ("All units there are lost." if steps >= steps_left(units)
                                       else f"{units[0].label} takes the loss."))
            return
        for k in range(steps):
            v = self.view()
            units = [v.by_id[i] for i in ids if i in v.by_id and v.by_id[i].hex]
            if not units:
                return
            if len(units) == 1:
                for how, u in E.step_loss_plan(v, units, steps - k):
                    self.apply_loss(u, how)
                self.say(f"10.5: {units[0].label} takes the remaining loss(es).")
                return
            plan = E.step_loss_plan(v, units, 1)
            rec = plan[0][1] if plan else units[0]
            opts = []
            for u in units:
                reducible = not u.flipped and (not u.stats or u.stats.get("has_reduced_side", True))
                opts.append(f"{'Flip' if reducible else 'Eliminate'} {u.label} at {u.hex}"
                            + (" (to its reduced side)" if reducible else ""))
            pick = self._ask(f"Step loss {k + 1} of {steps}", f"{why}\nChoose the unit that takes "
                             f"step {k + 1} of {steps} (10.5).", opts,
                             default=[units.index(rec)], focus=[u.hex for u in units if u.hex])
            u = units[pick[0]] if pick else rec
            self.apply_loss(u, "eliminate" if u.flipped else "flip")
            self.say(f"10.5: {u.label} takes a step loss")

    def _choose_retreat(self, unit, rp, target, result):
        """10.6: the owning player retreats his units. The rule's priorities (no elimination, the
        fewest step losses, no overstacking, the shortest way to supply) often leave several
        hexes that are equally good; you choose between those. Returns the path."""
        v = self.view()
        hm = v.game.hexmap
        labels = []
        for path in rp["options"]:
            h = path[-1]
            t = (hm.terrain_of(h) or "").replace("_", " ")
            with_ = " + ".join(p.label for p in v.at(h) if p.kind in ("unit", "hq", "fort") and p.id != unit.id)
            labels.append(f"{h}" + (f" ({t})" if t else "") + (f", with {with_}" if with_ else "")
                          + (f", by {', '.join(path[:-1])}" if len(path) > 1 else ""))
        loss = f" It loses {rp['step_losses']} step(s) on the way either way." if rp["step_losses"] else ""
        pick = self._ask(f"{unit.label} must retreat",
                         f"The attack on {target} ({result}) makes {unit.label} retreat. These hexes are "
                         f"equally good by 10.6(6), so the choice is yours.{loss}",
                         labels, default=[0], focus=[unit.hex] + [p[-1] for p in rp["options"]])
        return rp["options"][pick[0] if pick else 0]

    def _human_fortress_losses(self, target, ids, steps, why):
        """14.2 / 10.5 for a fortified hex you hold: one choice per step between the fortress
        and your units there, until only one kind is left. Returns the steps still to take
        (the rest of the normal procedure takes them)."""
        for k in range(steps):
            v = self.view()
            fort = next((p for p in v.pieces if p.kind == "fort" and p.hex == target), None)
            units = [v.by_id[i] for i in ids if i in v.by_id and v.by_id[i].hex]
            if fort is None or not units:
                return steps - k
            fs = E.fortress_steps(fort)
            opts = [f"The fortress at {target} (+{fs} -> " + ("+1)" if fs >= 2 else "removed)")]
            for u in units:
                reducible = not u.flipped and (not u.stats or u.stats.get("has_reduced_side", True))
                opts.append(f"{'Flip' if reducible else 'Eliminate'} {u.label} at {u.hex}")
            pick = self._ask(f"Step loss {k + 1} of {steps}", f"{why}\nWho takes step {k + 1} of "
                             f"{steps}? A fortress counts as a combat unit (14.2).", opts,
                             default=[0], focus=[target])
            i = pick[0] if pick else 0
            if i == 0:
                if fs >= 2:
                    self.game.flip(fort)
                else:
                    self.game.eliminate(fort)
                self.say(f"14.2: the fortress at {target} takes a step loss")
            else:
                u = units[i - 1]
                self.apply_loss(u, "eliminate" if u.flipped else "flip")
                self.say(f"10.5: {u.label} takes a step loss")
        return 0

    def _human_advance(self, attackers, target):
        """10.7: after your attack empties the hex, choose who advances (optional), and how far
        each mechanized unit goes."""
        v = self.view()
        alive = [v.by_id[a.id] for a in attackers if a.id in v.by_id and v.by_id[a.id].hex]
        room = v.stack_room(target, alive[0].side) if alive else 0
        if not alive or room <= 0:
            return
        hm = v.game.hexmap
        extra = {a.id: max(0, (E.max_advance(hm, a, a.hex, target) or 1) - 1) for a in alive}
        opts = [f"{a.label} (from {a.hex})" + ("  - mechanized: may go one hex further" if extra[a.id] else "")
                for a in alive]
        rec = sorted(range(len(alive)), key=lambda i: -((alive[i].attack or 0) + (alive[i].defense or 0)))[:room]
        chosen = self._ask(f"Advance into {target}?",
                           f"{target} is empty. Advance after combat is optional (10.7): tick the "
                           f"units that move in (at most {room}, the stacking limit).",
                           opts, multi=True, min=0, max=min(room, len(alive)), default=rec,
                           focus=[target])
        for i in chosen:
            u = self.view().by_id.get(alive[i].id)
            if u is None or not u.hex or self.view().stack_room(target, u.side) <= 0:
                continue
            self.game.move(u, target, "advance", force=True)
            self.say(f"10.7: {u.label} advances into {target}")
            if extra.get(u.id):
                cands = self._advance_candidates(u, target)
                if cands:
                    pick = self._ask(f"{u.label}: a second hex?",
                                     f"{u.label} is mechanized and may advance one more hex (10.7).",
                                     [f"Stay in {target}"] + [f"Advance to {c}" for c in cands], default=[0],
                                     focus=[target])
                    if pick and pick[0] > 0:
                        u2 = self.view().by_id.get(u.id)
                        self.game.move(u2, cands[pick[0] - 1], "advance", force=True)
                        self.say(f"10.7: {u.label} advances on to {cands[pick[0] - 1]}")

    # ================================================================ registry
    def reset_registry(self):
        self.moved = set()
        self.attacked = set()
        self.attacked_hexes = set()
        self.attacked_defender = {}            # attacked hex -> the side that defended it
        self.attacked_unit_ids = set()
        self.just_retreated = set()
        self.pending_advance = []
        self.pending_losses = None
        self._legal_cache = {}
        # The Attacked badges of the side that starts an activation come off: its units have not
        # attacked in this new combat segment (10.1). The other side's stay, so you can still
        # see which of its units made the attacks you just faced.
        act = (getattr(self, "st", None) or {}).get("act") or {}
        if act.get("side") in SIDES:
            self._clear_badges({act["side"]})   # unused ATK marks from an earlier activation
        self._publish_attacked()                # a new segment: every hex may be attacked again

    # ---- show the player where the decision is
    def _center_on(self, hexes):
        """Scroll the main map so these hexes are in view (their middle at the centre of the
        window), so a decision never starts with the player hunting for the units."""
        pos = self.game.hexmap.pos
        pts = [pos[h] for h in hexes if h in pos]
        if not pts:
            return
        x = sum(p[0] for p in pts) / len(pts)
        y = sum(p[1] for p in pts) / len(pts)
        try:
            self.game.b._post("/center", map=A.MAP, x=round(x), y=round(y))
        except Exception:
            pass                            # an older plugin without /center: never mind

    # ---- the activated HQ's command range (8.2), shaded on the map by the module itself
    RANGE_COMMAND = "Command Radius"        # an on/off command every HQ has (Ctrl+Shift+R)

    def _show_range(self, act, hq):
        """Shade the command range of the HQ a chit has just activated. Range shading the player
        has already switched on by hand is left alone, and stays theirs to switch off."""
        try:
            cur = self.view().by_id.get(hq.id)
            if cur is None or self._range_on(cur):
                return
            self.game.b.command(hq.id, self.RANGE_COMMAND)
            act["range"] = hq.id            # ours to switch off again (kept in the saved state)
        except Exception:
            pass                            # only a display aid: never hold up the game for it

    def _hide_range(self, act):
        """End of the activation: the shading _show_range switched on goes off again."""
        hid = (act or {}).pop("range", None)
        if hid is None:
            return
        try:
            cur = self.view().by_id.get(hid)
            if cur is not None and self._range_on(cur):
                self.game.b.command(hid, self.RANGE_COMMAND)
        except Exception:
            pass

    @staticmethod
    def _range_on(hq):
        return ((hq.raw or {}).get("properties") or {}).get("_Active") == "true"

    # ---- the look-ahead's copy of the live game
    @staticmethod
    def _sim_code(code):
        """A chit's code as the simulator spells it."""
        code = (code or "").strip()
        if "reinf" in code.lower():
            return "Soviet Reinforcement" if code.lower().startswith("sov") else "Axis Reinforcement"
        return code

    def _sim_snapshot(self):
        """The live board and the sidecar's own knowledge as a simulator game (ava_sim)."""
        import ava_sim as S
        v = self.view()

        sim_code = self._sim_code
        # the cup is face down: a chit's name comes from when it was last seen face up
        known = self.st.setdefault("chitCodes", {})
        known.update(getattr(self.game, "chit_codes", {}))
        for c in v.chits():
            if c.code and c.code != "?":
                known[c.id] = c.code
        cup = [sim_code(known[c.id]) for c in v.chits() if c.box == A.CUP and known.get(c.id)]
        used = [sim_code(c.code) for c in v.chits() if c.box in A.USED_CHITS.values() and c.code]
        held = self.st.get("held") or {}
        return S.SimGame.from_live(
            v, dict(self.game.control or {}), self.turn(), cup, used,
            held={"Axis": "Manstein" if held.get("Axis") else None,
                  "Soviet": "Soviet Reinforcement" if held.get("Soviet") else None},
            zhukov=self.st.get("zhukov"), armies=self.st.get("armies") or [],
            attacked_hexes=self.attacked_hexes, attacked_unit_ids=self.attacked_unit_ids,
            just_retreated=self.just_retreated, seed=random.randrange(1 << 30),
            seen=self.st.get("seen") or [], returned=self.st.get("returned") or [])

    # ---- the "Attacked" badge (a layer on every unit; see bridge/add_ai_bridge.py)
    BADGE_PROP = "Attacked_Active"

    @staticmethod
    def _badge_on(piece):
        return ((piece.raw or {}).get("properties") or {}).get(Controller.BADGE_PROP) == "true"

    @staticmethod
    def _has_badge(piece):
        return Controller.BADGE_PROP in ((piece.raw or {}).get("properties") or {})

    def _unbadge(self, units):
        """Take the ATK badge off units whose attack has just been made. The badge is only
        the player's own marker of who is to attack next (right-click > Mark attacked)."""
        for u in units:
            try:
                cur = self.view().by_id.get(u.id, u)
                if self._badge_on(cur):
                    self.game.b.command(cur.id, "Clear attacked")
            except Exception:
                pass                        # a module without the badge layer: nothing to do

    def _publish_attacked(self, view=None):
        """The hexes attacked in this combat segment, for the plugin's faint red crosses
        (global property AiAttackedHexes, "x,y;x,y" map points)."""
        try:
            pos = self.game.hexmap.pos
        except Exception:
            return
        hexes = sorted(getattr(self, "attacked_hexes", ()))
        if hexes:
            # 10.1 bars the HEX: once its defenders have retreated out, or the attacker has
            # advanced in, there is nothing left there that the cross would protect
            v = view or self.view()
            defender = getattr(self, "attacked_defender", {})
            hexes = [h for h in hexes if v.occupant_side(h) == defender.get(h, v.occupant_side(h))
                     and v.occupant_side(h) is not None]
        value = ";".join(f"{pos[h][0]},{pos[h][1]}" for h in hexes if h in pos)
        if value == getattr(self, "_published_attacked", None):
            return
        try:
            self.game.b.set_property("AiAttackedHexes", value)
            self._published_attacked = value
        except Exception:
            pass                            # an older module without the property

    def _clear_badges(self, sides=SIDES):
        try:
            for p in self.view().pieces:
                if p.kind in ("unit", "hq") and p.side in sides and self._badge_on(p):
                    self.game.b.command(p.id, "Clear attacked")
        except Exception:
            pass

    def _marked_units(self, side, view=None):
        """Your units wearing the ATK badge that have not attacked yet this segment: the ones
        you marked (right-click > Mark attacked) for the next attack."""
        view = view or self.view()
        return [p for p in view.units(side, "map")
                if self._badge_on(p) and p.id not in self.attacked_unit_ids]

    # ================================================================ the director
    def next_step(self):
        """Next: play on until a human decision is needed (AI vs AI: one chit per press)."""
        with self._op():
            if not self._ensure_seat():
                return {"ok": False, "error": "no game is open - start the Leningrad scenario in VASSAL"}
            return self._run()

    def _run(self, max_steps=400):
        watch = not self.human_sides()
        last = {"ok": True}
        for _ in range(max_steps):
            try:
                r = self._step()
            except Exception as exc:
                import traceback
                traceback.print_exc()
                act = self.st.get("act")
                if act is not None:
                    act["errors"] = act.get("errors", 0) + 1
                    if act["errors"] >= 2:
                        self.say(f"!! {act.get('name')}: error again ({exc}) - the rest of this "
                                 f"chit is skipped so the game can go on.")
                        try:
                            self._finish_chit()
                        except Exception:
                            self.st["act"] = None
                        continue
                self.say(f"!! app error: {exc} - press Next to try again")
                return {"ok": False, "error": str(exc)}
            last = r
            if r.get("wait") or r.get("over") or not r.get("ok", True):
                break
            if watch and r.get("chitDone"):
                break
        return last

    def _wait(self, text, **extra):
        self.say(text)
        out = {"ok": True, "wait": True, "message": text}
        out.update(extra)
        return out

    def _step(self):
        st = self.st
        if st.get("over"):
            self.say(f"The game is over: {st['over'].get('text')}")
            return {"ok": True, "over": True, "result": st["over"]}
        v = self.view()

        # ---- 4.0 deployment, the Soviet first
        for side in ("Soviet", "Axis"):
            if st["setup"].get(side):
                continue
            if side not in self.human_sides():
                if self._piled(v, side):
                    out = self.deploy_side(side)
                    if self._piled(self.view(), side):
                        return {"ok": False, "error": f"4.0: the {side} deployment failed: {out}"}
                st["setup"][side] = True
                return {"ok": True, "step": f"{side} deployed"}
            if st.get("review") != side:
                if self._piled(v, side):
                    self.deploy_side(side)
                st["review"] = side
                self._center_on([u.hex for u in self.view().units(side, "map") if u.hex])
                return self._wait(
                    f"4.0 SETUP: your {side} units have been placed on legal start hexes. You may "
                    f"drag any of them to another hex of the same formation's deployment zone "
                    f"(max 2 per hex, HQs stay on their HQ hex). Press Next when you are happy.")
            bad = self._deployment_violations(side)
            if bad:
                return self._wait("4.0: your setup breaks the deployment rules: "
                                  + " | ".join(bad[:5]) + " - fix it, then press Next.")
            st["setup"][side] = True
            st["review"] = None
            self.say(f"4.0: {side} setup accepted.")
            return {"ok": True, "step": "setup accepted"}

        turn = v.turn() or 1

        # ---- 15.1 the surprise attack, before turn 1
        if turn == 1 and st.get("surprise") != "done" and st.get("selTurn") != 1:
            if "Axis" not in self.human_sides():
                self.reset_registry()
                self._ai_surprise()
                st["surprise"] = "done"
                self.reset_registry()
                return {"ok": True, "step": "surprise attack", "chitDone": True}
            if st.get("surprise") == "pending":
                st["surprise"] = "human"
                self.reset_registry()
                opts = self.surprise_attack_options()
                listing = ", ".join(f"{o['target']} ({o['column']})" for o in opts) or "none"
                self._center_on([o["target"] for o in opts])
                return self._wait(
                    "15.1 SURPRISE ATTACK: before turn 1 your Panzergruppe (4PzG formation) "
                    "units attack - no movement, rivers ignored. Right-click your Panzer units "
                    "and choose Mark attacked, then right-click the Soviet unit and choose Attack "
                    "with marked units (its menu also lists every other attack), or press Fight to pick "
                    f"from the list. Possible targets: {listing}. Press Next when you are done.")
            self._settle_human_combat()
            st["surprise"] = "done"
            self.reset_registry()
            self.say("15.1: the surprise attack is over. Turn 1 begins.")
            return {"ok": True}

        chit = v.current_chit()
        if chit is None:
            cup = (v.cup() or {}).get("count", 0)
            if st.get("selTurn") != turn:
                if cup:
                    st["selTurn"] = turn          # chits already in the cup (loaded game)
                    return {"ok": True}
                self.do_selection()
                return {"ok": True, "step": "selection"}
            if cup:
                d = self.draw_chit()
                return {"ok": d.get("ok", False), "step": "draw", "error": d.get("error")}
            # 7.3: a Manstein chit still in hand is played immediately before the End Phase
            if st["held"].get("Axis"):
                return self._play_manstein("7.3: every chit is drawn - Manstein is played now, before the End Phase.")
            if st["held"].get("Soviet"):
                return self._play_zhukov("18.1: the held Soviet Reinforcements chit is played before the End Phase.")
            return self._end_phase()
        return self._resolve_chit(v, chit)

    # ---------------------------------------------------------------- one chit
    def _note(self, what, code):
        """What both players know about the chits (7.1 #4): "seen" / "returned" in the state."""
        codes = self.st.setdefault(what, [])
        code = self._sim_code(code)
        if code not in codes:
            codes.append(code)

    def _resolve_chit(self, v, chit):
        st = self.st
        act = st.get("act")
        if not act or act.get("id") != chit.id:
            code = chit.code or chit.name
            act = {"id": chit.id, "code": code, "name": chit.name,
                   "side": self.chit_side(chit), "stage": "new"}
            st["act"] = act
            self.reset_registry()
            self._note("seen", code)
            who = {"both": "both sides", None: "?"}.get(act["side"], act["side"])
            self.say(f"--- chit drawn: {chit.name} ({who}) ---")
        if act["stage"] in ("new", "ask"):
            r = self._interrupts(v, chit, act)
            if r is not None:
                return r
            act["stage"] = "go"
        name = chit.name or ""
        if "Supply" in name:
            return self._supply_check()
        if "Reinforcement" in name:
            return self._reinforcements(act)
        return self._activation(act)

    def _finish_chit(self):
        chit = self.current_chit()
        if chit is not None:
            side = self.chit_side(chit)
            self.game.finish_chit(chit, "Soviet" if side in ("both", None) else side)
        self._hide_range(self.st.get("act"))
        # 3.4: settle who entered which city before the next chit - several AI chits can follow
        # in one go, and a unit may move on before anybody has looked
        self._update_control()
        self.st["act"] = None
        self._check_zhukov()
        self.reset_registry()
        return {"ok": True, "chitDone": True}

    # ---------------------------------------------------------------- 7.3 / 18.1 interrupts
    def _interrupts(self, v, chit, act):
        """A held Manstein (7.3) or Zhukov's held Reinforcements (18.1) may replace the chit
        just drawn; the drawn chit goes back into the cup."""
        st = self.st
        if act.get("interrupt"):
            return None
        code = act["code"]
        held = st["held"]
        # Zhukov's Command first: Manstein may never cancel it, the reverse is allowed
        cup_left = (v.cup() or {}).get("count", 0) + 1
        cup_total = max(1, st.get("cupTotal") or cup_left)
        if held.get("Soviet") and code not in (SOV_REINF,):
            if "Soviet" in self.ai:
                if self.policies["Soviet"].wants_interrupt("Soviet", act["side"], cup_left, cup_total,
                                                           game=self.game, chit=self._sim_code(code)):
                    return self._play_zhukov(f"18.1 Zhukov's Command: the Soviet cancels {chit.name} "
                                             f"and plays the Soviet Reinforcements instead.")
            elif act["stage"] == "new":
                act["stage"] = "ask"
                return self._wait(f"{chit.name} was drawn. You hold the Soviet Reinforcements "
                                  f"(Zhukov's Command, 18.1): press Zhukov to play it instead "
                                  f"({chit.name} goes back into the cup), or Next to go on.")
            else:
                return None
        if held.get("Axis") and E.interrupt_cancellable(code, bool(st.get("zhukov"))):
            if "Axis" in self.ai:
                if self.policies["Axis"].wants_interrupt("Axis", act["side"], cup_left, cup_total,
                                                         game=self.game, chit=self._sim_code(code)):
                    return self._play_manstein(f"7.3: the Axis plays Manstein - {chit.name} goes back into the cup.")
            elif act["side"] in ("Soviet", "both") and act["stage"] == "new":
                # 7.3: Manstein may replace ANY drawn chit. The Soviet's chits and the Supply
                # Check stop here to ask; for your own chit, press Manstein at the start of the
                # activation, before moving anything.
                act["stage"] = "ask"
                who = "The Soviet drew" if act["side"] == "Soviet" else "Drawn:"
                return self._wait(f"{who} {chit.name}. You hold Manstein: press Manstein "
                                  f"to play him now (4PzG activates, {chit.name} goes back into "
                                  f"the cup, 7.3), or press Next to let it happen.")
        return None

    def play_manstein(self):
        """The Manstein button."""
        with self._op():
            if not self._ensure_seat():
                return {"ok": False, "error": "no game open"}
            st = self.st
            if "Axis" not in self.human_sides():
                return self._say_err("Manstein belongs to the AI's side.")
            if not st["held"].get("Axis"):
                return self._say_err("You do not hold Manstein right now (6.3: he is held only "
                                     "after you select him, and only until he is played).")
            act = st.get("act") or {}
            chit = self.current_chit()
            cup = (self.view().cup() or {}).get("count", 0)
            own_untouched = (act.get("stage") == "human" and act.get("side") == "Axis"
                             and not act.get("interrupt") and self._activation_untouched(act))
            if chit is not None and act.get("stage") not in ("new", "ask") and not own_untouched:
                return self._say_err("Manstein interrupts a chit just after it is drawn (7.3) - "
                                     "for your own chit, before you move or attack with it; "
                                     "otherwise wait for the next draw.")
            if chit is None and cup:
                return self._say_err("Manstein can interrupt a chit once one is drawn (7.3). "
                                     "Press Next to draw.")
            self._play_manstein("7.3: you play Manstein.")
            return self._run()

    def _activation_untouched(self, act):
        """Nothing has been done in this activation yet: no unit moved, no attack made."""
        if act.get("combat") or self.attacked_unit_ids:
            return False
        v = self.view()
        for uid, start in (act.get("start") or {}).items():
            u = v.by_id.get(uid)
            if u is not None and u.hex != start:
                return False
        return True

    def play_zhukov(self):
        """The Zhukov button."""
        with self._op():
            if not self._ensure_seat():
                return {"ok": False, "error": "no game open"}
            st = self.st
            if "Soviet" not in self.human_sides():
                return self._say_err("Zhukov's Command belongs to the AI's side.")
            if not st["held"].get("Soviet"):
                return self._say_err("You do not hold the Soviet Reinforcements chit (18.1 Zhukov's "
                                     "Command lets you hold it from the turn after an Axis unit "
                                     "reaches a hex next to Leningrad).")
            act = st.get("act") or {}
            if self.current_chit() is not None and act.get("stage") not in ("new", "ask"):
                return self._say_err("Zhukov's Command interrupts a chit just after it is drawn.")
            self._play_zhukov("18.1: you play the held Soviet Reinforcements.")
            return self._run()

    def _say_err(self, text):
        self.say(text)
        return {"ok": False, "error": text}

    def _play_manstein(self, text):
        v = self.view()
        man = self._chit(v, "Manstein")
        if man is None:
            self.st["held"]["Axis"] = None
            return {"ok": False, "error": "Manstein chit not found"}
        drawn = v.current_chit()
        if drawn is not None and drawn.id != man.id:
            self._note("returned", drawn.code or drawn.name)
            self.game.chit_to_cup(drawn)
        self.game.b.move(man.id, map=A.ACTIVATIONS, location=A.CURRENT_CHIT)
        self.st["held"]["Axis"] = None
        self.st["act"] = {"id": man.id, "code": "Manstein", "name": man.name, "side": "Axis",
                          "stage": "go", "interrupt": True}
        self.reset_registry()
        self.say(text + " The 4PzG HQ activates.")
        return {"ok": True, "step": "manstein"}

    def _play_zhukov(self, text):
        v = self.view()
        sr = self._chit(v, SOV_REINF)
        if sr is None:
            self.st["held"]["Soviet"] = None
            return {"ok": False, "error": "Soviet Reinforcement chit not found"}
        drawn = v.current_chit()
        if drawn is not None and drawn.id != sr.id:
            self._note("returned", drawn.code or drawn.name)
            self.game.chit_to_cup(drawn)
        self.game.b.move(sr.id, map=A.ACTIVATIONS, location=A.CURRENT_CHIT)
        self.st["held"]["Soviet"] = None
        self.st["act"] = {"id": sr.id, "code": SOV_REINF, "name": sr.name, "side": "Soviet",
                          "stage": "go", "interrupt": True}
        self.reset_registry()
        self.say(text)
        return {"ok": True, "step": "zhukov"}

    # ---------------------------------------------------------------- 6.0 selection
    def _selectable(self, v, side, turn):
        """6.2 / 18.1: the chits this side may select from (ava_engine.chit_pool, the same rule
        as the simulator). The Soviet first gets its new army chit of turns 4-7."""
        if side == "Soviet":
            # 18.1 / turn track: "Soviet Army x1" on turns 4, 5, 6 and 7 - one more army chit
            # of the Soviet player's choice becomes available each of those turns
            armies = list(self.st.get("armies") or [])
            while len(armies) < E.armies_available(turn):
                left = [c for c in ARMY_CHOICE if c not in armies]
                on_map = [c for c in left if v.hq(c) is not None and v.hq(c).hex]
                rec = (on_map or left)[0]
                if "Soviet" in self.human_sides() and len(left) > 1:
                    pick = self._ask(f"Turn {turn}: a new Soviet army chit",
                                     "18.1: from turn 4, each turn one more Soviet army chit of your "
                                     "choice becomes available for selection.",
                                     [f"{c}" + (" (HQ on the map)" if c in on_map else " (HQ not on the map yet)")
                                      for c in left], default=[left.index(rec)])
                    rec = left[pick[0]] if pick else rec
                armies.append(rec)
            self.st["armies"] = armies
        return E.chit_pool(side, turn, self.st.get("armies") or [], reinforcement=SOV_REINF)

    def do_selection(self):
        """6.0: each side puts its turn-track number of chits in the cup; Manstein is held in
        hand (6.3); Supply Check always goes in; the Reinforcements chit is mandatory (6.2)."""
        with self._op():
            st = self.st
            v = self.view()
            turn = v.turn() or 1
            self.recycle_used_chits()
            v = self.view()
            # 18.1 Zhukov's Command is declared as an Axis unit gets next to Leningrad. A unit
            # already there now (a game saved by an older version) arrived last turn at the latest
            if turn > 1:
                self._check_zhukov(v, turn - 1)
            st["held"] = {"Axis": None, "Soviet": None}
            st["returned"] = []
            summary = {}
            for side in SIDES:
                row = A.TURN_TRACK[turn]
                limit = row["ger"] if side == "Axis" else row["su"]
                pool = self._selectable(v, side, turn)
                picks = self.policies[side].choose_chits(self.game, side, pool, limit)
                if side in self.human_sides():
                    picks = self._ask_chits(v, side, turn, pool, limit, picks)
                chosen = []
                for code in picks:
                    chit = next((c for c in v.chits(side) if c.code == code), None)
                    if chit is None:
                        continue
                    if code == "Manstein":
                        self.game.b.move(chit.id, map=A.ACTIVATIONS, location=A.CHIT_POOL["Axis"])
                        st["held"]["Axis"] = "Manstein"
                        chosen.append("Manstein (held in hand, 6.3)")
                        continue
                    if code == SOV_REINF and st.get("zhukov") and st["zhukov"] < turn \
                            and self._hold_reinforcements():
                        st["held"]["Soviet"] = SOV_REINF
                        chosen.append("Soviet Reinforcements (held - Zhukov's Command)")
                        continue
                    self.game.chit_to_cup(chit)
                    chosen.append(code)
                summary[side] = chosen
            supply = self._chit(self.view(), "Supply Check")
            if supply is not None and supply.box not in (A.CUP, A.CURRENT_CHIT):
                self.game.chit_to_cup(supply)
            st["selTurn"] = turn
            cup = (self.view().cup() or {}).get("count", 0)
            st["cupTotal"] = cup
            self.say(f"=== TURN {turn} ({A.TURN_TRACK[turn]['date']}) - Selection Phase ===")
            for side in SIDES:
                if side in self.human_sides():
                    self.say(f"6.2: your {side} chits: {', '.join(summary[side])}")
                elif not self.human_sides():             # nobody plays: nothing is secret
                    self.say(f"6.2: the {side} selects {', '.join(summary[side])}")
                else:
                    self.say(f"6.2: the {side} selects {len(summary[side])} chit(s)")
            self.say(f"6.2: {cup} chits are in the cup (with the Supply Check).")
            return {"ok": True, "selection": summary, "cup": cup}

    def _hold_reinforcements(self):
        """18.1 Zhukov's Command: the Soviet "may hold" the Reinforcements chit instead of putting
        it in the cup. The AI always does; you are asked."""
        if "Soviet" not in self.human_sides():
            return True
        pick = self._ask("Zhukov's Command", "18.1: you may hold the Soviet Reinforcements chit in your "
                         "hand this turn and play it in place of any chit that is drawn (the Zhukov "
                         "button), or put it in the cup like the others.",
                         ["Hold it in my hand", "Put it in the cup"], default=[0])
        return not pick or pick[0] == 0

    def _check_zhukov(self, v=None, turn=None):
        """18.1: has an Axis unit got next to Leningrad? While your own units are still moving
        nothing is declared: the move can be taken back until you attack or press Next."""
        act = self.st.get("act") or {}
        if self.st.get("zhukov") or self._still_moving(act):
            return
        v = v or self.view()
        near = E.next_to_leningrad(v.game.hexmap)
        there = sorted(u.hex for u in v.units("Axis", "map") if u.hex in near)
        if there:
            self._declare_zhukov(there[0], turn)

    def _declare_zhukov(self, hexname, turn=None):
        self.st["zhukov"] = turn or self.turn() or 1
        self.say(f"18.1: an Axis unit has reached Leningrad ({hexname}) - the Soviet declares Zhukov's "
                 f"Command: from the next turn on, the Soviet Reinforcements chit may be held in hand.")

    @staticmethod
    def _still_moving(act):
        """A human movement segment that can still be changed (user's ruling on 9.1)."""
        return bool(act) and act.get("stage") == "human" and not act.get("combat")

    def _on_move(self, unit, dest, why):
        """Called by ava_leningrad.Leningrad.move just before a unit moves (the AI's moves, every
        retreat and advance): 3.4 cities it enters on the way, 18.1 reaching Leningrad."""
        if self.watching:
            time.sleep(self.WATCH_MOVE)
        if self._still_moving(self.st.get("act") or {}) or self.st.get("review"):
            return                                  # your own moves: see _update_control
        v = self.view()
        u = v.by_id.get(unit.id, unit)
        if why == "move":
            for h in E.cities_passed(v, u, u.hex, dest, self._not_ours(v, u.side)):
                self._entered([h], u.side)
                if h in v.major_city_hexes() or v.game.hexmap.supply(h):
                    self.say(f"3.4: {u.label} passes through {self._city_name(v, h) or h} ({h}) - the "
                             f"{u.side} now controls it.")
        if u.side == "Axis" and not self.st.get("zhukov") and dest in E.next_to_leningrad(v.game.hexmap):
            self._declare_zhukov(dest)

    @staticmethod
    def _not_ours(v, side):
        """The hexes that score (major cities 16.1, Soviet supply sources 16.3) `side` does not
        control. Towns change hands too (3.4), but nothing in this scenario depends on them."""
        hm = v.game.hexmap
        return [h for h in E.control_hexes(hm)
                if (h in v.major_city_hexes() or hm.supply(h) == "soviet") and E.control_of(v, h) != side]

    def _ask_chits(self, v, side, turn, pool, limit, recommended):
        """6.1-6.3: the human picks this turn's chits; the AI's choice is pre-selected. When
        every available chit fits (turns 1-3), there is nothing to choose and nothing is asked."""
        n = min(limit, len(pool))
        if len(pool) <= limit:
            return list(pool)
        labels = []
        for code in pool:
            if code == "Manstein":
                labels.append("Manstein - held in hand, may interrupt a draw (6.3, 7.3)")
            elif code.endswith("Reinforcement"):
                labels.append(f"{code} - must be selected once available (6.2)")
            else:
                hq = v.hq(code)
                if hq is None or not hq.hex:
                    labels.append(f"{code} - its HQ is not on the map: no activation (13.0)")
                else:
                    labels.append(f"{code} - HQ at {hq.hex} activates {len(E.activated_units(v, hq)[0])} unit(s) now")
        pick = self._ask(f"Turn {turn}: your {side} chits",
                         f"Select {n} command chit(s) for this turn (turn track: {limit}). The AI's "
                         f"suggestion is ticked.", labels, multi=True, min=n, max=n,
                         default=[pool.index(c) for c in recommended if c in pool])
        chosen = [pool[i] for i in pick]
        for m in [c for c in pool if c.endswith("Reinforcement")]:
            if m not in chosen:
                chosen = [m] + [c for c in chosen if c != m][:n - 1]
                self.say(f"6.2: {m} is mandatory once available - it was added to your selection.")
        return chosen

    def recycle_used_chits(self):
        """7.1: drawn chits come back for the next Selection Phase."""
        for side in SIDES:
            for c in self.view().chits():
                if c.side == side and c.box == A.USED_CHITS.get(side):
                    try:
                        self.game.b.move(c.id, map=A.ACTIVATIONS, location=A.CHIT_POOL[side])
                    except Exception:
                        pass

    def draw_chit(self):
        """5.0(2): draw a chit at random from the cup."""
        with self._op():
            if self.current_chit() is not None:
                return {"ok": False, "error": "a chit is already drawn"}
            cid = self.game.draw_chit()
            if cid is None:
                return {"ok": False, "error": "the cup is empty"}
            v = self.view()
            chit = v.by_id.get(cid)
            return {"ok": True, "chit": chit.name if chit else cid, "side": self.chit_side(chit)}

    # ---------------------------------------------------------------- 5.0(5) End Phase
    def end_turn(self):
        """The End turn button: play out the rest of the turn (never skips chits)."""
        with self._op():
            if not self._ensure_seat():
                return {"ok": False, "error": "no game open"}
            start = self.turn()
            last = {"ok": True}
            for _ in range(60):
                if self.turn() != start or self.st.get("over"):
                    break
                last = self._run()
                if last.get("wait") or not last.get("ok", True):
                    break
            return last

    def _end_phase(self):
        v = self.view()
        turn = v.turn() or 1
        if turn >= A.LAST_TURN:
            return self._game_over()
        marker = next((p for p in v.pieces if p.kind == "turn"), None)
        if marker is None:
            return {"ok": False, "error": "no turn marker found"}
        y = A.TURN_MARKER_Y0 + turn * A.TURN_ROW_HEIGHT
        self.game.b.move(marker.id, map=DISPLAY, x=marker.raw["x"], y=y)
        self.st["held"] = {"Axis": None, "Soviet": None}
        self.st["act"] = None
        self.reset_registry()
        self._clear_badges()                # a new turn: every badge comes off
        self.say(f"=== End Phase: the turn marker moves to turn {turn + 1} ===")
        self._turn_track_arrivals(turn + 1)
        return {"ok": True, "step": "end phase", "chitDone": True}

    def _turn_track_arrivals(self, turn):
        """5.0(5): Axis units on the turn space just entered go to the Axis Available box
        (18.1: the three 3PzG units sit on turn 7)."""
        v = self.view()
        lo = A.TURN_MARKER_Y0 + (turn - 1) * A.TURN_ROW_HEIGHT - A.TURN_ROW_HEIGHT / 2
        hi = lo + A.TURN_ROW_HEIGHT
        moved = []
        for p in v.pieces:
            if p.kind not in ("unit", "hq") or p.side != "Axis" or p.hex or p.box:
                continue
            raw = p.raw or {}
            if raw.get("map") != DISPLAY:
                continue
            try:
                y = float(raw.get("y"))
            except (TypeError, ValueError):
                continue
            if lo <= y < hi:
                self.game.b.move(p.id, map=DISPLAY, location=A.AVAILABLE_BOX["Axis"])
                moved.append(p.label)
                self.st["track"].append(p.id)
        if moved:
            self.say(f"5.0(5): {', '.join(moved)} move from the turn track to the Axis Available box.")

    # ---------------------------------------------------------------- 16.0 victory
    def _breakthrough_hexes(self, v):
        hm = v.game.hexmap
        return [h for h in hm.pos if hm.supply(h) == "soviet" and hm.in_play(h)]

    def score(self):
        v = self.view()
        return E.vp_score(v, breakthrough_hexes=self._breakthrough_hexes(v))

    def _game_over(self):
        s = self.score()
        target = E.vp_target("Leningrad")
        winner = "AXIS" if s["total"] >= target else "SOVIET"
        parts = [f"cities {sum(x[1] for x in s['major_cities'])}",
                 f"Stand Fast {sum(x[1] for x in s['stand_fast'])}",
                 f"German mech on map {s['german_mech']}",
                 f"Soviet mech eliminated {s['soviet_mech_dead']}",
                 f"breakthrough {sum(x[1] for x in s['breakthrough'])}"]
        text = f"Axis {s['total']} VP (needs {target}) - {winner} WINS"
        self.st["over"] = {"text": text, "vp": s["total"], "winner": winner}
        self.say("=" * 20 + f" GAME OVER (18.1: after the turn {A.LAST_TURN} Supply Check) " + "=" * 20)
        self.say(f"{text}. ({'; '.join(parts)})")
        return {"ok": True, "over": True, "result": self.st["over"], "score": s}

    def _publish_control(self, v=None):
        """The rules engine and the AI read control from game.control, and treat it as the
        whole map: give them start-of-game control (3.4) overlaid with every change."""
        try:
            v = v or self.view()
            base = dict(E.initial_control(v))
        except Exception:
            base = {}
        base.update(self.st.get("control") or {})
        self.game.control = base
        return base

    def _entered(self, hexes, side):
        """3.4: a unit of `side` passed through these hexes (a retreat path): it took control
        of every major city / town / supply source hex among them."""
        hm = self.game.hexmap
        for h in hexes:
            if hm.is_city(h) or hm.terrain_of(h) == "major_city" or hm.supply(h):
                self.st["control"][h] = side
                if isinstance(self.game.control, dict):
                    self.game.control[h] = side

    def _update_control(self):
        """3.4: a major city or town is controlled by the side whose unit last entered it.
        Supply source hexes are tracked the same way for breakthrough (16.3)."""
        if not self.info().get("gameStarted"):
            return
        v = self.view()
        hm = v.game.hexmap
        ctrl = self.st["control"]
        self._publish_control(v)
        before = dict(self.game.control)
        act = self.st.get("act") or {}
        if self._still_moving(act) and "control0" in act:
            # your moves can be changed or taken back until you attack or press Next: work it
            # out afresh each time, from how things stood when this activation began
            ctrl.clear()
            ctrl.update(act["control0"])
            self._publish_control(v)
            for uid, start in (act.get("start") or {}).items():
                u = v.by_id.get(uid)
                if u is not None and u.hex and u.hex != start:
                    self._entered(E.cities_passed(v, u, start, u.hex, self._not_ours(v, u.side)), u.side)
        for u in v.units(None, "map"):
            h = u.hex
            if h and h in E.control_hexes(hm) and E.control_of(v, h) != u.side:
                ctrl[h] = u.side
                self.game.control[h] = u.side
        self._publish_control(v)
        names = {p.hex: p.name.split(" Control")[0] for p in v.pieces
                 if p.kind == "control" and p.hex and " Control" in (p.name or "")}
        changed = [(self.game.control.get(h), h) for h in sorted(v.major_city_hexes())
                   if self.game.control.get(h) != before.get(h)]
        for side, h in changed:
            back = " again" if ctrl.get(h) == (act.get("control0") or {}).get(h) else ""
            self.say(f"3.4: the {side} now controls {names.get(h, '') + ' ' if names.get(h) else ''}({h}){back}.")
        self._sync_markers(v if not changed else None)
        self._count_points(v)

    def _count_points(self, v):
        """The Axis points as they stand (16.1-16.3), for the counter on the toolbar (GET /vp). Worked out
        afresh only when the board or the control of a city has changed."""
        key = (v.turn(), tuple((p.id, p.hex, p.box, bool(p.flipped)) for p in v.pieces if p.kind != "chit"),
               tuple(sorted((self.game.control or {}).items())))
        if key == getattr(self, "_points_key", None):
            return
        s = E.vp_score(v, breakthrough_hexes=self._breakthrough_hexes(v))
        name = lambda h: f"{self._city_name(v, h) or 'city'} ({h})"
        lines = [f"{name(h)}: {vp}" + ("" if loc else " (no line of communications, else 10)")
                 for h, vp, loc in s["major_cities"]]
        lines += [f"Stand Fast {name(h)}: {vp}" for h, vp, _ in s["stand_fast"]]
        lines.append(f"full-strength German mechanized units on the map: {s['german_mech']}")
        lines.append(f"Soviet mechanized units eliminated: {s['soviet_mech_dead']}")
        lines += [f"breakthrough ({h}): {vp}" for h, vp, _ in s["breakthrough"]]
        # a city that changed hands: easily overlooked on the map, so the counter says it for a while
        held = {h for h in v.major_city_hexes() if E.control_of(v, h) == "Axis"}
        before, old = getattr(self, "_points_held", None), getattr(self, "points", None) or {}
        news = old.get("news")
        if before is not None and before != held and self.st.get("setup", {}).get("Axis"):
            names = lambda hexes: " and ".join(sorted({self._city_name(v, h) or h for h in hexes}))
            said = [f"{names(held - before)} is GERMAN"] if held - before else []
            said += [f"{names(before - held)} is SOVIET"] if before - held else []
            news = {"text": ", ".join(said), "at": time.time()}
            self.say(f"*** {news['text']} *** Axis points: {old.get('total', '?')} -> {s['total']} "
                     f"(needs {E.vp_target('Leningrad')})")
        self._points_held = held
        self.points = {"total": s["total"], "target": E.vp_target("Leningrad"), "lines": lines, "news": news}
        self._points_key = key

    def _sync_markers(self, v=None):
        """Show 3.4 control on the board: flip each city's control marker to the side that
        holds it (front = the side that held it at the start, Flip = the other side)."""
        v = v or self.view()
        for p in v.pieces:
            if p.kind != "control" or not p.hex or p.hex not in v.major_city_hexes():
                continue
            want = E.control_of(v, p.hex)
            shown = E.marker_shows(v, p)
            if want and shown and want != shown:
                try:
                    self.game.b.command(p.id, "Flip")
                except Exception as exc:
                    self.say(f"(could not flip the control marker in {p.hex}: {exc})")

    # ---------------------------------------------------------------- 11.0 supply
    def _supply_check(self):
        v = self.view()
        turn = v.turn() or 1
        act = self.st.get("act") or {}
        done = act.setdefault("done", [])
        if "losses" not in done:
            done.append("losses")             # each part runs once, even if a later part fails
            self._supply_losses(v, turn)
        if "withdraw" not in done:
            done.append("withdraw")
            self._axis_withdrawals()
        if turn >= 4 and "fort" not in done:
            done.append("fort")
            self._build_fortress()
        if turn >= 6 and "standfast" not in done:
            done.append("standfast")
            self._remove_stand_fast()
        self._finish_chit()
        if turn >= A.LAST_TURN:
            return self._game_over()
        return {"ok": True, "chitDone": True}

    def _axis_withdrawals(self):
        """11.2: the Axis may take units off the map into the Axis Available box if they can
        trace an LOC; they can come back later as reinforcements. Offered to a human Axis at
        each Supply Check (one dialog, "No withdrawals" ticked). As the Axis, the C++ general
        withdraws worn units and units far behind the front."""
        v = self.view()
        if "Axis" not in self.human_sides():
            wants = getattr(self.policies["Axis"], "withdrawals", None)
            chosen = wants(self.game, v) if wants else []
            where = ", ".join(f"{u.label} ({u.hex})" for u in chosen)
            for u in chosen:
                self.game.to_available(u)
            if chosen:
                self._restore_available("Axis")
                self.say(f"11.2: the AI takes units off the map; they can return as reinforcements: {where}")
            return
        last = (v.turn() or 1) >= A.LAST_TURN       # still allowed, but the game ends now: say what it costs
        sup = E.Supply(v, "Axis")
        cands = [u for u in v.units("Axis", "map") if u.hex and sup.in_supply(u)]
        if not cands:
            return
        def note(u):
            point = last and u.kind == "unit" and not u.flipped and (u.stats or {}).get("mechanized")
            return (" (HQ)" if u.kind == "hq" else "") + (" - COSTS YOU 1 POINT" if point else "")
        opts = ["No withdrawals"] + [f"{u.label} at {u.hex}" + note(u) for u in cands]
        pick = self._ask("Withdraw units (11.2)?",
                         "Supply Check: you may take Axis units that can trace a line of "
                         "communications off the map into the Axis Available box; they can "
                         "return as normal reinforcements later. Tick the units, or leave "
                         "'No withdrawals'." + (" NOTE: this is the last Supply Check. The game ends now, so nothing can "
                                                "come back, and only units on the map count for points." if last else ""),
                         opts, multi=True, min=1, max=len(opts), default=[0])
        chosen = [cands[i - 1] for i in (pick or []) if i >= 1]
        for u in chosen:
            try:
                self.game.to_available(u)
            except Exception as exc:
                self.say(f"11.2: could not withdraw {u.label}: {exc}")
        if chosen:
            self._restore_available("Axis")                 # they return at full strength
            self.say("11.2: withdrawn to the Axis Available box: " + ", ".join(u.label for u in chosen))

    def _supply_losses(self, v, turn):
        self.say(f"11.0 SUPPLY CHECK (turn {turn}): Soviet first.")
        for side in ("Soviet", "Axis"):
            if side == "Axis" and turn < 4:
                self.say("15.1: Axis units do not check supply on turns 1-3.")
                continue
            # 11.1 #2: the Soviet losses are taken before the Axis checks, on the new board
            lost = [u for u in E.supply_losses(self.view(), side) if u.hex]
            for u in lost:
                self.apply_loss(u, "eliminate" if u.flipped else "flip", supply=True)
            if lost:
                self.say(f"11.1: {side} units out of supply take a step loss: "
                         + ", ".join(f"{u.label} ({u.hex})" for u in lost))
                dead = [u for u in lost if u.flipped]        # they had one step left
                if dead:
                    self.say("11.1: eliminated for lack of supply, so out of the game for good: "
                             + ", ".join(u.label for u in dead))
            else:
                self.say(f"11.1: all {side} units are in supply.")

    def _remove_stand_fast(self):
        """16.2: from turn 6 the Soviet may remove one Stand Fast marker per map per Supply
        Check (it only ever gives the Axis bonus VP, so the AI always does). The module's
        marker has no 'send to box' command, so it is moved off the map to the Soviet box."""
        if "Soviet" in self.human_sides() and "Soviet" not in self.ai:
            pass                      # a human Soviet gets the same (always beneficial) removal
        v = self.view()
        removable = [h for h in E.stand_fast_hexes(v) if E.can_remove_stand_fast(v, h)]
        if removable and "Soviet" in self.human_sides():
            pick = self._ask("Stand Fast (16.2)",
                             "From turn 6 you may remove one Stand Fast marker per Supply Check "
                             "(each one left gives the Axis bonus VP if it takes that city).",
                             [f"Remove the marker in {h} {self._city_name(v, h)}" for h in removable]
                             + ["Keep them all"], default=[0], focus=list(removable))
            if pick and pick[0] == len(removable):
                return
            removable = [removable[pick[0]]] if pick else removable
        for h in removable:
            if E.can_remove_stand_fast(v, h):
                m = next((p for p in v.pieces if p.kind == "standfast" and p.hex == h), None)
                if m is None:
                    continue
                try:
                    self.game.b.move(m.id, map=DISPLAY, location=A.AVAILABLE_BOX["Soviet"])
                    self.say(f"16.2: the Soviet removes the Stand Fast marker from {h}.")
                except Exception as exc:
                    self.say(f"16.2: could not remove the Stand Fast marker in {h}: {exc}")
                return

    def _build_fortress(self):
        """14.1 / 18.1: one fortress step per Supply Check from turn 4, at most three hexes."""
        v = self.view()
        options = E.fortress_build_options(v)
        if not options:
            return
        target = E.fortress_choice(v, options)
        if "Soviet" not in self.human_sides() and hasattr(self.policies["Soviet"], "fortress_site"):
            target = self.policies["Soviet"].fortress_site(self.game, target, options)
        if "Soviet" in self.human_sides():
            labels = [f"{h} {self._city_name(v, h)}" + (" (strengthen to +2)" if E.fortress_steps_at(v, h) else " (new +1)")
                      for h in options] + ["Build nothing this time"]
            pick = self._ask("Fortress construction (14.1)",
                             "Supply Check: you may build one fortress step (18.1: at most three "
                             "fortress hexes, two steps a hex).", labels, default=[options.index(target)],
                             focus=list(options))
            if pick and pick[0] == len(options):
                self.say("14.1: the Soviet builds no fortress this time.")
                return
            target = options[pick[0]] if pick else target
        existing = next((p for p in v.pieces if p.kind == "fort" and p.hex == target), None)
        if existing is not None:
            if not existing.flipped:
                self.game.flip(existing)
                self.say(f"14.1: the Soviet strengthens the fortress in {target} to +2.")
            return
        fort = next((p for p in v.pieces if p.kind == "fort" and not p.hex
                     and p.box in (A.AVAILABLE_BOX["Soviet"], None)), None)
        if fort is None:
            return
        try:
            self.game.move(fort, target, force=True)
            self.say(f"14.1: the Soviet builds a fortress (+1) in {target}.")
        except Exception as exc:
            self.say(f"14.1: fortress build failed: {exc}")

    # ---------------------------------------------------------------- 12.0 reinforcements
    def _restore_available(self, side):
        """Every unit waiting in `side`'s Available box is turned to its full-strength side."""
        try:
            back = self.game.restore_available(side)
        except Exception as exc:
            self.say(f"12.0: could not restore the {side} Available box to full strength: {exc}")
            return []
        return back

    def _entered_full_strength(self, act):
        """The same for units you have already dragged onto the map this Reinforcements chit
        (one can be flipped by hand, or have been placed before this check existed)."""
        v = self.view()
        for i in act.get("avail", []):
            u = v.by_id.get(i)
            if u is not None and u.hex and u.flipped:
                try:
                    self.game.flip(u)
                    self.say(f"12.0: {u.label} enters at full strength.")
                except Exception as exc:
                    self.say(f"12.0: could not restore {u.label} to full strength: {exc}")

    def _reinforcements(self, act):
        st = self.st
        side = act["side"] or ("Axis" if (act["code"] or "").startswith("Axis") else "Soviet")
        back = self._restore_available(side)
        if back:
            self.say(f"12.0: {len(back)} reduced {side} unit(s) in the Available box are back at "
                     f"full strength: {', '.join(u.label for u in back)}.")
        v = self.view()
        turn = v.turn() or 1
        due = E.reinforcements_due(turn, side)
        box = A.AVAILABLE_BOX[side]
        waiting = [p for p in v.pieces if p.kind in ("unit", "hq") and p.side == side and p.box == box]
        if side == "Axis":
            track = [p for p in waiting if p.id in (st.get("track") or [])]
            due += len(track)               # 18.1: the 3PzG units enter with the turn 7 reinforcements
        if due <= 0 or not waiting:
            self.say(f"12.0: no {side} reinforcements this turn.")
            return self._finish_chit()
        hexes = E.reinforcement_hexes(v, side)
        if not hexes:
            self.say(f"12.1: no railroad hex can receive {side} reinforcements - they are lost.")
            return self._finish_chit()
        if side not in self.human_sides():
            if act.get("aiRan"):
                return self._finish_chit()
            act["aiRan"] = True
            n = self._place_reinforcements(side, due)
            self.say(f"12.0: the {side} brings in {n} reinforcement(s).")
            return self._finish_chit()
        if act.get("stage") != "place":
            act["stage"] = "place"
            act["due"] = min(due, len(waiting))
            act["avail"] = [p.id for p in waiting]
            self._center_on(hexes)
            return self._wait(
                f"12.0 YOUR REINFORCEMENTS: bring in {act['due']} unit(s) from your Available "
                f"box. Drag each onto a railroad hex that traces along the railroad to your supply "
                f"source and is not in an enemy ZOC: {', '.join(hexes[:18])}"
                f"{' ...' if len(hexes) > 18 else ''}. Press Next when done - any still due "
                f"are placed for you.")
        self._entered_full_strength(act)
        placed = [i for i in act.get("avail", []) if (self.view().by_id.get(i) and self.view().by_id[i].hex)]
        left = act["due"] - len(placed)
        if left > 0:
            n = self._place_reinforcements(side, left)
            self.say(f"12.0: {n} more reinforcement(s) placed for you.")
        return self._finish_chit()

    def _place_reinforcements(self, side, count):
        placed = 0
        for _ in range(count):
            v = self.view()
            box = A.AVAILABLE_BOX[side]
            waiting = [p for p in v.pieces if p.kind in ("unit", "hq") and p.side == side and p.box == box]
            if not waiting:
                break
            first = list(self.st.get("track") or [])
            if side == "Soviet":
                hq = next((p for p in waiting if p.kind == "hq" and p.code in (self.st.get("armies") or [])), None)
                if hq is not None:
                    first.append(hq.id)
            unit = self.policies[side].reinforcement_order(waiting, first)[0]
            hexes = [h for h in E.reinforcement_hexes(v, side) if v.stack_room(h, side) > 0]
            if not hexes:
                break
            self.policies[side]._arriving = unit.id
            dest = self.policies[side].choose_reinforcement_hex(self.game, v, side, hexes) or hexes[0]
            try:
                self.game.b.move(unit.id, location=dest, map=A.MAP, board=A.BOARD)
                placed += 1
                self.say(f"  12.1: {unit.label} enters at {dest}")
            except Exception as exc:
                self.say(f"  reinforcement {unit.label} failed: {exc}")
                break
        return placed

    # ---------------------------------------------------------------- 8.0 activation
    def activation_units(self, side=None):
        """The HQ and the units of the current activation. 8.1: units are activated when the
        chit is drawn - those within the HQ's command range at that moment - and stay activated
        for the whole activation, movement and combat, wherever the HQ moves afterwards. So
        once the activation has started this is the list recorded then, not the HQ's range
        now (which used to drop units the HQ had moved away from, so they could not attack)."""
        v = self.view()
        chit = self.current_chit()
        if chit is None:
            return None, []
        code = chit.code or chit.name
        hq = v.hq(E.INTERRUPT_HQ.get(code, code))
        act = self.st.get("act") or {}
        if act.get("units") and act.get("stage") == "human":
            units = [v.by_id[i] for i in act["units"] if i in v.by_id and v.by_id[i].hex]
            return hq, units
        if hq is None or not hq.hex:
            return None, []
        units, spare = E.activated_units(v, hq, E.MAX_MECH_ACTIVATION if hq.side == "Axis" else None)
        return hq, [hq] + list(units)

    def _activation(self, act):
        v = self.view()
        side = act["side"]
        code = act["code"]
        hq = v.hq(E.INTERRUPT_HQ.get(code, code))
        if hq is None or not hq.hex:
            self.say(f"13.0: the {E.INTERRUPT_HQ.get(code, code)} HQ is not on the map - no activation.")
            return self._finish_chit()
        units, spare = E.activated_units(v, hq, E.MAX_MECH_ACTIVATION if side == "Axis" else None)
        active = [hq] + list(units)
        if side not in self.human_sides():
            if act.get("aiRan"):
                return self._finish_chit()    # it already ran (an error came after it)
            act["aiRan"] = True
            self.say(f"AI {side}: the {hq.label} at {hq.hex} activates {len(active)} unit(s).")
            if self.watching:
                self._center_on([u.hex for u in active])
            self._show_range(act, hq)
            pol = self.policies[side]
            pol.last_choice = None
            pol.activate(self.game, v, hq, active)
            self.pending_advance = []
            self.pending_losses = None
            plan = ""
            told = getattr(pol, "last_plan", None)
            if told:
                # what it is up to stays in the log file: a player would not say it either
                plan = f" It played {told['tried']:,} games ahead to choose."
                self._log_only(f"AI {side}: {code} follows the plan '{told['plan']}' (outlook {told['good']:.2f}).")
                pol.last_plan = None
            elif getattr(pol, "last_choice", None):
                gain = abs(getattr(pol, "last_gain", 0) or 0)
                plan = (f" Plan: '{pol.last_choice}' - best of {len(pol.last_report)} tried ahead "
                        f"to the end of the turn" + (f", about {gain:.1f} VP better than its usual play."
                                                     if pol.last_choice != "normal" else "."))
            self.say(f"AI {side}: {code} activation done.{plan}")
            return self._finish_chit()
        if act.get("stage") != "human":
            act["stage"] = "human"
            act["units"] = [u.id for u in active]
            act["start"] = {u.id: u.hex for u in active}
            act["combat"] = False
            act["control0"] = dict(self.st["control"])      # 3.4, in case a move is taken back
            self.reset_registry()
            names = ", ".join(f"{u.label} ({u.hex})" for u in active)
            self._center_on([hq.hex])
            self._show_range(act, hq)
            return self._wait(
                f"YOUR ACTIVATION - {act['name']}: the {hq.label} at {hq.hex} activates "
                f"{len(active)} unit(s): {names}. 1) MOVE: drag them (the app checks each move "
                f"and undoes illegal ones). 2) ATTACK: right-click your units > Mark attacked, then "
                f"right-click the enemy > Attack with marked units, or press Fight. A red ATK badge "
                f"shows which units have attacked. Once you attack, movement is over. "
                f"Press Next when you are done.")
        self._settle_human_combat()
        self.say(f"{act['name']}: your activation is over.")
        return self._finish_chit()

    def _settle_human_combat(self):
        """End of a human combat segment: step losses still owed are taken for you (10.5),
        advances not taken are given up (10.7 is optional)."""
        loss = self.pending_losses
        if loss and loss.get("count"):
            v = self.view()
            units = [v.by_id[i] for i in loss.get("units", []) if i in v.by_id and v.by_id[i].hex]
            for how, u in E.step_loss_plan(v, units, loss["count"]):
                self.apply_loss(u, how)
                self.say(f"10.5: {u.label} takes the step loss you still owed")
        self.pending_losses = None
        self.pending_advance = []

    def _legal_moves(self, uid):
        """Hexes a unit may end its move in this activation, from where it started (9.2/9.3).
        Stacking is checked separately, against the board at the end of each move (3.1)."""
        if uid in self._legal_cache:
            return self._legal_cache[uid]
        act = self.st.get("act") or {}
        start = (act.get("start") or {}).get(uid)
        v = self.view()
        u = v.by_id.get(uid)
        if u is None or start is None:
            return set()
        import copy
        ghost = copy.copy(u)
        ghost.hex = start
        out = set(v.reachable(ghost, ignore_stacking=True).keys())
        try:
            out |= set(E.reachable_strategic(v, ghost, ignore_stacking=True).keys())
        except Exception:
            pass
        out.add(start)
        self._legal_cache[uid] = out
        return out

    # ---------------------------------------------------------------- 15.1 surprise attack
    def surprise_attack_options(self):
        """15.1: every legal surprise attack by the Panzergruppe formation on the map."""
        v = self.view()
        sa = E.surprise_attack(v)
        out = []
        for code, data in sa.items():
            for target in data["targets"]:
                if target in self.attacked_hexes:
                    continue
                attackers = [u for u in data["units"] if u.hex and u.id not in self.attacked_unit_ids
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

    def _ai_surprise(self):
        """15.1 for the AI: plan the attacks with the policy's own combat values, best first,
        each unit attacking once (10.1), then take the ground (10.7)."""
        self.say("15.1 SURPRISE ATTACK: the Axis Panzergruppe attacks before turn 1.")
        done = self.policies["Axis"].surprise_attacks(
            self.game, lambda view, att, t: self.execute_attack(view, [u.id for u in att], t,
                                                                ignore_rivers=True))
        self.pending_advance = []
        self.say(f"15.1: {done} surprise attack(s) made. Turn 1 begins.")

    # ---------------------------------------------------------------- 4.0 deployment
    def deploy_side(self, side, scenario="Leningrad"):
        with self._op():
            return self._deploy_side(side, scenario)

    def _deploy_side(self, side, scenario="Leningrad"):
        """4.0(2): put one side's units into their deployment zones."""
        dep = E.Deployment()
        v = self.view()
        units = [u for u in v.units(None, "map", kinds=("unit", "hq")) if u.side == side]
        if not units:
            return {"ok": True, "side": side, "moved": 0}
        vars_ = [E.UnitVar(u.id, u.name, u.side, u.kind, u.hex,
                           E.formation_of(u.name, u.side, u.hex, dep.zones), u) for u in units]
        plan = dep.solve(vars_)
        how = "the optimised setup" if getattr(dep, "used_preferred", False) else "a standard legal setup"
        if side == "Axis" and getattr(dep, "used_preferred", False):
            plan, how = self._fit_to_soviet(v, vars_, plan, how)
        moved, errors = 0, []
        for uid, hexname in plan.items():
            piece = self.view().by_id.get(uid)
            if piece is None or piece.hex == hexname:
                continue
            try:
                self.game.b.move(piece.id, location=hexname, map=A.MAP, board=A.BOARD)
                moved += 1
            except Exception as exc:
                errors.append(f"{piece.label}: {exc}")
        self.say(f"4.0: {side} deployed ({moved} units placed in their deployment zones, {how}).")
        if errors:
            self.say("4.0: some units could not be placed: " + "; ".join(errors[:5]))
        return {"ok": not errors, "side": side, "moved": moved, "errors": errors}

    def _fit_to_soviet(self, view, vars_, plan, how):
        """4.0 #2: the Axis sets up second, so the AI fits its setup to yours (ava_setup.adapt).
        Returns (plan, how); the usual ones when yours is the usual Soviet setup, when nothing
        better turns up, or if the search fails. AVA_LOOKAHEAD=0 turns it off."""
        soviet = {p.name: p.hex for p in view.units("Soviet", "map", kinds=("unit", "hq")) if p.hex}
        known = E.load_ai_deployment() or {}
        if "Axis" in self.human_sides() or os.environ.get("AVA_LOOKAHEAD", "1") == "0" \
                or all(known.get(("Soviet", n)) == h for n, h in soviet.items()):
            return plan, how
        self.say("4.0: the Axis AI is studying the Soviet setup before it places its units "
                 "(about a minute)...")
        try:
            import multiprocessing
            import ava_setup
            base = {("Axis", u.name): plan[u.id] for u in vars_}
            with multiprocessing.get_context("spawn").Pool(max(1, (os.cpu_count() or 2) - 2)) as pool:
                r = ava_setup.adapt(soviet, {s: self.policies[s].w for s in SIDES}, pool, base=base)
        except Exception as exc:
            self.say(f"4.0: that did not work ({exc}); the usual setup is used.")
            return plan, how
        if not r["changed"]:
            return plan, ("the optimised setup; no time to finish comparing others" if r.get("late") else
                          f"the optimised setup; {r['tried']} others tried against yours, none was better")
        fitted = {u.id: r["setup"][("Axis", u.name)] for u in vars_}
        return fitted, ("fitted to the Soviet setup: " + ", ".join(
            f"{n} to {b}" for n, (_, b) in sorted(r["changed"].items())))

    @staticmethod
    def _hq_setup_hex(piece, start_hex=None):
        """4.0 #4: the hex an HQ sets up in (its formation's HQ hex), or None if unknown."""
        dep = E.Deployment()
        f = E.formation_of(piece.name, piece.side, start_hex, dep.zones)
        return (dep.zones.get(f) or {}).get("hq") if f else None

    def _deployment_violations(self, side):
        dep = E.Deployment()
        units = [u for u in dep.build(self.view()) if u.side == side]
        return dep.violations(units)

    # ================================================================ combat
    def _ai_resolver(self, view, attackers, target):
        return self.execute_attack(view, [u.id for u in attackers], target)

    def _advance_candidates(self, unit, dest):
        """10.7: hexes a mechanized unit may enter as its second advance hex."""
        v = self.view()
        u = v.by_id.get(unit.id, unit)
        return E.second_advance_hexes(v, u, dest)

    def execute_attack(self, view, attacker_ids, target, ignore_rivers=False):
        with self._op():
            out = self._execute_attack(view, attacker_ids, target, ignore_rivers)
            if self.watching:
                time.sleep(self.WATCH_FIGHT)
            return out

    def _execute_attack(self, view, attacker_ids, target, ignore_rivers=False):
        """Resolve one attack on the live game with the full combat rules (10.1-10.8)."""
        view = self.view()
        attackers = [view.by_id[i] for i in attacker_ids if i in view.by_id and view.by_id[i].hex]
        if not attackers:
            return {"ok": False, "error": "no attackers"}
        attacker_side = attackers[0].side
        human_attacks = attacker_side in self.human_sides()
        if target in self.attacked_hexes:
            return {"ok": False, "error": f"{target} was already attacked this combat segment (10.1)"}
        barred = [a for a in attackers if not E.may_attack(view.game.hexmap, a, target)]
        if barred:
            return {"ok": False, "error": "may not attack across the red start line (9.1, 10.1): "
                                          + ", ".join(a.label for a in barred)}
        spent = [a for a in attackers if a.id in self.attacked_unit_ids]
        if spent:
            return {"ok": False, "error": "already attacked this segment: "
                                          + ", ".join(a.label for a in spent) + " (10.1)"}
        if human_attacks and self.pending_losses and self.pending_losses.get("count"):
            self._settle_human_combat()
        combat = E.plan_combat(view, attackers, target, ignore_rivers=ignore_rivers,
                               excluded_from_defense=self.just_retreated)
        if combat.cancelled:
            return {"ok": False, "error": "attack cancelled below 1:1 (10.3(4))"}
        die = self.game.roll()
        if die is None:
            return {"ok": False, "error": "the module's die did not answer"}
        result, def_steps, def_retreat = E.resolve_combat(combat, die)
        self.say(f"COMBAT {target}: {'+'.join(a.label for a in attackers)} "
                 f"{combat.attack_total:g} vs {combat.defense_total} -> {combat.column_name}, "
                 f"die {die} -> {'no effect' if result == '-' else result}")
        tired = [d.label for d in view.at(target) if d.id in self.just_retreated]
        if tired:
            self.say(f"10.3: {', '.join(tired)} retreated into {target} in this combat segment and added nothing to "
                     f"its defence (the {combat.defense_total} is without it); the result still applies to it.")
        self.attacked_hexes.add(target)
        self.attacked_unit_ids.update(a.id for a in attackers)
        self.attacked_defender[target] = E.enemy_of(attacker_side)
        self._unbadge(attackers)            # your ATK marks were for this attack: used up
        act = self.st.get("act")
        if human_attacks and self._still_moving(act):
            self._update_control()            # 3.4: the moves are final now
            act["combat"] = True              # 5.0(4): the movement segment is over
            self._check_zhukov()

        defenders = [d for d in combat.defenders if d.hex]
        defender_side = defenders[0].side if defenders else other(attacker_side)

        # 14.2: a fortress is treated as a combat unit, so its owner chooses for each step
        # whether the fortress or a unit takes it. You are asked when the AI attacks your
        # fortified hex (the fortress is suggested first); the AI spends the fortress first.
        if def_steps and defenders and defender_side in self.human_sides() and not human_attacks \
                and any(p.kind == "fort" and p.hex == target for p in view.pieces):
            def_steps = self._human_fortress_losses(target, [d.id for d in defenders], def_steps,
                                                    f"The {attacker_side} attack on {target} "
                                                    f"({result}) costs you {def_steps} step(s).")
        if def_steps:
            fort = next((p for p in view.pieces if p.kind == "fort" and p.hex == target), None)
            if fort is not None:
                try:
                    fsteps = int(E.fortress_steps(fort))
                except Exception:
                    fsteps = 2 if getattr(fort, "flipped", False) else 1
                absorbed = min(def_steps, max(0, fsteps))
                for _ in range(absorbed):
                    f2 = next((p for p in self.view().pieces if p.kind == "fort" and p.hex == target), None)
                    if f2 is None:
                        break
                    try:
                        if E.fortress_steps(f2) >= 2:
                            self.game.flip(f2)
                        else:
                            self.game.eliminate(f2)
                    except Exception as exc:
                        self.say(f"14.2: fortress step failed: {exc}")
                def_steps -= absorbed
                if absorbed:
                    self.say(f"14.2: the fortress in {target} absorbs {absorbed} step loss(es)")

        # 10.5: step losses - the owner picks; the AI's are picked by the rules engine, and
        # a human's are picked for them while the AI is the attacker (it cannot wait mid-turn)
        if def_steps and defenders:
            if defender_side in self.human_sides() and not human_attacks:
                self._human_takes_losses([d.id for d in defenders], def_steps,
                                         f"The {attacker_side} attack on {target} ({result}) costs you "
                                         f"{def_steps} step(s).")
            else:
                for how, u in E.step_loss_plan(self.view(), [self.view().by_id.get(d.id, d) for d in defenders], def_steps,
                                               prefer=self._loss_order(defender_side)):
                    self.apply_loss(u, how)

        # 10.6: retreats, with the EZOC step loss
        if def_retreat:
            for d in list(defenders):
                d = self.view().by_id.get(d.id)
                if d is None or not d.hex:
                    continue
                rp = E.retreat_plan(self.view(), d, def_retreat)
                left = 1 if d.flipped or (d.stats and not d.stats.get("has_reduced_side", True)) else 2
                if d.side in self.human_sides() and len(rp["options"]) > 1 and rp["step_losses"] < left:
                    rp["path"] = self._choose_retreat(d, rp, target, result)
                if rp["step_losses"]:
                    for how, u in E.step_loss_plan(self.view(), [d], rp["step_losses"]):
                        self.apply_loss(u, how)
                    self.say(f"10.6(4): {d.label} takes a step loss retreating through an enemy ZOC")
                d2 = self.view().by_id.get(d.id)
                if rp["eliminated"] or d2 is None or not d2.hex:
                    if d2 is not None and d2.hex:
                        self.apply_loss(d2, "eliminate")
                    self.say(f"  {d.label} is destroyed in the retreat (10.6)")
                else:
                    self._entered(rp["path"][:-1], d2.side)   # 3.4: cities on the way
                    self.game.move(d2, rp["path"][-1], "retreat", force=True)
                    self.just_retreated.add(d.id)
                    self.say(f"  {d.label} retreats to {rp['path'][-1]}"
                             + (f" (by {', '.join(rp['path'][:-1])})" if len(rp["path"]) > 1 else ""))

        atk = E.attacker_losses(result)
        if atk:
            alive = [a for a in (self.view().by_id.get(x.id) for x in attackers) if a and a.hex]
            if human_attacks and alive:
                self._human_takes_losses([a.id for a in alive], atk,
                                         f"Your attack on {target} ({result}) costs you {atk} step(s).")
            else:
                for how, u in E.step_loss_plan(self.view(), alive, atk, prefer=self._loss_order(attacker_side)):
                    self.apply_loss(u, how)

        # 10.7: advance after combat if the hex is now empty
        vacated = not [p for p in self.view().pieces
                       if p.hex == target and p.kind in ("unit", "hq", "fort")]
        if vacated and human_attacks:
            self._human_advance(attackers, target)
        return {"ok": True, "result": result, "die": die,
                "defSteps": def_steps, "defRetreat": def_retreat}

    def _loss_order(self, side):
        """10.5: the owner decides who takes a loss. The AI's order, or None for the usual one."""
        return None if side in self.human_sides() else getattr(self.policies[side], "loss_order", None)

    def apply_loss(self, unit, how, supply=False):
        """10.5 step loss. Eliminated: Soviet foot/HQ back to Available, the rest to the
        Eliminated box (10.8); supply eliminations always to Eliminated (11.1)."""
        try:
            has_reduced = not unit.stats or unit.stats.get("has_reduced_side", True)
            if how == "flip" and not unit.flipped and has_reduced:
                self.game.flip(unit)
            else:
                if not supply and E.broken_unit_goes_to(unit) == "available":
                    self.game.to_available(unit)
                    self._restore_available(unit.side)      # it returns at full strength
                else:
                    self.game.eliminate(unit)
        except Exception as exc:
            self.say(f"  loss on {unit.label} failed: {exc}")

    # ================================================================ human actions
    def _human_combat_open(self, side):
        st = self.st
        if st.get("surprise") == "human" and side == "Axis":
            return "surprise"
        act = st.get("act") or {}
        if act.get("stage") == "human" and act.get("side") == side:
            return "activation"
        return None

    def execute_action(self, action):
        with self._op():
            return self._execute_action(action or {})

    def _execute_action(self, action):
        kind = action.get("type")
        v = self.view()
        if kind in ("stay", "no_attack", "end_selection", "end_supply", "skip_reinforcements"):
            return {"ok": True, "noop": kind}
        if kind == "play_interrupt":
            return self._play_manstein("7.3: Manstein is played.")
        if kind == "attack":
            side = action.get("side")
            if side is None:
                u0 = v.by_id.get((action.get("attackers") or [None])[0])
                side = u0.side if u0 else None
            mode = self._human_combat_open(side) if side in self.human_sides() else "ai"
            if mode is None:
                return self._say_err("You can only attack during your own activation (or the "
                                     "Axis surprise attack before turn 1).")
            if mode == "activation":
                _, active = self.activation_units(side)
                ok_ids = {u.id for u in active}
                bad = [i for i in action["attackers"] if i not in ok_ids]
                if bad:
                    return self._say_err("Only units activated by this HQ may attack (8.1).")
            if mode == "surprise":
                allowed = {u.id for d in E.surprise_attack(v).values() for u in d["units"]}
                if any(i not in allowed for i in action["attackers"]):
                    return self._say_err("15.1: only 4PzG formation units attack in the surprise attack.")
            r = self._execute_attack(v, action["attackers"], action["target"],
                                     ignore_rivers=(mode == "surprise" or bool(action.get("surprise"))))
            if r.get("ok"):
                self.attacked.update(action["attackers"])
            else:
                self.say(f"Attack refused: {r.get('error')}")
            return r
        if kind in ("advance", "advance_pick"):
            return self._advance_action(v, action)
        if kind == "step_loss_pick":
            return self._step_loss_action(v, action)
        if kind == "end_activation":
            return self.next_step()
        if kind == "end_turn":
            return self.end_turn()
        if kind == "move":
            unit = v.by_id.get(action.get("unit"))
            if unit is None:
                return {"ok": False, "error": "unit not found"}
            act = self.st.get("act") or {}
            if self._human_combat_open(unit.side) != "activation" or unit.id not in (act.get("units") or []):
                return {"ok": False, "error": f"{unit.label} is not activated right now"}
            if act.get("combat"):
                return {"ok": False, "error": "movement is over once you have attacked"}
            if action["to"] not in self._legal_moves(unit.id) or v.stack_room(action["to"], unit.side) <= 0:
                return {"ok": False, "error": f"{action['to']} is not a legal destination (9.2/9.3/3.1)"}
            self.game.move(unit, action["to"], "move")
            self.moved.add(unit.id)
            return {"ok": True}
        if kind == "step_loss":
            unit = v.by_id.get(action.get("unit"))
            if unit is None:
                return {"ok": False, "error": "unit not found"}
            self.apply_loss(unit, action.get("effect", "flip"))
            return {"ok": True}
        return {"ok": False, "error": f"cannot execute action type {kind!r}"}

    def _advance_action(self, v, action):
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
        if v.occupant_side(dest) not in (None, unit.side) or v.stack_room(dest, unit.side) <= 0:
            return {"ok": False, "error": f"{dest} is full (3.1)"}
        self.game.move(unit, dest, "advance", force=True)
        self.moved.add(unit.id)
        self.pending_advance = [p for p in self.pending_advance if p["unit"] != unit.id]
        self.say(f"10.7: {unit.label} advances into {dest}")
        if pend.get("stage") != 2 and pend.get("extra"):
            cands = self._advance_candidates(unit, dest)
            if cands:
                self.pending_advance.append({"unit": unit.id, "label": unit.label,
                                             "to": None, "stage": 2, "candidates": cands})
                self.say(f"10.7: {unit.label} is mechanized and may advance one more hex: "
                         + ", ".join(sorted(cands)) + " (right-click it)")
        return {"ok": True, "advanced": dest}

    def _step_loss_action(self, v, action):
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
        self.apply_loss(unit, "eliminate" if unit.flipped else "flip")
        loss["count"] -= 1
        if loss["count"] <= 0:
            self.pending_losses = None
            self.say("10.5: step losses taken")
        else:
            self.say(f"10.5: {unit.label} took a step loss - {loss['count']} still to take")
        return {"ok": True, "remaining": (self.pending_losses or {}).get("count", 0)}

    # ================================================================ move guard
    def start_guard(self):
        if getattr(self, "_guard_started", False):
            return
        self._guard_started = True
        threading.Thread(target=self._guard_loop, daemon=True).start()

    def _guard_loop(self):
        while True:
            time.sleep(0.8)
            try:
                if self.guard:
                    self._guard_tick()
            except Exception:
                pass

    def _guard_tick(self):
        with self._op():                         # every entry point checks the drags first
            pass

    def _watch_bridge(self):
        """Note which pieces the program itself moves (bridge calls "move" and "command"); every
        other change of place is a drag of yours, to be checked."""
        self._mine = set()

        def noting(call):
            def run(pid, *args, **kw):
                self._mine.add(pid)
                return call(pid, *args, **kw)
            return run
        self.game.b.move = noting(self.game.b.move)
        self.game.b.command = noting(self.game.b.command)

    def _remember_positions(self):
        """The places the next drag is measured from. A unit you dragged while the program was busy
        keeps its old place here until _check_drags has looked at it: taking over every place at
        once let such drags through unchecked (a reinforcement on a cut railroad, 2026-12-16)."""
        now, old = self._positions(), self.last_positions
        self.last_positions = {pid: at if not self.guard or pid in self._mine or pid not in old else old[pid]
                               for pid, at in now.items()}
        self._mine.clear()

    def _check_drags(self):
        if not self.guard or not self.last_positions:
            return
        try:
            if not self.info().get("gameStarted"):
                return
            now, prev = self._positions(), self.last_positions
            changed = [(pid, prev[pid], now[pid]) for pid in now if pid in prev and prev[pid] != now[pid]]
            v = self.view() if changed else None
            for pid, src, dst in changed:
                piece = v.by_id.get(pid)
                if piece is None:
                    continue
                ok, why = self._drag_allowed(v, piece, src, dst)
                if ok:
                    prev[pid] = dst
                    if self._human_combat_open(piece.side) == "activation":
                        self.moved.add(pid)
                    continue
                if self._revert(pid, src):
                    where = dst[1] or dst[2] or "there"
                    self.say(f"Move undone: {piece.label} back to {src[1] or src[2]} - {why}")
                v = self.view()
        except Exception as exc:
            self._log_only(f"(the check of dragged units failed: {exc!r})")

    @staticmethod
    def _why_gone(piece):
        """Why a unit in the Eliminated box never returns (10.8, 12.3, 13.0)."""
        if piece.side == "Axis":
            return "eliminated German units never return (10.8)"
        if piece.kind != "hq" and (piece.stats or {}).get("mechanized"):
            return "eliminated Soviet mechanized units never return (12.3)"
        return ("it was lost in a supply check. Only Soviet foot units and HQs lost in combat come back "
                + ("(12.3, 13.0); other HQs in range can still activate its units" if piece.kind == "hq" else "(12.3)"))

    def _why_not_by_rail(self, v, side, h):
        """12.1 in words: why a reinforcement cannot enter at `h`."""
        hm = v.game.hexmap
        foes = {p.hex for p in v.units(other(side), "map")}
        zoc = v.enemy_zoc(side)
        track = lambda a: [n for n in hm.neighbours(a) if E._rail(hm, a, n)
                           and not (side == "Soviet" and E._start_line(hm, a, n))]
        if not track(h):
            return f"there is no railroad in {h}"
        if h in zoc:
            return f"{h} is in an enemy zone of control"
        sources, came, queue = set(E.Supply(v, side).sources), {h: None}, [h]
        for a in queue:                                   # along the rails, as if nobody were in the way
            if a in sources:
                way = []
                while a is not None:
                    way.append(a)
                    a = came[a]
                cut = next((x for x in reversed(way) if x in foes or x in zoc), None)
                if cut:
                    return (f"the railroad from {h} to your supply source is cut in {cut}, "
                            + ("which the enemy holds" if cut in foes else
                               "an enemy zone of control (it counts here even where your own units stand)"))
                break
            for n in track(a):
                if n not in came:
                    came[n] = a
                    queue.append(n)
        return f"the railroad in {h} does not lead to one of your supply sources"

    def _drag_allowed(self, v, piece, src, dst):
        st = self.st
        side = piece.side
        if st.get("over"):
            return False, "the game is over"
        if side in self.ai:
            return False, "that unit belongs to the AI's side"
        if st.get("review") == side or not st["setup"].get(side):
            if piece.kind == "hq":                            # 4.0 #4: the HQ never moves
                home = self._hq_setup_hex(piece, src[1])
                if not home:
                    return False, ("this HQ does not set up on the map - it arrives later as a "
                                   "reinforcement (4.0, 12.1)")
                if dst[1] != home:
                    return False, f"an HQ sets up on its own HQ hex, {home}, and stays there (4.0 #4)"
            return True, ""                                   # 4.0: the rest checked at Next
        act = st.get("act") or {}
        dest = dst[1]
        if act.get("stage") == "human" and act.get("side") == side:
            if act.get("combat"):
                return False, "your movement segment ended when you attacked (5.0 #4)"
            if piece.id not in (act.get("units") or []):
                return False, f"{piece.label} is not activated by this HQ (8.1/8.2)"
            if not dest:
                return False, "units move from hex to hex (9.1)"
            # any unit may be moved again, and in any order, until you attack or press Next
            # (user's ruling; 9.1 has units move one at a time) - always checked from where it
            # started this activation, so it can never go further than one legal move
            if dest not in self._legal_moves(piece.id):
                start = act['start'].get(piece.id)
                if frozenset((start, dest)) in getattr(v.game.hexmap, "lake_sides", ()):
                    return False, (f"a lake lies between {start} and {dest}: a lake can be neither "
                                   f"entered nor crossed (Terrain Effects Chart)")
                return False, (f"{dest} is beyond {piece.label}'s movement allowance from "
                               f"{act['start'].get(piece.id)} (9.2 TEC costs, +2 MP to enter/"
                               f"leave enemy ZOC, rivers, lakes, 9.3 strategic movement)")
            occ = v.at(dest)
            if any(p.side != side for p in occ):
                return False, f"{dest} holds enemy units (3.1)"
            if len(occ) > A.STACK_LIMIT:
                return False, f"{dest} would hold {len(occ)} units - the limit is {A.STACK_LIMIT} (3.1)"
            return True, ""
        if act.get("stage") == "place" and act.get("side") == side:
            if piece.id not in (act.get("avail") or []) or not dest:
                if src[2] == A.ELIMINATED_BOX:
                    return False, f"{piece.label} is out of the game for good: " + self._why_gone(piece)
                return False, "only units from your Available box enter now (12.1)"
            if dest not in E.reinforcement_hexes(v, side):
                return False, self._why_not_by_rail(v, side, dest) + " (12.1)"
            occ = v.at(dest)
            if any(p.side != side for p in occ) or len(occ) > A.STACK_LIMIT:
                return False, f"{dest} is full (3.1)"
            placed = [i for i in act.get("avail", []) if v.by_id.get(i) and v.by_id[i].hex]
            if len(placed) > act.get("due", 0):
                return False, f"only {act.get('due')} reinforcement(s) this turn (12.2)"
            return True, ""
        return False, "units only move during their own side's activation (5.0)"

    def _revert(self, pid, src):
        mp, hexname, box = src
        try:
            if hexname:
                self.game.b.move(pid, location=hexname, map=A.MAP, board=A.BOARD)
            elif box:
                self.game.b.move(pid, map=mp or DISPLAY, location=box)
            else:
                return False
            return True
        except Exception as exc:
            self.say(f"(could not undo that move: {exc})")
            return False

    # ================================================================ buttons
    def poll_buttons(self):
        """The module's toolbar buttons push commands into /api/ai/command; act on them."""
        last_check = 0.0
        while True:
            try:
                r = self.game.b._get("/ai/command")
                cmd = (r or {}).get("command")
                if cmd:
                    self.dispatch_button(cmd)
                elif self.watching and time.time() >= self.watch_at:
                    self.watch_step()
            except Exception:
                pass
            if time.time() - last_check > 30:
                last_check = time.time()
                self._announce_update()
            time.sleep(0.4)

    # ---- updates (web version in a GitHub codespace: web/start.sh flags new versions)
    @staticmethod
    def _update_dirs():
        """(repository folder, data folder) when running from a git checkout that can be
        updated - the codespace - else (None, None)."""
        app = os.environ.get("APP") or os.path.dirname(HERE)
        data = os.environ.get("DATA") or ""
        if os.path.isdir(os.path.join(app, ".git")) and data:
            return app, data
        return None, None

    def _announce_update(self):
        app, data = self._update_dirs()
        if not app or not os.path.exists(os.path.join(data, "update-available")):
            return
        if getattr(self, "_update_announced", False):
            return
        self._update_announced = True
        try:
            self.say("UPDATE: a new version of the AI is ready. When it suits you, press Update on "
                     "the toolbar: it saves this game, updates, restarts VASSAL and tells you "
                     "which save to load.")
        except Exception:
            pass

    def _update(self):
        """The Update button: save the game, pull the new version, restart VASSAL and the AI
        (web/start.sh starts them again)."""
        import subprocess
        app, data = self._update_dirs()
        if not app:
            self.say("Update: this copy is not a git checkout - get the latest zip instead "
                     "(the web version in a codespace updates itself).")
            return
        stamp = time.strftime("%Y%m%d-%H%M")
        save = os.path.join(data, "saves", f"before-update-{stamp}.vsav")
        saved = False
        try:
            if self.info().get("gameStarted"):
                os.makedirs(os.path.dirname(save), exist_ok=True)
                self.game.b.save_game(save)
                saved = True
        except Exception as exc:
            self.say(f"Update: could not save the game ({exc}) - nothing was changed.")
            return
        r = subprocess.run(["git", "-C", app, "pull", "--ff-only"], capture_output=True, text=True,
                           timeout=180)
        if r.returncode != 0:
            self.say("Update failed: " + (r.stderr or r.stdout).strip()[:300])
            return
        try:
            os.remove(os.path.join(data, "update-available"))
        except OSError:
            pass
        self.say("Updated. VASSAL restarts in a few seconds - reload the browser tab"
                 + (f", then in VASSAL's wizard choose Load saved game: {save}" if saved else "")
                 + ".")
        time.sleep(2)
        subprocess.run(["pkill", "-f", "VASSAL.launch.Player"], capture_output=True)
        os._exit(0)                       # web/start.sh starts the new AI too

    def dispatch_button(self, cmd):
        cmd = str(cmd).upper()
        try:
            if cmd in ("NEXT", "AI_ACT"):
                self.next_step()
            elif cmd == "END_TURN":
                self.end_turn()
            elif cmd == "MANSTEIN":
                self.play_manstein()
            elif cmd == "ZHUKOV":
                self.play_zhukov()
            elif cmd == "OPTIONS":
                self.show_options()
            elif cmd in ("SETUP",):
                self.next_step()
            elif cmd == "WATCH":
                self.toggle_watch()
            elif cmd == "I_AXIS":
                self.configure("Axis")
            elif cmd == "I_SOVIET":
                self.configure("Soviet")
            elif cmd == "UPDATE":
                self._update()
            elif cmd == "QUIT":
                self.say("Quit AI pressed - the AI sidecar stops. Start it again with AVA AI.bat.")
                os._exit(0)
        except Exception as exc:
            self.say(f"!! {cmd} failed: {exc}")

    def show_options(self):
        with self._op():
            w = self._waiting_for()
            self.say(f"Now: {w or 'press Next to continue'}")
            side = next(iter(self.human_sides()), "Axis")
            mode = self._human_combat_open(side)
            if mode:
                atts = self.attacks_only(side)
                if atts:
                    self.say(f"Attacks you can make ({len(atts)}): " + "; ".join(
                        f"{a['target']} by {'+'.join(a['labels'])} at {a['column']}" for a in atts[:10]))
                if mode == "activation":
                    act = self.st.get("act") or {}
                    left = [i for i in act.get("units", []) if i not in self.moved and i not in self.attacked]
                    v = self.view()
                    self.say("Not yet moved: " + ", ".join(v.by_id[i].label for i in left if i in v.by_id))
            return {"ok": True}

    # ================================================================ queries for the UI
    def legal_options(self, side):
        with self._op():
            mode = self._human_combat_open(side)
            if mode == "surprise":
                return self.surprise_attack_options()
            if mode != "activation":
                return [{"type": "next", "note": self._waiting_for() or "press Next"}]
            v = self.view()
            hq, active = self.activation_units(side)
            out = []
            act = self.st.get("act") or {}
            if not act.get("combat"):
                for u in active:
                    if u.id in self.moved or u.id in self.attacked:
                        continue
                    for h in sorted(self._legal_moves(u.id)):
                        if h != u.hex and v.stack_room(h, u.side) > 0:
                            out.append({"type": "move", "unit": u.id, "label": u.label, "to": h})
            out += self.attacks_only(side)
            out.append({"type": "end_activation", "side": side, "rule": "5.0"})
            return out

    def attacks_only(self, side):
        """Just the attacks - no movement enumeration, so a right-click answers fast."""
        mode = self._human_combat_open(side)
        if mode == "surprise":
            return self.surprise_attack_options()
        if mode != "activation":
            return []
        v = self.view()
        hq, active = self.activation_units(side)
        if hq is None:
            return []
        fresh = [u for u in active
                 if u.id not in self.attacked and u.id not in self.attacked_unit_ids and u.hex]
        if not fresh:
            return []
        out = [a for a in AC.attack_actions(v, fresh) if a["type"] == "attack"]
        return [a for a in out if a.get("target") not in self.attacked_hexes]

    def attacks_from_click(self, side, map_name, x, y):
        """Right-click: your unit -> its attacks/advance/loss menu; an enemy unit -> attacks on it."""
        with self._op():
            side = self._click_side(side)
            clicked = self._unit_at(map_name, x, y)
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
                mine = [a for a in acts if hexname in (a.get("hexes") or [])] or \
                       [a for a in acts if a.get("target") == hexname]
            marked_option, marked_note = None, ""
            if role == "target" and clicked is not None:
                marked = self._marked_units(side)
                if marked:
                    r = self._marked_attack(side, clicked, marked)
                    marked_option = (r.get("options") or [None])[0]
                    marked_note = r.get("note") or ""
            if not mine and not marked_option and not self._human_combat_open(side):
                note = self._waiting_for() or "it is not your activation - press Next"
            advance_to, advance_options, take_loss = None, [], 0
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
            return {"piece": label, "unit": clicked.id if clicked is not None else None,
                    "hex": hexname, "role": role, "own": role == "attacker",
                    "attacks": mine, "note": note,
                    "marked": marked_option, "markedNote": marked_note,
                    "badged": bool(clicked is not None and self._badge_on(clicked)),
                    "advanceTo": advance_to, "advanceOptions": advance_options,
                    "takeLoss": take_loss}

    def reach_from_click(self, map_name, x, y, name=None):
        """Left-click on one of your activated units: the hexes it may end its move in this
        activation, split into normal movement (9.2) and strategic movement only (9.3), from
        the hex it started the activation in - exactly what the move checker accepts. The
        plugin draws them (blue / light blue)."""
        with self._op():
            hm = self.game.hexmap
            out = {"normal": [], "strategic": [], "radius": round(0.33 * (hm.dx or 60)), "note": ""}
            u = self._unit_mark(name, map_name, x, y) if name else self._unit_at(map_name, x, y)
            if u is None or u.kind not in ("unit", "hq") or not u.hex:
                return out
            act = self.st.get("act") or {}
            if u.side not in self.human_sides() or act.get("stage") != "human" \
                    or u.id not in (act.get("units") or []):
                out["note"] = "not activated now"
                return out
            if act.get("combat"):
                out["note"] = "movement is over once you have attacked"
                return out
            start = (act.get("start") or {}).get(u.id, u.hex)
            v = self.view()
            import copy as _copy
            ghost = _copy.copy(u)
            ghost.hex = start
            normal = set(v.reachable(ghost, ignore_stacking=True))
            strategic = set(E.reachable_strategic(v, ghost, ignore_stacking=True)) - normal
            normal.add(start)

            def room(h):                     # 3.1 at the end of the move, the unit itself aside
                if h in (u.hex, start):
                    return True
                return v.stack_room(h, u.side) > 0

            pos = hm.pos
            out["unit"] = u.label
            out["start"] = {"hex": start, "x": pos[start][0], "y": pos[start][1]} if start in pos else None
            out["normal"] = [{"hex": h, "x": pos[h][0], "y": pos[h][1]}
                             for h in sorted(normal) if h in pos and room(h)]
            out["strategic"] = [{"hex": h, "x": pos[h][0], "y": pos[h][1]}
                                for h in sorted(strategic) if h in pos and room(h)]
            return out

    def _click_side(self, side):
        """The plugin sends its guess of your side; with Solo (you play both) the side that is
        acting right now is the one that clicks."""
        if self.human == "Solo":
            act = self.st.get("act") or {}
            if self.st.get("surprise") == "human":
                return "Axis"
            if act.get("side") in SIDES:
                return act["side"]
        if self.human in SIDES:
            return self.human
        return side if side in SIDES else "Axis"

    def _unit_at(self, map_name, x, y):
        try:
            x, y = float(x), float(y)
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
        """A marked counter: name AND position, because stacked units share a position."""
        try:
            x, y = float(x), float(y)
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

    def _marked_attack(self, side, target_unit, marked):
        """The attack on target_unit's hex by exactly the marked units, checked against the
        rules: {"target", "options": [one attack action] or [], "note": why not}."""
        with self._op():
            v = self.view()
            hexname = target_unit.hex
            bad = []
            mode = self._human_combat_open(side)
            if mode == "surprise":
                allowed = {u.id: u for d in E.surprise_attack(v).values() for u in d["units"]}
            elif mode == "activation":
                _, active = self.activation_units(side)
                allowed = {u.id: u for u in active}
            else:
                return {"target": hexname, "options": [],
                        "note": self._waiting_for() or "it is not your activation"}
            legal = []
            for u in marked:
                if u.id not in allowed:
                    bad.append(f"{u.label} is not activated right now")
                elif u.id in self.attacked_unit_ids:
                    bad.append(f"{u.label} has already attacked (10.1)")
                elif frozenset((u.hex, hexname)) in getattr(v.game.hexmap, "lake_sides", ()):
                    bad.append(f"{u.label} may not attack across the lake between {u.hex} and {hexname} (10.1, TEC)")
                elif u.hex not in v.game.hexmap.neighbours(hexname):
                    bad.append(f"{u.label} is not adjacent to {hexname}")
                elif not E.may_attack(v.game.hexmap, u, hexname):
                    bad.append(f"{u.label} may not attack across the red start line (9.1, 10.1)")
                else:
                    legal.append(u)
            if hexname in self.attacked_hexes:
                bad.append(f"{hexname} was already attacked this segment (10.1)")
                legal = []
            if not legal:
                return {"target": hexname, "options": [], "note": "; ".join(bad)}
            surprise = mode == "surprise"
            combat = E.plan_combat(v, legal, hexname, ignore_rivers=surprise,
                                   excluded_from_defense=self.just_retreated)
            if combat.cancelled:
                return {"target": hexname, "options": [],
                        "note": f"{combat.attack_total:g} vs {combat.defense_total} is below 1:1 after terrain - not allowed (10.3)"}
            option = {"type": "attack", "side": side, "target": hexname,
                      "attackers": [u.id for u in legal], "labels": [u.label for u in legal],
                      "hexes": sorted({u.hex for u in legal}),
                      "attack_total": combat.attack_total, "defense_total": combat.defense_total,
                      "column": combat.column_name, "surprise": surprise,
                      "rule": "15.1" if surprise else "10.1-10.4"}
            return {"target": hexname, "options": [option], "note": "; ".join(bad)}

    # ---- compatibility with older scripts

# ---------------------------------------------------------------------- HTTP control panel
PAGE = """<!doctype html><html><head><title>AVA - AI control</title>
<style>body{font:14px system-ui;margin:20px;max-width:980px}button,select{font-size:15px;padding:7px 10px;margin:3px}
pre{background:#f4f4f4;padding:10px;overflow:auto;max-height:420px}.box{border:1px solid #ccc;border-radius:8px;padding:10px;margin:8px 0}
#wait{font-size:16px;font-weight:600;color:#8a3b00}</style></head><body>
<h2>A Victory Awaits - AI control</h2>
<div class="box"><b>1. Who am I?</b><br>
<select id="myside"><option>Axis</option><option>Soviet</option><option value="Solo">Both (no AI)</option><option value="AI">Neither (AI vs AI)</option></select>
<button onclick="cfg()">Set</button> <span id="who"></span></div>
<div class="box"><b>2. Play</b> <span id="wait"></span><br>
<button onclick="post('/next',{})">Next</button>
<button onclick="post('/manstein',{})">Manstein</button>
<button onclick="post('/zhukov',{})">Zhukov</button>
<button onclick="post('/act',{action:{type:'end_turn'}})">End turn</button>
<button onclick="opts()">Show my options</button></div>
<div class="box"><b>3. State</b><pre id="state">...</pre></div>
<pre id="out"></pre>
<script>
let st={};
function cfg(){post('/config',{human:document.getElementById('myside').value});}
function opts(){fetch('/options?side='+(st.humanSide||'Axis')).then(r=>r.json()).then(j=>document.getElementById('out').textContent=JSON.stringify(j,null,1));}
function load(){fetch('/state').then(r=>r.json()).then(s=>{st=s;document.getElementById('state').textContent=JSON.stringify(s,null,1);document.getElementById('who').textContent=' you: '+(s.humanSide||'?')+' | AI: '+(s.aiSides.join(',')||'none');document.getElementById('wait').textContent=s.waitingFor?('- waiting for: '+s.waitingFor):'';});}
function post(u,b){fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json()).then(j=>{document.getElementById('out').textContent=JSON.stringify(j,null,1);load();});}
load();setInterval(load,3000);
</script></body></html>"""


def serve(ctl, port):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            body = json.dumps(obj, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                from urllib.parse import urlparse, parse_qs
                q = parse_qs(urlparse(self.path).query)
                if self.path.startswith("/reach"):
                    return self._send(ctl.reach_from_click(
                        (q.get("map") or ["Maps"])[0], float((q.get("x") or [0])[0]),
                        float((q.get("y") or [0])[0]), (q.get("name") or [None])[0]))
                if self.path.startswith("/attacks"):
                    return self._send(ctl.attacks_from_click(
                        (q.get("side") or ["Axis"])[0], (q.get("map") or ["Maps"])[0],
                        float((q.get("x") or [0])[0]), float((q.get("y") or [0])[0])))
                if self.path.startswith("/state"):
                    return self._send(ctl.state())
                if self.path.startswith("/vp"):             # the counter: never waits for a busy AI
                    p = dict(getattr(ctl, "points", None) or {})
                    p["watch"] = "on" if ctl.watching else "paused" if ctl.human == "AI" else ""
                    news = p.pop("news", None)
                    if news and time.time() - news["at"] < 90:
                        p["news"] = news["text"]
                    return self._send(p)
                if self.path.startswith("/options"):
                    side = (q.get("side") or ["Axis"])[0]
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
            except Exception as exc:
                self._send({"error": str(exc)}, 500)

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                p = self.path
                if p.startswith("/guard"):
                    ctl.guard = bool(body.get("on", True))
                    return self._send({"ok": True, "guard": ctl.guard})
                if p.startswith("/config"):
                    return self._send(ctl.configure(body.get("human"), body.get("ai")))
                if p.startswith("/next") or p.startswith("/setup") or p.startswith("/ai/"):
                    return self._send(ctl.next_step())
                if p.startswith("/manstein"):
                    return self._send(ctl.play_manstein())
                if p.startswith("/zhukov"):
                    return self._send(ctl.play_zhukov())
                if p.startswith("/act"):
                    return self._send(ctl.execute_action(body.get("action", {})))
                self._send({"error": "unknown"}, 404)
            except Exception as exc:
                self._send({"error": str(exc)}, 500)

    print(f"control panel: http://127.0.0.1:{port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", default="", help="Axis, Soviet or both")
    ap.add_argument("--human", default=None, help="Axis, Soviet, Solo (both) or AI (neither)")
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    ai = None
    if a.ai.strip():
        ai = set(SIDES) if a.ai.strip().lower() == "both" else {a.ai.strip().title()}
    ctl = Controller(ai, a.human, load_config=(ai is None and a.human is None))
    try:                     # a button press left over from an earlier session must not fire
        for _ in range(50):
            r = ctl.game.b._get("/ai/command")
            if not (r or {}).get("command"):
                break
    except Exception:
        pass
    threading.Thread(target=ctl.poll_buttons, daemon=True).start()
    ctl.start_guard()
    weights_note, look = ctl.notes
    print("ruleset", E.rules_version(), "| human:", ctl.human, "| AI:", sorted(ctl.ai) or "none",
          "|", weights_note, "|", look, flush=True)
    try:
        with ctl._op():         # a game already open gets its "AI sidecar ready" line now;
            pass                # one opened later gets it from the guard's next tick (_sync_state)
    except Exception:
        pass
    serve(ctl, a.port)


if __name__ == "__main__":
    main()
