#!/usr/bin/env python3
"""
reds_control.py - the Reds! AI in VASSAL: the sidecar that runs the game.

The C++ general (reds_general.dll / .so, through reds_general.py) holds the rules and the AI.
This program connects it to the live VASSAL module through the AI bridge plugin:

    * the game itself is a seed plus the record of every decision, kept in the module's global
      property RedsAiState - so File > Save keeps it, and a loaded save goes on exactly;
    * after every step it puts the VASSAL board in line with the general's: units, disordered
      sides, Control / Resource Control / Done markers, turn and resource markers, seas, gold,
      Red Terror - and posts the general's log lines in the chat;
    * your decisions: drag units in your activation or strategic movement (each drag is checked
      by the general and undone, with the reason, if the rules forbid it), Fight for attacks,
      Next when you are done, and a dialog for every other choice (the general's own choice
      ticked already);
    * the general's activations are shown one at a time.

    python reds_control.py                    # you play the side you took in VASSAL
    python reds_control.py --think 0          # the general without look-ahead (faster)

The toolbar buttons (Next, Fight, Undo, I=Red, I=White, Watch AI, Quit AI) come in through the
bridge's command queue. Served on http://127.0.0.1:8780/ for the plugin:
    GET /status      the toolbar label (turn, resources, withdrawal, news)
    GET /reach       left-click: where a unit of yours may move now
    GET /state       what the sidecar is waiting for
"""
import argparse
import json
import os
import random
import re
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from reds_general import RULES, General, GeneralError      # noqa: E402

ROOT = os.path.dirname(HERE)
PIECE_MAP = os.path.join(ROOT, "data", "reds_vassal.json")
LOG_FILE = os.path.join(HERE, "reds_ai_sidecar.log")
STATE_PROPERTY = "RedsAiState"
CROSS_PROPERTY = "AiAttackedHexes"
MAIN = "Main Map"
HEX_RADIUS = 66                 # a click or a drop this close to a hex centre is in that hex
SIDES = {"red": "Red", "white": "White"}
TAG = {"red": "R", "white": "W"}
SCENARIOS = ("1918-21", "1918-19")
SHOW_AI_SECONDS = 1.2           # how long each of the general's activations stays on screen

# The random event tables (6.3), for the chat
EVENTS = {
    "Red": {2: "political intrigue: the initiative goes to the Reds", 3: "a Red leader", 4: "a Red partisan",
            5: "White corruption (+1 to White rallies this turn)", 6: "Semenov raid (+1 to Siberian rallies this turn)",
            7: "a Red armoured train", 8: "Red Terror", 9: "a Red river flotilla (not in winter)", 10: "a Red leader",
            11: "a Red aircraft", 12: "a Red leader"},
    "White": {2: "the Freikorps (after turn B)", 3: "typhus: a full-strength Red unit is disordered",
              4: "a White tank (after turn B, before the Major Allied Withdrawal)",
              5: "an amphibious invasion or a cavalry raid", 6: "AIF offensive (the AIF may attack this turn)",
              7: "a White armoured train", 8: "a White partisan", 9: "a White river flotilla (not in winter)",
              10: "a White aircraft (before the Major Allied Withdrawal)",
              11: "political intrigue: a Red leader is removed and the initiative goes to the Whites",
              12: "Wrangel replaces Denikin (after turn C)"},
}
RESULTS = {"a": "attacker's largest unit disordered", "ad": "both largest units disordered",
           "d": "defender's largest unit disordered", "A": "all attackers disordered",
           "D": "all defenders disordered", "R": "retreat"}


def log(text):
    line = time.strftime("%H:%M:%S ") + text
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


class BridgeError(RuntimeError):
    pass


class Bridge:
    """The AI bridge inside VASSAL (http://127.0.0.1:8775/api)."""

    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}/api"

    def _call(self, method, path, body=None, timeout=30):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
            req.add_header("X-AIBridge", "1")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                why = json.loads(e.read().decode("utf-8")).get("error", str(e))
            except Exception:
                why = str(e)
            raise BridgeError(why) from None
        except (urllib.error.URLError, OSError) as e:
            raise BridgeError(f"VASSAL is not answering ({e})") from None

    def get(self, path, timeout=30):
        return self._call("GET", path, None, timeout)

    def post(self, path, timeout=30, **body):
        return self._call("POST", path, body, timeout)

    def info(self):
        return self.get("/info", 5)

    def pieces(self, props=True):
        return self.get("/pieces?props=1" if props else "/pieces", 30)

    def move(self, pid, mp, x, y):
        return self.post("/move", piece=pid, map=mp, x=int(x), y=int(y))

    def command(self, pid, name):
        return self.post("/command", piece=pid, command=name)

    def chat(self, text):
        return self.post("/chat", text=text)

    def ask(self, title, message, options, multi=False, lo=None, hi=None, default=()):
        body = {"title": title, "message": message, "options": list(options), "multi": multi,
                "default": list(default)}
        if lo is not None:
            body["min"] = lo
        if hi is not None:
            body["max"] = hi
        r = self.post("/ask", timeout=3700, **body)
        return None if r.get("cancelled") else r.get("choice", [])

    def prop(self, name):
        for p in self.get("/properties", 10):
            if p.get("name") == name:
                return p.get("value") or ""
        return None

    def set_prop(self, name, value):
        return self.post("/property", name=name, value=value)

    def create(self, slot, mp, x, y):
        return self.post("/create", slot=slot, map=mp, x=int(x), y=int(y))["piece"]["id"]

    def delete(self, pid):
        return self.post("/delete", piece=pid)

    def center(self, mp, x, y):
        return self.post("/center", map=mp, x=int(x), y=int(y))

    def command_queue(self):
        return self.get("/ai/command", 5).get("command") or ""


