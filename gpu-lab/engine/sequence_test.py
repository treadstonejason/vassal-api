"""Compare a single native call per game with Python's board and ordered pools."""
from replay import HERE, Scenario, SIDE, OFF, s, ct, np, U, P, json, Counter, median, perf_counter

sequence=ct.CDLL(str(HERE/"board.dll")).sequence
sequence.argtypes=[U]*4+[P]*4+[U]+[P]*4+[U,P,U]
sequence.restype=ct.c_int
names="Move Remove SupplyRemove Deploy Begin Order Flip Build Absorb ClearMarker Claim Declare".split()
MOVE,REMOVE,SUPPLY,DEPLOY,BEGIN,ORDER,FLIP,BUILD,ABSORB,CLEAR,CLAIM,DECLARE=range(len(names))

def capture(seed,driver=None):
    class Recorder(s.S.SimGame):
        path=None
        deploying=None
        started=0
        def state(self):
            result=layout.pack(self)+[self.started]
            for q in [self.eliminated,self.available["Axis"],self.available["Soviet"]]:
                result.extend(ids[p.id] for p in q)
                result.extend([OFF]*(len(ids)-len(q)))
            return result

        def emit(self,op,i=0,h=OFF,args=()):
            if driver is not None:
                driver.record(op,i,h,args)
                return
            commands.append((op,i,h))
            extras.append(list(args))
            expected.append(self.state())

        def begin_turn(self,policies=None):
            super().begin_turn(policies)
            self.started=self.turn
            self.emit(BEGIN,self.turn)

        def declare_zhukov(self):
            old=self.zhukov
            super().declare_zhukov()
            if old!=self.zhukov: self.emit(DECLARE)

        def move(self,piece,dest,why=""):
            self.path=[]
            super().move(piece,dest,why)
            path,self.path=self.path,None
            if path.pop()!=hexes[dest]: raise AssertionError("missing destination")
            self.emit(MOVE,ids[piece.id],hexes[dest],path)

        def set_control(self,h,side):
            super().set_control(h,side)
            if self.path is not None: self.path.append(hexes[h])
            elif self.deploying is not None:
                p=self.deploying.pop(0)
                if p.hex!=h: raise AssertionError("deployment order")
                self.emit(DEPLOY,ids[p.id],hexes[h])
            else: self.emit(CLAIM,SIDE[side],hexes[h])

        def do_reinforcements(self,side,policies):
            if getattr(driver,"native_queues",False):
                return driver.deploy(side,policies[side])
            self.deploying=[]
            super().do_reinforcements(side,policies)
            self.deploying=None

        watching=()
        def flips(self):
            if driver is not None:
                for p in self.watching:
                    if p.flipped: self.emit(FLIP,ids[p.id])
                self.watching=[p for p in self.watching if not p.flipped]
                return
            # The reference sets flipped directly. Record each change before
            # any subsequent removal, even within the same loss resolution.
            last=expected[-1] if expected else root
            for i,p in enumerate(self.pieces):
                if p.flipped and not last[3+3*i]:
                    self.emit(FLIP,i)
                    state=last.copy()
                    state[3+3*i]=1
                    expected[-1]=last=state
            if last!=self.state(): raise AssertionError("unrecorded change before loss")

        def remove(self,piece,supply=False):
            self.flips()
            super().remove(piece,supply)
            self.emit(SUPPLY if supply else REMOVE,ids[piece.id])

        def apply_losses(self,*args,**kwargs):
            if driver is not None:
                units=args[1] if len(args)>1 else kwargs["units"]
                self.watching=[p for p in units if not p.flipped]
            super().apply_losses(*args,**kwargs)
            self.flips()
            self.watching=()

        def build_fortress_step(self,hexname):
            super().build_fortress_step(hexname)
            self.emit(BUILD,0,hexes[hexname])

        def fortress_absorb(self,target,steps):
            left=super().fortress_absorb(target,steps)
            if steps!=left:
                if steps-left!=1: raise AssertionError("unexpected stacked markers")
                self.emit(ABSORB,0,hexes[target])
            return left

        def remove_stand_fast(self,hexname):
            super().remove_stand_fast(hexname)
            self.emit(CLEAR,0,hexes[hexname])

    class Policy(s.A.Policy):
        @staticmethod
        def reinforcement_order(waiting,first_ids=()):
            ordered=s.A.Policy.reinforcement_order(waiting,first_ids)
            if ordered:
                side=ordered[0].side
                game.available[side]=ordered
                game.deploying=ordered.copy()
                game.emit(ORDER,SIDE[side],args=[ids[p.id] for p in ordered])
            return ordered

    game=Recorder(seed)
    layout=Scenario(game)
    ids,hexes=layout.ids,layout.hexes
    schedule=[(turn,ids[p.id]) for turn,q in game.track.items() for p in q]
    kinds=[{"fort":1,"standfast":2}.get(p.kind,0) for p in game.pieces]
    commands,extras,expected=[],[],[]
    root=game.state()
    if driver is not None:
        return driver.play(game,{side:Policy(s.weights[side]) for side in SIDE},layout,kinds,schedule,root)
    score=game.play(Policy(s.weights["Axis"]),Policy(s.weights["Soviet"]))["total"]
    if game.state()!=expected[-1]: raise AssertionError("final position")
    return layout,kinds,schedule,root,commands,extras,expected,score

