"""Profile representative AVA search simulations, excluding setup and capture."""
import sys, cProfile, pstats, pickle
sys.dont_write_bytecode=True
from pathlib import Path
import search_benchmark as s
ROOT=Path(__file__).resolve().parent
if __name__=="__main__":
    s.setup(ROOT.parent/"ava ai/github/vassal-api")
    positions=s.capture(101)
    profile=cProfile.Profile()
    for game,hid,units in positions:
        h=game.by_id[hid]
        p=s.policy(h.side)
        for k,m in ((0,0),(3,1)):
            sim=game.clone(seed=1000+m)
            w=s.H.variant_weights(p.w,p.variants[k][1])
            profile.enable()
            s.A.Policy(w).activate(sim,sim.view(),sim.by_id[hid],[sim.by_id[i] for i in units])
            p._score(sim,h.side)
            profile.disable()
    with (ROOT/"profile.txt").open("w") as f:
        stats=pstats.Stats(profile,stream=f).strip_dirs()
        stats.sort_stats("cumulative").print_stats(50)
        stats.sort_stats("time").print_stats(40)
    print("Profiled",2*len(positions),"trials")
