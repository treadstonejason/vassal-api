"""Worker sweep using identical jobs and the real training episode function."""
import os,sys,random,hashlib,json,multiprocessing as mp
from contextlib import contextmanager, ExitStack
from pathlib import Path
from time import perf_counter as clock
from concurrent.futures import ProcessPoolExecutor
from multiprocessing.util import Finalize
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent/"ava ai/github/vassal-api"
sys.path.insert(0,str(REPO/"python"))
import train as T
import ava_ai as A

def environment():
    if os.environ.get("PYTHONHASHSEED")!="0":
        raise SystemExit("Set PYTHONHASHSEED=0 before starting Python.")
    os.environ["OPENBLAS_NUM_THREADS"]="1"

def init(gpu,barrier):
    global ctx,active_graph
    active_graph=None
    ctx=ExitStack()
    if gpu=="cpp":
        from native_core import Native
        import ava_engine as E
        active_graph=Native(T.SimGame(seed=0),E,A)
        ctx.callback(active_graph.close)
        ctx.enter_context(active_graph)
    elif gpu:
        from gpu_graph import Graph
        from move_eval import Movement
        import ava_engine as E
        graph=Graph(T.SimGame(seed=0),E,A)
        active_graph=graph
        ctx.callback(graph.close)
        moves=Movement(graph,A)
        ctx.callback(moves.close)
        ctx.enter_context(graph)
        ctx.enter_context(moves)
    Finalize(None,ctx.close,exitpriority=10)
    barrier.wait(timeout=120)

def ready(i):
    return i

def play(job):
    result=T.episode(job)
    if active_graph is not None and active_graph.error is not None:
        raise RuntimeError(active_graph.error)
    return result

@contextmanager
def workers(n,gpu):
    start=clock()
    barrier=mp.Barrier(n)
    with ProcessPoolExecutor(n,initializer=init,initargs=(gpu,barrier)) as pool:
        list(pool.map(ready,range(n)))
        print(f"{'C++' if gpu=='cpp' else 'GPU' if gpu else 'CPU'} x{n} ready in {clock()-start:.2f}s",flush=True)
        yield pool

def current():
    return {side:dict(A.DEFAULT_WEIGHTS,**A.side_weights(side)) for side in ("Axis","Soviet")}

def main():
    environment()
    w=current()
    rng=random.Random(751)
    trial=T.mutate(w["Axis"],rng,0.1)
    jobs=[(a,b,750000+i) for a,b in ((w["Axis"],w["Soviet"]),(trial,w["Soviet"]),(trial,A.DEFAULT_WEIGHTS)) for i in range(8)]
    rows=[]
    reference=None
    for n,gpu in [(11,False),(6,True),(8,True)]:
        with workers(n,gpu) as pool:
            for batch in ([8,24] if not gpu else [24]):
                start=clock()
                values=[]
                for i in range(0,len(jobs),batch):
                    values.extend(pool.map(play,jobs[i:i+batch],chunksize=1))
                elapsed=clock()-start
                if reference is None: reference=values
                if values!=reference: raise RuntimeError(f"Training scores differ: {values} vs {reference}")
                row=dict(workers=n,gpu=gpu,batch=batch,seconds=round(elapsed,3),games_per_min=round(60*len(values)/elapsed,2))
                rows.append(row)
                print("PASS", row,flush=True)
                (ROOT/"worker_results.json").write_text(json.dumps(dict(scores=values,rows=rows),indent=2))

if __name__=="__main__":
    mp.freeze_support()
    main()
