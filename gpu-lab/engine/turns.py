"""Native turn driver for fresh SimGame games using the standard AVA policies."""
import ctypes as ct
from pathlib import Path

U=ct.c_uint32
State=U*40
RandomState=U*625
lib=ct.CDLL(str(Path(__file__).with_name("board.dll")))
lib.start_turn.argtypes=[ct.POINTER(U),ct.POINTER(U),U,U,ct.POINTER(U)]
lib.next_event.argtypes=[ct.POINTER(U),ct.c_double,ct.c_double,ct.POINTER(U)]
READY,DRAW,AXIS,SOVIET,AXIS_END,SOVIET_END,ADVANCE,OVER,NEED_RANDOM=range(9)

class Scheduler:
    def __init__(self,game,last):
        self.game=game
        self.state=State(game.turn,last)
        self.codes={"Supply Check":1,"Manstein":2,"Soviet Reinforcement":3}
        self.names={v:k for k,v in self.codes.items()}

    def code(self,chit):
        if chit not in self.codes:
            code=2*len(self.codes)+int(self.game.chit_owner(chit)=="Soviet")
            self.codes[chit]=code
            self.names[code]=chit
        return self.codes[chit]

    def random_call(self,fn,*args):
        rng=self.game.rng
        version,words,gauss=rng.getstate()
        if version!=3 or len(words)!=625: raise ValueError("Expected Python MT19937 state")
        state=RandomState(*words)
        rc=fn(*args,state)
        if rc<0: raise ValueError("Invalid scheduler input",rc)
        rng.setstate((version,tuple(state),gauss))
        return rc

    def sync(self):
        g,t=self.game,self.state
        g.cup=[self.names[x] for x in t[8:8+t[3]]]
        g.held={"Axis":self.names.get(t[5]),"Soviet":self.names.get(t[6])}

    def begin(self,selected):
        codes=(U*len(selected))(*(self.code(c) for c in selected))
        self.random_call(lib.start_turn,self.state,codes,len(codes),self.game.zhukov)
        self.sync()
        self.game.cup_total=self.state[4]
        self.game.used=[]
        self.game.returned=set()

    def next(self,axis_at,soviet_at):
        args=(self.state,axis_at,soviet_at)
        event=lib.next_event(*args,None)
        if event==NEED_RANDOM: event=self.random_call(lib.next_event,*args)
        if event<0: raise ValueError("Turn not started")
        self.sync()
        self.game.turn=self.state[0]
        return event,self.names.get(self.state[7])

def play(game,policies,checkpoint=None,on_turn=None,scheduler=None):
    import ava_engine as E
    import ava_ai as A
    import ava_leningrad as L
    if game.turn!=1 or game.cup or any(type(p).wants_interrupt is not A.Policy.wants_interrupt for p in policies.values()):
        raise ValueError("Use a fresh game with the standard policies")
    game.policies=policies
    game.run_surprise_attack(policies)
    game.over=False
    if scheduler is None: scheduler=Scheduler(game,E.last_turn(game.scenario))
    def begin():
        if getattr(scheduler,"native_queues",False):
            scheduler.arrivals()
        else:
            game.track_arrivals=[]
            for p in game.track.pop(game.turn,[]):
                p.box=L.AVAILABLE_BOX[p.side]
                game.available[p.side].append(p)
                game.track_arrivals.append(p.id)
        scheduler.begin(game.selection("Axis",policies)+game.selection("Soviet",policies))
        if checkpoint: checkpoint(game,"begin")

    begin()
    while True:
        event,chit=scheduler.next(policies["Axis"].w.get("manstein_at",1.0),
                                  policies["Soviet"].w.get("zhukov_at",1.0))
        if event==OVER:
            game.over=True
            return game.vp_score()
        if event==ADVANCE:
            if on_turn: on_turn(game)
            begin()
            continue
        if event==AXIS_END:
            game.activate_hq("Axis",E.INTERRUPT_HQ["Manstein"],policies)
            continue
        if event==SOVIET_END:
            game.do_reinforcements("Soviet",policies)
            continue
        game.declare_zhukov()
        game.just_retreated=set()
        game.attacked_hexes=set()
        game.attacked_unit_ids=set()
        if event==DRAW:
            game.do_chit(chit,policies)
        else:
            game.returned.add(chit)
            if event==SOVIET:
                game.log.append("  Zhukov's Command: Soviet Reinforcements as an interrupt (18.1)")
                game.do_reinforcements("Soviet",policies)
            elif event==AXIS:
                game.log.append("  Manstein interrupt (7.3)")
                game.activate_hq("Axis",E.INTERRUPT_HQ["Manstein"],policies)
            else: raise AssertionError(event)
        if checkpoint: checkpoint(game,chit)
