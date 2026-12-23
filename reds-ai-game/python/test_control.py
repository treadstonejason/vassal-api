#!/usr/bin/env python3
"""
test_control.py - the VASSAL side (reds_control.py) without VASSAL: whole games through the
sidecar against a stand-in for the AI bridge that keeps pieces, markers, properties and dialogs
the way the module does (VASSAL snaps a piece dropped in a hex to its centre; Flip toggles a
layer; Change Control cycles 1 -> 2 -> 3).

Checked on the way: after every step every unit on the map stands in its hex with the right side
up; legal drags are kept and illegal ones put back with a reason; Fight, Undo, the dialogs, Watch
AI, side changes, a game picked up again from the module's property (a load), and the end.

    python test_control.py            # 3 games: as Red, as White, watching
"""
import json
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import reds_control as C                     # noqa: E402
from reds_general import General             # noqa: E402

G = General()


class FakeBridge:
    """The AI bridge as the Reds module answers it."""

    def __init__(self, side="Reds"):
        with open(C.PIECE_MAP, encoding="utf-8") as f:
            vm = json.load(f)
        self.vm = vm
        hexes = {h[0]: (h[1], h[2]) for h in G.data()["hexes"]}
        self.centres = list(hexes.values())
        start = G.step(1, "1918-21", "red", 0, {}, [])
        dis = {u: d for u, l, d, dn in start["units"]}
        self.p = {}
        for u, v in vm["units"].items():
            act = "true" if (v["map"] != C.MAIN and v.get("flip")) or dis.get(u) else "false"
            self._add(v["piece"], v["name"], v["map"], v["x"], v["y"], {"_Active": act})
        mk = vm["markers"]
        self._add(mk["turn"], "TURN White Initiative", C.MAIN, 4160, 218, {"_Active": "false"})
        self._add(mk["red resources"], "Red Resource", C.MAIN, 4704, 1253, {"_Active": "false"})
        self._add(mk["white resources"], "White Resource", C.MAIN, 4358, 1248, {"_Active": "false"})
        self._add(mk["wrangel"], "AFSR Denikin", C.MAIN, 477, 3658, {"_Active": "true"})
        self._add(mk["tsar"], "Nicholas II", C.MAIN, 477, 3800, {"_Active": "false"})
        for sea, pid in mk["seas"].items():
            self._add(pid, f"{sea} Sea", C.MAIN, 100, 100, {} if sea == "Black" else {"_Active": "false"})
        for i, pid in enumerate(mk["gold"]):
            x, y = hexes["2910"] if i == 0 else (5056, 1397)
            self._add(pid, "People's Gold", C.MAIN, x, y, {"_Active": "true"})
        for m in mk["control"]:
            x, y = hexes[m["hex"]]
            self._add(m["piece"], "Control", C.MAIN, x, y, {"_Active": "false"})
        for m in mk["resource control"]:
            x, y = hexes.get(m["hex"], (5056, 1397))
            self._add(m["piece"], "Resource Control", C.MAIN, x, y, {"Change Control_Level": "1"})
        for pid in mk["red terror"]:
            self._add(pid, "Red Terror", "Countersheet", 400, 900, {})
        self.props = {C.STATE_PROPERTY: "", C.CROSS_PROPERTY: ""}
        self.side = side
        self.chats = []
        self.asked = []
        self.next_id = 1
        self.answers = []          # scripted dialog answers; None = take the default
        self.choose = None         # or a function (title, message, options) -> an answer, None = the default

    def _add(self, pid, name, mp, x, y, props):
        self.p[pid] = {"id": pid, "name": name, "map": mp, "x": x, "y": y, "properties": dict(props)}

    def _zone(self, q):
        for side in ("Red", "White"):
            bx, by = self.vm["places"][f"box {side}"]["xy"]
            if q["map"] == C.MAIN and abs(q["x"] - bx) < 160 and abs(q["y"] - by) < 160:
                return f"{side} Special Units Holding Box"
        return None

    def _view(self, q, props=True):
        out = dict(q, zone=self._zone(q))
        if props:
            out["properties"] = dict(q["properties"])
        else:
            out.pop("properties")
        return out

    # ------------------------------------------------------------------ the bridge's calls
    def info(self):
        return {"gameStarted": True, "mySide": self.side}

    def pieces(self, props=True):
        return [self._view(q, props) for q in self.p.values()]

    def move(self, pid, mp, x, y):
        q = self.p[pid]
        if mp == C.MAIN:                       # snapTo: a hex centre within reach
            best = min(self.centres, key=lambda c: (c[0] - x) ** 2 + (c[1] - y) ** 2)
            if (best[0] - x) ** 2 + (best[1] - y) ** 2 < 70 * 70:
                x, y = best
        q.update(map=mp, x=int(x), y=int(y))
        return {"ok": True, "piece": self._view(q, False)}

    def command(self, pid, name):
        q = self.p[pid]
        if name == "Flip":
            assert "_Active" in q["properties"], f"{q['name']} has no Flip"
            on = q["properties"]["_Active"] != "true"
            q["properties"]["_Active"] = "true" if on else "false"
            if q["name"] in ("Control", "White Control"):
                q["name"] = "White Control" if on else "Control"
        elif name == "Change Control":
            lv = int(q["properties"]["Change Control_Level"])
            q["properties"]["Change Control_Level"] = str(lv % 3 + 1)
        else:
            raise AssertionError(f"unknown command {name}")
        return {"ok": True, "piece": self._view(q)}

    def chat(self, text):
        self.chats.append(text)

    def ask(self, title, message, options, multi=False, lo=None, hi=None, default=()):
        assert options, f"a dialog without options: {message}"
        self.asked.append((title, message))
        if "too many units" in title:
            return [1]                          # end the movement all the same (the default goes back)
        if self.choose:
            a = self.choose(title, message, options)
            if a is not None:
                return a
        if self.answers:
            a = self.answers.pop(0)
            if a is not None:
                return a
        d = list(default) if default else [0]
        if multi:
            n = len(d)
            assert (lo is None or n >= lo) and (hi is None or n <= hi), f"default {d} outside {lo}-{hi}: {message}"
        return d

    def prop(self, name):
        return self.props.get(name)

    def set_prop(self, name, value):
        assert name in self.props
        self.props[name] = value

    def create(self, slot, mp, x, y):
        pid = f"new{self.next_id}"
        self.next_id += 1
        self._add(pid, slot, mp, x, y, {"_Active": "false"})
        self.move(pid, mp, x, y)
        return pid

    def delete(self, pid):
        del self.p[pid]

    def center(self, mp, x, y):
        pass

    def post(self, path, timeout=30, **body):
        assert path == "/button"
        return {"ok": True}


