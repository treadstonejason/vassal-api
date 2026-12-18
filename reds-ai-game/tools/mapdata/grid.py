import math, numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS=None
X0,Y0,DX,DY=61,57,111.01727708819261,127.70000000000007
R=DX/1.5
def center(lab):
    c,r=int(lab[:2])-9,int(lab[2:])+1
    return X0+c*DX, Y0+r*DY-(DY/2 if c%2 else 0)
def label(c,r): return f"{c+9:02d}{r-1:02d}"
def hex_at(x,y):
    c=round((x-X0)/DX); r=round((y-Y0+(DY/2 if c%2 else 0))/DY); return label(c,r)
def corners(lab):
    cx,cy=center(lab); return [(cx+R*math.cos(math.radians(a)), cy+R*math.sin(math.radians(a))) for a in range(0,360,60)]
def neighbours(lab):
    c,r=int(lab[:2])-9,int(lab[2:])+1
    # flat-top, odd columns (idx) higher
    if c%2: d=[(0,-1),(0,1),(-1,-1),(-1,0),(1,-1),(1,0)]
    else:   d=[(0,-1),(0,1),(-1,0),(-1,1),(1,0),(1,1)]
    return [label(c+a,r+b) for a,b in d]
def all_hexes(w=5888,h=3810):
    out=[]
    for c in range(0,60):
        for r in range(0,40):
            l=label(c,r); x,y=center(l)
            if 0<=x<w and 0<=y<h: out.append(l)
    return out
_img=None
def img():
    global _img
    if _img is None: _img=np.asarray(Image.open(__import__('os').environ.get('REDS_MAP_IMAGE','Map 200p.jpg')).convert('RGB'))
    return _img
def side(a,b):
    ca,cb=corners(a),corners(b)
    sh=[p for p in ca if any(abs(p[0]-q[0])<3 and abs(p[1]-q[1])<3 for q in cb)]
    return sh if len(sh)==2 else None
def band_pixels(a_,b_,t0=0.15,t1=0.85,w=6,n=40):
    s=side(a_,b_); A=img()
    (x1,y1),(x2,y2)=s; L=math.hypot(x2-x1,y2-y1); nx,ny=-(y2-y1)/L,(x2-x1)/L
    out=[]
    for t in np.linspace(t0,t1,n):
        px,py=x1+t*(x2-x1),y1+t*(y2-y1)
        row=[]
        for o in range(-w,w+1):
            X,Y=int(round(px+o*nx)),int(round(py+o*ny))
            if 0<=X<A.shape[1] and 0<=Y<A.shape[0]: row.append(A[Y,X])
        out.append(np.array(row))
    return out
