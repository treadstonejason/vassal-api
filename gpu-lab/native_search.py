"""Benchmark real activation choices and a larger native search budget."""
import sys,os,json,argparse,multiprocessing as mp
sys.dont_write_bytecode=True
from pathlib import Path
from time import perf_counter as clock
from concurrent.futures import ProcessPoolExecutor
import native_rate as nr
import search_benchmark as s

def worker(pair):
    native,job=pair
    if native:
        nr.native.reset()
        with nr.native: return s.trial(job)
    return s.trial(job)

class Dispatcher:
    def __init__(self,pool,native):
        self.pool=pool
        self.native=native
    def map(self,fn,jobs,chunksize):
        assert fn is s.trial
        return list(self.pool.map(worker,[(self.native,x) for x in jobs],chunksize=chunksize))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--seed",type=int,default=101)
    ap.add_argument("--workers",type=int,default=6,choices=range(1,13))
    args=ap.parse_args()
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Use launcher to pin PYTHONHASHSEED")
    s.setup(nr.ROOT.parent/"ava ai/github/vassal-api")
    cases=s.capture(args.seed)
    barrier=mp.Barrier(args.workers)
    rows=[]
    modes=["python2","cpp2","cpp4"]
    with ProcessPoolExecutor(args.workers,initializer=nr.init,initargs=(barrier,False)) as pool:
        list(pool.map(nr.ready,range(args.workers)))
        for i,(orig,hid,units) in enumerate(cases):
            shift=i%3
            record=dict(turn=orig.turn,side=orig.by_id[hid].side)
            states={}
            for mode in modes[shift:]+modes[:shift]:
                g=s.snapshot(orig)
                dispatcher=Dispatcher(pool,mode.startswith("cpp"))
                start=clock()
                values,choice,_=s.parallel(g,hid,units,dispatcher,None,rollouts=int(mode[-1]))
                elapsed=clock()-start
                record[mode]=dict(seconds=elapsed,scores=values,choice=choice)
                states[mode]=s.state(g)
                print(g.turn,record["side"],mode,round(elapsed,3),choice,flush=True)
            if (record["python2"]["scores"]!=record["cpp2"]["scores"] or
                record["python2"]["choice"]!=record["cpp2"]["choice"] or
                states["python2"]!=states["cpp2"]): raise RuntimeError("Decision parity failed")
            if record["cpp2"]["scores"]!=[v for j,v in enumerate(record["cpp4"]["scores"]) if j%4<2]:
                raise RuntimeError("Common trials differ")
            rows.append(record)
    print("PASS",len(rows),"matched activations")
    for mode in modes: print(mode,sum(r[mode]["seconds"] for r in rows))
    (nr.ROOT/"native_search_results.json").write_text(json.dumps(dict(config=vars(args),rows=rows),indent=2))

if __name__=="__main__":
    mp.freeze_support()
    main()
