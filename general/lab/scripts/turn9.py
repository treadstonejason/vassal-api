import sys, json, os, statistics as st
sys.path.insert(0, sys.argv[1])
import ava_sim as S, ava_leningrad as A, ava_general as G
from ava_ai import side_weights, Policy
d = json.load(open("C:/Users/YOU/Desktop/ava ai/general-work/results/game5_turn9.json"))
def game(seed):
    g = S.SimGame(seed=seed); byname = {}
    for n, side, kind, h, box, fl in d["pieces"]: byname.setdefault((n, side), []).append((h, box, fl))
    for p in g.pieces:
        if p.kind in ("unit", "hq", "fort", "standfast") and byname.get((p.name, p.side)):
            if p.kind == "standfast":
                p.hex = p.hex if any(x[0] == p.hex for x in byname[(p.name, p.side)]) else None; continue
            p.hex, p.box, p.flipped = byname[(p.name, p.side)].pop(0)
    g.eliminated = [p for p in g.pieces if p.box == A.ELIMINATED_BOX and p.kind in ("unit", "hq")]
    g.available = {s: [p for p in g.pieces if p.side == s and p.box == A.AVAILABLE_BOX[s] and p.kind in ("unit", "hq")] for s in ("Axis", "Soviet")}
    g.control.update({h: s for h, s in d["control"].items() if h in g.control}); g.turn = 9; g.armies = list(d["armies"]); g.zhukov = True
    g.seen = set(d["seen"]); g.used, g.returned = ["Soviet Reinforcement"], {"23A"}; g.held = {"Axis": "Manstein", "Soviet": None}
    g.cup = ["Axis Reinforcement", "18A", "16A", "4PzG", "8A", "11A", "27A", "23A", "3SA"]; g.rng.shuffle(g.cup); g.cup_total = 10
    return g
g = game(1); print("points now:", g.vp_score()["total"])
said = []
gen = G.GeneralPolicy("Axis", side_weights("Axis"), side_weights("Soviet"), folder=os.path.abspath(sys.argv[2]), threads=6, plan_time=.6, fight_time=.3, say=said.append)
print("Supply Check drawn, Manstein in hand. Put it back?", [gen.wants_interrupt("Axis", "both", 10, 10, game=game(k), chit="Supply Check") for k in range(3)], said)
out = []
for k in range(int(sys.argv[3]) if len(sys.argv) > 3 else 8):
    g = game(k); pol = {"Axis": gen, "Soviet": Policy(side_weights("Soviet"))}; g.policies = pol
    if not g.try_interrupt("Supply Check", pol): out.append(g.vp_score()["total"]); continue
    n = len(g.log); g.finish(pol); out.append(g.vp_score()["total"])
    if k < 2: print(k, g.used, *g.log[n:n+40], sep="\n   ")
print("played on from there:", out, "| won", sum(x >= 54 for x in out), "of", len(out), said + g.validate())
