"""Replay simulator transitions against the independent native board."""
import ctypes as ct
import json, sys
from pathlib import Path
from collections import Counter
from statistics import median
from time import perf_counter
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import search_benchmark as s

OFF=65535
SIDE={"Axis":1,"Soviet":2}
U=ct.c_uint32
P=ct.c_void_p
branch=ct.CDLL(str(HERE/"board.dll")).branch
branch.argtypes=[U]*4+[P]*6+[U,P,P]
branch.restype=ct.c_int

class Scenario:
    def __init__(self,g):
        self.ids={p.id:i for i,p in enumerate(g.pieces)}
        self.hexes={h:i for i,h in enumerate(sorted(g.hm.pos))}
        self.cities={h:i for i,h in enumerate(g.major)}
        self.boxes={None:0,s.L.ELIMINATED_BOX:3,**{b:SIDE[a] for a,b in s.L.AVAILABLE_BOX.items()}}
        self.pieces=[(SIDE[p.side],p.kind in ("unit","hq"),p.kind=="hq",s.E._is_mech(p))
                     for p in g.pieces]
        trigger=s.E.next_to_leningrad(g.hm)
        self.cells=[(g.hm.is_water(h),self.cities.get(h,OFF),h in trigger) for h in self.hexes]
        self.rows=[]

    def pack(self,g):
        root=[int(g.zhukov)]
        for p in g.pieces:
            root.extend((self.hexes[p.hex] if p.hex else OFF,self.boxes[p.box],int(p.flipped)))
        root.extend(SIDE[g.control[h]] for h in self.cities)
        return root

    def run(self):
        n,m,k=len(self.pieces),len(self.cells),len(self.cities)
        rows=len(self.rows)
        roots,commands,paths,expected,valid=zip(*self.rows)
        pieces,cells,boards,cmd,passed=[np.ascontiguousarray(x,dtype=np.uint16)
            for x in (self.pieces,self.cells,roots,commands,[h for path in paths for h in path])]
        offsets=np.cumsum([0]+list(map(len,paths)),dtype=np.uint32)
        out=np.empty_like(boards)
        flags=np.empty(rows,dtype=np.uint16)
        if (pieces.shape,cells.shape,boards.shape,cmd.shape)!=((n,4),(m,3),(rows,1+3*n+k),(rows,3)):
            raise ValueError("Wrong input dimensions")
        original=boards.copy()
        args=(n,m,k,rows,pieces.ctypes.data,cells.ctypes.data,boards.ctypes.data,cmd.ctypes.data,
              offsets.ctypes.data,passed.ctypes.data,len(passed),out.ctypes.data,flags.ctypes.data)
        def native():
            status=branch(*args)
            if status: raise RuntimeError(status)
        native()
        np.testing.assert_array_equal(out,expected)
        np.testing.assert_array_equal(flags,valid)
        np.testing.assert_array_equal(original,boards)
        # Equivalent packed Python board operations, excluding data preparation.
        def python_batch():
            children=[]
            legality=[]
            base=1+3*n
            for root,(action,i,dest),path in zip(roots,commands,paths):
                child=root.copy()
                side,_,hq,mech=self.pieces[i]
                pos=1+3*i
                if action in (0,3):
                    child[pos]=dest
                    if action==3: child[pos+1]=0
                    elif side==1 and self.cells[dest][2]: child[0]=1
                    for h in (*path,dest):
                        city=self.cells[h][1]
                        if city!=OFF: child[base+city]=side
                elif child[pos]!=OFF:
                    child[pos]=OFF
                    if action==1 and side==2 and (hq or not mech):
                        child[pos+1]=2
                        child[pos+2]=0
                    else: child[pos+1]=3
                stacks={}
                ok=True
                for j,(owner,counts,_,_) in enumerate(self.pieces):
                    h=child[1+3*j]
                    if h==OFF or not counts: continue
                    prev=stacks.get(h,0)
                    if self.cells[h][0] or (prev and prev!=owner):
                        ok=False
                        break
                    stacks[h]=owner+2 if prev else owner
                legality.append(ok)
                children.append(child)
            return children,legality
        children,legal=python_batch()
        if children!=list(expected) or legal!=list(valid): raise AssertionError("packed Python mismatch")
        python_times=[]
        for _ in range(9):
            start=perf_counter()
            python_batch()
            python_times.append(perf_counter()-start)
        times=[]
        for _ in range(9):
            start=perf_counter()
            for _ in range(50): native()
            times.append((perf_counter()-start)/50)
        return dict(pieces=n,hexes=m,city_count=k,board_bytes=boards.strides[0],
                    branches=rows,actions=dict(Counter(c[0] for c in commands)),
                    invalid=sum(not x for x in valid),passed=sum(map(len,paths)),
                    python_ms=median(python_times)*1000,speedup=median(python_times)/median(times),median_batch_ms=median(times)*1000,branches_per_second=round(rows/median(times)))

def main():
    s.setup(HERE.parent.parent/"ava ai/github/vassal-api")
    data=Scenario(s.template)
    class Replay(s.S.SimGame):
        path=None
        def set_control(self,h,side):
            if self.path is not None: self.path.append(data.hexes[h])
            super().set_control(h,side)
        def move(self,piece,dest,why=""):
            before=data.pack(self)
            self.path=[]
            super().move(piece,dest,why)
            path,self.path=self.path,None
            if path.pop()!=data.hexes[dest]: raise AssertionError("destination")
            self.record(before,(0,data.ids[piece.id],data.hexes[dest]),path)
        def remove(self,piece,supply=False):
            before=data.pack(self)
            super().remove(piece,supply)
            self.record(before,(2 if supply else 1,data.ids[piece.id],OFF),[])
        def record(self,before,cmd,path):
            data.rows.append((before,cmd,path,data.pack(self),not self.validate()))

    # Additional boundary cases separate from the recorded games.
    g=Replay()
    p=g.units_of("Soviet")[0]
    p.flipped=True
    g.remove(p)
    g.remove(p)
    g.remove(g.units_of("Axis")[0],True)
    p=g.available["Soviet"][0]
    before=data.pack(g)
    h=next(h for h in sorted(g.hm.open_land) if not any(q.hex==h for q in g.pieces))
    p.box=None
    p.hex=h
    g.set_control(h,p.side)
    g.record(before,(3,data.ids[p.id],data.hexes[h]),[])
    g.move(p,g.units_of("Axis")[0].hex)
    g.move(p,next(h for h in data.hexes if g.hm.is_water(h)))
    for q in g.units_of("Soviet")[:3]: g.move(q,h)
    # A pre-resolved intermediate city and an independent destination.
    g=Replay()
    p=g.units_of("Axis")[0]
    city=next(h for h in g.major if g.control[h]!=p.side)
    dest=next(h for h in sorted(s.E.next_to_leningrad(g.hm)) if h in data.hexes and h!=city)
    before=data.pack(g)
    g.set_control(city,p.side)
    s.S.SimGame.move(g,p,dest)
    g.record(before,(0,data.ids[p.id],data.hexes[dest]),[data.hexes[city]])
    extra=len(data.rows)
    scores={}
    for seed in range(131,137):
        game=Replay(seed)
        scores[seed]=game.play(s.A.Policy(s.weights["Axis"]),s.A.Policy(s.weights["Soviet"]))["total"]
    result=data.run()
    result.update(extra_cases=extra,game_scores=scores)
    print(json.dumps(result,indent=2))
    (HERE/"results.json").write_text(json.dumps(result,indent=2))

if __name__=="__main__": main()
