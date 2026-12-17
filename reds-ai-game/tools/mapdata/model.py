"""Build the draft map model from the detection results + overrides.json."""
import json, numpy as np
from grid import *
from decide import T
OV=json.load(open('overrides.json')) if __import__('os').path.exists('overrides.json') else {}
S=json.load(open('sides.json')); RG=json.load(open('regions.json'))
RAIL=json.load(open('rail_cross.json')); RIV=json.load(open('river_cross.json'))
COAST=json.load(open('coast.json'))
CITY={ # hex: (kind) from symbols: city / resource / red / red_resource ; names filled from overrides
 }
sy=json.load(open('symbols.json'))
for o in sy:
    if o['kind'] in ('red','grey','purple','blue') and 600<=o['area']<=1500 and o['x']<5200:
        circle=o['fill']<0.88
        if o['kind']=='red': k='red_resource' if circle else 'red'
        else: k='resource' if circle else 'city'
        CITY[o['hex']]=k
CITY['1221']='city'   # Warsaw: square with a star (not a resource)
def build():
    hexes={}
    for h,(t,amb) in T.items():
        if t=='offmap': continue
        hexes[h]={'terrain':t,'front':RG['front'].get(h,''),'region':RG['region'].get(h,''),
                  'west_of_line':h in RG['west_of_line'],'city':CITY.get(h,''),'name':'','port':'','krug':'','supply':'','makhno':False,
                  'coast':sorted(k for k in COAST.get(h,{}) if k in('White','Baltic','Black','Caspian'))}
    for h in ['2422','2423','2521','2522','2523','2622','2623']: hexes[h]['makhno']=True
    for h,l in {'4301':'S','3612':'O','3414':'U','2921':'D','3623':'T','2924':'K'}.items(): hexes[h]['krug']=l
    for h,s in {'2313':'Red','5412':'Red','2124':'AFSR','2525':'AFSR','2825':'AFSR','3326':'AFSR','4301':'Siberian','1201':'North','1904':'North',
                '1312':'Northwest','1221':'Polish','4922':'Islamic','5421':'Islamic'}.items(): hexes[h]['supply']=s
    sides={}
    land={h for h,v in hexes.items() if v['terrain'] not in('sea','lake')}
    for k,s in S.items():
        a,b=k.split('-')
        if a not in hexes or b not in hexes: continue
        e={}
        if RAIL.get(k): e['rail']=True
        if RIV.get(k): e['river']=True
        if s['front']>0.15 or k=='1519-1620': e['front']=True
        if k in RG['national_sides']: e['national']=True
        if k in RG['occupation_sides']: e['occupation']=True
        if a in land and b in land and s['water']>0.8: e['water']='lake' if s['lake']>0.6 else 'sea'
        if e: sides[k]=e
    # apply overrides
    for h,v in OV.get('hexes',{}).items():
        hexes.setdefault(h,{}).update(v)
    for k,v in OV.get('sides',{}).items():
        e=sides.setdefault(k,{})
        for f,val in v.items():
            if val in (None,False,''): e.pop(f,None)
            else: e[f]=val
        if not e: sides.pop(k)
    for h in OV.get('remove_hexes',[]): hexes.pop(h,None)
    return hexes,sides
if __name__=='__main__':
    H,Sd=build(); json.dump({'hexes':H,'sides':Sd},open('model.json','w'),indent=0)
    from collections import Counter
    print(len(H),'hexes',len(Sd),'sides', Counter(f for e in Sd.values() for f in e))
