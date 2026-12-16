"""Identical full games with Python, OpenCL and C++ calculation backends."""
import sys,os,argparse,hashlib,json,multiprocessing as mp
sys.dont_write_bytecode=True
from time import perf_counter as clock
from contextlib import ExitStack
from pathlib import Path
from multiprocessing.util import Finalize
from concurrent.futures import ProcessPoolExecutor
import search_benchmark as s
ROOT=Path(__file__).resolve().parent

def init(ready,gpu):
    global native,graph,move
    s.setup(ROOT.parent/"ava ai/github/vassal-api")
    from native_core import Native
    native=Native(s.template,s.E,s.A)
    Finalize(None,native.close,exitpriority=10)
    if gpu:
        from gpu_graph import Graph
        from move_eval import Movement
        graph=Graph(s.template,s.E,s.A)
        move=Movement(graph,s.A)
        Finalize(None,graph.close,exitpriority=9)
        Finalize(None,move.close,exitpriority=10)
    ready.wait(timeout=120)

def ready(x): return x

def episode(job):
    mode,seed=job
    native.reset()
    native.extra=[0,0]
    native.movement.stats=[0]*5
    native.verify=mode=="verify"
    with ExitStack() as ctx:
        if mode=="gpu":
            graph.reset()
            ctx.enter_context(graph)
            ctx.enter_context(move)
        elif mode!="python": ctx.enter_context(native)
        game=s.S.SimGame(seed=seed)
        vp=game.play(s.A.Policy(s.weights["Axis"]),s.A.Policy(s.weights["Soviet"]))["total"]
        trace=(game.log,[(p.id,p.hex,p.flipped,p.box) for p in game.pieces],
               sorted(game.control.items()),game.rng.getstate(),vp)
        return vp,hashlib.sha256(repr(trace).encode()).hexdigest(),native.extra+native.counts+native.movement.stats

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers",type=int,choices=range(1,13),default=6)
    ap.add_argument("--rounds",type=int,choices=range(1,11),default=3)
    ap.add_argument("--seed",type=int,default=101)
    ap.add_argument("--no-gpu",action="store_true")
    args=ap.parse_args()
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Use the launcher to pin PYTHONHASHSEED=0")
    if args.workers>8 and not args.no_gpu: ap.error("Use --no-gpu above 8 workers to avoid driver contention")
    modes=["python","cpp"] if args.no_gpu else ["python","gpu","cpp"]
    readybar=mp.Barrier(args.workers)
    start=clock()
    report=dict(config=vars(args),runs=[])
    with ProcessPoolExecutor(args.workers,initializer=init,initargs=(readybar,not args.no_gpu)) as pool:
        list(pool.map(ready,range(args.workers)))
        print("Workers ready after %.2fs"%(clock()-start),flush=True)
        def play(mode,r):
            k=args.seed+r*args.workers
            return list(pool.map(episode,[(mode,i) for i in range(k,k+args.workers)]))
        checks=play("verify",0)
        report["checks"]=[sum(items) for items in zip(*(x[2] for x in checks))]
        print("Native shadow checks",report["checks"],flush=True)
        for r in range(args.rounds):
            ref=[row[:2] for row in checks] if not r else None
            offset=r%len(modes)
            for mode in modes[offset:]+modes[:offset]:
                t=clock()
                games=play(mode,r)
                elapsed=clock()-t
                results=[row[:2] for row in games]
                if ref is None: ref=results
                if ref!=results: raise RuntimeError(f"Trace mismatch {mode} round {r}: {ref} vs {results}")
                report["runs"].append(dict(mode=mode,seconds=elapsed,seed=args.seed+r*args.workers,results=results))
                print(mode,"%.3fs, %.2f games/min"%(elapsed,60*len(games)/elapsed),[v for v,_ in results],flush=True)
    for mode in modes:
        duration=sum(x["seconds"] for x in report["runs"] if x["mode"]==mode)
        print("TOTAL",mode,"%.3fs %.2f games/min"%(duration,60*args.rounds*args.workers/duration))
    dest=ROOT/f"native_results_{args.workers}_{args.seed}.json"
    dest.write_text(json.dumps(report,indent=2))

if __name__=="__main__":
    mp.freeze_support()
    main()
