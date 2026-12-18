from grid import *
from PIL import ImageDraw, ImageFont
def overlay(x0,y0,x1,y1,scale=0.5,colors=None,out='ov.jpg',text=None):
    x0,y0=max(0,int(x0)),max(0,int(y0)); x1,y1=min(5888,int(x1)),min(3810,int(y1))
    im=Image.fromarray(img()[y0:y1,x0:x1].copy())
    d=ImageDraw.Draw(im,'RGBA')
    try: f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',22)
    except: f=ImageFont.load_default()
    for h in all_hexes():
        cx,cy=center(h)
        if not (x0-80<cx<x1+80 and y0-80<cy<y1+80): continue
        pts=[(px-x0,py-y0) for px,py in corners(h)]
        if colors and h in colors: d.polygon(pts,fill=colors[h])
        d.polygon(pts,outline=(255,0,255,160))
        t=text.get(h,h) if text else h
        d.text((cx-x0-28,cy-y0+18),t,fill=(200,0,200,255),font=f)
    im=im.resize((int(im.width*scale),int(im.height*scale)))
    im.save(out,quality=85); return out
