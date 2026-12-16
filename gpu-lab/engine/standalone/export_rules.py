"""Development-only export of static rule tables. No game recordings."""
from export_reference import ROOT,s,flat,nested
from replay import Scenario

def main():
    s.setup(ROOT.parents[2]/"ava ai/github/vassal-api")
    g=s.template
    hm,E=g.hm,s.E
    layout=Scenario(g)
    stats=[]
    order=sorted(layout.ids)
    for p in g.pieces:
        row=[]
        for flip in (False,True):
            p.flipped=flip
            row.extend([p.attack or 0,p.defense or 0,p.movement if p.movement is not None else 4])
        p.flipped=False
        row.extend([not p.stats or p.stats.get("has_reduced_side",True),
                    p.kind in ("unit","hq") and E.formation_of(p.name,p.side)=="4PzG",order.index(p.id)])
        assert all(int(x)==x for x in row)
        stats.append(row)
    terrain=[]
    edges=[]
    for h in layout.hexes:
        cost=hm.tec_mp.get(h)
        terrain.append([int(h),h in hm.open_land,{"axis":1,"soviet":2}.get(hm.supply(h),0),
                        hm.defense_shifts(h),*(cost or (255,255)),*hm.axial[h]])
        row=[]
        for n in hm.neighbours(h):
            if hm.is_water(n): continue
            river,road,rail,line=hm._edge.get((h,n),hm.NO_EDGE)
            row.append(int(bool(road))+2*bool(rail)+4*bool(line)+8*(river=="minor")+16*(river=="major"))
        edges.append(row+[0]*(6-len(row)))
    crt=[]
    for die in range(1,7):
        for outcome in E.CRT[die]:
            crt.append([E.attacker_losses(outcome),*E._decode_result(outcome),E._fortress_steps(outcome)])
    assert len(crt)==66
    with (ROOT/"rules.inc").open("w",encoding="ascii") as f:
        def emit(t,name,rows): print("constexpr "+t+" "+name+"[]={"+nested(rows)+"};",file=f)
        emit("Stats","stats",stats)
        emit("Terrain","terrain",terrain)
        emit("Flags","flags",edges)
        emit("Outcome","crt",crt)
        emit("Limits","allowance",[[E.reinforcements_due(i,side) for side in ("Axis","Soviet")] for i in range(10)])
        print("constexpr int maxMech=%d, goal=%d, zocMP=%d, minorMP=%d, railRange=%d, supplyFrom=%d;"%
              (E.MAX_MECH_ACTIVATION or len(stats),g.axis_target,s.L.ZOC_MP,s.L.MINOR_RIVER_MP,E.AXIS_LOC_FROM_RAIL,E.AXIS_SUPPLY_FROM_TURN),file=f)
    print(len(stats),len(terrain),len(crt),g.vp_score())
if __name__=="__main__": main()
