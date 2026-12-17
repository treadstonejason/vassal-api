"""The sidecar's Controller on a stand-in for VASSAL, the general leading the Germans: live.py <games> <first seed>
Every German activation of a game is done through the Controller on a copy of the board; the game itself goes on in the simulator."""
import os, sys, time
PY = os.environ.get("PY", "C:/Users/YOU/Desktop/ava ai/github/vassal-api/python"); sys.path.insert(0, PY)
import ava_general as G, ava_control as C, test_rules as T, ava_engine as E, ava_leningrad as A
from ava_ai import side_weights, Policy
from ava_sim import SimGame
says, times, count = [], [], [0, 0, 0]
G_ = G.GeneralPolicy("Axis", side_weights("Axis"), side_weights("Soviet"), plan_time=float(os.environ.get("PLAN", 3)), fight_time=float(os.environ.get("FIGHT", .7)), say=says.append)
assert G_.ready
class Mirror(Policy):
    def activate(self, game, view, hq, units):
        g = game.clone(seed=1)
        c, undo = T._live_game(g, "Soviet", {"stage": "go", "side": "Axis", "code": hq.code, "name": hq.code}, turn=g.turn)
        try:
            import threading, random; c.lock, c._depth = threading.RLock(), 1; c.game.roll = lambda: random.randint(1, 6)
            c.policies["Axis"] = G_
            chits = list(g.cup)
            G_.snapshot = lambda: SimGame.from_live(c.view(), dict(c.game.control or {}), g.turn, chits, list(g.used), held=dict(g.held), zhukov=g.zhukov, armies=list(g.armies),
                attacked_hexes=c.attacked_hexes, attacked_unit_ids=c.attacked_unit_ids, just_retreated=c.just_retreated, seed=3, seen=set(g.seen), returned=set(g.returned))
            G_.resolver = c._ai_resolver
            c._finish_chit = lambda: {"ok": True}
            before = {u.id: (u.hex, u.flipped) for u in c.view().units()}
            t = time.time(); c._activation(c.st["act"]); times.append(time.time() - t)
            v = c.view(); after = {u.id: (u.hex, u.flipped) for u in v.units()}
            count[0] += 1; count[1] += sum(after.get(k) != b for k, b in before.items()); count[2] += len(c.attacked_hexes)
            bad = [m for m in c.log if any(w in m.lower() for w in ("illegal", "cannot", "could not", "error", "stays where", "does not advance", "not allowed"))]
            for h in {u.hex for u in v.units() if u.hex}:
                s = [u for u in v.units() if u.hex == h]
                if len({u.side for u in s}) > 1: bad.append(f"both sides in {h}")
            if bad or os.environ.get("SHOW"): print(f"turn {g.turn} {hq.code}:", *(c.log if os.environ.get("SHOW") else bad), sep="\n   ", flush=True)
        finally:
            undo()
        super().activate(game, view, hq, units)
for s in range(int(sys.argv[1])):
    g = SimGame(seed=int(sys.argv[2]) + s)
    g.play(Mirror(side_weights("Axis")), Policy(side_weights("Soviet")))
print(f"{count[0]} German activations through the sidecar: {count[1]} units moved or hit, {count[2]} attacks, {sum(times) / len(times):.1f} s each (longest {max(times):.1f}); the general said: {says[:5] or 'no trouble'}")