def check(seed):
    layout,kinds,schedule,root,commands,extras,expected,score=capture(seed)
    n,m,k=len(layout.pieces),len(layout.cells),len(layout.cities)
    rows,width=len(commands),2+6*n+k
    pieces,cells,markers,track,initial,cmd,args,reference=[
        np.ascontiguousarray(a,dtype=np.uint16) for a in
        (layout.pieces,layout.cells,kinds,schedule,root,commands,
         [x for a in extras for x in a],expected)]
    offsets=np.cumsum([0]+list(map(len,extras)),dtype=np.uint32)
    if [a.size for a in (pieces,cells,markers,track,initial,cmd,offsets,reference)]!=[
        n*4,m*3,n,2*len(schedule),width,rows*3,rows+1,rows*width]:
        raise ValueError("invalid input dimensions")
    trace=np.empty_like(reference)
    final=np.empty(width,dtype=np.uint16)
    params=(n,m,k,rows,pieces.ctypes.data,cells.ctypes.data,markers.ctypes.data,
            track.ctypes.data,len(schedule),initial.ctypes.data,cmd.ctypes.data,
            offsets.ctypes.data,args.ctypes.data,len(args))
    rc=sequence(*params,trace.ctypes.data,1)
    if rc: raise RuntimeError((seed,rc,commands[rc-1] if rc>0 else "input"))
    if not np.array_equal(trace,reference):
        i,j=np.argwhere(trace!=reference)[0]
        raise AssertionError((seed,int(i),commands[i],int(j),int(trace[i,j]),int(reference[i,j])))
    fast=(*params,final.ctypes.data,0)
    times=[]
    for _ in range(7):
        start=perf_counter()
        for _ in range(200):
            if sequence(*fast): raise AssertionError("final-only replay")
        times.append((perf_counter()-start)/200)
    np.testing.assert_array_equal(final,reference[-1])
    np.testing.assert_array_equal(initial,root)
    # Exercise the same kernel one command per call. Prebuild parameters
    # outside the timer. Alternate output buffers so inputs never alias.
    buffers=np.empty((2,width),dtype=np.uint16)
    single=[]
    offsets_one=np.zeros((rows,2),dtype=np.uint32)
    offsets_one[:,1]=np.diff(offsets)
    for i in range(rows):
        src=initial if i==0 else buffers[(i-1)%2]
        single.append((n,m,k,1,*params[4:9],src.ctypes.data,cmd[i].ctypes.data,
                       offsets_one[i].ctypes.data,args.ctypes.data+2*int(offsets[i]),
                       int(offsets_one[i,1]),buffers[i%2].ctypes.data,0))
    separate=[]
    for _ in range(9):
        start=perf_counter()
        for call in single:
            if sequence(*call): raise AssertionError("single command")
        separate.append(perf_counter()-start)
    np.testing.assert_array_equal(buffers[(rows-1)%2],final)

    for op in [BEGIN,DEPLOY,ORDER]:
        i=next(j for j,c in enumerate(commands) if c[0]==op)
        call=list(fast)
        if op==ORDER:
            broken=args.copy()
            if offsets[i]==offsets[i+1]: raise AssertionError("empty order")
            broken[offsets[i]]=OFF
            call[12]=broken.ctypes.data
        else:
            broken=cmd.copy()
            broken[i,1]=3 if op==BEGIN else (int(cmd[i,1])+1)%n
            call[10]=broken.ctypes.data
        if sequence(*call)!=i+1: raise AssertionError(("accepted bad event",op,i))
    np.testing.assert_array_equal(initial,root)
    return dict(separate_us=median(separate)*1e6,seed=seed,reference_score=score,events=rows,bytes=final.nbytes,
                replay_us=median(times)*1e6,counts=dict(Counter(names[a] for a,_,_ in commands)))

if __name__=="__main__":
    s.setup(HERE.parent.parent/"ava ai/github/vassal-api")
    results=[]
    for seed in range(131,137):
        result=check(seed)
        print(result,flush=True)
        results.append(result)
    (HERE/"sequence_results.json").write_text(json.dumps(results,indent=2))
