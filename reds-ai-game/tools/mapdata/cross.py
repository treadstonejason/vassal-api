import json, math, numpy as np
from grid import *
from regions import LAND, key
A=img().astype(int)
H,W=A.shape[:2]
def crossings(a_,b_,mask_fn,band=1,probe=(8,12),t0=0.04,t1=0.96,minrun=2,maxrun=26,along=range(-22,23,2)):
    (x1,y1),(x2,y2)=side(a_,b_); L=math.hypot(x2-x1,y2-y1); ux,uy=(x2-x1)/L,(y2-y1)/L; nx,ny=-uy,ux
    ts=np.arange(t0*L,t1*L,1.0)
    PX=x1+ts*ux; PY=y1+ts*uy
    def m_at(X,Y):
        X=np.clip(np.round(X).astype(int),0,W-1); Y=np.clip(np.round(Y).astype(int),0,H-1)
        return mask_fn(A[Y,X])
    on=np.zeros(len(ts),bool)
    for o in range(-band,band+1): on|=m_at(PX+o*nx,PY+o*ny)
    runs=[];i=0
    while i<len(on):
        if on[i]:
            j=i
            while j<len(on) and on[j]: j+=1
            runs.append((i,j)); i=j
        else: i+=1
    out=[]
    for i,j in runs:
        if not (minrun<=j-i<=maxrun): continue
        c=(i+j)//2; px,py=PX[c],PY[c]
        ok=0
        for s in (1,-1):
            hit=False
            for d in probe:
                for e in along:
                    if m_at(np.array([px+s*d*nx+e*ux]),np.array([py+s*d*ny+e*uy]))[0]: hit=True
            ok+=hit
        if ok==2: out.append(round(ts[c]/L,3))
    return out
black=lambda p: p.max(-1)<80
if __name__=='__main__':
    R={}
    for h in LAND:
        for n in neighbours(h):
            if n in LAND and h<n and side(h,n): R[key(h,n)]=crossings(h,n,black)
    json.dump(R,open('rail_cross.json','w'))
    from collections import Counter
    print(Counter(len(v) for v in R.values()))
