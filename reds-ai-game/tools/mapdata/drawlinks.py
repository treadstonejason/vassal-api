import json, sys
from grid import *
from PIL import ImageDraw, ImageFont
def draw(links, out, box=(0,0,5300,3810), scale=0.25, col=(0,200,0,200), width=16, labels=False, extra=None):
    im=Image.fromarray(img().copy()); d=ImageDraw.Draw(im,'RGBA')
    for k in links:
        a,b=k.split('-'); d.line([center(a),center(b)],fill=col,width=width)
    if extra:
        for k,c in extra.items():
            a,b=k.split('-'); d.line([center(a),center(b)],fill=c,width=width)
    if labels:
        f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',22)
        for h in all_hexes():
            cx,cy=center(h)
            if box[0]-80<cx<box[2]+80 and box[1]-80<cy<box[3]+80: d.text((cx-28,cy+18),h,fill=(200,0,200,255),font=f)
    im=im.crop(box); im.resize((int(im.width*scale),int(im.height*scale))).save(out,quality=85)
