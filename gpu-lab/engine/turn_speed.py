"""Six-worker game throughput with the same native kernels on both sides."""
import sys,os,json,multiprocessing as mp,hashlib
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from turn_test import run,HERE
import native_rate as nr

def episode(job):
    seed,mode=job
    nr.native.reset()
    with nr.native:
        states,log,score,over,_=run(seed,mode,False)
    digest=hashlib.sha256(repr((log,score,over,states)).encode()).hexdigest()
    return digest

def main():
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Set PYTHONHASHSEED=0")
    rows=[]
    with ProcessPoolExecutor(6,initializer=nr.init,initargs=(mp.Barrier(6),False)) as pool:
        list(pool.map(nr.ready,range(6)))
        def batch(seed,mode):
            start=perf_counter()
            digests=list(pool.map(episode,[(i,mode) for i in range(seed,seed+6)]))
            return digests,perf_counter()-start
        for mode in (False,True): batch(125,mode)
        for i in range(4):
            first=131+6*i
            baseline=None
            for mode in (False,True)[::(-1)**i]:
                digests,elapsed=batch(first,mode)
                if baseline is not None and baseline!=digests: raise AssertionError(first)
                baseline=digests
                print(first,mode,round(360/elapsed,2),flush=True)
                rows.append(dict(first=first,native_turns=mode,seconds=elapsed,digests=digests))
    rates=[1440/sum(row["seconds"] for row in rows if row["native_turns"]==mode) for mode in (False,True)]
    print("Games/min",rates)
    (HERE/"turn_speed.json").write_text(json.dumps(dict(games_per_minute=rates,batches=rows),indent=2))

if __name__=="__main__": main()