def in_sync(d, fb):
    """Every unit on the map in its hex, the right side up."""
    bad = []
    for u, loc, dis, done in d.res["units"]:
        q = fb.p[d.pid[u]]
        if loc in d.hexes:
            if q["map"] != C.MAIN or d.hex_at(q["x"], q["y"]) != loc:
                bad.append(f"{u} should be in {loc}")
            elif d.vm["units"][u].get("flip") and (q["properties"].get("_Active") == "true") != bool(dis):
                bad.append(f"{u} wrong side up")
    return bad


def drag(d, fb, u, h):
    x, y = d.hexes[h]["x"], d.hexes[h]["y"]
    fb.move(d.pid[u], C.MAIN, x, y)
    before = len(fb.chats)
    d.check_drags()
    return [c for c in fb.chats[before:] if c.startswith("Move undone")]


class TestGeneral(unittest.TestCase):
    """What the general must understand about Poland, over whole games of the AI against itself."""
    @classmethod
    def setUpClass(cls):
        cls.games = [G.step(s, "1918-21", "none", 0, G.plans(), []) for s in range(1, 61)]

    def test_red_keeps_poland_neutral_15_2(self):
        """4 manpower within five hexes and nobody in the Baltics: Poland does not come in at the first chance."""
        early = [g for g in self.games if any("Poland enters the war" in x and x.startswith(("[5]", "[6]", "[7]")) for x in g["log"])]
        self.assertLess(len(early), 20)                   # 37 of 60 before the general knew the rule

    def test_red_holds_a_conquered_poland_15_4(self):
        """Red must have 4 manpower there at every victory check: the general does not throw the game away."""
        thrown = [g for g in self.games if g["poland"] == "conquered" and g["winner"] == "White" and g["control"].get("2313") != "White" and g["turn"] != "24"]
        self.assertLess(len(thrown), 4)


