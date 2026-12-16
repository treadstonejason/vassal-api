"""Six-worker game throughput with the same native kernels on both sides."""
import argparse,os,json,multiprocessing as mp,hashlib
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from turn_test import run,HERE,fingerprint
from session import play
import native_rate as nr

def episode(job):
    seed,mode=job
    nr.native.reset()
    with nr.native:
        if mode:
            driver,score=play(seed)
            game=driver.game
            states,log,over=[fingerprint(game,"end")],game.log,game.over
        else:
            states,log,score,over,_=run(seed,True,False)
    digest=hashlib.sha256(repr((log,score,over,states)).encode()).hexdigest()
    return digest

def main():
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Set PYTHONHASHSEED=0")
    parser=argparse.ArgumentParser()
    parser.add_argument("--repeat",action="store_true",help="Use fresh seeds and reverse the starting order")
    repeat=parser.parse_args().repeat
    rows=[]
    with ProcessPoolExecutor(6,initializer=nr.init,initargs=(mp.Barrier(6),False)) as pool:
        list(pool.map(nr.ready,range(6)))
        def batch(seed,mode):
            start=perf_counter()
            digests=list(pool.map(episode,[(i,mode) for i in range(seed,seed+6)]))
            return digests,perf_counter()-start
        for mode in (False,True): batch(125,mode)
        for i in range(4):
            first=(155 if repeat else 131)+6*i
            baseline=None
            for mode in (False,True)[::(-1)**(i+repeat)]:
                digests,elapsed=batch(first,mode)
                if baseline is not None and baseline!=digests: raise AssertionError(first)
                baseline=digests
                print(first,mode,round(360/elapsed,2),flush=True)
                rows.append(dict(first=first,integrated=mode,seconds=elapsed,digests=digests))
    rates=[1440/sum(row["seconds"] for row in rows if row["integrated"]==mode) for mode in (False,True)]
    print("Games/min",rates)
    (HERE/("session_repeat.json" if repeat else "session_speed.json")).write_text(json.dumps(dict(games_per_minute=rates,batches=rows),indent=2))

if __name__=="__main__": main()
