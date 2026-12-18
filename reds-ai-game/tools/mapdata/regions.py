import json
from grid import *
from decide import T
S=json.load(open('sides.json'))
LAND={h for h,(t,_) in T.items() if t not in ('offmap','sea','lake')}
WATER={k for k,s in S.items() if s['water']>0.8}
def key(a,b): return '-'.join(sorted([a,b]))
def fill(start, barrier, land=LAND):
    seen={start}; st=[start]
    while st:
        h=st.pop()
        for n in neighbours(h):
            if n in land and n not in seen and key(h,n) not in barrier and key(h,n) not in WATER:
                seen.add(n); st.append(n)
    return seen
def comps(barrier):
    left=set(LAND); out=[]
    while left:
        h=min(left); c=fill(h,barrier); out.append(c); left-=c
    return sorted(out,key=len,reverse=True)
from collections import deque
def path(a,b,bar):
    par={a:None}; q=deque([a])
    while q:
        h=q.popleft()
        for n in neighbours(h):
            if n in LAND and n not in par and key(h,n) not in bar and key(h,n) not in WATER:
                par[n]=h; q.append(n)
    p=[]; h=b
    while h: p.append(h); h=par.get(h)
    return list(reversed(p))
