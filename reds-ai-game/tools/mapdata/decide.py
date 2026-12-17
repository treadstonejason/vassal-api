import json
F=json.load(open('fractions.json'))
LAND=['clear','makhno','swamp','forest','mountain','desert']
def decide(f):
    off=f.get('offmap',0); sea=f.get('sea',0); lake=f.get('lake',0)
    land=sum(f.get(k,0) for k in LAND)
    if off>0.5: return 'offmap',0
    if land<0.12 and (sea+lake)>0.3: return ('sea' if sea>=lake else 'lake'),0
    sh={k:f.get(k,0)/land for k in LAND} if land else {}
    best=max(['swamp','forest','mountain','desert'],key=lambda k:sh.get(k,0))
    b=sh.get(best,0)
    amb = 0.3<=b<=0.6
    t = best if b>0.45 else 'clear'
    return t, amb
T={h:decide(f) for h,f in F.items()}
if __name__=='__main__':
    from collections import Counter
    print(Counter(t for t,_ in T.values()), sum(1 for _,a in T.values() if a),'ambiguous')
