"""Reverse CPU queue order on the same games to check scheduling noise."""
import worker_sweep as w
from time import perf_counter as clock
import json,random

if __name__=="__main__":
    w.environment()
    saved=json.loads((w.ROOT/"worker_results.json").read_text())
    baseline=w.current()
    candidate=w.T.mutate(baseline["Axis"],random.Random(751),.1)
    jobs=[(a,b,750000+i) for a,b in ((baseline["Axis"],baseline["Soviet"]),(candidate,baseline["Soviet"]),(candidate,w.A.DEFAULT_WEIGHTS)) for i in range(8)]
    rows=[]
    with w.workers(11,False) as pool:
        for size in (24,8):
            start=clock()
            values=[]
            for i in range(0,24,size):
                values.extend(pool.map(w.play,jobs[i:i+size],chunksize=1))
            elapsed=clock()-start
            if values!=saved["scores"]: raise RuntimeError("Different results on rerun")
            rows.append(dict(batch=size,seconds=elapsed,games_per_min=1440/elapsed))
            print("PASS",rows[-1],flush=True)
    (w.ROOT/"cpu_repeat.json").write_text(json.dumps(rows,indent=2))
