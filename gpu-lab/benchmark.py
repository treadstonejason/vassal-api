"""Read-only reference comparison. No training, game saves or weight updates."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from statistics import median
from time import perf_counter as clock
import argparse
import numpy as np
from opencl_backend import Runner

def graph(hm, ids):
    n=len(ids)
    edges=np.zeros((n,6,4),np.uint32)
    edges[:,:,0]=n
    for h,i in ids.items():
        for j,b in enumerate(hm._nb[h]):
            if b not in ids: continue
            river,road,rail,line=hm._edge.get((h,b),hm.NO_EDGE)
            mech,foot=hm.tec_mp[b]
            if road: mech=foot=1
            if not (rail or road) and river=="minor":
                mech+=1
                foot+=1
            major=river=="major" and not (rail or road)
            edges[i,j]=ids[b],foot,mech,int(bool(road))+2*major+4*bool(line)
    return edges

def pack(states,ids):
    boards, jobs, cases=[],[],[]
    for g in states:
        v=g.view()
        for side,other in (("Axis","Soviet"),("Soviet","Axis")):
            flags=np.zeros(len(ids),np.uint8)
            for u in v.units(other):
                flags[ids[u.hex]] |= 1
            for h in v.enemy_zoc(side):
                if h in ids: flags[ids[h]] |= 2
            units=v.units(side)
            for u in units:
                if not v.stack_room(u.hex,side): flags[ids[u.hex]] |= 4
            for u in units:
                for strategic in (0,1):
                    mp=u.movement
                    if mp is None: mp=0 if strategic else 4
                    assert 0<=mp<127 and int(mp)==mp
                    mode=strategic+2*bool(u.stats and u.stats.get("mechanized"))+4*(side=="Soviet")
                    jobs.append((len(boards),ids[u.hex],mp,mode))
                    cases.append((v,u,strategic))
            boards.append(flags)
    return np.stack(boards),np.array(jobs,np.uint32),cases

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--repo",type=Path,default=Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api")
    ap.add_argument("--games",type=int,default=1,choices=range(1,17))
    ap.add_argument("--seed",type=int,default=42)
    args=ap.parse_args()
    sys.path.insert(0,str(args.repo.resolve()/"python"))
    import ava_sim as S, ava_engine as E, ava_ai as A
    states=[]
    for seed in range(args.seed,args.seed+args.games):
        g=S.SimGame(seed=seed)
        states.append(g.clone(seed=seed))
        g.play(A.Policy(A.side_weights("Axis")),A.Policy(A.side_weights("Soviet")),
               on_turn=lambda game: states.append(game.clone(seed=seed)))
        states.append(g)
    hm=states[0].hm
    names=sorted(h for h in hm.open_land if hm.tec_mp[h] is not None)
    ids={h:i for i,h in enumerate(names)}
    edges=graph(hm,ids)
    boards,jobs,cases=pack(states,ids)
    print(f"{len(states)} boards, {len(ids)} hexes, {len(jobs)} queries, seeds {args.seed}..{seed}")
    def reference():
        return [E.reachable_strategic(v,u) if road else v.reachable(u) for v,u,road in cases]
    truth=reference()
    expected=np.full((len(jobs),len(ids)),255,np.uint8)
    for i,row in enumerate(truth):
        for h,mp in row.items(): expected[i,ids[h]]=round(mp*2)
    output=np.empty_like(expected)
    runner=Runner(len(ids),edges,boards,jobs,output)
    try:
        def verify():
            if not np.array_equal(output,expected):
                i,h=np.argwhere(output!=expected)[0]
                v,u,road=cases[i]
                raise RuntimeError(f"Mismatch turn {v.turn()} {u.name} {u.hex}->{names[h]} strategic={road} GPU={output[i,h]} CPU={expected[i,h]} in half-MP")
        runner.run()
        verify()
        def measure(fn,n):
            times=[]
            for _ in range(n):
                start=clock()
                fn()
                times.append((clock()-start)*1000)
            return median(times)
        def full():
            board,requests,_=pack(states,ids)
            runner.arrays=board,requests,output
            runner.run()
            restored=[{} for _ in cases]
            rows,cols=np.nonzero(output!=255)
            vals=output[rows,cols].tolist()
            for i,j,cost in zip(rows.tolist(),cols.tolist(),vals):
                restored[i][names[j]]=cost/2 if i%2 else cost//2
            return restored
        if full()!=truth:
            raise RuntimeError("Failed Python dictionary round-trip")
        pack_ms=measure(lambda:pack(states,ids),5)
        cpu=measure(reference,5)
        full_ms=measure(full,5)
        gpu=measure(runner.run,15)
        verify()
        resident=measure(lambda:runner.run(10,False),5)/10
        print(f"GPU complete Python dictionary round trip {full_ms:.2f} ms | vs 1 Python process {cpu/full_ms:.2f}x")
        print(f"PASS: {output.size:,} costs incl. unreachable, {np.count_nonzero(output!=255):,} valid destinations incl. starts")
        print(f"Python single process {cpu:.2f} ms | GPU resident {resident:.3f} ms | GPU incl. transfers {gpu:.3f} ms")
        print(f"Pack inputs {pack_ms:.2f} ms | GPU incl. pack + transfers {pack_ms+gpu:.2f} ms | ratio {cpu/(pack_ms+gpu):.2f}x")
    finally:
        runner.close()

if __name__=="__main__":
    main()
