from grid import *
import cv2, json
PAL={'clear':[(230,230,180),(216,217,173)],'makhno':[(255,238,189)],'swamp':[(187,214,169),(152,205,164)],
 'forest':[(122,139,94),(63,101,60),(95,120,78)],'mountain':[(195,162,118),(167,137,95),(208,191,144)],
 'desert':[(252,251,230),(243,235,205)],'sea':[(97,194,239),(62,186,231)],'lake':[(142,216,248),(164,222,247)],
 'offmap':[(151,169,187),(200,62,39)],
 'other':[(33,31,17),(18,164,212),(233,82,71),(191,198,159),(158,151,135),(220,241,249),(253,225,155),(255,255,255),(0,0,0)]}
NAMES=list(PAL); cols=[];idx=[]
for i,n in enumerate(NAMES):
    for c in PAL[n]: cols.append(c); idx.append(i)
cols=np.array(cols,np.float32); idx=np.array(idx)
EXCL=[(4060,70,5840,1320),(5240,1330,5888,3160),(4900,2880,5240,3160),(4360,3120,4680,3340),(4680,3160,5888,3810),
      (3800,3400,4680,3810),(3360,3460,3760,3700),(60,3280,1200,3810)]
def pixclass(a):
    flat=a.reshape(-1,3).astype(np.float32)
    out=np.empty(len(flat),np.int8)
    for s in range(0,len(flat),2_000_000):
        d=((flat[s:s+2_000_000,None,:]-cols[None])**2).sum(-1)
        out[s:s+2_000_000]=idx[d.argmin(1)]
    return out.reshape(a.shape[:2])
def hexmask(h,shrink=0.8,shape=None):
    cx,cy=center(h); pts=np.array([(cx+R*shrink*math.cos(math.radians(t)),cy+R*shrink*math.sin(math.radians(t))) for t in range(0,360,60)],np.int32)
    return pts
if __name__=='__main__':
    a=img(); pc=pixclass(a); np.save('pixclass.npy',pc)
    res={}
    for h in all_hexes():
        cx,cy=center(h)
        if any(x0<=cx<=x1 and y0<=cy<=y1 for x0,y0,x1,y1 in EXCL): continue
        pts=hexmask(h); x0,y0=pts.min(0); x1,y1=pts.max(0)
        x0=max(x0,0);y0=max(y0,0);x1=min(x1,a.shape[1]-1);y1=min(y1,a.shape[0]-1)
        m=np.zeros((y1-y0+1,x1-x0+1),np.uint8); cv2.fillPoly(m,[pts-[x0,y0]],1)
        cls=pc[y0:y1+1,x0:x1+1][m>0]
        cnt=np.bincount(cls,minlength=len(NAMES)); tot=cnt.sum()
        res[h]={n:round(cnt[i]/tot,3) for i,n in enumerate(NAMES) if cnt[i]}
    json.dump(res,open('fractions.json','w'))
    print(len(res))
