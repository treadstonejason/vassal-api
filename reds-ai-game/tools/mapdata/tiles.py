import json, math, sys
from grid import *
from PIL import ImageDraw, ImageFont
M=json.load(open('model.json')); H,S=M['hexes'],M['sides']
F=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',20)
TINT={'forest':(0,140,0,70),'swamp':(0,200,255,80),'mountain':(150,70,0,100),'desert':(255,255,255,120),'sea':(0,0,255,55),'lake':(0,255,255,90)}
CC={'city':'c','resource':'R','red':'r','red_resource':'RR'}
def render(box,out,scale=0.7):
    x0,y0,x1,y1=box
    im=Image.fromarray(img()[y0:y1,x0:x1].copy()); d=ImageDraw.Draw(im,'RGBA')
    sh=lambda p:(p[0]-x0,p[1]-y0)
    vis=lambda h:x0-120<center(h)[0]<x1+120 and y0-120<center(h)[1]<y1+120
    for h,v in H.items():
        if vis(h) and v['terrain'] in TINT: d.polygon([sh(p) for p in corners(h)],fill=TINT[v['terrain']])
    for k,e in S.items():
        a,b=k.split('-')
        if not vis(a): continue
        ca,cb=sh(center(a)),sh(center(b))
        p,q=side(a,b); p,q=sh(p),sh(q)
        if e.get('water'): d.line([p,q],fill=(0,0,140,230),width=12)
        if e.get('front'): d.line([p,q],fill=(255,0,0,200),width=9)
        if e.get('national'): d.line([p,q],fill=(255,0,255,200),width=7)
        if e.get('occupation'): d.line([p,q],fill=(0,0,0,255),width=4)
        if e.get('rail'): d.line([ca,cb],fill=(0,210,0,170),width=10)
        if e.get('river'):
            dx,dy=cb[0]-ca[0],cb[1]-ca[1]; L=math.hypot(dx,dy); ox,oy=-dy/L*9,dx/L*9
            d.line([(ca[0]+ox,ca[1]+oy),(cb[0]+ox,cb[1]+oy)],fill=(0,60,255,200),width=7)
    for h,v in H.items():
        if not vis(h): continue
        cx,cy=sh(center(h))
        code=' '.join(x for x in [{'forest':'F','swamp':'SW','mountain':'MT','desert':'D','lake':'L','sea':'~'}.get(v['terrain'],''),CC.get(v['city'],''),'P' if v.get('port') else '',v['krug'],'S' if v['supply'] else '','M' if v['makhno'] else '',
                                   {'Poland':'PL','Baltic':'BA','Transcaucasus':'TC'}.get(v['region'],''),'W' if v['west_of_line'] else ''] if x)
        d.text((cx-26,cy+16),h,fill=(210,0,210,255),font=F)
        if code: d.text((cx-26,cy+36),code,fill=(0,0,0,255),font=F,stroke_width=2,stroke_fill=(255,255,255,255))
    im=im.resize((int(im.width*scale),int(im.height*scale))); im.save(out,quality=85)
if __name__=='__main__':
    i=int(sys.argv[1]); TW,TH=1350,1000
    cols=[0,1300,2600,3900]; rows=[0,950,1900,2810]
    c,r=i%4,i//4; render((cols[c],rows[r],min(cols[c]+TW,5300),min(rows[r]+TH,3810)),f'tile{i:02d}.jpg')
