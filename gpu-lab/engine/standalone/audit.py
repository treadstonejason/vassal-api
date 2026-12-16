"""Check decisions from the executable using original Python rules, offline."""
import subprocess,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[2]/"ava ai/github/vassal-api/python"))
import ava_sim as S
import ava_ai as A
import ava_engine as E
import ava_leningrad as L

def check(seed):
    g=S.SimGame(seed)
    names=sorted(g.hm.pos)
    ids={h:i for i,h in enumerate(names)}
    labels=['-','Supply Check','Manstein','Soviet Reinforcement','4PzG','8A',
            '16A','11A','18A','27A','Axis Reinforcement','23A','-','34A','-','3SA','-','52A','-','54A']
    sides=[None,"Axis","Soviet"]
    boxes={None:0,L.AVAILABLE_BOX["Axis"]:1,L.AVAILABLE_BOX["Soviet"]:2,L.ELIMINATED_BOX:3}
    stats=Counter()
    # Reproduce C++ MT19937 seeding, then let Python independently draw/roll.
    mt=[seed]
    for j in range(1,624): mt.append((1812433253*(mt[-1]^(mt[-1]>>30))+j)&0xffffffff)
    g.rng.setstate((3,tuple(mt+[624]),None))
    policies={side:A.Policy(A.side_weights(side)) for side in sides[1:]}
    g.control=dict(g.control)
    for h in g.breakthrough: g.control.setdefault(h,"Soviet")
    pending=("#",0)
    phase="begin"
    last_supply=False
    remaining=0
    legal=[]
    def check_event(values):
        nonlocal phase,pending,last_supply
        ev,turn,drawn,axis,soviet,*cup=values
        require(pending is None,"unresolved event")
        if remaining>0 and g.available[side]:
            require(not any(g.view().stack_room(h,side)>0 for h in legal),"missing placements")
        if phase=="begin":
            g.begin_turn(policies)
            expected,code=0,0
            phase="draw"
        elif last_supply:
            expected,code=7,1
            phase="done"
        elif g.cup:
            chit=g.cup.pop(0)
            code=labels.index(chit)
            owner=g.chit_owner(chit)
            for who,kind in [("Soviet",3),("Axis",2)]:
                if g.held[who] and policies[who].wants_interrupt(who,owner,len(g.cup)+1,g.cup_total,game=g,chit=chit):
                    g.held[who]=None
                    g.cup.insert(g.rng.randint(0,len(g.cup)),chit)
                    g.returned.add(chit)
                    expected=kind
                    break
            else:
                g.used.append(chit)
                g.seen.add(chit)
                expected=1
                last_supply=g.turn==9 and code==1
        elif g.held["Axis"]:
            g.held["Axis"]=None
            expected,code=4,0
        elif g.held["Soviet"]:
            g.held["Soviet"]=None
            expected,code=5,0
        else:
            expected,code=6,0
            phase="begin"
        require((ev,turn,drawn)==(expected,g.turn+(expected==6),code),"scheduler event")
        require([labels[c] for c in cup]==g.cup and
                [labels[c] if c else None for c in (axis,soviet)]==[g.held[x] for x in sides[1:]],"shuffle / held")
        if ev in (2,4): pending=("#",4)
        elif ev in (3,5): pending=("D",2)
        elif ev==1: pending={1:("$",0),3:("D",2),10:("D",1)}.get(code,("#",code))
        stats["scheduler"]+=1
        stats["event_"+str(ev)]+=1
    def require(ok,reason):
        if not ok: raise AssertionError((seed,index,g.turn,line[:60],reason))
    def board():
        result=[int(g.zhukov)]
        for p in g.pieces:
            result.extend([ids.get(p.hex,65535),boxes[p.box],int(p.flipped)])
        result.extend(sides.index(g.control[h]) for h in g.major)
        return result
    output=subprocess.check_output([str(ROOT/"AVA.exe"),"--trace",str(seed)],text=True)
    resolving=False
    for index,line in enumerate(output.splitlines()):
        tag,*tokens=line.split()
        if tag in ("#","D","$"):
            require(pending==(tag,int(tokens[0]) if tokens else 0),"wrong resolution")
            pending=None
        if tag=='E':
            check_event(list(map(int,tokens)))
            remaining=0
        elif tag=='T':
            require(int(tokens[0])==g.turn,"turn number")
        elif tag=='#':
            g.just_retreated=set()
            g.attacked_hexes=set()
            g.attacked_unit_ids=set()
            code=int(tokens[0])
            if code:
                hq=g.view().hq(labels[code])
                active=set()
                if hq and hq.hex:
                    active={p.id for p in E.activated_units(g.view(),hq)[0]}|{hq.id}
            else:
                active={p.id for p in g.units_of("Axis") if E.formation_of(p.name,p.side)=="4PzG"}
            moved=set()
        elif tag=='D':
            side=sides[int(tokens[0])]
            legal=E.reinforcement_hexes(g.view(),side)
            queue=g.available[side]
            first=[p.id for p in queue if p.id in g.track_arrivals]
            remaining=E.reinforcements_due(g.turn,side)+len(first)
            if side=="Soviet":
                hq=next((p for p in queue if p.kind=="hq" and p.code in g.armies),None)
                if hq: first.append(hq.id)
            g.available[side]=A.Policy.reinforcement_order(queue,first)
        elif tag=='!':
            h,die,column,opening,*att=map(int,tokens)
            require(die==g.rng.randint(1,6) and bool(opening)==(code==0),"die or opening")
            target=names[h]
            attackers=[g.pieces[i] for i in att]
            require(all(p.id in active and target in g.hm.neighbours(p.hex) for p in attackers),"participants")
            require(len(set(att))==len(att) and all(E.may_attack(g.hm,p,target) for p in attackers),"illegal attacker")
            c=g.resolve_attack(g.view(),attackers,target,die,ignore_rivers=bool(opening))
            require(c is not None and c.column==column,"combat column")
            resolving=True
            stats["combats"]+=1
        elif tag=='$':
            g.do_supply()
            resolving=True
            stats["supply"]+=1
        elif tag=='=':
            actual=list(map(int,tokens))
            expected=board()
            if actual!=expected:
                require(False,[(i,x,y) for i,(x,y) in enumerate(zip(actual,expected)) if x!=y][:10])
            resolving=False
        elif tag=='@' and not resolving:
            mode=tokens[0]
            op,i,h,*path=map(int,tokens[1:])
            p=g.pieces[i]
            dest=names[h]
            if mode=='M':
                require(p.id in active and p.id not in moved,"activation")
                moved.add(p.id)
                require(dest in g.view().reachable(p) or dest in E.reachable_strategic(g.view(),p),"unreachable move")
                g.move(p,dest,"move")
                stats["moves"]+=1
            elif mode=='V':
                require(p in attackers and dest==target and g.view().stack_room(dest,p.side)>0,"advance")
                g.move(p,dest,"advance")
                stats["advances"]+=1
            elif op==3:
                require(remaining>0 and dest in legal and g.view().stack_room(dest,side)>0,"placement")
                require(g.available[side].pop(0)==p,"queue")
                remaining-=1
                p.hex,p.box=dest,None
                g.set_control(dest,p.side)
                g.declare_zhukov()
                stats["placements"]+=1
            else: require(False,"unexpected command")
        elif tag=='S':
            turn,vp=map(int,tokens)
            require(turn==g.turn and g.vp_score()["total"]==vp,"score")
            require(not g.validate(),"board")
            stats["scores"]+=1
            if phase=="begin": g.turn+=1
    if stats["scores"]!=9 or stats["supply"]!=9 or resolving or phase!="done": raise AssertionError("incomplete")
    return stats

if __name__=="__main__":
    start,count=map(int,sys.argv[1:] or ["131","6"])
    total=Counter()
    for seed in range(start,start+count): total.update(check(seed))
    print(count,"games passed",dict(total))
