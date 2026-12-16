"""GPU supply replay. Imports AVA read-only. No VASSAL or training writes."""
import sys
sys.dont_write_bytecode = True
import argparse
import hashlib
from pathlib import Path
from statistics import median
from time import perf_counter
import numpy as np
from opencl_backend import Runner

SIDES = ("Soviet","Axis")

def topology(hm, ids, engine):
    assert len(ids)<65535 and engine.AXIS_LOC_FROM_RAIL==6 and engine.AXIS_SUPPLY_FROM_TURN==4
    links=np.full((len(ids),7),65535,np.uint32)
    for h,i in ids.items():
        links[i,6]={"soviet":1,"axis":2}.get(hm.supply(h),0)
        for k,n in enumerate(hm._nb[h]):
            if n not in ids: continue
            assert h in hm._nb[n]
            _,_,rail,line=hm._edge.get((h,n),hm.NO_EDGE)
            links[i,k]=ids[n] | (bool(rail)<<16) | (bool(line)<<17)
    return links

def pack(states,ids):
    rows=[]
    for g in states:
        occ=bytearray(len(ids))
        for u in g.pieces:
            if not u.hex: continue
            if u.kind=="fort":
                occ[ids[u.hex]] |= 4
            elif u.kind in ("unit","hq"):
                survives=not u.flipped and (not u.stats or u.stats.get("has_reduced_side",True))
                occ[ids[u.hex]] |= (1 | (8 if survives else 0)) if u.side=="Soviet" else 2
        rows.append(occ)
    return np.asarray(rows,np.uint8),np.asarray([g.turn for g in states],np.uint32)

def reference(g, engine):
    # Work on a private snapshot. Each Soviet loss is applied before
    # constructing the Axis view, as in SimGame.do_supply.
    result=[]
    for side in SIDES:
        v=g.view()
        trace=engine.Supply(v,side)
        losses=[] if side=="Axis" and g.turn<4 else [
            u for u in v.units(side) if not trace.in_supply(u)]
        result.append((trace.reach,trace.terminal,{u.hex for u in losses}))
        if side=="Soviet":
            for u in losses: g.apply_losses(v,[u],1,supply=True)
    return result

def unpack(out,names):
    return [[tuple(set(names[np.flatnonzero(row & (bit << shift))])
                   for bit in (1,2,4)) for shift in (0,3)] for row in out]

def fixtures(initial,engine):
    # Synthetic stress position only. All three Axis sources occupied by
    # reduced Soviet pieces west of the start line. Removing them must
    # reopen supply for a nearby Axis unit on the same check.
    g=initial.clone(seed=1)
    g.turn=4
    v=g.view()
    sv=[u for u in v.units("Soviet") if u.stats.get("has_reduced_side",True)]
    ax=v.units("Axis")[0]
    for u in v.units(): u.hex=None
    for u,h in zip(sv,engine._supply_sources(g.hm,"Axis")):
        u.hex=h
        u.flipped=True
    ax.hex="0230"
    assert ax.hex in g.hm.open_land and not engine.Supply(g.view(),"Axis").in_supply(ax)
    assert not reference(g.clone(seed=1),engine)[1][2]
    keep=g.clone(seed=1)
    for u in keep.view().units("Soviet"): u.flipped=False
    assert reference(keep.clone(seed=1),engine)[1][2]=={ax.hex}
    early=keep.clone(seed=1)
    early.turn=3
    assert not reference(early.clone(seed=1),engine)[1][2]
    return [g,keep,early]

def replay(args,S,A):
    states=[]
    class Capture(S.SimGame):
        def do_supply(self):
            states.append(self.clone(seed=0))
            super().do_supply()
    for seed in range(args.seed,args.seed+args.games):
        g=Capture(seed=seed)
        g.play(A.Policy(A.side_weights("Axis")),A.Policy(A.side_weights("Soviet")))
        print(f"Seed {seed} complete, {len(states)} cumulative supply checks")
    assert len(states)==9*args.games
    return states

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api")
    ap.add_argument("--seed",type=int,default=101)
    ap.add_argument("--games",type=int,default=1,choices=range(17),help="0 for synthetic checks only")
    args=ap.parse_args()
    sys.path.insert(0,str(args.repo.resolve()/"python"))
    import ava_sim as S, ava_engine as E, ava_ai as A
    initial=S.SimGame(seed=0)
    names=np.array(sorted(initial.hm.open_land),dtype=object)
    ids={h:i for i,h in enumerate(names)}
    edges=topology(initial.hm,ids,E)
    samples=fixtures(initial,E)
    states=replay(args,S,A)
    cases=states+samples
    boards,turns=pack(cases,ids)
    print("Input fingerprint:",hashlib.sha256(boards.tobytes()+turns.tobytes()).hexdigest()[:16])
    out=np.empty_like(boards)
    runner=Runner(len(ids),edges,boards,turns,out,source="supply.cl")
    try:
        def cpu():
            copies=[g.clone(seed=0) for g in cases]
            start=perf_counter()
            truth=[reference(g,E) for g in copies]
            return truth,(perf_counter()-start)*1000
        truth,_=cpu()
        def full():
            runner.arrays=(*pack(cases,ids),out)
            runner.run()
            return unpack(out,names)
        def verify(got):
            for i,(expected,actual) in enumerate(zip(truth,got)):
                for s in range(2):
                    for j,kind in enumerate(("reach","terminal","loss")):
                        diff=expected[s][j]^actual[s][j]
                        if diff:
                            raise ValueError(f"Board {i} turn {cases[i].turn} {SIDES[s]} {kind} mismatch {sorted(diff)[:10]}")
        verify(full())
        print(f"PASS {len(states)} actual checks + {len(samples)} synthetic, {len(cases)*2*len(ids):,} side/hex statuses")
        print("Actual loss hexes by side:",{s:sum(len(row[i][2]) for row in truth[:len(states)]) for i,s in enumerate(SIDES)})
        def ms(fn,n):
            times=[]
            for _ in range(n):
                t=perf_counter()
                fn()
                times.append((perf_counter()-t)*1000)
            return median(times)
        cpu_ms=median(cpu()[1] for _ in range(5))
        full_ms=ms(full,9)
        transfer_ms=ms(runner.run,9)
        resident_ms=ms(lambda:runner.run(10,False),5)/10
        verify(full())
        print(f"Batch median: CPU {cpu_ms:.3f} ms | GPU with Python sets {full_ms:.3f} ms | ratio {cpu_ms/full_ms:.2f}x")
        print(f"GPU incl transfers {transfer_ms:.3f} ms | resident amortized {resident_ms:.3f} ms")
    finally:
        runner.close()

if __name__=="__main__":
    main()
