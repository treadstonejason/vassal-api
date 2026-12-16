"""Compare fused supply + AVA scoring with Python on identical board snapshots."""
import sys
sys.dont_write_bytecode=True
import argparse
import hashlib
from pathlib import Path
from statistics import median
from time import perf_counter
import numpy as np
from opencl_backend import Runner
from supply_benchmark import topology

def static(g,ids,E,V,model):
    assert len(g.major)==7 and set(V.LENINGRAD)<=set(g.major)
    cities=[ids[h] for h in g.major]
    mask=sum(1<<i for i,h in enumerate(g.major) if h in V.LENINGRAD)
    distances=[g.hm.distance(h,b) for h in g.major for b in ids]
    coef=np.asarray([model.coef[str(i)] for i in range(1,10)],np.float64)
    assert coef.shape==(9,17)
    return np.concatenate((topology(g.hm,ids,E).ravel(),
        np.array(cities+[mask]+distances,np.uint32),coef.ravel().view(np.uint32)))

def pack(states,ids,A):
    boards=[]
    tasks=np.zeros((len(states),256),np.uint32)
    for i,g in enumerate(states):
        occ=bytearray(len(ids))
        for h,side in g.control.items():
            if side=="Axis" and h in ids: occ[ids[h]]|=16
        units=[]
        dead=0
        for p in g.pieces:
            if p.kind in ("unit","hq"):
                mech=bool(p.stats and p.stats.get("mechanized"))
                axis=p.side=="Axis"
                if not p.hex:
                    if p.box==A.ELIMINATED_BOX and not axis and mech: dead+=1
                    continue
                h=ids[p.hex]
                occ[h]|=2 if axis else 1
                atk=p.attack or 0
                strength=atk+(p.defense or 0)
                assert int(strength)==strength and 0<=strength<256
                units.append(h | (int(strength)<<16) | (axis<<24) |
                             ((atk>0)<<25) | ((axis and mech and not p.flipped)<<26))
            elif p.hex and p.kind in ("fort","standfast"):
                occ[ids[p.hex]] |= 4 if p.kind=="fort" else 32
        assert 1<=g.turn<=9 and len(units)<=244
        used=len(g.used)
        tasks[i,:6]=g.turn,used,used+len(g.cup),int(getattr(g,"over",False)),dead,len(units)
        tasks[i,6:6+len(units)]=units
        import ava_value
        v=g.view()
        extra=ava_value._river(v,g.hm,v.units("Axis"),v.units("Soviet"))
        tasks[i,250:]=np.asarray(extra,np.float64).view(np.uint32)
        boards.append(occ)
    return np.asarray(boards,np.uint8),tasks

def record(S,A,args):
    snapshots=[]
    class Capture(S.SimGame):
        def resolve_chit(self,*a,**kw):
            snapshots.append(self.clone(seed=0))
            return super().resolve_chit(*a,**kw)
    for seed in range(args.seed,args.seed+args.games):
        g=Capture(seed=seed)
        g.play(A.Policy(A.side_weights("Axis")),A.Policy(A.side_weights("Soviet")))
        snapshots.append(g)
        print("Seed",seed,"cumulative snapshots",len(snapshots))
    return snapshots

def stress(g):
    # Deliberately artificial scoring cases for rare bonuses and empty boards.
    out=[g.clone(seed=0)]
    # Detach from the shared initial-control cache before overriding ownership.
    g.control=dict(g.control)
    for h in g.major+g.breakthrough: g.control[h]="Axis"
    out.append(g.clone(seed=0))
    for p in g.view().units("Axis"): p.hex=None
    g.turn=8
    out.append(g.clone(seed=0))
    g.turn=9
    g.over=True
    out.append(g)
    return out

def measure(fn,n):
    samples=[]
    for _ in range(n):
        t=perf_counter()
        fn()
        samples.append((perf_counter()-t)*1000)
    return median(samples)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api")
    ap.add_argument("--games",type=int,default=1,choices=range(9))
    ap.add_argument("--seed",type=int,default=101)
    args=ap.parse_args()
    sys.path.insert(0,str(args.repo.resolve()/"python"))
    import ava_sim as S, ava_engine as E, ava_value as V, ava_ai as A, ava_leningrad as L
    model=V.ValueModel.load()
    if model is None: raise RuntimeError("Compatible value_model.json required")
    g=S.SimGame(seed=0)
    ids={h:i for i,h in enumerate(sorted(g.hm.open_land))}
    data=static(g,ids,E,V,model)
    states=record(S,A,args)
    real=len(states)
    states+=stress(g)
    if real:
        # Live search normally tries nine plans with two trials each.
        # Use positions scattered across the playable, non-terminal turns.
        pool=[s for s in states[:real] if not getattr(s,"over",False) and s.turn<8]
        for count in (1,18):
            indices=np.linspace(0,len(pool)-1,count,dtype=int) if count>1 else [len(pool)//2]
            compare([pool[i] for i in indices],count,ids,data,L,V,model)
    compare(states,real,ids,data,L,V,model)

def compare(states,real,ids,data,L,V,model):
    boards,tasks=pack(states,ids,L)
    print("Fingerprint",hashlib.sha256(data.tobytes()+boards.tobytes()+tasks.tobytes()).hexdigest()[:16])
    output=np.empty((len(states),18),np.float64)
    runner=Runner(len(ids),data,boards,tasks,output,source="evaluate.cl")
    try:
        def full():
            runner.arrays=(*pack(states,ids,L),output)
            runner.run()
            return output[:,17].tolist()
        def cpu():
            return [model.value(s) for s in states]
        full()
        truth=np.array([V.features(s)+[model.value(s)] for s in states])
        def verify():
            delta=np.abs(output-truth)
            errors=np.argwhere(~np.isfinite(delta) | (delta>1e-8))
            if len(errors):
                for i,j in errors[:6]:
                    print(f"State {i}, turn {states[i].turn}, {(V.FEATURES+['value'])[j]}: GPU {output[i,j]}, CPU {truth[i,j]}")
                raise RuntimeError(f"{len(errors)} differences")
            print(f"PASS: {real} real + {len(states)-real} fixture boards, {truth.size} checks; max VP prediction error vs CPU {max(delta[:,17]):.3g}")
        verify()
        ref=measure(cpu,9 if real<=18 else 3)
        end=measure(full,9)
        copies=measure(runner.run,9)
        resident=measure(lambda:runner.run(10,False),5)/10
        full()
        verify()
        print(f"CPU {ref:.3f} ms | full GPU path {end:.3f} ms | ratio {ref/end:.2f}x")
        print(f"GPU with transfers {copies:.3f} ms | queued dispatch amortized {resident:.3f} ms")
    finally:
        runner.close()

if __name__=="__main__":
    main()