class Director:
    """One game of Reds! between you and the general, played on the VASSAL board."""

    def __init__(self, bridge, general, think):
        self.b = bridge
        self.engines = {RULES: general}    # rules number -> the library that plays them
        self.think = think
        d = general.data()
        self.hexes = {h[0]: {"x": h[1], "y": h[2], "terrain": h[3], "front": h[4], "region": h[5],
                             "city": h[6], "name": h[12]} for h in d["hexes"]}
        self.units = {u[0]: {"name": u[1], "side": u[2], "faction": u[3], "type": u[4]} for u in d["units"]}
        with open(PIECE_MAP, encoding="utf-8") as f:
            self.vm = json.load(f)
        self.pid = {u: v["piece"] for u, v in self.vm["units"].items()}
        self.uid = {v: u for u, v in self.pid.items()}
        self.lock = threading.RLock()
        self.st = None                 # the game: seed, scenario, human, record, posted ...
        self.res = None                # the general's last answer
        self.written = None            # RedsAiState as we last wrote it
        self.positions = {}            # unit piece id -> (map, x, y) where the board has it
        self.watch = ""                # "" / "on" / "paused"
        self.news, self.news_until = "", 0.0
        self.waiting = ""              # what the sidecar waits for, in words
        self.quit = False
        self._shown = False            # Watch AI: one of the general's activations shown
        self.gold_at = None

    @property
    def G(self):
        """The engine of this game: a game begun before a change of the rules goes on with the old ones."""
        rules = self.st.get("rules", 1) if self.st else RULES
        if rules not in self.engines:
            self.engines[rules] = General(rules=rules)
        return self.engines[rules]

    @property
    def plans(self):
        """The trained plans that go with this game's engine."""
        return self.G.plans()

    # ------------------------------------------------------------------ helpers
    def say(self, text):
        log("say: " + text)
        try:
            self.b.chat(text)
        except BridgeError as e:
            log(f"(chat failed: {e})")

    def hex_at(self, x, y):
        best, bd = None, HEX_RADIUS * HEX_RADIUS
        for h, v in self.hexes.items():
            d = (v["x"] - x) ** 2 + (v["y"] - y) ** 2
            if d < bd:
                best, bd = h, d
        return best

    def hname(self, h):
        if not h or h == "-":
            return "none"
        v = self.hexes.get(h)
        return f"{h} {v['name']}" if v and v["name"] else str(h)

    def uname(self, u):
        if not u or u == "-":
            return "none"
        v = self.units.get(u)
        return v["name"] if v else str(u)

    def pretty(self, text):
        """The general's words for people: unit names for unit codes, city names after hex numbers,
        what a random event is."""
        m = re.search(r"\b(Red|White) random event (\d+)\b", text)
        if m:
            what = EVENTS[m.group(1)].get(int(m.group(2)), "")
            text = text.replace(m.group(0), f"{m.group(1)} random event (rolled {m.group(2)}): {what}")

        def unit(mo):
            return " + ".join(self.uname(x) if x in self.units else x for x in mo.group(0).split("+"))
        text = re.sub(r"\b[A-Z][A-Z0-9]{1,7}(\+[A-Z][A-Z0-9]{1,7})*\b",
                      lambda mo: unit(mo) if any(x in self.units for x in mo.group(0).split("+")) else mo.group(0), text)
        text = re.sub(r"\b\d{4}\b", lambda mo: self.hname(mo.group(0)) if mo.group(0) in self.hexes else mo.group(0), text)
        return text

    def where(self, u):
        for x, loc, dis, done in self.res["units"]:
            if x == u:
                return loc
        return None

    def human(self):
        return self.st["human"] if self.st else "red"

    def tag(self):
        return TAG.get(self.human(), "R")

    def pending(self):
        return (self.res or {}).get("pending")

    def my_turn(self, *kinds):
        p = self.pending()
        return bool(p) and p.get("side", "").lower() == self.human() and (not kinds or p["kind"] in kinds)

    # ------------------------------------------------------------------ the game state
    def save(self):
        text = json.dumps(self.st, separators=(",", ":"))
        if text != self.written:
            self.b.set_prop(STATE_PROPERTY, text)
            self.written = text

    def step(self, extra_line=None, pause=True):
        """Ask the general to play on from the record (plus one new line of yours). A line the
        rules refuse comes back as an error, and the record stays as it was."""
        rec = list(self.st["record"]) + ([extra_line] if extra_line else [])
        human = self.human() if self.st["human"] in SIDES else "none"
        r = self.G.step(self.st["seed"], self.st["scenario"], human, self.think, self.plans, rec,
                        pause=len(rec) + 1 if pause else None,
                        optional=bool(self.st.get("optional")))        # a game saved before they were in goes on without
        if r.get("error") and extra_line:
            return r["error"]
        self.res = r
        self.st["record"] = r["record"]
        self.save()
        return None

    def new_game(self, info):
        side = {"Reds": "red", "Whites": "white"}.get(info.get("mySide") or "")
        if side is None:
            c = self.b.ask("Reds! against the AI", "Which side do you play?",
                           ["The Reds", "The Whites", "Neither: watch the AI play both sides"], default=[0])
            side = ["red", "white", "none"][c[0] if c else 0]
        c = self.b.ask("Reds! against the AI", "Which scenario?",
                       ["1918-1921 campaign (24 turns; Red must win outright by turn 24)",
                        "1918-1919 (short; Red wins if the Allies withdraw, 4.4)"], default=[0])
        scen = SCENARIOS[c[0] if c else 0]
        self.st = {"v": 1, "seed": random.randrange(1, 2 ** 31), "scenario": scen, "human": side,
                   "record": [], "posted": 0, "optional": 1, "rules": RULES}           # the optional rules 21.1-21.4
        self.watch = "paused" if side == "none" else ""
        self.step()
        self.sync()
        who = {"red": "the Reds", "white": "the Whites", "none": "neither side"}[side]
        look = f"thinks ahead ({self.think} ideas a decision)" if self.think else "no look-ahead"
        self.say(f"Reds AI ready: scenario {scen}, you play {who} against the C++ general ({look}). "
                 "Press Next to begin.")
        self.waiting = "Next to begin"

    def adopt(self, text):
        """A game the module already holds (a loaded save, or a restart of this program)."""
        self.st = json.loads(text)
        self.written = text
        self.watch = "paused" if self.st["human"] == "none" else ""
        self.step()
        self.sync()
        self.post_log(quiet=True)
        self.waiting = self.describe_wait()
        self.say(f"Reds AI: game picked up at turn {self.res['turn']} ({len(self.st['record'])} decisions so far). "
                 + self.describe_wait())

    def check_game(self):
        """Called often: notices a new game, a loaded save, or that the game was closed."""
        info = self.b.info()
        if not info.get("gameStarted"):
            if self.st is not None:
                log("game closed")
            self.st, self.res, self.written = None, None, None
            return False
        text = self.b.prop(STATE_PROPERTY)
        if text is None:
            if self.st is None:
                self.say("Reds AI: this module has no RedsAiState property - use Reds_v4.31-AI.vmod.")
                self.st = {"broken": True}
            return False
        if self.st and self.st.get("broken"):
            return False
        if not text:
            if self.st is None or self.written:
                self.st, self.res, self.written = None, None, None
                self.new_game(info)
            return True
        if text != self.written:
            self.adopt(text)
        return True

    # ------------------------------------------------------------------ playing on
    def run(self, one=False):
        """Play on until you have something to decide (or, with one=True, for one of the
        general's activations: Watch AI). Your dialogs come up on the way."""
        for _ in range(4000):
            p = self.pending()
            if p is None:
                self.game_over()
                return
            if p["kind"] == "pause":
                if one and self._shown:
                    return
                self._shown = True
                self.clear_moved()
                self.step()
                self.sync()
                self.post_log()
                self.show_activation()
                if not one and self.pending() and self.pending()["kind"] == "pause":
                    time.sleep(SHOW_AI_SECONDS)
                continue
            if p["kind"] in ("activation", "strategic"):
                if self.nothing_to_do(p):
                    what = f"{p['chit']} activation" if p["kind"] == "activation" else "strategic movement"
                    self.say(f"Your {what}: none of your units can move or attack - it passes.")
                    err = self.step(f"{self.tag()} {'act' if p['kind'] == 'activation' else 'strategic'} end")
                    if err:
                        self.say(f"Reds AI: {err}")
                        return
                    self.sync()
                    self.post_log()
                    continue
                self.start_moves()
                return
            line = self.question(p)
            if line is None:
                self.waiting = "your answer (press Next)"
                self.say("Reds AI: waiting for your answer - press Next to see the question again.")
                return
            err = self.step(line)
            if err:
                self.say(f"Reds AI: that answer was refused - {err}")
                continue
            self.sync()
            self.post_log()

    def my_turn_started(self):
        """Has this activation or strategic movement of yours already seen a move?"""
        rec = self.st["record"]
        kind = "act" if self.my_turn("activation") else "strategic"
        return bool(rec) and rec[-1].startswith(f"{self.tag()} {kind} ") and not rec[-1].endswith(" end")

    @staticmethod
    def nothing_to_do(p):
        if p["kind"] == "activation":
            return not p.get("targets") and not any(u.get("to") or u.get("garrison") or u.get("raid") or u.get("land")
                                                    for u in p.get("units", []))
        return not p.get("units") and not p.get("gold")

    def next(self):
        p = self.pending()
        if p is None:
            if self.res and self.res.get("winner") not in (None, "", "None"):
                self.game_over()
            return
        if self.my_turn("activation", "strategic") and not self.over_full_ok():
            return
        if self.my_turn("activation"):
            self.end_moves(f"{self.tag()} act end")
        elif self.my_turn("strategic"):
            self.end_moves(f"{self.tag()} strategic end")
        self._shown = False
        self.run(one=self.st["human"] == "none")

    def over_full_ok(self):
        """9.1: hexes over the stacking limits lose units when the step ends. False: go on moving."""
        over = self.pending().get("over")
        if not over:
            return True
        c = self.b.ask("Reds!: too many units", "Over the stacking limits: " + ", ".join(self.hname(h) for h in over)
                       + ". What is too much there is eliminated when your movement ends (9.1).",
                       ["Go back and move units out", "End the movement all the same"], default=[0])
        return bool(c) and c[0] == 1

    def end_moves(self, line):
        err = self.step(line)
        if err:
            self.say(f"Reds AI: {err}")
            return
        self.sync()
        self.post_log()

    def game_over(self):
        r = self.res
        w = r.get("winner")
        if w in (None, "", "None"):
            return
        self.waiting = "nothing: the game is over"
        if not self.st.get("over"):
            self.st["over"] = True
            self.save()
            self.say(f"*** GAME OVER at turn {r['turn']}: the {w}s win. "
                     f"(Red resources {r['resources']['Red']}, Allied withdrawal {r['withdrawal']}, Poland {r['poland']}) ***")
            self.news, self.news_until = f"The {w}s win", time.time() + 3600

    # ------------------------------------------------------------------ your activation and strategic movement
    def start_moves(self):
        p = self.pending()
        if not self.my_turn_started():
            self.clear_moved()
        if p["kind"] == "activation":
            units = [u for u in p["units"] if u.get("to") or u.get("garrison")]
            names = ", ".join(self.uname(u["id"]) for u in p["units"][:12])
            more = "" if len(p["units"]) <= 12 else f" and {len(p['units']) - 12} more"
            self.waiting = f"your {p['chit']} activation"
            if not p.get("combat"):
                self.say(f"YOUR ACTIVATION: {p['chit']}. Activated: {names}{more}. Drag them (click a unit to see "
                         "where it may go), press Fight to attack, Undo to take a move back, Next when done.")
            else:
                self.say(f"Your {p['chit']} activation goes on: attack with Fight, or press Next when done.")
            first = next((u for u in (units or p["units"])), None)
            if first:
                self.center_on_unit(first["id"])
        else:
            self.waiting = "your strategic movement"
            self.say("YOUR STRATEGIC MOVEMENT (10.2): drag units between your cities by rail, river or sea "
                     f"(click a unit to see where it may go). {p.get('limits', '')}. Next when done.")
        self.remember_positions()

    def center_on_unit(self, u):
        loc = self.where(u)
        if loc in self.hexes:
            try:
                self.b.center(MAIN, self.hexes[loc]["x"], self.hexes[loc]["y"])
            except BridgeError:
                pass

    def remember_positions(self, pieces=None):
        pieces = pieces if pieces is not None else self.b.pieces(props=False)
        self.positions = {p["id"]: (p["map"], p["x"], p["y"]) for p in pieces if p["id"] in self.uid}
        self.gold_at = None
        for gid in self.vm["markers"]["gold"][:1]:
            for p in pieces:
                if p["id"] == gid:
                    self.gold_at = (p["map"], p["x"], p["y"])

    def check_drags(self):
        """A unit of yours that has moved since we last put the board in order: check the move
        with the general, keep it or put the unit back with the reason."""
        if not self.positions or self.st is None or self.res is None:
            return
        pieces = self.b.pieces(props=False)
        moved = [p for p in pieces if p["id"] in self.positions
                 and self.positions[p["id"]] != (p["map"], p["x"], p["y"])]
        gold = None
        gid = self.vm["markers"]["gold"][0]
        for p in pieces:
            if p["id"] == gid and self.gold_at and self.gold_at != (p["map"], p["x"], p["y"]):
                gold = p
        if not moved and not gold:
            return
        groups = {(self.positions[p["id"]], (p["map"], p["x"], p["y"])) for p in moved}
        if len(groups) > 2:
            # a drag moves one unit or one stack: this is something else (VASSAL's own undo, a
            # load): put the board back as the game has it, without a word per piece
            log(f"board changed outside a drag: {len(moved)} pieces in {len(groups)} places, e.g. "
                + "; ".join(f"{self.uid[p['id']]} {self.positions[p['id']]} -> {(p['map'], p['x'], p['y'])}" for p in moved[:4]))
            self.sync()
            self.say("Reds AI: the board was put back in line with the game (only your own activated units move, "
                     "one unit or stack at a time).")
            return
        changed = False
        # in a stack the infantry and cavalry go first: a train, flotilla or tank may only end with one of them (20.3)
        moved.sort(key=lambda p: self.units[self.uid[p["id"]]]["type"] in ("armored_train", "river_flotilla", "tank"))
        for p in moved:
            u = self.uid[p["id"]]
            ok, why = self.try_drag(u, p)
            if ok:
                changed = True
                continue
            src = self.positions[p["id"]]
            try:
                self.b.move(p["id"], *src)
            except BridgeError as e:
                log(f"could not put {u} back: {e}")
            self.say(f"Move undone: {self.uname(u)} - {why}")
        if gold:
            dest = self.hex_at(gold["x"], gold["y"]) if gold["map"] == MAIN else None
            ok = False
            if self.my_turn("strategic") and dest:
                err = self.step(f"{self.tag()} strategic gold {dest}")
                ok = err is None
                why = err or ""
            else:
                why = "the gold moves only in your strategic movement (10.2), by rail or river"
            if ok:
                changed = True
            else:
                try:
                    self.b.move(gid, *self.gold_at)
                except BridgeError:
                    pass
                self.say(f"Gold move undone - {why}")
        if changed:
            self.sync()
            self.post_log()
            if self.my_turn("activation", "strategic") and self.pending().get("over"):
                self.say("Over the stacking limits for now: " + ", ".join(self.hname(h) for h in self.pending()["over"])
                         + ". Move units out before your movement ends, or the excess is eliminated (9.1).")
            if not self.my_turn("activation", "strategic"):
                self.run()
        else:
            self.remember_positions()

    def try_drag(self, u, piece):
        side = self.units[u]["side"]
        if side not in ("Red", "White"):             # Makhno's men fight for whichever side he joined
            side = self.res.get("makhno")
        if self.st.get("over"):
            return False, "the game is over"
        if self.st["human"] not in SIDES or SIDES[self.human()] != side:
            return False, "that unit belongs to the AI's side"
        dest = self.hex_at(piece["x"], piece["y"]) if piece["map"] == MAIN else None
        loc = self.where(u)
        p = self.pending()
        if self.my_turn("activation"):
            if self.units[u]["type"] == "garrison" and dest:
                # 20.5: a garrison goes into a city where an activated unit of yours began or which it entered
                for a in p["units"]:
                    if dest in (a.get("cities") or []):
                        err = self.step(f"{self.tag()} act garrison {a['id']} {dest}")
                        return (True, "") if err is None else (False, err)
                return False, ("a garrison is placed in a city where one of your activated infantry or cavalry units "
                               "began or which it entered in this movement, one per city, before you attack (20.5)")
            entry = next((a for a in p["units"] if a["id"] == u), None)
            if not dest:
                return False, "units move from hex to hex on the map"
            if dest == loc:
                return True, ""
            if entry is None:
                return False, f"it is not activated in this {p['chit']} activation (7.10)"
            if p.get("combat"):
                return False, "your movement ended when you attacked (7.10: all movement, then combat)"
            if entry.get("moved"):
                return False, "it has moved already in this activation (press Undo to take that move back)"
            if dest not in (entry.get("to") or []):
                return False, (f"{self.hname(dest)} is out of its reach from {self.hname(loc)} "
                               "(10.6 movement points, terrain, rivers, enemy zones of control, stacking)")
            err = self.step(f"{self.tag()} act move {u} {dest}")
            return (True, "") if err is None else (False, err)
        if self.my_turn("strategic"):
            if not dest:
                return False, "units move from hex to hex on the map"
            if dest == loc:
                return True, ""
            entry = next((a for a in p["units"] if a["id"] == u), None)
            if entry is None:
                return False, ("it cannot move strategically now (10.2: infantry and cavalry in supply, from a "
                               "friendly city, within your manpower limits; once a turn)")
            for mode in ("rail", "river", "sea"):
                if dest in (entry.get(mode) or []):
                    err = self.step(f"{self.tag()} strategic {mode} {u} {dest}")
                    return (True, "") if err is None else (False, err)
            return False, f"{self.hname(dest)} cannot be reached by rail, river or sea from {self.hname(loc)} (10.2)"
        if dest and dest == loc:
            return True, ""
        return False, "units move only in their own activation or strategic movement - " + self.describe_wait()

    def undo(self):
        if not self.my_turn("activation", "strategic"):
            self.say("Undo works in your activation or strategic movement, for moves only.")
            return
        rec = self.st["record"]
        t = self.tag()
        kind = "act" if self.my_turn("activation") else "strategic"
        last = rec[-1] if rec else ""
        if not last.startswith(f"{t} {kind} "):
            self.say("Nothing to undo in this activation yet.")
            return
        if " attack " in last or kind == "act" and self.pending().get("combat"):
            self.say("Attacks cannot be taken back (the dice have been rolled).")
            return
        self.st["record"] = rec[:-1]
        self.step()
        self.sync()
        self.say(f"Undone: {last.split(' ', 2)[2]}")
        self.remember_positions()

    # ------------------------------------------------------------------ Fight
    def fight(self):
        if not self.my_turn("activation"):
            self.say("Fight works in your own activation. " + self.describe_wait())
            return
        p = self.pending()
        options, acts = [], []
        for t in p.get("targets", []):
            dfn = ", ".join(self.uname(x) for x in t["defenders"])
            options.append(f"Attack {self.hname(t['hex'])} ({dfn}) with up to {len(t['attackers'])} unit(s)")
            acts.append(("attack", t))
        if not p.get("combat"):
            ports = {}
            for a in p["units"]:
                if a.get("raid"):
                    options.append(f"Send {self.uname(a['id'])} raiding: the Cavalry Raid marker (20.4)")
                    acts.append(("raid", a))
                if a.get("land"):
                    ports.setdefault((self.where(a["id"]), self.units[a["id"]]["type"]), []).append(a)
            for (port, kind), units in ports.items():
                options.append(f"Land {kind} from {self.hname(port)}: the Amphibious Invasion marker (20.2)")
                acts.append(("land", units))
            offered = set()
            for a in p["units"]:
                for h in a.get("cities") or []:
                    if h not in offered:
                        offered.add(h)
                        options.append(f"Place a garrison in {self.hname(h)} ({self.uname(a['id'])} was there, 20.5)")
                        acts.append(("garrison", (a, h)))
        if not options:
            self.say("Fight: no attack is possible for your activated units right now (press Next when done).")
            return
        c = self.b.ask("Fight", "Choose an attack (movement ends with your first attack):", options, default=[0])
        if not c:
            return
        what, t = acts[c[0]]
        if what in ("garrison", "raid", "land"):
            if what == "garrison":
                line = f"garrison {t[0]['id']} {t[1]}"
            elif what == "raid":
                line = f"raid {t['id']}"
            else:
                line = self.landing(t)
            err = self.step(f"{self.tag()} act {line}") if line else None
            if err:
                self.say(f"Refused - {err}" + (" (one kind of unit from one port, up to three manpower points of infantry "
                                               "or two of cavalry, 20.2)" if what == "land" else ""))
            self.sync()
            self.post_log()
            self.remember_positions()
            return
        if not self.over_full_ok():
            return
        att = t["attackers"]
        names = [f"{self.uname(u)} (in {self.hname(self.where(u))})" for u in att]
        c = self.b.ask("Fight: attackers", f"Which units attack {self.hname(t['hex'])}?", names, multi=True,
                       lo=1, hi=len(att),          # partisans attack alone (11.2)
                       default=[i for i, u in enumerate(att) if self.units[u]["type"] != "partisan"] or [0])
        if not c:
            return
        chosen = [att[i] for i in c]
        air = nav = "-"
        if p.get("air"):
            c = self.b.ask("Fight: air support", "Add an aircraft to the attack (20.1)?",
                           ["No aircraft"] + [self.uname(a) for a in p["air"]], default=[0])
            if c is None:
                return
            if c and c[0] > 0:
                air = p["air"][c[0] - 1]
        if p.get("naval"):
            c = self.b.ask("Fight: naval support", "Add a naval flotilla (20.7)?",
                           ["No flotilla"] + [self.uname(a) for a in p["naval"]], default=[0])
            if c is None:
                return
            if c and c[0] > 0:
                nav = p["naval"][c[0] - 1]
        odds = self.G.odds(self.st["seed"], self.st["scenario"], self.human(), self.think, self.plans,
                           self.st["record"], t["hex"], chosen, air, nav, optional=bool(self.st.get("optional")))
        if not odds.get("ok"):
            self.say(f"Fight: that attack is not allowed - {odds.get('why', 'check the attackers')}")
            return
        res = ", ".join(f"{k} {v}/36" for k, v in odds["results"].items())
        c = self.b.ask("Fight: roll?", f"Odds column {odds['column']}. Possible results: {res}.\nRoll the dice?",
                       ["Roll", "Cancel"], default=[0])
        if not c or c[0] != 0:
            return
        line = f"{self.tag()} act attack {t['hex']} {'+'.join(chosen)} {air} {nav}"
        err = self.step(line)
        if err:
            self.say(f"Fight refused - {err}")
            return
        self.sync()
        self.post_log()
        self.run()

    def landing(self, units):
        """20.2: which units of a port land, and where. The action, or None when you closed a dialog."""
        c = self.b.ask("Amphibious invasion: units", "Which units land (up to three manpower points of infantry or two of cavalry)? "
                       "They may not move afterwards but may attack.", [self.uname(a["id"]) for a in units],
                       multi=True, lo=1, hi=len(units), default=[0])
        if not c:
            return None
        chosen = [units[i] for i in c]
        hexes = [h for h in chosen[0]["land"] if all(h in a["land"] for a in chosen)]
        cities = [h for h in hexes if self.hexes[h]["city"]]
        hexes = cities + [h for h in hexes if h not in cities]
        if not hexes:
            self.say("Those units cannot land together anywhere.")
            return None
        c = self.b.ask("Amphibious invasion: where", "Land in which vacant coastal hex?", [self.hname(h) for h in hexes], default=[0])
        return f"land {hexes[c[0]]} {'+'.join(a['id'] for a in chosen)}" if c else None

    # ------------------------------------------------------------------ dialogs
    def question(self, p):
        """One of your decisions in a dialog, the general's choice ticked. Returns the record
        line, or None when you closed the dialog."""
        t, k = self.tag(), p["kind"]
        title = "Reds!: your decision"
        msg = self.pretty(p.get("prompt", ""))
        if k == "chits":
            fronts = p["fronts"]
            opts = [f[1] for f in fronts]
            dflt = [i for i, f in enumerate(fronts) if f[0] in p.get("suggest", [])]
            n = p.get("count", 2)
            c = self.b.ask(title, msg, opts, multi=True, lo=n, hi=n, default=dflt)
            return None if c is None else f"{t} chits " + " ".join(str(fronts[i][0]) for i in c)
        if k in ("first", "staff"):
            items = p["chits"] if k == "first" else p["fronts"]
            dflt = [i for i, f in enumerate(items) if f[0] == p.get("suggest")]
            c = self.b.ask(title, msg, [f[1] for f in items], default=dflt or [0])
            return None if not c else f"{t} {k} {items[c[0]][0]}"
        if k == "hex":
            hs = p["hexes"]
            opts = [self.hname(h) for h in hs] + (["None"] if p.get("none") else [])
            dflt = [hs.index(p["suggest"])] if p.get("suggest") in hs else [len(hs)] if p.get("none") else [0]
            self.highlight(hs, p.get("suggest"))
            c = self.b.ask(title, msg, opts, default=dflt)
            self.highlight([])
            if not c:
                return None
            return f"{t} {p['name']} " + (hs[c[0]] if c[0] < len(hs) else "-")
        if k == "unit":
            us = p["units"]
            opts = [f"{self.uname(u)} ({self.hname(self.where(u))})" for u in us] + (["None"] if p.get("none") else [])
            dflt = [us.index(p["suggest"])] if p.get("suggest") in us else [0]
            c = self.b.ask(title, msg, opts, default=dflt)
            if not c:
                return None
            return f"{t} {p['name']} " + (us[c[0]] if c[0] < len(us) else "-")
        if k == "units":
            us = p["units"]
            opts = [f"{self.uname(u)} ({self.hname(self.where(u))})" for u in us]
            dflt = [i for i, u in enumerate(us) if u in p.get("suggest", [])]
            c = self.b.ask(title, msg, opts, multi=True, lo=p.get("min", 0), hi=p.get("max", len(us)), default=dflt)
            if c is None:
                return None
            return f"{t} {p['name']}" + (" " + ",".join(us[i] for i in c) if c else "")
        if k == "yesno":
            opts = [p.get("yesText", "Yes"), p.get("noText", "No")]
            c = self.b.ask(title, msg, opts, default=[0 if p.get("suggest") == p.get("yes") else 1])
            if not c:
                return None
            return f"{t} {p['name']} " + (p["yes"] if c[0] == 0 else p["no"])
        if k == "partisan":
            o = p["options"]
            opts = [f"{self.uname(u)} in {self.hname(h)}" for u, h in o] + (["None"] if p.get("none") else [])
            c = self.b.ask(title, msg, opts, default=[p["suggest"]] if 0 <= p.get("suggest", -1) < len(o) else [0])
            if not c:
                return None
            return f"{t} partisan " + (str(c[0]) if c[0] < len(o) else "-")
        if k == "retreat":
            ends = p["ends"]
            opts = [self.hname(h) + (" - eliminated there" if dies else f" - loses {x} more step(s)" if x else "")
                    for h, x, dies in ends]
            hs = [e[0] for e in ends]
            self.center_on_unit(p["unit"])
            self.highlight(hs, p.get("suggest"))
            c = self.b.ask(title, msg, opts, default=[hs.index(p["suggest"])] if p.get("suggest") in hs else [0])
            self.highlight([])
            if not c:
                return None
            return f"{t} retreat {p['unit']} {hs[c[0]]}"
        if k == "support":
            air, nav = p.get("air", []), p.get("naval", [])
            sa, sn = (p.get("suggest") or ["-", "-"])[:2]
            a = n = "-"
            if air:
                c = self.b.ask(title, msg, ["No aircraft"] + [self.uname(x) for x in air],
                               default=[air.index(sa) + 1 if sa in air else 0])
                if c is None:
                    return None
                a = air[c[0] - 1] if c and c[0] > 0 else "-"
            if nav:
                c = self.b.ask(title, msg, ["No flotilla"] + [self.uname(x) for x in nav],
                               default=[nav.index(sn) + 1 if sn in nav else 0])
                if c is None:
                    return None
                n = nav[c[0] - 1] if c and c[0] > 0 else "-"
            return f"{t} support {a} {n}"
        log(f"unknown question {p}")
        return None

    def highlight(self, hexes, best=None):
        """Scroll the map to the hex a dialog suggests."""
        if best in self.hexes:
            try:
                self.b.center(MAIN, self.hexes[best]["x"], self.hexes[best]["y"])
            except BridgeError:
                pass

    # ------------------------------------------------------------------ the board
    def sync(self):
        """Put the VASSAL board in line with the general's board."""
        r = self.res
        pieces = self.b.pieces()
        by = {p["id"]: p for p in pieces}
        places = self.vm["places"]
        for u, loc, dis, done in r["units"]:
            pid = self.pid[u]
            p = by.get(pid)
            if p is None:
                continue
            side = self.units[u]["side"]
            if side not in ("Red", "White"):         # Makhno's men: with whichever side he has joined
                side = r.get("makhno") if r.get("makhno") in ("Red", "White") else "Red"
            setup = self.vm["units"][u]
            if loc in self.hexes:
                h = self.hexes[loc]
                if not (p["map"] == MAIN and self.hex_at(p["x"], p["y"]) == loc):
                    self.b.move(pid, MAIN, h["x"], h["y"])
                if setup.get("flip"):
                    active = p.get("properties", {}).get("_Active") == "true"
                    if active != bool(dis):
                        self.b.command(pid, "Flip")
                continue
            if loc in ("box", "avail", "winter"):
                zone = f"{side} Special Units Holding Box"
                if p.get("zone") != zone:
                    self.b.move(pid, MAIN, *places[f"box {side}"]["xy"])
            elif loc in ("reinf", "pool"):
                if p["map"] != setup["map"] or (p["map"] == MAIN and p.get("zone") is None):
                    self.b.move(pid, setup["map"], setup["x"], setup["y"])
            elif loc == "elim":
                pl = places[f"elim {side}"]
                if p["map"] != pl["map"] or abs(p["x"] - pl["xy"][0]) + abs(p["y"] - pl["xy"][1]) > 250:
                    self.b.move(pid, pl["map"], *pl["xy"])
            elif loc in ("gone", "off"):
                pl = places["out of play"]
                if p["map"] != pl["map"]:
                    self.b.move(pid, pl["map"], *pl["xy"])
            elif f"leader {loc}" in places:
                pl = places[f"leader {loc}"]
                if p["map"] != pl["map"] or abs(p["x"] - pl["xy"][0]) + abs(p["y"] - pl["xy"][1]) > 60:
                    self.b.move(pid, pl["map"], *pl["xy"])
        self.sync_markers(by)
        self.sync_crosses()
        self.remember_positions()

    def _flip_to(self, p, want_active):
        if p is None:
            return
        active = p.get("properties", {}).get("_Active") == "true"
        if active != bool(want_active):
            self.b.command(p["id"], "Flip")

    def _place(self, p, mp, x, y, slack=20):
        if p is None:
            return
        if p["map"] != mp or abs(p["x"] - x) > slack or abs(p["y"] - y) > slack:
            self.b.move(p["id"], mp, x, y)

    def sync_markers(self, by):
        r, mk = self.res, self.vm["markers"]
        # turn and initiative (5.0)
        turn = r["turn"]
        if turn in self.vm["turnTrack"]:
            p = by.get(mk["turn"])
            self._place(p, MAIN, *self.vm["turnTrack"][turn])
            self._flip_to(p, r["initiative"] == "Red")
        # resources (4.2, 13.0)
        track = self.vm["resourceTrack"]
        for side, key in (("Red", "red resources"), ("White", "white resources")):
            n = max(0, min(len(track) - 1, r["resources"][side]))
            self._place(by.get(mk[key]), MAIN, *track[n])
        # seas (16.0): the front of the marker is White control
        for sea, side in r["seas"].items():
            p = by.get(mk["seas"].get(sea))
            if p is not None and "_Active" in p.get("properties", {}):
                self._flip_to(p, side == "Red")
        # the gold (4.2, 20.9)
        gold = r.get("gold") or {}
        p = by.get(mk["gold"][0])
        if gold.get("hex") in self.hexes:
            h = self.hexes[gold["hex"]]
            if p and not (p["map"] == MAIN and self.hex_at(p["x"], p["y"]) == gold["hex"]):
                self.b.move(p["id"], MAIN, h["x"], h["y"])
            self._flip_to(p, gold.get("side") == "Red")
        # the Tsar (3.3): the front of the marker is his R.I.P. side
        self._flip_to(by.get(mk["tsar"]), not r.get("tsar"))
        # Denikin, then Wrangel (random event 12)
        self._flip_to(by.get(mk["wrangel"]), not r.get("wrangel"))
        # Resource Control markers: level 1 neutral, 2 Red, 3 White
        level = {None: "1", "Red": "2", "White": "3"}
        for m in mk["resource control"]:
            if m["hex"] not in self.hexes:
                continue
            p = by.get(m["piece"])
            if p is None:
                continue
            want = level[r["control"].get(m["hex"])]
            for _ in range(3):
                if p.get("properties", {}).get("Change Control_Level", "1") == want:
                    break
                p = self.b.command(p["id"], "Change Control").get("piece") or p
        # Control markers (13.1): on a controlled city the controller does not occupy
        occupied = {}
        for u, loc, dis, done in r["units"]:
            if loc in self.hexes:
                occupied.setdefault(loc, set()).add(self.units[u]["side"])
        want = {}
        for h, v in self.hexes.items():
            if v["city"] not in ("city", "red"):
                continue
            c = r["control"].get(h)
            default = "Red" if v["city"] == "red" else None
            if c and c != default and c not in occupied.get(h, ()):
                want[h] = c
            elif c and c == default:
                pass
        self.sync_counters(by, ("Control", "White Control"), want, "Control",
                           side_of=lambda p: "White" if p["name"] == "White Control" else "Red")
        # Done markers (10.9): on each hex with a unit that may not move again this action phase
        done = {loc: "Red" for u, loc, dis, d in r["units"] if d and loc in self.hexes}
        self.sync_counters(by, ("Done",), done, "Done", side_of=lambda p: "Red")
        # Red Terror (random event): the cities it made Red
        terror = list(r.get("terror", []))
        free = []
        for pid in mk["red terror"]:
            p = by.get(pid)
            if p is None:
                continue
            at = self.hex_at(p["x"], p["y"]) if p["map"] == MAIN else None
            if at in terror:
                terror.remove(at)
            else:
                free.append(p)
        for h in terror:
            if free:
                p = free.pop(0)
                self.b.move(p["id"], MAIN, self.hexes[h]["x"] + 18, self.hexes[h]["y"] + 18)
        for p in free:
            if p["map"] == MAIN:
                pl = self.vm["places"]["out of play"]
                self.b.move(p["id"], pl["map"], *pl["xy"])

    def sync_counters(self, by, names, want, slot, side_of):
        """Markers that come and go (Control, Done): one on each wanted hex, flipped to the
        wanted side; spare ones are taken off, missing ones taken from the palette."""
        mine = [p for p in by.values() if p["map"] == MAIN and p["name"] in names]
        spare = []
        need = dict(want)
        for p in mine:
            h = self.hex_at(p["x"], p["y"])
            if h in need and side_of(p) == need[h]:
                del need[h]
            else:
                spare.append(p)
        for h, side in need.items():
            x, y = self.hexes[h]["x"], self.hexes[h]["y"]
            if spare:
                p = spare.pop(0)
                self.b.move(p["id"], MAIN, x, y)
            else:
                pid = self.b.create(slot, MAIN, x, y)
                p = {"id": pid, "name": slot, "properties": {"_Active": "false"}}
            if len(names) > 1 and side_of(p) != side:
                self.b.command(p["id"], "Flip")
        for p in spare:
            self.b.delete(p["id"])

    def sync_crosses(self):
        """The hexes attacked in the latest activation (yours or the general's) get the plugin's
        faint red cross, until the next activation starts."""
        rec = self.st["record"]
        i = len(rec)
        while i > 0 and " act " not in rec[i - 1]:
            i -= 1
        if i > 0 and rec[i - 1].endswith(" act end"):
            i -= 1
        j = i
        while j > 0 and " act " in rec[j - 1] and not rec[j - 1].endswith(" act end"):
            j -= 1
        pts = []
        for line in rec[j:i]:
            w = line.split()
            if len(w) > 3 and w[2] == "attack" and w[3] in self.hexes:
                h = self.hexes[w[3]]
                pts.append(f"{h['x']},{h['y']}")
        text = ";".join(pts)
        if text != getattr(self, "_crosses", None):
            try:
                self.b.set_prop(CROSS_PROPERTY, text)
                self._crosses = text
            except BridgeError:
                pass

    def show_activation(self):
        """Scroll to where the general's last activation happened."""
        rec = self.st["record"]
        for line in reversed(rec[-40:]):
            w = line.split()
            if len(w) > 3 and w[1] == "act" and w[2] in ("attack", "move"):
                h = w[3] if w[2] == "attack" else w[4]
                if h in self.hexes:
                    try:
                        self.b.center(MAIN, self.hexes[h]["x"], self.hexes[h]["y"])
                    except BridgeError:
                        pass
                return

    def post_log(self, quiet=False):
        r = self.res
        total = r.get("logCount", len(r["log"]))
        posted = self.st.get("posted", 0)
        if total <= posted:
            self.st["posted"] = total
            return
        new = r["log"][-(total - posted):] if total - posted <= len(r["log"]) else r["log"]
        self.st["posted"] = total
        self.save()
        if quiet:
            return
        for line in new:
            self.say(self.pretty(line))
            low = line.lower()
            if "victory" in low or "withdraw" in low or "resource" in low and "control" in low:
                self.news, self.news_until = line.split("] ", 1)[-1][:60], time.time() + 90

    # ------------------------------------------------------------------ what the plugin asks
    def describe_wait(self):
        p = self.pending()
        if self.st is None:
            return "Start a game in VASSAL (File > New Game)."
        if p is None:
            return "The game is over."
        if p["kind"] == "pause":
            return "Press Next to see the AI's next activation." if self.st["human"] == "none" else "Press Next to go on."
        if self.my_turn("activation"):
            return f"Your {p.get('chit', '')} activation: drag units, Fight to attack, Next when done."
        if self.my_turn("strategic"):
            return "Your strategic movement: drag units by rail, river or sea, Next when done."
        return "Press Next to answer the question."

    def status(self):
        if self.st is None or self.res is None:
            return {"text": "Reds AI - (no game)", "lines": ["Start a game in VASSAL with the AI running."],
                    "watch": self.watch}
        r = self.res
        text = (f"Turn {r['turn']}  Reds {r['resources']['Red']} res  Whites {r['resources']['White']} res  "
                f"Withdrawal {r['withdrawal']}")
        who = {"red": "the Reds", "white": "the Whites", "none": "neither side (watching)"}[self.st["human"]]
        lines = [f"Scenario {r['scenario']}; you play {who}",
                 f"Initiative: {r['initiative']}",
                 f"Resource cities: Reds {r['resources']['Red']}, Whites {r['resources']['White']} (of 13)",
                 f"Allied withdrawal level: {r['withdrawal']}",
                 f"Poland: {r['poland']}",
                 "Seas: " + ", ".join(f"{k} {v}" for k, v in r["seas"].items()),
                 "White's special markers: " + (", ".join(
                     [n for k, n in (("raid", "Cavalry Raid in hand"), ("amphib", "Amphibious Invasion in hand")) if (r.get("markers") or {}).get(k)]
                     + [f"{self.uname(u)} is raiding" for u in r.get("raiding", [])]) or "none"),
                 f"Gold: {(r.get('gold') or {}).get('side')} in {self.hname((r.get('gold') or {}).get('hex'))}",
                 f"Makhno: {r.get('makhno')}; the Tsar: rolled {r.get('tsarDie')}, "
                 f"{'rescued by the Whites' if r.get('tsar') else 'executed by the Reds'} (3.3)",
                 "Optional rules 21.1-21.4: " + ("in play" if r.get("optional") else "not in play (a game begun before they were in)"),
                 "Red wins at a Victory Check with every city outside Poland and the Baltic, or every resource city "
                 "and Poland conquered (4.2); White wins if Red does not hold Moscow and at least two other resource cities (4.3).",
                 f"Waiting for: {self.describe_wait()}"]
        news = self.news if time.time() < self.news_until else ""
        return {"text": text, "lines": lines, "news": news, "watch": self.watch,
                "over": bool(self.st.get("over"))}

    def reach(self, mp, x, y, name):
        """Left-click on a unit: where it may go now."""
        out = {"normal": [], "strategic": [], "radius": 40}
        if mp != MAIN or self.res is None or not self.my_turn("activation", "strategic"):
            return out
        h = self.hex_at(x, y)
        base = (name or "").replace(" (-)", "").strip()
        p = self.pending()
        cands = [a for a in p["units"] if self.where(a["id"]) == h]
        pick = next((a for a in cands if self.vm["units"][a["id"]]["name"] == base), cands[0] if cands else None)
        if pick is None:
            return out
        start = self.hexes.get(self.where(pick["id"]))
        if start:
            out["start"] = {"x": start["x"], "y": start["y"]}
        if self.my_turn("activation"):
            out["normal"] = [{"x": self.hexes[t]["x"], "y": self.hexes[t]["y"]} for t in pick.get("to") or []
                             if t in self.hexes]
        else:
            seen = set()
            for mode in ("rail", "river", "sea"):
                for t in pick.get(mode) or []:
                    if t in self.hexes and t not in seen:
                        seen.add(t)
                        out["strategic"].append({"x": self.hexes[t]["x"], "y": self.hexes[t]["y"]})
        return out

    # ------------------------------------------------------------------ buttons
    def clear_moved(self):
        """VASSAL's blue MOVED flags: only the latest activation's moves keep them."""
        try:
            self.b.post("/button", name="Mark all pieces on this map as not moved")
        except BridgeError:
            pass

    def button(self, cmd):
        log(f"button {cmd}")
        if cmd == "QUIT":
            self.say("Reds AI stopped. Start it again with Reds AI.bat.")
            self.quit = True
            return
        if self.st is None or self.res is None:
            self.say("Reds AI: start a game first (File > New Game > Scenario Setup).")
            return
        if cmd == "NEXT":
            if self.st["human"] == "none" and self.watch == "on":
                return
            self.next()
        elif cmd == "FIGHT":
            self.fight()
        elif cmd == "UNDO":
            self.undo()
        elif cmd in ("I_RED", "I_WHITE"):
            side = "red" if cmd == "I_RED" else "white"
            self.st["human"] = side
            self.watch = ""
            self.step()
            self.sync()
            self.say(f"You now play the {SIDES[side]}s; the AI plays the other side.")
            self._shown = False
            self.run()
        elif cmd == "WATCH":
            if self.st["human"] != "none":
                self.st["human"] = "none"
                self.step()
                self.sync()
                self.watch = "on"
                self.say("Watch AI: the AI plays both sides. Press Watch AI again to pause; I=Red or I=White "
                         "gives you a side.")
            else:
                self.watch = "paused" if self.watch == "on" else "on"
                self.say("Watch AI paused - press it again to go on." if self.watch == "paused" else "Watch AI goes on.")
        else:
            self.say(f"Reds AI: unknown button {cmd}")

    def tick(self):
        """Between button presses: a new game or a loaded save, your drags, and Watch AI."""
        if not self.check_game():
            return
        if self.my_turn("activation", "strategic"):
            self.check_drags()
        if self.st["human"] == "none" and self.watch == "on" and self.pending() is not None:
            self._shown = False
            self.run(one=True)
            time.sleep(SHOW_AI_SECONDS)


