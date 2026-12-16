"""Paired comparison of the previous and current C++ backends."""
import os, json, multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter as clock
import native_rate as nr
import search_benchmark as s

def game(job):
    mode,seed=job
    nr.native.route_mode="native" if mode=="verify" else mode
    nr.native.stats=[0,0]
    vp,digest,_=nr.episode(("verify" if mode=="verify" else "cpp",seed))
    return (vp,digest),nr.native.stats

def trial(job):
    mode,item=job
    nr.native.route_mode=mode
    nr.native.verify=False
    nr.native.reset()
    with nr.native:
        return s.trial(item)

class Dispatch:
    def __init__(self,pool,mode):
        self.pool,self.mode=pool,mode
    def map(self,fn,jobs,chunksize):
        return list(self.pool.map(trial,[(self.mode,j) for j in jobs],chunksize=chunksize))

def main():
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Use Run efficiency.bat")
    s.setup(nr.ROOT.parent/"ava ai/github/vassal-api")
    cases=s.capture(121)
    rows=[]
    modes=["old","native"]
    with ProcessPoolExecutor(6,initializer=nr.init,initargs=(mp.Barrier(6),False)) as pool:
        list(pool.map(nr.ready,range(6)))
        def batch(mode,seed):
            return list(pool.map(game,[(mode,i) for i in range(seed,seed+6)]))
        verified=batch("verify",131)
        print("Checked",sum(x[1][0] for x in verified),"route fields")
        for mode in modes: batch(mode,125)
        for r in range(4):
            seed=131+r*6
            baseline=None
            for mode in modes[::(-1)**r]:
                start=clock()
                outputs=batch(mode,seed)
                elapsed=clock()-start
                traces=[x[0] for x in outputs]
                if baseline is not None and traces!=baseline: raise AssertionError(seed)
                if not r and traces!=[x[0] for x in verified]: raise AssertionError("verification mismatch")
                baseline=traces
                print(mode,seed,round(360/elapsed,1),"games/min")
                rows.append(dict(mode=mode,seed=seed,seconds=elapsed,traces=traces,
                                 counts=list(map(sum,zip(*(x[1] for x in outputs))))))
        for r in range(2):
            baseline=None
            for mode in modes[::(-1)**r]:
                outcomes=[]
                times=[]
                for orig,hid,units in cases:
                    g=s.snapshot(orig)
                    start=clock()
                    scores,name,_=s.parallel(g,hid,units,Dispatch(pool,mode),None,rollouts=2)
                    times.append(clock()-start)
                    outcomes.append((scores,name,s.state(g)))
                if baseline is not None and outcomes!=baseline: raise AssertionError("search mismatch")
                baseline=outcomes
                print(mode,len(times),"decisions",round(sum(times),3),"seconds")
                rows.append(dict(mode=mode,times=times,choices=[v[1] for v in outcomes]))
    for mode in modes:
        games=[x for x in rows if x["mode"]==mode and "seconds" in x]
        times=[t for x in rows if x["mode"]==mode for t in x.get("times",[])]
        print(mode,1440/sum(x["seconds"] for x in games),"games/min",sum(times)/len(times),"sec/decision",
              list(map(sum,zip(*(x["counts"] for x in games)))))
    (nr.ROOT/"efficiency_results.json").write_text(json.dumps(rows,indent=2))

if __name__=="__main__": main()
