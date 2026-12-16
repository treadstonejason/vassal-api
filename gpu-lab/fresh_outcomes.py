"""Check changed decisions with independent, paired, full-game continuations."""
import sys,os
sys.dont_write_bytecode=True
import json,pickle,multiprocessing as mp
from statistics import mean
from concurrent.futures import ProcessPoolExecutor
import native_rate as nr
import search_benchmark as s

def finish(job):
    blob,hid,units,plan,seed=job
    g=object.__new__(s.S.SimGame)
    g.__dict__=s.template.__dict__.copy()
    g.__dict__.update(pickle.loads(blob))
    side=g.by_id[hid].side
    p=s.policy(side)
    sim=g.clone(seed=seed)
    sim.hide_from(side)
    w=s.H.variant_weights(p.w,dict(p.variants)[plan])
    nr.native.reset()
    with nr.native:
        s.A.Policy(w).activate(sim,sim.view(),sim.by_id[hid],[sim.by_id[i] for i in units])
        sim.finish(p._rollout_policies(sim,side))
        return sim.vp_score()["total"]

def main():
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Set PYTHONHASHSEED=0")
    report=json.loads((nr.ROOT/"native_search_results.json").read_text())
    s.setup(nr.ROOT.parent/"ava ai/github/vassal-api")
    cases=s.capture(report["config"]["seed"])
    n=report["config"]["workers"]
    output=[]
    skip={"terrain","hm","hexmap","unit_stats","zones","_rows_cache","policies","_field_cache"}
    with ProcessPoolExecutor(n,initializer=nr.init,initargs=(mp.Barrier(n),False)) as pool:
        list(pool.map(nr.ready,range(n)))
        for i,(g,hid,units) in enumerate(cases):
            row=report["rows"][i]
            names=[row[k]["choice"] for k in ("cpp2","cpp4")]
            assert (g.turn,g.by_id[hid].side)==(row["turn"],row["side"])
            if names[0]==names[1]: continue
            blob=pickle.dumps({k:v for k,v in vars(g).items() if k not in skip},protocol=5)
            seeds=list(range(873500+i*100,873500+i*100+12))
            jobs=[(blob,hid,units,name,seed) for seed in seeds for name in names]
            values=list(pool.map(finish,jobs))
            out=dict(side=row["side"],turn=g.turn,seeds=seeds)
            for j,name in enumerate(names):
                vp=values[j::2]
                out[name]=dict(vp=vp,mean=mean(vp),side_wins=sum((v>=54)==(row["side"]=="Axis") for v in vp))
            print(out,flush=True)
            output.append(out)
            (nr.ROOT/"fresh_outcomes.json").write_text(json.dumps(output,indent=2))
    print("Tested",len(output),"disagreements out of",len(cases))

if __name__=="__main__":
    mp.freeze_support()
    main()
