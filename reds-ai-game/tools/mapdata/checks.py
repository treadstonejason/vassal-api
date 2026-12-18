import json
from collections import defaultdict
from grid import neighbours
M=json.load(open('model.json')); H,S=M['hexes'],M['sides']
def graph(f):
    g=defaultdict(set)
    for k,e in S.items():
        if e.get(f): a,b=k.split('-'); g[a].add(b); g[b].add(a)
    return g
def edge(h): return any(n not in H for n in neighbours(h))
if __name__=='__main__':
    for f in ['rail','river']:
        g=graph(f)
        dang=sorted(h for h,n in g.items() if len(n)==1 and not H[h]['city'] and not edge(h) and not H[h].get('coast'))
        print(f,'dangling (no city, not edge/coast):',dang)
        print(f,'degree>=3 without city:',sorted(h for h,n in g.items() if len(n)>=3 and not H[h]['city']))
    g=graph('rail')
    print('cities without rail:',sorted(h for h,v in H.items() if v['city'] and h not in g))
