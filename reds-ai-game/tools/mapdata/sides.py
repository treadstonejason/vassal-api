from grid import *
import json
from decide import T
pc=np.load('pixclass.npy')  # classes index per classify.NAMES
from classify import NAMES
SEA,LAKE=NAMES.index('sea'),NAMES.index('lake')
A=img().astype(int)
def isfront(p): r,g,b=p[...,0],p[...,1],p[...,2]; return (r>195)&(g>60)&(g<135)&(b>30)&(b<115)&(r-g>80)
def ispink(p): r,g,b=p[...,0],p[...,1],p[...,2]; return (r>232)&(g>132)&(g<190)&(b>100)&(b<165)
def iswhite(p): return (p>238).all(-1)
def sample(a_,b_,t0=0.18,t1=0.82,w=7,n=30):
    (x1,y1),(x2,y2)=side(a_,b_); L=math.hypot(x2-x1,y2-y1); nx,ny=-(y2-y1)/L,(x2-x1)/L
    ts=np.linspace(t0,t1,n); os_=np.arange(-w,w+1)
    X=np.clip(np.round(x1+ts[:,None]*(x2-x1)+os_[None]*nx).astype(int),0,A.shape[1]-1)
    Y=np.clip(np.round(y1+ts[:,None]*(y2-y1)+os_[None]*ny).astype(int),0,A.shape[0]-1)
    px=A[Y,X]; cl=pc[Y,X]
    return {'front':float((isfront(px).sum(1)>=2).mean()),'pink':float((ispink(px).sum(1)>=3).mean()),
            'white':float((iswhite(px).sum(1)>=3).mean()),
            'water':float(np.isin(cl[:,w-1:w+2],[SEA,LAKE]).all(1).mean()),
            'lake':float((cl[:,w-1:w+2]==LAKE).any(1).mean())}
if __name__!="__main__": raise SystemExit
hexes=[h for h,(t,_) in T.items() if t!='offmap']
S={}
for h in hexes:
    for n in neighbours(h):
        if n in T and T[n][0]!='offmap' and h<n and side(h,n):
            S[h+'-'+n]=sample(h,n)
json.dump(S,open('sides.json','w'))
print(len(S))
for k in ['front','pink','white','water']:
    v=np.array([s[k] for s in S.values()]); print(k, np.histogram(v,bins=[0,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.01])[0])

def isgrey(p):
    r,g,b=p[...,0],p[...,1],p[...,2]
    mx=np.maximum(np.maximum(r,g),b); mn=np.minimum(np.minimum(r,g),b)
    return (mx-mn<14)&(mx>90)&(mx<200)
def grey_frac(a_,b_,w=7,n=30):
    (x1,y1),(x2,y2)=side(a_,b_); L=math.hypot(x2-x1,y2-y1); nx,ny=-(y2-y1)/L,(x2-x1)/L
    ts=np.linspace(0.12,0.88,n); os_=np.arange(-w,w+1)
    X=np.clip(np.round(x1+ts[:,None]*(x2-x1)+os_[None]*nx).astype(int),0,A.shape[1]-1)
    Y=np.clip(np.round(y1+ts[:,None]*(y2-y1)+os_[None]*ny).astype(int),0,A.shape[0]-1)
    return float((isgrey(A[Y,X]).sum(1)>=2).mean())
