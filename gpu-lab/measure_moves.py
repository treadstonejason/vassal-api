"""Paired movement costs inside single-process full games."""
import sys,os
sys.dont_write_bytecode=True
from pathlib import Path
from time import perf_counter as now
import search_benchmark as s
from gpu_graph import Graph
from move_eval import Movement
from contextlib import nullcontext
import hashlib

def main():
    s.setup(Path(__file__).resolve().parent.parent/"ava ai/github/vassal-api")
    gg=Graph(s.template,s.E,s.A)
    m=Movement(gg,s.A)
    times={}
    def timed(fn,name):
        def wrap(*a,**kw):
            t=now()
            result=fn(*a,**kw)
            times[name]+=now()-t
            return result
        return wrap
    m.prepare=timed(m.prepare,"prepare")
    m.runner.run=timed(m.runner.run,"driver")
    m.choose=timed(m.choose,"choose")
    m.original=timed(m.original,"fallback")
    upload=m.runner.transfer
    def count(i,a,read=False):
        times["bytes"]+=a.nbytes
        return upload(i,a,read)
    m.runner.transfer=count
    try:
        with gg:
            for seed in (101,102):
                signatures=[]
                for use in ([False,True] if seed==101 else [True,False]):
                    gg.cache.clear()
                    m.stats=[0]*5
                    times=dict.fromkeys(["prepare","driver","choose","bytes","fallback","cpu"],0)
                    original=s.A.Policy.choose_move
                    if not use: s.A.Policy.choose_move=timed(original,"cpu")
                    with (m if use else nullcontext()):
                        game=s.S.SimGame(seed=seed)
                        t=now()
                        game.play(s.A.Policy(s.weights["Axis"]),s.A.Policy(s.weights["Soviet"]))
                        elapsed=now()-t
                    s.A.Policy.choose_move=original
                    signatures.append(hashlib.sha256(repr(game.log).encode()).hexdigest())
                    print(seed,"GPU moves" if use else "CPU moves",round(elapsed,3),
                          {k:round(v,4) for k,v in times.items()},m.stats,flush=True)
                assert signatures[0]==signatures[1]
    finally:
        m.close()
        gg.close()
if __name__=="__main__": main()
