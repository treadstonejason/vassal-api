from grid import *
import json
from PIL import ImageDraw
S=json.load(open('sides.json'))
def draw(sel, out, box=None, scale=0.25, width=14):
    im=Image.fromarray(img().copy()); d=ImageDraw.Draw(im,'RGBA')
    for k,s in S.items():
        a,b=k.split('-'); col=sel(s)
        if col: d.line(side(a,b),fill=col,width=width)
    if box: im=im.crop(box)
    im.resize((int(im.width*scale),int(im.height*scale))).save(out,quality=85)
if __name__=='__main__':
    def sel(s):
        if s['front']>0.25: return (255,0,0,255)
        if s['pink']>0.25: return (255,0,255,255)
        if s['white']>0.4: return (0,0,0,255)
        if s['water']>0.8: return (0,0,255,255)
    draw(sel,'sides_overview.jpg')
