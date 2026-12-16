"""Build independent checksums and static metadata using the Python rules."""
from export_reference import s,ROOT,digest,flat
from replay import Scenario

s.setup(ROOT.parents[2]/"ava ai/github/vassal-api")
g=s.template
E=s.E
v=g.view()
hm=g.hm
layout=Scenario(g)
errors=E.Deployment(g.zones).violations(v)
if errors: raise RuntimeError(errors)
rows={}
def record(name,data):
    values=list(data)
    rows[name]=digest(values)
    print(name,len(values))
def movement():
    for p in g.pieces:
        if not p.hex or p.kind not in ("unit","hq"): continue
        normal=v.reachable(p,ignore_stacking=True)
        road=E.reachable_strategic(v,p,ignore_stacking=True)
        for h in layout.hexes:
            yield normal.get(h,999)
            yield 2*road[h] if h in road else 999
def networks():
    for side in ["Axis","Soviet"]:
        sup=E.Supply(v,side)
        rail=set(E.reinforcement_hexes(v,side))
        for h in layout.hexes:
            yield int(sup.traced(h))
            yield int(h in rail)
            yield int(h in v.enemy_zoc(side))
def command():
    for h in sorted(hm.open_land):
        d=E.command_range_hexes(v,h)
        for x in layout.hexes: yield x in d
def columns():
    for a in range(81):
        for d in range(21):
            for shift in range(5):
                c=E.odds_column_exact(a*0.5,d,shift)
                yield 0 if c is None else c+1
record("movement",movement())
record("networks",networks())
record("commands",command())
record("columns",columns())
record("results",(x for die in range(1,7) for r in E.CRT[die] for x in (E.attacker_losses(r),*E._decode_result(r),E._fortress_steps(r))))
record("initial",layout.pack(g))
with (ROOT/"reference.inc").open("w",encoding="ascii") as f:
    for name,h in rows.items(): print(f"constexpr Hash expected_{name}={h}ULL;",file=f)
    print("constexpr bool caps[]={"+flat(hm.is_city(h) or hm.terrain_of(h) in E.ADVANCE_CAPPING_TERRAIN for h in layout.hexes)+"};",file=f)

