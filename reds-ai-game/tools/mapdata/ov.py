import json,sys
def ov(kind,key,**kw):
    O=json.load(open('overrides.json'))
    O.setdefault(kind,{}).setdefault(key,{}).update(kw)
    json.dump(O,open('overrides.json','w'),indent=1,sort_keys=True)
def side(a,b,**kw): ov('sides','-'.join(sorted([a,b])),**kw)
def hexo(h,**kw): ov('hexes',h,**kw)
