"""Run the independent rules oracle across multiple seeds with fixed hashing."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from audit import check,ROOT
import json,os,sys
if __name__=="__main__":
    if os.getenv("PYTHONHASHSEED")!="0": raise SystemExit("Set PYTHONHASHSEED=0")
    first,n=map(int,sys.argv[1:] or ["1","128"])
    total=Counter()
    with ProcessPoolExecutor(6) as pool:
        for i,stats in enumerate(pool.map(check,range(first,first+n)),1):
            total.update(stats)
            if i%32==0: print(i,"games",flush=True)
    data=dict(first=first,games=n,checks=dict(total))
    print(data)
    (ROOT/"rules_results.json").write_text(json.dumps(data,indent=2))