def serve(director, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            try:
                if u.path == "/status":
                    return self._send(director.status())
                if u.path == "/reach":
                    return self._send(director.reach(q.get("map"), float(q.get("x", 0)), float(q.get("y", 0)),
                                                     q.get("name", "")))
                if u.path == "/state":
                    st = director.st or {}
                    return self._send({"humanSide": SIDES.get(st.get("human"), "none"), "waiting": director.waiting,
                                       "describe": director.describe_wait(), "decisions": len(st.get("record", [])),
                                       "turn": (director.res or {}).get("turn"), "pending": director.pending()})
                return self._send({"error": "unknown"}, 404)
            except Exception as e:
                return self._send({"error": repr(e)}, 500)

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8780, help="this program's port (the plugin asks it here)")
    ap.add_argument("--bridge", type=int, default=8775, help="the AI bridge port inside VASSAL")
    ap.add_argument("--think", type=int, default=192,
                    help="look-ahead: ideas the general tries before each activation (0 = none)")
    a = ap.parse_args()
    log(f"==== start (think {a.think})")
    general = General()
    director = Director(Bridge(a.bridge), general, a.think)
    serve(director, a.port)
    print(f"Reds AI sidecar on http://127.0.0.1:{a.port}/ - waiting for VASSAL on port {a.bridge}")
    last_err = ""
    while not director.quit:
        try:
            cmd = director.b.command_queue()
            with director.lock:
                if cmd:
                    if director.check_game() or cmd == "QUIT":
                        director.button(cmd)
                    else:
                        director.say("Reds AI: start a game first (File > New Game > Scenario Setup).")
                else:
                    director.tick()
            last_err = ""
        except BridgeError as e:
            if str(e) != last_err:
                log(f"bridge: {e}")
                last_err = str(e)
            time.sleep(2)
        except GeneralError as e:
            log("general: " + str(e))
            director.say(f"Reds AI: the general stopped - {e}")
            time.sleep(2)
        except Exception:
            log(traceback.format_exc())
            try:
                director.say("Reds AI: something went wrong (see reds_ai_sidecar.log); press Next to go on.")
            except Exception:
                pass
            time.sleep(2)
        time.sleep(0.4)
    log("==== stop")


if __name__ == "__main__":
    main()
