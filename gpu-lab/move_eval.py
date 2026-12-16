"""Lab-only movement experiment. Keep dependent decisions in simulator order."""
import numpy as np
from collections import Counter
from benchmark import graph
from opencl_backend import Runner

KEYS=("objective","terrain","stack","zoc_penalty","threat","supply",
      "oos_penalty","leash","hunt")

class Movement:
    def __init__(self,engine,ai,verify=False,minimum=1,runner_factory=Runner):
        self.names=engine.names
        self.ids=engine.ids
        self.hm=engine.hm
        self.A=ai
        self.verify=verify
        self.minimum=minimum
        self.stats=[0]*5
        n=len(self.names)
        self.buf=np.zeros(8*n+16+3*n,np.float64)
        self.flags=self.buf.view(np.uint8)[:n]
        self.weights=self.buf[n:n+16]
        self.fields=self.buf[n+16:8*n+16].reshape(7,n)
        self.members=self.buf[8*n+16:].reshape(n,3)
        off=(n+1)//2
        self.buf.view(np.int16)[off:off+2*n]=np.asarray([self.hm.axial[h] for h in self.names],np.int16).ravel()
        self.fields[1]=[self.hm.defense_shifts(h) for h in self.names]
        self.tasks=np.zeros((128,4),np.uint32)
        self.out=np.empty((128,n,2),np.float64)
        self.runner=runner_factory(n,graph(self.hm,self.ids),self.buf,self.tasks,self.out,source="move_eval.cl")
        self.original=ai.Policy.choose_move
        self.plan=ai.Policy.plan_attacks
    def close(self):
        self.runner.close()
    def __enter__(self):
        def plan(policy,game,view,units,f,*args,**kw):
            used=self.plan(policy,game,view,units,f,*args,**kw)
            policy._lab_pending=[u for u in units if u.kind in ("unit","hq") and u.hex and u.id not in used]
            policy._lab_index={}
            return used
        def choose(policy,game,view,unit,f=None):
            return self.choose(policy,game,view,unit,f)
        self.A.Policy.plan_attacks=plan
        self.A.Policy.choose_move=choose
        return self
    def __exit__(self,*exc):
        self.A.Policy.plan_attacks=self.plan
        self.A.Policy.choose_move=self.original
    def prepare(self,p,view,units,f):
        side=units[0].side
        ix=self.ids
        w=p.w
        flags=bytearray(len(ix))
        for u in view.units(self.A.E.enemy_of(side),"map"):
            flags[ix[u.hex]]|=1
        for h in f["ezoc"]:
            if h in ix: flags[ix[h]]|=2
        loc=f.get("loc")
        if loc:
            for h in ix.keys()-loc.reach-loc.terminal: flags[ix[h]]|=8
        hqs=[u for u in units if u.kind=="hq"]
        if len(hqs)>1: return
        if hqs:
            hq=hqs[0]
            rng=self.A.E.COMMAND_RANGE_HEXES
            for h in f.get("enemy_set",()):
                for n in self.hm.neighbours(h):
                    if n in ix: flags[ix[n]]|=16
            others=[h for i,h in f["hqs"].items() if i!=hq.id]
            counts=Counter(f["friends"])
            for j,h in enumerate(set(f["friends"])):
                other=any(self.hm.distance(o,h)<=rng for o in others)
                val=counts[h]+f["punch"].get(h,0)/3.
                cover=val*(0.4 if other else 1.)*(1.5 if h in f["engaged"] else 1.)
                abandon=val if not other and self.hm.distance(h,hq.hex)<=rng else 0.
                self.members[j]=(ix[h],cover,abandon)
            self.weights[9:13]=[w.get(k,0) for k in ("hq_cover","hq_abandon","hq_rescue","hq_exposed")]
            self.weights[13:16]=len(counts),2*rng,bool(f.get("lost"))
            if f.get("lost"): self.fields[6]=[f["lost"].get(h,40) for h in self.names]
        self.flags[:]=np.frombuffer(flags,np.uint8)
        self.weights[:len(KEYS)]=[w.get(k,0) for k in KEYS]
        river=self.buf[-len(ix)-3:]
        if 3*len(f.get("friends",()))>=2*len(ix)-3: raise ValueError("Member buffer full")
        river[0]=f.get("oos",1.)
        river[1:3]=w.get("bridge_race_foot",0.),w.get("bridge_race",0.)
        if f.get("race"): river[3:]=[f["race"].get(h,40) for h in self.names]
        else: river[3:].fill(0.)
        for i,key in ((0,"objective"),(2,"enemy"),(3,"supply"),(5,"hunt")):
            field=f.get(key) or {}
            if field:
                self.fields[i]=[field.get(h,40) for h in self.names]
            else: self.fields[i].fill(40)
        act=getattr(p,"_act_hq_hex",None)
        if act and w.get("leash"):
            radius=int(w.get("leash_range",6))
            self.fields[4]=[self.hm.distance(h,act)-radius for h in self.names]
        else: self.fields[4].fill(0)
        for i,u in enumerate(units):
            hunt=bool(f.get("hunt") and f["supply"].get(u.hex,99)<=f.get("median",0))
            mode=2*bool(u.stats and u.stats.get("mechanized"))+4*(side=="Soviet")+8*hunt+16*(u.kind=="hq")
            mp=u.movement
            if mp is None or mp<0 or mp>=127 or int(mp)!=mp:
                raise ValueError("Unsupported movement allowance")
            for road in (0,1):
                self.tasks[2*i+road]=(0,ix[u.hex],mp,mode+road)
            p._lab_index[u.id]=(2*i,u.hex)
        size=2*len(units)
        self.runner.size=size*64
        self.runner.arrays=self.buf,self.tasks[:size],self.out[:size]
        self.runner.run()
        self.stats[0]+=1
    def choose(self,p,game,v,u,f):
        if not f or u.kind not in ("unit","hq") or not hasattr(p,"_lab_pending"):
            return self.original(p,game,v,u,f)
        if p._lab_pending:
            units=p._lab_pending
            p._lab_pending=[]
            if self.minimum<=len(units)<=64: self.prepare(p,v,units,f)
        record=p._lab_index.pop(u.id,None)
        if not record or u.hex!=record[1]: return self.original(p,game,v,u,f)
        k=record[0]
        costs=self.out[k:k+2,:,0]
        if self.verify:
            for mode,ref in enumerate((self.A.A.View.reachable(v,u,ignore_stacking=True),
                        self.A.E.reachable_strategic(v,u,ignore_stacking=True))):
                got={self.names[i]:costs[mode,i]/2 for i in np.flatnonzero(costs[mode]!=255)}
                if got!=ref: raise AssertionError(("routes",u.name,mode,list(set(got.items())^set(ref.items()))[:5]))
        self.stats[1]+=1
        w=p.w
        best=-float("inf")
        runner_up=best
        dest=None
        guard=f.get("guard") if u.kind=="unit" else None
        raid=f.get("raid") if u.kind=="unit" else None
        for j in np.flatnonzero((costs[0]!=255)|(costs[1]!=255)).tolist():
            h=self.names[j]
            here=v.at(h)
            if h!=u.hex and len(here)>=2: continue
            val=float(self.out[k+bool(here),j,1])
            if guard and h in guard: val+=w.get("rail_guard",0)*p._guard_value(v,u,h,f)
            if raid: val+=w.get("raid",0)*raid.get(h,0.)
            if f.get("river") and u.kind=="unit": val+=p._river_value(u,h,f)
            if h==u.hex: val+=w["stay"]
            if self.verify:
                ref=p.move_score(game,v,u,h,f)
                if abs(val-ref)>1e-9: raise AssertionError(("score",u.name,h,val,ref))
            self.stats[2]+=1
            if val>best: runner_up,best,dest=best,val,h
            elif val>runner_up: runner_up=val
        choice=dest if dest!=u.hex else None
        # Preserve original insertion-order tie breaks. No artificial epsilon winner.
        if best-runner_up<1e-9:
            self.stats[3]+=1
            return self.original(p,game,v,u,f)
        if self.verify and choice!=self.original(p,game,v,u,f):
            raise AssertionError(("choice",u.name,choice))
        self.stats[4]+=1
        return choice
