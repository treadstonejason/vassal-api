import json, csv
from grid import center
M=json.load(open('model.json')); H,S=M['hexes'],M['sides']
out=__import__('os').path.join(__import__('os').path.dirname(__file__),'..','..','data','')
with open(out+'reds_hexes.csv','w',newline='') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['hex','x','y','terrain','front','region','west_of_line','city','name','port','krug','supply','makhno','coast','checked','note'])
    for h in sorted(H):
        v=H[h]; x,y=center(h)
        w.writerow([h,round(x),round(y),v['terrain'],v.get('front',''),v.get('region',''),'Y' if v.get('west_of_line') else '',
                    v.get('city',''),v.get('name',''),v.get('port',''),v.get('krug',''),v.get('supply',''),'Y' if v.get('makhno') else '',
                    ';'.join(v.get('coast',[])),'',''])
with open(out+'reds_hexsides.csv','w',newline='') as f:
    w=csv.writer(f,lineterminator='\n')
    w.writerow(['hex_a','hex_b','rail','river','water','front','national','occupation'])
    for k in sorted(S):
        e=S[k]; a,b=k.split('-')
        riv=e.get('river'); riv='river' if riv is True else (riv or '')
        w.writerow([a,b,'Y' if e.get('rail') else '',riv,e.get('water',''),'Y' if e.get('front') else '','Y' if e.get('national') else '','Y' if e.get('occupation') else ''])
print(len(H),len(S))
