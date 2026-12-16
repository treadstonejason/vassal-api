"""Windows C++ kernel bindings. Only installed in lab process contexts."""
from pathlib import Path
import ctypes as c
import numpy as np
from gpu_graph import Graph
from move_eval import Movement
from benchmark import graph

P,I=c.c_void_p,c.c_int
lib=c.CDLL(str(Path(__file__).with_name("ava_native.dll")))
def api(name,result,*args):
    f=getattr(lib,name)
    f.restype=result
    f.argtypes=args
    return f
weighted=api("weighted",None,P,P,P,I,P,c.c_double,c.c_double,P)
make=api("make_map",P,I,P,P)
destroy=api("free_map",None,P)
distances=api("distances",None,P,P)
variants=api("variants",None,P,P,P,I,P)
supply=api("supply",None,P,P,I,P)
route=api("route",I,P,P,I,I,I,P,P)
batch=api("batch",None,P,P,P,I,P)
def ptr(a):
    assert a.flags.c_contiguous
    return a.ctypes.data

class Bridge:
    def __init__(self,native,kind,arrays):
        self.native=native
        self.kind=kind
        self.arrays=arrays
        self.size=len(arrays[1])*64
    def run(self):
        b,t,o=self.arrays
        m=self.native.handle
        n=len(self.native.names)
        size=self.size//64
        if self.kind=="graph.cl":
            if o.ndim==2:
                assert o.shape==(n,n) and o.dtype==np.uint16
                distances(m,ptr(o))
            else:
                assert size<=n and b.nbytes>=n and t.nbytes>=size*4 and o.nbytes>=size*2
                variants(m,ptr(b),ptr(t),size,ptr(o))
        else:
            assert size==len(t)==len(o) and size%2==0 and b.size==11*n+16
            batch(m,ptr(b),ptr(t),size,ptr(o))
    def close(self): pass

