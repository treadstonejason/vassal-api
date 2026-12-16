"""A/B activation benchmark with GPU graph calls inside six CPU workers."""
import os,sys,argparse,multiprocessing as mp
sys.dont_write_bytecode=True
from time import perf_counter as clock
from pathlib import Path
from multiprocessing.util import Finalize
import search_benchmark as s

def init(repo,ready):
    global graph
    s.setup(repo)
    from gpu_graph import Graph
    graph=Graph(s.template,s.E,s.A)
    Finalize(None,graph.close,exitpriority=10)
    ready.wait(timeout=120)

def dispatch(pair):
    mode,job=pair
    if mode=="cpu": return s.trial(job),0
    graph.reset()
    with graph:
        if mode=="static": s.E.loc_cut_values=graph.old_query
        score=s.trial(job)
    return score,graph.counts[2]

class PoolAdapter:
    def __init__(self,pool,mode):
        self.pool,self.mode,self.count=pool,mode,0
    def map(self,fn,jobs,chunksize):
        assert fn is s.trial
        rows=self.pool.map(dispatch,[(self.mode,j) for j in jobs],chunksize=chunksize)
        self.count=sum(c for _,c in rows)
        return [x for x,_ in rows]

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers",type=int,default=6,choices=range(1,10))
    ap.add_argument("--repeat",type=int,default=1,choices=range(1,5))
    ap.add_argument("--seed",type=int,default=101)
    ap.add_argument("--offset",type=int,default=0,choices=range(3))
    args=ap.parse_args()
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Use the launcher to pin PYTHONHASHSEED")
    repo=Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api"
    s.setup(repo)
    cases=s.capture(args.seed)
    modes=["cpu","static","gpu"]
    times={k:0.0 for k in modes}
    count=0
    ready=mp.Barrier(args.workers+1)
    t=clock()
    with mp.Pool(args.workers,initializer=init,initargs=(repo,ready)) as pool:
        ready.wait(timeout=120)
        print(f"Pool with GPU contexts ready in {clock()-t:.2f}s")
        for r in range(args.repeat):
            for i,(orig,hid,units) in enumerate(cases):
                row={}
                shift=(i+r+args.offset)%3
                for mode in modes[shift:]+modes[:shift]:
                    adapter=PoolAdapter(pool,mode)
                    g=s.snapshot(orig)
                    start=clock()
                    scores,choice,_=s.parallel(g,hid,units,adapter,None)
                    dt=clock()-start
                    times[mode]+=dt
                    count+=adapter.count
                    row[mode]=(scores,choice,s.state(g))
                    print(f"T{g.turn} {g.by_id[hid].side} {mode} {dt:.3f}s {choice}")
                if not row["cpu"]==row["static"]==row["gpu"]:
                    raise RuntimeError("Score, choice or resulting board mismatch")
        print("PASS",len(cases)*args.repeat,"decisions per mode;",count,"GPU candidate tests")
        print("Totals (seconds)",times)
        print("Speedups: distance table %.3fx | both %.3fx"%(times["cpu"]/times["static"],times["cpu"]/times["gpu"]))
        pool.close()
        pool.join()
if __name__=="__main__":
    mp.freeze_support()
    main()
