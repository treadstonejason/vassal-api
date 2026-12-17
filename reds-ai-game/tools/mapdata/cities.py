import numpy as np, cv2, json
from grid import *
A=img().astype(int); r,g,b=A[...,0],A[...,1],A[...,2]
masks={
 'red':  (r>215)&(g<110)&(b<110)&(g>40),
 'grey': (abs(r-160)<22)&(abs(g-180)<18)&(abs(b-190)<22)&(b>=g-6),
 'purple':(abs(r-120)<25)&(abs(g-72)<22)&(abs(b-140)<25),
 'blue': (r<40)&(g>100)&(g<175)&(b>170),
 'yellow':(r>225)&(g>225)&(b<60),
}
out=[]
for name,m in masks.items():
    m=m.astype(np.uint8)
    m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((3,3),np.uint8))
    n,lab,st,cen=cv2.connectedComponentsWithStats(m,8)
    for i in range(1,n):
        x,y,w,h,area=st[i]
        if area<250 or area>4000 or w>90 or h>90 or w<14 or h<14: continue
        fill=area/(w*h); asp=w/h
        if not (0.7<asp<1.4): 
            if name!='yellow': continue
        cx,cy=cen[i]
        out.append(dict(kind=name,hex=hex_at(cx,cy),x=int(cx),y=int(cy),w=int(w),h=int(h),area=int(area),fill=round(fill,2)))
json.dump(out,open('symbols.json','w'))
from collections import Counter
print(Counter(o['kind'] for o in out))
for o in out:
    if o['kind'] in ('red','purple','blue','yellow'): print(o)