class Native(Graph):
    def __init__(self,game,E,A,verify=False):
        self.handle=None
        super().__init__(game,E,A,verify,runner_factory=self.factory)
        n=len(self.names)
        self.seq=np.empty(n,np.uint16)
        self.cost=np.empty(n,np.uint8)
        self.scratch=np.empty(n,np.uint8)
        self.orig=(A.A.View.reachable,E.reachable_strategic,E.Supply._axis_reach,
                   E.Supply._soviet_reach,E.Supply._axis_rail_set)
        self.extra=[0,0]
        self.old_routes=getattr(A,"route_field",None)
        self.route_mode="native"
        self.memo={}
        self.stats=[0,0]
        self.endpoints=frozenset(h for a,b,bridge in A.river_map(game.hm).crossings
                                 if not bridge for h in (a,b)) if self.old_routes else frozenset()
        self.movement=Movement(self,A,verify,runner_factory=self.factory)
    def factory(self,n,edges,b,t,o,source):
        if source=="graph.cl":
            moves=graph(self.hm,self.ids)
            assert moves.shape==(n,6,4) and edges.shape==(n,7)
            self.handle=make(n,ptr(edges),ptr(moves))
            if not self.handle: raise ValueError("Invalid native graph")
        return Bridge(self,source,(b,t,o))
    def close(self):
        if self.handle:
            destroy(self.handle)
            self.handle=None
    def trace(self,s,side,rail=False):
        mask=bytearray(len(self.names))
        for h in s._blocked:
            if h in self.ids: mask[self.ids[h]]=1
        supply(self.handle,bytes(mask),side,ptr(self.scratch))
        indices=np.flatnonzero(self.scratch==2 if rail else self.scratch).tolist()
        result=set(map(self.names.__getitem__,indices))
        self.extra[0]+=1
        if self.verify:
            original=self.orig[4 if rail else 2 if side==2 else 3](s)
            if original!=result:
                self.error="supply mismatch "+str(list(original^result)[:6])
                raise AssertionError(self.error)
        return result
    def reach(self,v,u,road,mp,ignore):
        def base():
            if road: return self.orig[1](v,u,ignore_stacking=ignore)
            return self.orig[0](v,u,mp=mp,ignore_stacking=ignore)
        if not u.hex or u.hex not in self.ids: return base()
        limit=u.movement if mp is None else mp
        if limit is None or int(limit)!=limit or not 0<=limit<127:return base()
        side=u.side
        # Movement can change friendly occupancy but not enemy positions
        # inside a single immutable view. Do not cache friendly stack counts.
        cache=v.__dict__.setdefault("_lab_native_flags",{})
        if side not in cache:
            b=bytearray(len(self.names))
            for p in v.units(self.E.enemy_of(side),"map"): b[self.ids[p.hex]]=1
            for h in v.enemy_zoc(side):
                if h in self.ids:b[self.ids[h]]|=2
            cache[side]=bytes(b)
        mode=int(road)+2*bool(u.stats and u.stats.get("mechanized"))+4*(side=="Soviet")
        size=route(self.handle,cache[side],self.ids[u.hex],int(limit),mode,ptr(self.cost),ptr(self.seq))
        idx=self.seq[:size]
        costs=self.cost[idx].tolist()
        if road: costs=[x/2 for x in costs]
        result=dict(zip(map(self.names.__getitem__,idx.tolist()),costs))
        if not ignore:
            full=set()
            seen=set()
            for p in v.units(side,"map"):
                if p.hex in seen: full.add(p.hex)
                seen.add(p.hex)
            for h in full:
                if h!=u.hex: result.pop(h,None)
        self.extra[1]+=1
        if self.verify and list(result.items())!=list(base().items()):
            self.error=f"route mismatch: {u.name} {u.hex} road={road}"
            raise AssertionError(self.error)
        return result
    def routes(self,hm,sources,ezoc,enemy_set,cross,block):
        start=sources if isinstance(sources,dict) else dict.fromkeys(sources,0.)
        if hm is not self.hm or not start or any(h not in self.ids for h in start):
            return self.old_routes(hm,start,ezoc,enemy_set,cross,block)
        if min(cross,block)<0: return self.old_routes(hm,start,ezoc,enemy_set,cross,block)
        # Only open/closed major river endpoints enter edge costs. A source
        # has its own nonzero starting value, so cache both IDs and values.
        affected=self.endpoints.intersection(ezoc|enemy_set)
        key=(frozenset(start.items()),affected,cross,block)
        self.stats[0]+=1
        result=self.memo.get(key)
        if result is None:
            flags=bytearray(len(self.names))
            for h in affected: flags[self.ids[h]]=1
            idx=np.fromiter(map(self.ids.__getitem__,start),np.uint32)
            values=np.fromiter(start.values(),np.float64)
            data=np.empty(len(self.names),np.float64)
            weighted(self.handle,ptr(idx),ptr(values),len(idx),bytes(flags),cross,block,ptr(data))
            result=dict(zip(self.names,data.tolist()))
            if data.max()>=1e9: result={k:v for k,v in result.items() if v<1e9}
            if len(self.memo)>=128: self.memo.clear()
            self.memo[key]=result
        else:
            self.stats[1]+=1
        if self.verify and result!=self.old_routes(hm,start,ezoc,enemy_set,cross,block):
            self.error="weighted distance mismatch"
            raise AssertionError(self.error)
        return result
    def __enter__(self):
        if self.old_routes and self.route_mode=="native":
            self.A.route_field=self.routes
        super().__enter__()
        self.movement.verify=self.verify
        self.movement.__enter__()
        self.A.A.View.reachable=lambda v,unit,mp=None,ignore_stacking=False:self.reach(v,unit,False,mp,ignore_stacking)
        self.E.reachable_strategic=lambda view,unit,ignore_stacking=False:self.reach(view,unit,True,None,ignore_stacking)
        self.E.Supply._axis_reach=lambda s:self.trace(s,2)
        self.E.Supply._soviet_reach=lambda s:self.trace(s,1)
        self.E.Supply._axis_rail_set=lambda s:self.trace(s,2,True)
        return self
    def __exit__(self,*exc):
        if self.old_routes: self.A.route_field=self.old_routes
        (self.A.A.View.reachable,self.E.reachable_strategic,self.E.Supply._axis_reach,
         self.E.Supply._soviet_reach,self.E.Supply._axis_rail_set)=self.orig
        self.movement.__exit__(*exc)
        super().__exit__(*exc)
