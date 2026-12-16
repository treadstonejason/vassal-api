"""Run matched AVA self-play games without touching trainer files."""
import sys,os,argparse,hashlib,multiprocessing as mp
sys.dont_write_bytecode=True
from pathlib import Path
from multiprocessing.util import Finalize
from contextlib import ExitStack
from time import perf_counter as clock
import search_benchmark as s

def init(repo,ready,minimum):
    global graph,movement
    s.setup(repo)
    from gpu_graph import Graph
    from move_eval import Movement
    graph=Graph(s.template,s.E,s.A)
    movement=Movement(graph,s.A,minimum=minimum)
    Finalize(None,graph.close,exitpriority=9)
    Finalize(None,movement.close,exitpriority=10)
    ready.wait(timeout=120)

def episode(job):
    mode,seed=job
    graph.reset()
    movement.stats=[0]*5
    movement.verify=graph.verify=mode=="verify"
    with ExitStack() as scope:
        if mode!="cpu": scope.enter_context(graph)
        if mode in ("combined","verify"): scope.enter_context(movement)
        g=s.S.SimGame(seed=seed)
        score=g.play(s.A.Policy(s.weights["Axis"]),s.A.Policy(s.weights["Soviet"]))
        trace=(g.log,[(p.id,p.hex,p.flipped,p.box) for p in g.pieces],
               sorted(g.control.items()),g.rng.getstate(),score["total"])
        digest=hashlib.sha256(repr(trace).encode()).hexdigest()
        return score["total"],digest,movement.stats

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers",type=int,default=6,choices=range(1,10))
    ap.add_argument("--rounds",type=int,default=3,choices=range(1,11))
    ap.add_argument("--seed",type=int,default=101)
    ap.add_argument("--minimum",type=int,default=1,choices=range(1,65))
    ap.add_argument("--verify",action="store_true",help="also check routes and destination scores before timing")
    args=ap.parse_args()
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Use the launcher to set PYTHONHASHSEED=0.")
    repo=Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api"
    modes=["cpu","graph","combined"]
    totals=dict.fromkeys(modes,0.)
    ready=mp.Barrier(args.workers+1)
    start=clock()
    with mp.Pool(args.workers,initializer=init,initargs=(repo,ready,args.minimum)) as pool:
        ready.wait(timeout=120)
        print(f"Startup {clock()-start:.2f}s excluded. {args.workers} workers. Minimum group {args.minimum}.")
        if args.verify:
            checks=pool.map(episode,[("verify",args.seed+i) for i in range(args.workers)],1)
            print("Shadow checks: batches, moves, scores, ties, unique:",[sum(v) for v in zip(*(x[2] for x in checks))])
        for r in range(args.rounds):
            startseed=args.seed+r*args.workers
            seeds=range(startseed,startseed+args.workers)
            rows={}
            shift=r%len(modes)
            for mode in modes[shift:]+modes[:shift]:
                start=clock()
                results=pool.map(episode,[(mode,k) for k in seeds],1)
                elapsed=clock()-start
                rows[mode]=[x[:2] for x in results]
                totals[mode]+=elapsed
                print(f"Seed {startseed}+ {mode}: {elapsed:.3f}s, {60*len(seeds)/elapsed:.2f} games/min", flush=True)
            for i,k in enumerate(seeds):
                if len({rows[m][i] for m in modes})!=1:
                    raise RuntimeError(f"seed {k} trace mismatch: {[rows[m][i] for m in modes]}")
                if args.verify and r==0 and checks[i][:2]!=rows["cpu"][i]:
                    raise RuntimeError(f"shadow replay differs on seed {k}")
            print("PASS trace + state + RNG, VP:",[x[0] for x in rows["cpu"]],flush=True)
        pool.close()
        pool.join()
    n=args.workers*args.rounds
    for mode,t in totals.items():
        print(f"{mode}: {n} games in {t:.3f}s, {60*n/t:.2f} games/min, {totals['cpu']/t:.3f}x")

if __name__=="__main__":
    mp.freeze_support()
    main()
