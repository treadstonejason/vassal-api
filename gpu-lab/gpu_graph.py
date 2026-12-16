"""Lab-only replacements for two numerical graph calculations."""
import numpy as np
from opencl_backend import Runner
from supply_benchmark import topology

class Graph:
    def __init__(self,game,E,A,verify=False,runner_factory=Runner):
        self.hm=hm=game.hm
        self.E,self.A=E,A
        self.names=sorted(hm.open_land)
        self.ids={h:i for i,h in enumerate(self.names)}
        n=len(self.names)
        self.old_field,self.old_query=A.dist_field,E.loc_cut_values
        self.verify=verify
        self.reset()
        self.buf=np.zeros(n,np.uint8)
        self.jobs=np.arange(n,n*2,dtype=np.uint32)
        self.out=np.empty((n,n),np.uint16)
        self.runner=runner_factory(n,topology(hm,self.ids,E),self.buf,self.jobs,self.out,source="graph.cl")
        self.runner.run()
        # Static distances are computed once on the GPU, then read by NumPy.
        self.dist=self.out.copy()
        self.jobs.fill(0)
        self.runner.arrays=self.buf,self.jobs,self.out[0]
        self.cache={}
    def reset(self):
        self.counts=[0,0,0,0]
        self.error=None
    def field(self,hm,sources):
        sources=tuple(sources)
        if hm is not self.hm or any(h not in self.ids for h in sources) or not sources:
            return self.old_field(hm,sources)
        self.counts[0]+=1
        key=frozenset(sources)
        if key not in self.cache:
            d=self.dist[[self.ids[h] for h in key]].min(axis=0)
            row=dict(zip(self.names,d.tolist()))
            if 65535 in row.values(): row={h:x for h,x in row.items() if x!=65535}
            if len(self.cache)>=256: self.cache.clear()
            self.cache[key]=row
        result=self.cache[key]
        if self.verify and result!=self.old_field(hm,sources):
            self.error="distance mismatch"
            raise AssertionError(self.error)
        return result
    def query(self,view,side="Axis",sup=None,within=None):
        try:
            result=self.compute(view,side,sup,within)
            if self.verify:
                ref=self.old_query(view,side,sup,within)
                if result!=ref:
                    diff=list(set(result.items())^set(ref.items()))
                    raise AssertionError(f"query mismatch: {diff[:6]}")
            return result
        except Exception as e:
            # The original policy catches exceptions here. Fail the benchmark explicitly.
            self.error=str(e)
            raise
    def compute(self,view,side,sup,within):
        if side!="Axis": return {}
        self.counts[1]+=1
        s=sup or self.E.Supply(view,side)
        rail=s._axis_rail_set()
        cands=set(rail)
        for h in rail: cands.update(s.hm.neighbours(h))
        selected=[h for h in cands if h in self.ids and h not in s.enemy_hexes
                  and h not in s.friendly_hexes and (within is None or within(h))]
        if not selected: return {}
        m=len(selected)
        b=bytearray(len(self.ids))
        for hs,mask in ((s._blocked,1),(s.friendly_hexes,2),(s.ezoc,4)):
            for h in hs:
                if h in self.ids: b[self.ids[h]]|=mask
        for u in view.units(side,"map"):
            if s.in_supply(u): b[self.ids[u.hex]]+=8
        self.buf[:]=np.frombuffer(b,dtype=np.uint8)
        self.jobs[:m]=[self.ids[h] for h in selected]
        self.runner.size=m*64
        self.runner.run()
        self.counts[2]+=m
        self.counts[3]+=1
        return {h:x for h,x in zip(selected,self.out[0,:m].tolist()) if x}
    def __enter__(self):
        self.E.loc_cut_values=self.query
        self.A.dist_field=self.field
        return self
    def __exit__(self,*exc):
        self.E.loc_cut_values=self.old_query
        self.A.dist_field=self.old_field
        if self.error is not None: raise RuntimeError(self.error)
    def close(self):
        self.runner.close()
