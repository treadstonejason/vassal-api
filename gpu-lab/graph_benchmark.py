"""Compare matched simulator trials before/after GPU graph substitution."""
import sys,os,argparse
sys.dont_write_bytecode=True
from time import perf_counter as clock
from pathlib import Path
from contextlib import nullcontext
import search_benchmark as s
from gpu_graph import Graph

def run(case,k,m):
    orig,hid,units=case
    g=orig.clone(seed=1000+m)
    h=g.by_id[hid]
    p=s.policy(h.side)
    w=s.H.variant_weights(p.w,p.variants[k][1])
    s.A.Policy(w).activate(g,g.view(),h,[g.by_id[i] for i in units])
    score=p._score(g,h.side)
    return score,s.state(g),g.log,g.turn,g.cup,g.used

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--seed",type=int,default=101)
    ap.add_argument("--repeat",type=int,default=2)
    args=ap.parse_args()
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Use the launcher to pin PYTHONHASHSEED")
    s.setup(Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api")
    cases=s.capture(args.seed)
    start=clock()
    gg=Graph(s.template,s.E,s.A,True)
    print("GPU setup incl all-pairs distances %.3fs"%(clock()-start))
    jobs=[(c,k,m) for c in cases for k,m in ((0,0),(3,1))]
    try:
        with gg:
            refs=[run(*j) for j in jobs]
        print("GPU shadow checks passed: fields, board queries, candidates, dispatches",gg.counts)
        gg.verify=False
        for r in range(args.repeat):
            gg.cache.clear()
            gg.reset()
            timings={"cpu":0,"gpu":0,"static":0}
            for i,job in enumerate(jobs):
                order=["cpu","gpu","static"]
                off=(i+r)%3
                for mode in order[off:]+order[:off]:
                    gg.cache.clear()
                    with (nullcontext() if mode=="cpu" else gg):
                        if mode=="static": s.E.loc_cut_values=gg.old_query
                        start=clock()
                        result=run(*job)
                        timings[mode]+=clock()-start
                    if result!=refs[i]:
                        raise RuntimeError(f"Diverged trial {i}: {mode} {result[0]} vs {refs[i][0]}")
            print("PASS",len(jobs),"full trials per mode, seconds",timings)
            print("Speedup full %.3fx, precomputed distances alone %.3fx"%(timings["cpu"]/timings["gpu"],timings["cpu"]/timings["static"]))
    finally:
        gg.close()

if __name__=="__main__": main()
