import sys, json, hashlib
sys.path.insert(0, sys.argv[1])
import ava_ai as A, ava_sim as S, ava_search as SS
w = json.load(open(sys.argv[1] + "/weights_trained.json", encoding="utf8"))
W = {s: dict(A.DEFAULT_WEIGHTS, **{k: v for k, v in w[s].items() if k in A.DEFAULT_WEIGHTS}) for s in ("Axis", "Soviet")}
h = hashlib.sha256()
for seed in range(40):
    g = S.SimGame(seed=seed); g.play(A.Policy(W["Axis"]), A.Policy(W["Soviet"])); h.update("\n".join(g.log).encode()); h.update(str(g.vp_score()["total"]).encode())
print("40 games, every move and die:", h.hexdigest()[:20])
