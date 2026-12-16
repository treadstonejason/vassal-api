"""Replay complete AVA activation decisions. All changes are in-memory on copies."""
import sys, os, argparse, pickle, multiprocessing as mp
sys.dont_write_bytecode=True
from pathlib import Path
from statistics import median
from time import perf_counter as clock

def setup(repo):
    global S,A,H,V,E,L,B,np,template,ids,weights,model
    sys.path.insert(0,str(Path(repo)/"python"))
    import ava_sim as S, ava_ai as A, ava_search as H, ava_value as V
    import ava_engine as E, ava_leningrad as L, evaluate_benchmark as B, numpy as np
    template=S.SimGame(seed=0)
    ids={h:i for i,h in enumerate(sorted(template.hm.open_land))}
    weights={s:A.side_weights(s) for s in ("Axis","Soviet")}
    model=V.ValueModel.load()
    if model is None: raise RuntimeError("No reference model")

def snapshot(game):
    g=game.clone(seed=0)
    g.cup=list(game.cup)
    g.rng.setstate(game.rng.getstate())
    g.log=[]
    g.__dict__.pop("_field_cache",None)
    g.policies={s:A.Policy(w) for s,w in weights.items()}
    return g

def capture(seed):
    positions={}
    class Recorder(A.Policy):
        def activate(self,game,view,hq,units):
            if game.turn in (2,5,8) and len(units)>1:
                key=(game.turn,hq.side)
                # Sample a substantial formation per side and game phase.
                if key not in positions or len(units)>len(positions[key][2]):
                    positions[key]=(snapshot(game),hq.id,[u.id for u in units])
            super().activate(game,view,hq,units)
    g=S.SimGame(seed=seed)
    g.play(Recorder(weights["Axis"]),Recorder(weights["Soviet"]))
    return [positions[k] for k in sorted(positions)]

def state(g):
    return ([(p.id,p.hex,p.flipped,p.box) for p in g.pieces],
            g.control,g.rng.getstate(),g.attacked_hexes,g.attacked_unit_ids,g.just_retreated)

def policy(side):
    p=H.SearchPolicy(weights[side],value=model,opponent_weights=weights[E.enemy_of(side)])
    if p.variants is None:
        variants=H.SEARCH_VARIANTS+H.RIVER_VARIANTS[side]
        p.variants=[(name,delta) for name,delta in variants if not delta or H.variant_weights(p.w,delta)!=p.w]
    return p

def serial(g,hid,units):
    hq=g.by_id[hid]
    p=policy(hq.side)
    scores=[]
    score=p._score
    def record(sim,side):
        x=score(sim,side)
        scores.append(x)
        return x
    p._score=record
    p.activate(g,g.view(),hq,[g.by_id[i] for i in units])
    return scores,p.last_choice,0.0

def init_worker(repo,barrier):
    setup(repo)
    barrier.wait(timeout=120)

def trial(job):
    blob,hid,units,k,m,gpu=job
    g=object.__new__(S.SimGame)
    g.__dict__=template.__dict__.copy()
    g.__dict__.update(pickle.loads(blob))
    side=g.by_id[hid].side
    p=policy(side)
    s=g.clone(seed=1000+m)
    if hasattr(s,"hide_from"): s.hide_from(side)
    w=H.variant_weights(p.w,p.variants[k][1])
    A.Policy(w).activate(s,s.view(),s.by_id[hid],[s.by_id[i] for i in units])
    if not gpu:
        return p._score(s,side)
    stop=None if s.turn>=p.exact_from else s.turn+1
    s.finish(p._rollout_policies(s,side),stop_before_turn=stop)
    b,t=B.pack([s],ids,L)
    return b[0],t[0]

