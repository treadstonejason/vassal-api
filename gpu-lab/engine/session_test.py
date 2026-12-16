from session import play,s
from turn_test import run,fingerprint,HERE
import json
from time import perf_counter

def check(seed):
    original=run(seed,False)
    states=[]
    driver,result=play(seed,True,lambda g,label:states.append(fingerprint(g,label)),native_queues=True)
    game=driver.game
    states.append(fingerprint(game,"end"))
    if (states,game.log,result,game.over)!=original[:4]:
        raise AssertionError(("reference mismatch",seed))
    fast,score=play(seed,native_queues=True)
    if score!=result or fast.game.log!=game.log or fingerprint(fast.game,"end")!=states[-1]:
        raise AssertionError(("fast mismatch",seed))
    return dict(seed=seed,score=result["total"],checks=len(states),calls=driver.calls,
                arrivals=driver.arrival_count,plans=driver.plans,placements=driver.placements,
                commands=driver.actions,random_words=driver.words)

if __name__=="__main__":
    s.setup(HERE.parent.parent/"ava ai/github/vassal-api")
    from native_core import Native
    backend=Native(s.template,s.E,s.A)
    results=[]
    try:
        with backend:
            for seed in range(131,137):
                record=check(seed)
                results.append(record)
                print(record,flush=True)
    finally: backend.close()
    (HERE/"session_results.json").write_text(json.dumps(results,indent=2))
