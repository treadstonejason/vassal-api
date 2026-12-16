"""Compare turn-dependent policies on the current AVA simulator. Never install weights."""
import sys,json,hashlib,math
sys.dont_write_bytecode=True
from datetime import datetime
from statistics import mean,stdev
from pathlib import Path
import worker_sweep as lab
import ava_search as search

# An experiment is a list of inclusive turn ranges and policy changes.
def plan(name,start,end):
    options=dict(search.SEARCH_VARIANTS+search.RIVER_VARIANTS["Axis"])
    return (start,end,options[name])

def settings():
    return {
        "current":[],
        "early_special":[plan("race for a bridge",1,2)],
        "opening_value":[plan("push for the cities",1,3)],
        "late_value":[plan("push for the cities",6,9)],
        "late_risk":[(7,9,{"attack_threshold":("add",-1.2),"objective":("mul",2.0),
                            "capture":("mul",3.0),"loss_weight":("mul",0.5),"stay":("set",0)})],
        "early_tempo":[(1,2,{"oos_early":("set",0.05),"leash":("set",0),"stay":("set",0)})],
        "early_movement":[plan("maneuver only",1,1)],
        "early_focus":[plan("one big attack",1,3)],
        "late_focus":[plan("one big attack",5,9)],
        "early_caution":[plan("cautious",1,3)],
        "early_timing":[(1,3,{"manstein_at":("set",0.55)})],
        "late_timing":[(5,9,{"manstein_at":("set",0.25)})]}

class Schedule(lab.A.Policy):
    def __init__(self,w,changes):
        super().__init__(w)
        self.original=dict(self.w)
        self.changes=changes
    def turn_start(self,turn):
        self.w=dict(self.original)
        for start,end,delta in self.changes:
            if start<=turn<=end:
                self.w=search.variant_weights(self.w,delta)

class Game(lab.T.SimGame):
    def begin_turn(self,policies):
        policies["Axis"].turn_start(self.turn)
        return super().begin_turn(policies)

def episode(args):
    w,changes,seed=args
    g=Game(seed=seed)
    axis=Schedule(w["Axis"],changes)
    axis.turn_start(1)
    result=g.play(axis,lab.A.Policy(w["Soviet"]))
    if getattr(lab,"active_graph",None) and lab.active_graph.error is not None:
        raise RuntimeError(lab.active_graph.error)
    return result["total"]

def summarize(scores):
    return dict(mean_vp=mean(scores),wins=sum(x>=54 for x in scores),scores=scores)

def compare(a,b):
    d=[y-x for x,y in zip(a,b)]
    return dict(vp_delta=mean(d),paired_se=stdev(d)/math.sqrt(len(d)),
                wins_gained=sum(x<54<=y for x,y in zip(a,b)),
                wins_lost=sum(y<54<=x for x,y in zip(a,b)))

def main():
    lab.environment()
    folder=lab.ROOT/"experiments"/("phase-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
    folder.mkdir(parents=True)
    schemes=settings()
    w=lab.current()
    def signature():
        return (lab.A.code_fingerprint(),hashlib.sha256(Path(lab.A.WEIGHTS_FILE).read_bytes()).hexdigest())
    version=signature()
    report=dict(reference=version,policies=schemes,installed=False)
    print(folder,flush=True)
    def record():
        if signature()!=version: raise RuntimeError("Source changed")
        (folder/"phase_results.json").write_text(json.dumps(report,indent=2))
    with lab.workers(6,"cpp") as pool:
        def evaluate(names,first,size):
            jobs=[(w,schemes[n],seed) for seed in range(first,first+size) for n in names]
            scores=[]
            for i,value in enumerate(pool.map(episode,jobs,chunksize=1),1):
                scores.append(value)
                if i%48==0: print(i,"of",len(jobs),"games",flush=True)
            return {name:summarize(scores[i::len(names)]) for i,name in enumerate(names)}
        screen=evaluate(list(schemes),9420000,12)
        report["screen"]=dict(seed=9420000,results=screen)
        for name,row in screen.items(): print(name,row["wins"],round(row["mean_vp"],2),flush=True)
        # Prefer wins, using average points only to break ties.
        best=max(list(schemes)[1:],key=lambda k:(screen[k]["wins"],screen[k]["mean_vp"]))
        report["selected"]=best
        record()
        print("Independent test:",best,flush=True)
        fresh=evaluate(["current",best],9520000,48)
        a,b=[row["scores"] for row in fresh.values()]
        report["holdout"]=dict(seed=9520000,results=fresh,comparison=compare(a,b))
        record()
        print("Fresh",[(k,v["wins"],v["mean_vp"]) for k,v in fresh.items()],compare(a,b),flush=True)
    # Check both schedules independently on original Python, with the same RNG.
    for i in range(2):
        for name in ["current",best]:
            value=episode((w,schemes[name],9520000+i))
            if value!=fresh[name]["scores"][i]: raise RuntimeError("Python check failed")
    report["python_spot_checks"]=4
    record()
    print("4 Python spot checks passed. No live changes.")
if __name__=="__main__": main()
