"""Live CPU session. C++ owns the turn schedule and a persistent board.
The Python policy still reads its own board and emits resolved actions."""
import ctypes as ct
import random
from array import array
import numpy as np
import turns as t
from sequence_test import capture, s, U, P

lib=t.lib
lib.open_session.argtypes=[U,U,U,P,P,P,P,U,P,U,P]
lib.open_session.restype=P
lib.close_session.argtypes=[P]
lib.close_session.restype=None
lib.tick.argtypes=[P,P,U,P,U,U,ct.c_double,ct.c_double,P,P,P,P]
lib.tick.restype=ct.c_int

lib.prepare_arrivals.argtypes=[P,P,U,P,U]
lib.prepare_arrivals.restype=ct.c_int
lib.plan_queue.argtypes=[P,U,U,P,P,P,U,P,U]
lib.plan_queue.restype=ct.c_int
W=ct.c_uint16

class CountingRandom(random.Random):
    """Count MT words consumed by the Python board and policy between ticks."""
    words=0
    def random(self):
        self.words+=2
        return super().random()
    def getrandbits(self,k):
        self.words+=(k+31)//32
        return super().getrandbits(k)

class Live(t.Scheduler):
    def __init__(self,verify=False,checkpoint=None,native_queues=False):
        self.native_queues=native_queues
        self.arrival_count=self.plans=self.placements=0
        self.verify=verify
        self.checkpoint=checkpoint
        self.pending=array("H")
        self.calls=self.actions=self.words=0

    def record(self,op,i,h,args):
        self.pending.extend((op,i,h,len(args)))
        self.pending.extend(args)
        self.actions+=1

    def play(self,game,policies,layout,kinds,schedule,root):
        last=s.E.last_turn(game.scenario)
        super().__init__(game,last)
        n,m,k=len(layout.pieces),len(layout.cells),len(layout.cities)
        if self.native_queues:
            self.output=(W*(3+3*n))()
            self.strength=(ct.c_double*n)(*((p.attack or 0)+(p.defense or 0)
                                            for p in game.pieces))
            ranks={pid:i for i,pid in enumerate(sorted(layout.ids))}
            self.rank=(W*n)(*(ranks[p.id] for p in game.pieces))
            self.hqs=[(i,p.code) for i,p in enumerate(game.pieces)
                      if p.kind=="hq" and p.side=="Soviet"]
        self.tables=[np.ascontiguousarray(x,dtype=np.uint16)
                     for x in (layout.pieces,layout.cells,kinds,schedule,root)]
        if [a.size for a in self.tables]!=[4*n,3*m,n,2*len(schedule),2+6*n+k]:
            raise ValueError("Invalid session layout")
        pieces,cells,markers,track,initial=[a.ctypes.data for a in self.tables]
        rng=CountingRandom(0)
        rng.setstate(game.rng.getstate())
        game.rng=rng
        native_rng=t.RandomState(*rng.getstate()[1])
        self.snapshot=(ct.c_uint16*len(root))() if self.verify else None
        self.rng_out=t.RandomState() if self.verify else None
        self.consumed=U()
        self.handle=lib.open_session(n,m,k,pieces,cells,markers,track,len(schedule),
                                     initial,last,native_rng)
        if not self.handle: raise ValueError("Rejected scenario")
        try:
            hook=(lambda g:self.checkpoint(g,"advance")) if self.checkpoint else None
            return t.play(game,policies,self.checkpoint,hook,self)
        finally:
            lib.close_session(self.handle)
            self.handle=None

    def arrivals(self):
        g,out=self.game,self.output
        rc=lib.prepare_arrivals(self.handle,*self.pending.buffer_info(),out,len(out))
        if rc: raise RuntimeError(("arrivals",g.turn,rc))
        del self.pending[:]
        arriving=[g.pieces[i] for i in out[1:1+out[0]]]
        scheduled=g.track.pop(g.turn,[])
        if self.verify and arriving!=scheduled: raise AssertionError("arrival order")
        g.track_arrivals=[p.id for p in arriving]
        self.arrival_count+=len(arriving)
        for p in arriving: p.box=s.L.AVAILABLE_BOX[p.side]
        pos=1+out[0]
        for side in ("Axis","Soviet"):
            size=out[pos]
            queue=[g.pieces[i] for i in out[pos+1:pos+1+size]]
            if self.verify and queue!=g.available[side]+[p for p in scheduled if p.side==side]:
                raise AssertionError(("waiting list",side,g.turn))
            g.available[side]=queue
            pos+=1+size

    def deploy(self,side,policy):
        g,out=self.game,self.output
        eligible=[i for i,code in self.hqs if code in g.armies] if side=="Soviet" else []
        base=s.E.reinforcements_due(g.turn,side)
        rc=lib.plan_queue(self.handle,1 if side=="Axis" else 2,base,self.strength,self.rank,
                          (W*len(eligible))(*eligible),len(eligible),out,len(out))
        if rc: raise RuntimeError(("plan",g.turn,side,rc))
        self.plans+=1
        n=out[0]
        queue=[g.pieces[i] for i in out[2:2+out[1]]]
        if self.verify:
            old=g.available[side]
            first=[p.id for p in old if p.id in g.track_arrivals]
            due=min(len(old),base+len(first))
            hq=next((p for p in old if p.kind=="hq" and p.code in g.armies),None)
            if hq and side=="Soviet": first.append(hq.id)
            if n!=due or queue!=s.A.Policy.reinforcement_order(old,first):
                raise AssertionError(("queue order",g.turn,side))
        g.available[side]=queue
        if not n: return
        hexes=s.E.reinforcement_hexes(g.view(),side)
        if not hexes: return
        # The policy still needs the updated board after each placement.
        g.deploying=queue[:n]
        for _ in range(n):
            view=g.view()
            dest=policy.choose_reinforcement_hex(g,view,side,hexes)
            if dest is None or view.stack_room(dest,side)<=0:
                dest=g.rng.choice([h for h in hexes if view.stack_room(h,side)>0] or hexes)
            p=queue.pop(0)
            p.box=None
            p.hex=dest
            g.set_control(dest,side)
            g.log.append(f"  reinforcement {p.label} -> {dest}")
            self.placements+=1
        g.deploying=None

    def tick(self,codes=None,a=0,b=0):
        rng=self.game.rng
        ptr,length=self.pending.buffer_info()
        event=lib.tick(self.handle,ptr,length,codes,len(codes) if codes is not None else 0,
                       rng.words,a,b,self.state,ct.byref(self.consumed),self.snapshot,self.rng_out)
        if event<0: raise RuntimeError(("Session failed",self.calls,event))
        self.calls+=1
        del self.pending[:]
        # Advance Python past just the scheduler's draws, without copying
        # all 625 RNG words across the boundary at each shuffle.
        if self.consumed.value:
            self.words+=self.consumed.value
            rng.getrandbits(32*self.consumed.value)
        rng.words=0
        if self.verify:
            if tuple(self.rng_out)!=rng.getstate()[1]: raise AssertionError(("rng",self.calls))
            expected=self.game.state()
            for i,(x,y) in enumerate(zip(self.snapshot,expected,strict=True)):
                if x!=y: raise AssertionError(("board",self.calls,i,x,y))
        self.sync()
        self.game.turn=self.state[0]
        return event

    def begin(self,selected):
        self.game.started=self.game.turn
        codes=(U*len(selected))(*(self.code(c) for c in selected))
        if self.tick(codes)!=t.READY: raise AssertionError("expected start")
        self.game.cup_total=self.state[4]
        self.game.used=[]
        self.game.returned=set()

    def next(self,axis_at,soviet_at):
        event=self.tick(None,axis_at,soviet_at)
        return event,self.names.get(self.state[7])

def play(seed,verify=False,checkpoint=None,native_queues=False):
    driver=Live(verify,checkpoint,native_queues=native_queues)
    result=capture(seed,driver)
    return driver,result
