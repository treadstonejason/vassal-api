"""Paired comparisons of complete seeded games and individual draw schedules."""
import json,random,hashlib
from time import perf_counter
from replay import s,HERE
import turns as t

def fingerprint(g,label):
    return (label,g.turn,tuple(g.cup),g.cup_total,dict(g.held),tuple(g.used),
            frozenset(g.seen),frozenset(g.returned),g.zhukov,
            [(p.id,p.hex,p.flipped,p.box) for p in g.pieces],dict(g.control),
            [[p.id for p in g.available[side]] for side in ("Axis","Soviet")],
            g.rng.getstate(),len(g.log))

def run(seed,native,trace=True):
    states=[]
    def check(g,label):
        if trace: states.append(fingerprint(g,label))
    class Reference(s.S.SimGame):
        def begin_turn(self,policies=None):
            super().begin_turn(policies)
            check(self,"begin")
        def resolve_chit(self,chit,policies):
            super().resolve_chit(chit,policies)
            check(self,chit)
    g=(s.S.SimGame if native else Reference)(seed)
    policies={side:s.A.Policy(s.weights[side]) for side in ("Axis","Soviet")}
    hook=lambda game:check(game,"advance")
    start=perf_counter()
    if native: result=t.play(g,policies,check,hook)
    else: result=g.play(policies["Axis"],policies["Soviet"],hook)
    elapsed=perf_counter()-start
    states.append(fingerprint(g,"end"))
    return states,g.log,result,g.over,elapsed

def pairs():
    results=[]
    for seed in range(131,137):
        a,b=run(seed,False),run(seed,True)
        for i,(x,y) in enumerate(zip(a[0],b[0])):
            if x!=y: raise AssertionError((seed,i,x[:2],y[:2],[j for j in range(len(x)) if x[j]!=y[j]]))
        if a[:-1]!=b[:-1] or not b[3]: raise AssertionError(("game mismatch",seed))
        record=dict(seed=seed,checks=len(b[0]),score=b[2]["total"],turn=b[0][-1][1],
                    log_hash=hashlib.sha256(repr(b[1]).encode()).hexdigest())
        print(record,flush=True)
        results.append(record)
    return results

def schedules():
    # Keep Python's real turn loop, but replace board effects with a trace.
    class Stub(s.S.SimGame):
        def __init__(self,seed,declared):
            self.turn=1
            self.scenario="Leningrad"
            self.zhukov=declared
            self.rng=random.Random(seed)
            self.rng.getrandbits(32*(620+seed%5))
            self.track={}
            self.cup=[]
            self.seen=set()
            self.log=[]
            self.events=[]
        def selection(self,side,policies):
            if side=="Axis": return ["Manstein","4PzG","16A"]
            return ["Soviet Reinforcement","8A","11A"]
        def run_surprise_attack(self,policies): pass
        def declare_zhukov(self): pass
        def note(self,label):
            self.events.append((self.turn,label,tuple(self.cup),tuple(self.used),
                                tuple(self.held.items()),frozenset(self.returned)))
        def do_supply(self): self.note("supply")
        def activate_hq(self,side,code,policies): self.note(code)
        def do_reinforcements(self,side,policies): self.note(side)
        def vp_score(self): return 0

    total=0
    for seed in range(24):
        for declared in (False,True):
            for a,b in [(0,0),(1,1),(0.5,0.25),(1,0),(0,1)]:
                def policies():
                    return {"Axis":s.A.Policy({"manstein_at":a}),"Soviet":s.A.Policy({"zhukov_at":b})}
                g=Stub(seed,declared)
                p=policies()
                g.play(p["Axis"],p["Soviet"])
                h=Stub(seed,declared)
                t.play(h,policies())
                if (g.events,g.log,g.rng.getstate(),g.over)!=(h.events,h.log,h.rng.getstate(),h.over):
                    raise AssertionError(("schedule",seed,declared,a,b))
                if h.events[-1][:2]!=(9,"supply"): raise AssertionError("end condition")
                total+=1
    print("Matched schedules",total,flush=True)
    return total

if __name__=="__main__":
    s.setup(HERE.parent.parent/"ava ai/github/vassal-api")
    cases=schedules()
    from native_core import Native
    backend=Native(s.template,s.E,s.A)
    try:
        with backend: results=pairs()
    finally: backend.close()
    (HERE/"turn_results.json").write_text(json.dumps(dict(schedules=cases,games=results),indent=2))
