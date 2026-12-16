"""Profile both queue implementations inside the same live session."""
import cProfile,json,pstats
from session import s,play
from replay import HERE

def measure(native,seed):
    pr=cProfile.Profile()
    pr.enable()
    driver,result=play(seed,native_queues=native)
    pr.disable()
    stats=pstats.Stats(pr)
    times={}
    for (path,line,fn),(cc,n,own,total,_) in stats.stats.items():
        if fn in {"arrivals","deploy","do_reinforcements","reinforcement_order",
                  "choose_reinforcement_hex","begin","tick","play","step"}:
            times[f"{path.split(chr(92))[-1]}:{line} {fn}"]=[n,round(own*1000,3),round(total*1000,3)]
    return dict(seed=seed,native=native,score=result["total"],timings=times)

if __name__=="__main__":
    s.setup(HERE.parent.parent/"ava ai/github/vassal-api")
    from native_core import Native
    backend=Native(s.template,s.E,s.A)
    rows=[]
    try:
        with backend:
            for seed in (131,132):
                for native in (False,True)[::1 if seed==131 else -1]:
                    item=measure(native,seed)
                    print(item,flush=True)
                    rows.append(item)
    finally: backend.close()
    (HERE/"queue_profile.json").write_text(json.dumps(rows,indent=2))
