"""Isolated AVA self-play training. Never runs train.main or installs weights."""
import sys,json,random,argparse,hashlib
sys.dont_write_bytecode=True
from pathlib import Path
from datetime import datetime
from time import perf_counter as clock
from statistics import mean
from worker_sweep import ROOT,A,T,current,environment,workers,play

def settings():
    report=json.loads((ROOT/"worker_results.json").read_text())
    return min((r for r in report["rows"] if r["gpu"]),key=lambda r:r["seconds"])["workers"]

def write(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,indent=2,sort_keys=True))
    tmp.replace(path)

def main():
    environment()
    ap=argparse.ArgumentParser()
    ap.add_argument("--workers",type=int,choices=range(1,13))
    backend=ap.add_mutually_exclusive_group()
    backend.add_argument("--cpu",action="store_true")
    backend.add_argument("--cpp",action="store_true")
    ap.add_argument("--generations",type=int,default=1)
    ap.add_argument("--population",type=int,default=2)
    ap.add_argument("--games",type=int,default=4)
    ap.add_argument("--holdout",type=int,default=8)
    ap.add_argument("--sigma",type=float,default=0.1)
    ap.add_argument("--seed",type=int,default=873)
    args=ap.parse_args()
    if min(args.population,args.generations,args.games,args.holdout)<1 or args.sigma<=0:
        ap.error("All sizes and mutation scale must be positive")
    n=args.workers or (11 if args.cpu else 6 if args.cpp else settings())
    start=clock()
    folder=ROOT/"experiments"/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True,exist_ok=False)
    print("Lab run:",folder,flush=True)
    original=current()
    cur=dict(original)
    rng=random.Random(args.seed)
    history=[]
    count=0
    report=dict(config=vars(args),workers_used=n,source=A.code_fingerprint(),
        source_weights_sha256=hashlib.sha256(Path(A.WEIGHTS_FILE).read_bytes()).hexdigest(),
        history=history,experimental=True,installed=False)
    with workers(n,"cpp" if args.cpp else not args.cpu) as pool:
        def batch(pairings,seeds):
            nonlocal count
            jobs=[(ax,sv,seed) for ax,sv in pairings for seed in seeds]
            result=list(pool.map(play,jobs,chunksize=1))
            count+=len(jobs)
            return [result[i:i+len(seeds)] for i in range(0,len(result),len(seeds))]
        for gen in range(args.generations):
            for j,(side,other) in enumerate((("Axis","Soviet"),("Soviet","Axis"))):
                sign=1 if not j else -1
                first=args.seed*10**9+(2*gen+j)*2*args.games
                def compare(candidates,base):
                    opponents=(cur[other],A.DEFAULT_WEIGHTS)
                    pairs=[(c,o) if not j else (o,c) for c in candidates for o in opponents]
                    scores=batch(pairs,range(base,base+args.games))
                    return [sign*mean(a+b) for a,b in zip(scores[::2],scores[1::2])]
                options=[cur[side]]+[T.mutate(cur[side],rng,args.sigma) for _ in range(args.population)]
                trials=compare(options,first)
                best=max(range(len(options)),key=trials.__getitem__)
                check=compare([options[0],options[best]],first+args.games) if best else []
                accept=bool(check and check[1]>check[0])
                if accept: cur[side]=options[best]
                rec=dict(generation=gen+1,side=side,first_seed=first,signed_vp=trials,
                         best_index=best,confirmation=check,accepted_for_experiment=accept)
                history.append(rec)
                print(rec,"games",count,flush=True)
                write(folder/"checkpoint.json",dict(report,weights=cur,completed_games=count))
        # Independent comparisons changing only one player at a time.
        hold=args.seed*10**9+4*args.generations*args.games
        pairings=[(original["Axis"],original["Soviet"]),(cur["Axis"],original["Soviet"]),
                  (original["Axis"],cur["Soviet"]),(cur["Axis"],cur["Soviet"])]
        unique=[]
        for pair in pairings:
            if pair not in unique: unique.append(pair)
        results=batch(unique,range(hold,hold+args.holdout))
        # If no candidate survived, still exercise evaluation on new games.
        report["validation"]={}
        for name,pair in zip(("baseline","axis_only","soviet_only","both"),pairings):
            scores=results[unique.index(pair)]
            report["validation"][name]=dict(scores=scores,mean_vp=mean(scores),
                axis_wins=sum(x>=54 for x in scores))
        report.update(holdout_first_seed=hold,completed_games=count,seconds=round(clock()-start,3),
                      changed=[k for k in cur if cur[k]!=original[k]])
        if report["source_weights_sha256"]!=hashlib.sha256(Path(A.WEIGHTS_FILE).read_bytes()).hexdigest():
            raise RuntimeError("Source weights changed during experiment")
        write(folder/"candidate.json",dict(weights=cur,experimental=True,source=report["source"]))
        write(folder/"report.json",report)
        print(json.dumps(report["validation"]),flush=True)
        print(f"Complete: {count} games, {report['seconds']}s, changed {report['changed']}. No weights installed.")

if __name__=="__main__": main()