def parallel(g,hid,units,pool,runner,rollouts=None):
    # Ship the evolving board only. Each process already has the static map.
    skip={"terrain","hm","hexmap","unit_stats","zones","_rows_cache","policies","_field_cache"}
    blob=pickle.dumps({k:v for k,v in vars(g).items() if k not in skip},protocol=5)
    hq=g.by_id[hid]
    p=policy(hq.side)
    if rollouts is not None: p.rollouts=rollouts
    jobs=[(blob,hid,units,k,m,runner is not None)
          for k in range(len(p.variants)) for m in range(p.rollouts)]
    results=pool.map(trial,jobs,chunksize=1)
    scoring=0.0
    if runner is None:
        scores=results
    else:
        start=clock()
        b,t,out=runner.arrays
        if len(results)>len(out): raise ValueError("GPU batch too small")
        runner.size=64*len(results)
        for i,(board,task) in enumerate(results): b[i],t[i]=board,task
        runner.run()
        scores=out[:len(results),17].tolist()
        scoring=clock()-start
    sign=1 if hq.side=="Axis" else -1
    means=[sign*sum(scores[j:j+p.rollouts])/p.rollouts for j in range(0,len(scores),p.rollouts)]
    k=max(range(len(means)),key=means.__getitem__)
    if means[k]<means[0]+p.margin: k=0
    name,changes=p.variants[k]
    A.Policy(H.variant_weights(p.w,changes)).activate(g,g.view(),hq,[g.by_id[i] for i in units])
    return scores,name,scoring

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api")
    ap.add_argument("--workers",type=int,default=6,choices=range(1,13))
    ap.add_argument("--seed",type=int,default=101)
    ap.add_argument("--repeat",type=int,default=1,choices=range(1,6))
    ap.add_argument("--limit",type=int,default=6,choices=range(1,7))
    args=ap.parse_args()
    repo=args.repo.resolve()
    if os.environ.get("PYTHONHASHSEED")!="0":
        raise SystemExit("Please use the launcher to pin PYTHONHASHSEED=0.")
    setup(repo)
    from opencl_backend import Runner
    positions=capture(args.seed)[:args.limit]
    if not positions: raise RuntimeError("No activations captured")
    print("Captured",[(g.turn,g.by_id[h].side,len(u),len(g.cup)) for g,h,u in positions])
    start=clock()
    n=max(len(policy(side).variants)*policy(side).rollouts for side in weights)
    runner=Runner(len(ids),B.static(template,ids,E,V,model),
                  *B.pack([template]*n,ids,L),np.empty((n,18),np.float64),source="evaluate.cl")
    runner.run()
    print(f"GPU startup {clock()-start:.2f}s")
    start=clock()
    ready=mp.Barrier(args.workers+1)
    rows=[]
    labels=["serial","parallel","hybrid"]
    try:
        with mp.Pool(args.workers,initializer=init_worker,initargs=(repo,ready)) as pool:
            ready.wait(timeout=120)
            print(f"{args.workers} workers ready in {clock()-start:.2f}s")
            for r in range(args.repeat):
                for i,(orig,hid,units) in enumerate(positions):
                    row={}
                    order=(i+r)%3
                    for mode in labels[order:]+labels[:order]:
                        g=snapshot(orig)
                        start=clock()
                        if mode=="serial":
                            scores,name,scoring=serial(g,hid,units)
                        else:
                            scores,name,scoring=parallel(g,hid,units,pool,runner if mode=="hybrid" else None)
                        elapsed=clock()-start
                        row[mode]=(elapsed,scores,name,state(g),scoring)
                        print(f"T{g.turn} {g.by_id[hid].side} {mode}: {elapsed:.3f}s {name}")
                    ref=row["serial"]
                    for mode in labels[1:]:
                        actual=row[mode]
                        np.testing.assert_allclose(actual[1],ref[1],atol=1e-8,rtol=0)
                        if actual[2:4]!=ref[2:4]: raise RuntimeError("Choice or board mismatch")
                    rows.append([row[m][0] for m in labels]+[row["hybrid"][4]])
                    print(f"PASS {len(scores)} scores + choice + resulting board | Radeon batch {rows[-1][-1]*1000:.2f} ms")
    finally:
        runner.close()
    a,b,c,d=np.sum(rows,axis=0)
    print(f"{len(rows)} decisions, up to {n} trials per decision. Total seconds: serial {a:.3f}, parallel {b:.3f}, hybrid {c:.3f}")
    print(f"Speedup: CPU {a/b:.2f}x | hybrid {a/c:.2f}x | hybrid vs CPU parallel {b/c:.2f}x | GPU batch stage {100*d/c:.2f}% of hybrid time")

if __name__=="__main__":
    mp.freeze_support()
    main()