class TestControl(unittest.TestCase):
    def play(self, side, seed):
        random.seed(seed)
        rnd = random.Random(seed)
        fb = FakeBridge({"red": "Reds", "white": "Whites"}.get(side, "Solo"))
        if side == "none":
            fb.answers = [[2]]                  # the side dialog: neither, watch
        d = C.Director(fb, G, 0)
        C.SHOW_AI_SECONDS = 0
        self.assertTrue(d.check_game())
        self.assertEqual(d.st["human"], side)
        self.assertEqual(in_sync(d, fb), [], "the set-up")
        stats = {"kept": 0, "undone": 0, "fights": 0, "undo": 0, "picked_up": 0}
        for step in range(5000):
            if d.pending() is None:
                break
            if step == 12:                      # a load: a new sidecar picks the game up from the property
                d = C.Director(fb, G, 0)
                self.assertTrue(d.check_game())
                stats["picked_up"] += 1
            p = d.pending()
            if d.my_turn("activation"):
                units = [a for a in p["units"] if a.get("to") and not a.get("moved")]
                if units and not p.get("combat"):
                    a = rnd.choice(units)
                    far = [h for h in d.hexes if h not in a["to"] and h != d.where(a["id"])]
                    msgs = drag(d, fb, a["id"], rnd.choice(far))      # out of reach: put back
                    self.assertTrue(msgs, "an illegal drag was kept")
                    stats["undone"] += 1
                    msgs = drag(d, fb, a["id"], rnd.choice(a["to"]))
                    self.assertEqual(msgs, [], "a legal drag was put back")
                    stats["kept"] += 1
                    if rnd.random() < 0.2 and d.my_turn("activation"):
                        n = len(d.st["record"])
                        d.undo()
                        self.assertEqual(len(d.st["record"]), n - 1)
                        stats["undo"] += 1
                    self.assertEqual(in_sync(d, fb), [], f"after a drag at step {step}")
                if d.my_turn("activation") and d.pending().get("targets") and rnd.random() < 0.7:
                    n = len(d.st["record"])
                    d.fight()
                    if len(d.st["record"]) > n:
                        stats["fights"] += 1
                if d.my_turn("activation"):
                    d.next()
            elif d.my_turn("strategic"):
                units = [a for a in p["units"] if any(a.get(m) for m in ("rail", "river", "sea"))]
                if units and rnd.random() < 0.5:
                    a = rnd.choice(units)
                    mode = next(m for m in ("rail", "river", "sea") if a.get(m))
                    self.assertEqual(drag(d, fb, a["id"], rnd.choice(a[mode])), [], "a strategic move was put back")
                    stats["kept"] += 1
                d.next()
            else:
                d.next()
            self.assertEqual(in_sync(d, fb), [], f"step {step}")
            # an enemy unit is never the person's to drag
            if d.my_turn("activation") and side in C.SIDES:
                foe = next((u for u, loc, dis, dn in d.res["units"] if loc in d.hexes
                            and d.units[u]["side"] not in (C.SIDES[side], "Neutral")), None)
                if foe:
                    loc = d.where(foe)
                    near = next(h for h in d.hexes if h != loc)
                    self.assertTrue(drag(d, fb, foe, near), "an enemy unit could be dragged")
                    self.assertEqual(in_sync(d, fb), [])
        self.assertIsNone(d.pending(), "the game did not end")
        self.assertIn(d.res["winner"], ("Red", "White"))
        self.assertTrue(any("GAME OVER" in c for c in fb.chats))
        self.assertEqual(stats["picked_up"], 1)
        st = json.loads(fb.props[C.STATE_PROPERTY])
        self.assertEqual(st["record"], d.st["record"])
        return d, fb, stats

    def test_as_red(self):
        d, fb, s = self.play("red", 11)
        print(f"\nas Red: {d.res['winner']} wins at turn {d.res['turn']}; {s}; {len(fb.asked)} dialogs")
        self.assertGreater(s["kept"], 5)
        self.assertGreater(s["fights"], 0)
        self.assertTrue(any("Fight" == t for t, m in fb.asked))

    def test_as_white(self):
        d, fb, s = self.play("white", 12)
        print(f"\nas White: {d.res['winner']} wins at turn {d.res['turn']}; {s}; {len(fb.asked)} dialogs")
        self.assertGreater(s["kept"], 5)

    def test_watching(self):
        d, fb, s = self.play("none", 13)
        print(f"\nwatching: {d.res['winner']} wins at turn {d.res['turn']}; {len(d.st['record'])} decisions")

    def test_tsar_and_optional_rules(self):
        """3.3: the roll is told and the marker lies on its side; 21: in play in a new game, and a game
        saved before they were in goes on without them."""
        seen = set()
        for seed in range(12):
            random.seed(seed)
            fb = FakeBridge()
            d = C.Director(fb, G, 0)
            d.check_game()
            d.next()
            self.assertEqual(d.st["optional"], 1)
            self.assertTrue(d.res["optional"])
            alive = d.res["tsarDie"] == 1
            seen.add(alive)
            self.assertEqual(d.res["tsar"], alive)
            self.assertEqual(fb.p[fb.vm["markers"]["tsar"]]["properties"]["_Active"], "false" if alive else "true")
            self.assertTrue(any("fate of the Tsar: rolled" in c for c in fb.chats))
        self.assertEqual(seen, {True, False})
        old = {k: v for k, v in d.st.items() if k != "optional"}
        old["record"] = []
        fb.props[C.STATE_PROPERTY] = json.dumps(old)
        d2 = C.Director(fb, G, 0)
        d2.check_game()
        self.assertFalse(d2.res["optional"])

    def white_with(self, what, seeds):
        """A game as White, passed on to an activation in which some unit can `what` ("raid", "land")."""
        for seed in seeds:
            random.seed(seed)
            fb = FakeBridge("Whites")
            fb.choose = lambda title, message, options: next(     # event 5: the marker that is wanted
                ([i] for i, o in enumerate(options) if what == "land" and "mphib" in o), None)
            d = C.Director(fb, G, 0)
            d.check_game()
            for _ in range(220):
                if d.pending() is None:
                    break
                if d.my_turn("activation") and any(a.get(what) for a in d.pending()["units"]):
                    return d, fb
                d.next()
        self.fail(f"nobody could {what}")

    def pick_in_menu(self, fb, *words):
        def choose(title, message, options):
            for w in words:
                for i, o in enumerate(options):
                    if w in o:
                        return [i]
            return None
        fb.choose = choose

    def test_raid_20_4(self):
        d, fb = self.white_with("raid", range(20, 40))
        self.pick_in_menu(fb, "raiding")
        n = len(d.st["record"])
        d.fight()
        self.assertGreater(len(d.st["record"]), n)
        self.assertEqual(len(d.res["raiding"]), 1)
        self.assertFalse(d.res["markers"]["raid"])
        self.assertEqual(in_sync(d, fb), [])
        again = C.Director(fb, G, 0)                       # and it is still so after a load
        again.check_game()
        self.assertEqual(again.res["raiding"], d.res["raiding"])

    def test_landing_20_2(self):
        d, fb = self.white_with("land", range(40, 70))
        self.pick_in_menu(fb, "Amphibious Invasion")
        d.fight()
        self.assertFalse(d.res["markers"]["amphib"])
        self.assertTrue(any(" land " in line for line in d.st["record"]), d.st["record"][-3:])
        self.assertEqual(in_sync(d, fb), [])

    def test_an_old_game_keeps_its_rules(self):
        """A game begun before the rules were put right plays on with the library it was begun with."""
        old = General(rules=1)
        random.seed(5)
        fb = FakeBridge("Reds")
        d = C.Director(fb, G, 0)
        d.engines[C.RULES] = old                          # as the sidecar was before
        d.check_game()
        for _ in range(25):
            d.next()
        saved = {k: v for k, v in d.st.items() if k != "rules"}
        self.assertGreater(len(saved["record"]), 15)
        fb.props[C.STATE_PROPERTY] = json.dumps(saved)
        d2 = C.Director(fb, G, 0)
        d2.check_game()
        self.assertEqual(d2.res["units"], d.res["units"])
        self.assertEqual(d2.res["turn"], d.res["turn"])
        self.assertIsNot(d2.G, G)
        self.assertIs(C.Director(FakeBridge(), G, 0).G, G)
        for _ in range(10):                               # and it goes on
            d2.next()
        self.assertGreater(len(d2.st["record"]), len(saved["record"]))
        self.assertNotIn("rules", d2.st)

    def test_pretty(self):
        d = C.Director(FakeBridge(), G, 0)
        self.assertEqual(d.pretty("[1] R1A attack 2910 at 2-1: 9-4 = +5, dR"),
                         "[1] 1 Army attack 2910 Kazan at 2-1: 9-4 = +5, dR")
        self.assertIn("a Red aircraft", d.pretty("[1] Red random event 11"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
