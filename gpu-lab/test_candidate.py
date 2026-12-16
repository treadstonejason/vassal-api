"""Paired acceptance test for one isolated candidate, without weight installation."""
import sys,os,json,hashlib,argparse
sys.dont_write_bytecode=True
from statistics import mean,stdev
from pathlib import Path
from worker_sweep import ROOT,A,environment,workers,current,play

def main():
    environment()
    ap=argparse.ArgumentParser()
    ap.add_argument("folder",type=Path)
    ap.add_argument("--side",choices=["Axis","Soviet"],default="Axis")
    ap.add_argument("--seed",type=int,default=9124000)
    ap.add_argument("--games",type=int,default=48)
    args=ap.parse_args()
    run=args.folder.resolve()
    if not run.is_relative_to((ROOT/"experiments").resolve()) or args.games<2:
        ap.error("Select a lab experiment and at least two games")
    report=json.loads((run/"report.json").read_text())
    candidate=json.loads((run/"candidate.json").read_text())
    if candidate["source"]!=A.code_fingerprint() or report["source_weights_sha256"]!=hashlib.sha256(Path(A.WEIGHTS_FILE).read_bytes()).hexdigest():
        raise RuntimeError("Reference version changed. Rebuild the candidate first.")
    baseline=current()
    changed=dict(baseline)
    changed[args.side]=candidate["weights"][args.side]
    seeds=list(range(args.seed,args.seed+args.games))
    jobs=[(w["Axis"],w["Soviet"],seed) for seed in seeds for w in (baseline,changed)]
    with workers(6,"cpp") as pool:
        result=[]
        for i,x in enumerate(pool.map(play,jobs,chunksize=1),1):
            result.append(x)
            if i%24==0: print(i//2,"pairs",flush=True)
    original,trial=result[::2],result[1::2]
    sign=1 if args.side=="Axis" else -1
    wins=lambda scores:sum((x>=54)==(sign==1) for x in scores)
    delta=[sign*(b-a) for a,b in zip(original,trial)]
    summary=dict(side=args.side,n=args.games,original_vp=mean(original),candidate_vp=mean(trial),
                 wins_before=wins(original),wins_after=wins(trial),mean_gain=mean(delta),
                 paired_standard_error=stdev(delta)/len(delta)**0.5,
                 better=sum(x>0 for x in delta),worse=sum(x<0 for x in delta))
    print(summary)
    (run/f"pairs_{args.side}_{args.seed}.json").write_text(json.dumps(dict(summary=summary,seeds=seeds,
                       original=original,trial=trial),indent=2))

if __name__=="__main__": main()
