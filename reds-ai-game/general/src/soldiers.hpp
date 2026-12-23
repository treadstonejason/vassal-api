// The game's AI without look-ahead (python/reds_ai.py, class AI) in C++, for both sides: the same
// judgement, the same weights, the same arithmetic in the same order (float sums as Python adds them),
// so it makes the same choices as the Python AI (check.py --red ai --white ai). The general's plans and
// look-ahead come on top of this, as in AVA's general.
#pragma once
#include <cmath>
#include <map>
#include "turn.hpp"

namespace reds {

enum Weight { Wunit_mp,Wno_replace,Welim_extra,Wcity,Wresource,Wred_city_red,Wmoscow,Wsupply_source,Wwithdrawal_urgency,
    Wattack_threshold,Wattacker_risk,Wpull,Wdanger,Whold_city,Wrally_train,Wmove_margin,Wred_risk,Wred_late_risk,Wred_late_city,
    Wfront_idle,
    // the general's own (not in the Python AI; 0 = play exactly as it does): Red's road to the resource victory (4.2)
    Wpeace_ratio,Wmakhno_hold,Wresource_drive,Wwarsaw,Wpoland_hold,Wresource_deny,Wmoscow_min,
    // White's markers of random event 5 (20.2, 20.4; 0 = left unused): what a cut supply line is worth, how much a landing
    // is, and what either must bring before the marker is spent
    Wraid_cut,Wlanding,Wmarker_wait,
    // guarding what a victory check looks at (0 = as the Python AI): how strongly a city in danger calls units back to it,
    // how much more Moscow counts as the check comes near, and how near (land hexes) a Red may be before the last Pole stays in Warsaw
    Wguard_pull,Wcheck_near,Wwarsaw_guard,
    // 15.2: the manpower Red keeps within five hexes of a neutral Poland, and out of the Baltics, so that it stays neutral
    // and what it is worth to White to break that watch, so that the Poles come in
    Wpoland_watch,Wcall_poland,WEIGHTS };
inline const char* const WEIGHT_NAME[WEIGHTS]={"unit_mp","no_replace","elim_extra","city","resource","red_city_red","moscow",
    "supply_source","withdrawal_urgency","attack_threshold","attacker_risk","pull","danger","hold_city","rally_train","move_margin",
    "red_risk","red_late_risk","red_late_city","front_idle",
    "peace_ratio","makhno_hold","resource_drive","warsaw","poland_hold","resource_deny","moscow_min",
    "raid_cut","landing","marker_wait","guard_pull","check_near","warsaw_guard","poland_watch","call_poland"};
using Weights=std::array<double,WEIGHTS>;
constexpr Weights DEFAULT_WEIGHTS={1.0,1.5,0.5,1.5,6.0,1.0,25.0,2.0,1.5,0.4,1.0,0.35,1.0,1.0,1.5,0.05,0.7,0.5,1.5,3.0,
    0,0,0,0,0,0,0, 0,0,0, 0,0,0,0,0};

// Hexes from a start over land, not across all-water hexsides, up to 40 (AI._land_dist), in the order
// the Python BFS finds them.
struct LandDist {
    std::vector<std::vector<std::pair<Hex,std::int8_t>>> from;
    LandDist():from(NH){
        for(Hex s=0;s<NH;++s){
            std::array<std::int8_t,NH> d; d.fill(-1);
            auto& out=from[std::size_t(s)];
            d[s]=0; out.push_back({s,0});
            for(std::size_t i=0;i<out.size();++i){
                Hex h=out[i].first;
                if(d[h]>=40) continue;
                for(Hex n:neighbours(h)) if(d[n]<0 && isLand(n) && HEX[n].terrain!=DESERT && !waterSide(h,n)){ d[n]=std::int8_t(d[h]+1); out.push_back({n,d[n]}); }
            }
        }
    }
};
inline const LandDist& landDist(){ static const LandDist l; return l; }
inline const std::vector<std::pair<Hex,std::int8_t>>& landFrom(Hex h){ return landDist().from[std::size_t(h)]; }

struct AI : Player {
    Side me;
    Weights w=DEFAULT_WEIGHTS;
    explicit AI(Side side,const Weights& weights=DEFAULT_WEIGHTS):me(side),w(weights){}

    // ================================================================== values
    double unitValue(const Game&,Uid u) const {
        const auto& x=UNIT[u];
        int mp=orZero(x.mp);
        double v=std::max<double>(mp,0.5)*w[Wunit_mp];
        if(x.type==ARMORED_TRAIN || x.type==TANK || x.type==RIVER_FLOTILLA) v=1.5;
        if(x.type==AIRCRAFT) v=1.0;
        if(x.no_replace) v*=w[Wno_replace];
        return v;
    }
    double stepLoss(const Game& g,Uid u,bool alreadyHit=false) const {
        const auto& x=UNIT[u];
        if(x.type==NAVAL_FLOTILLA) return 0.0;
        double v=unitValue(g,u);
        bool flipped=g.dis[u] || alreadyHit;
        if(x.steps==2 && !flipped) return 0.45*v;
        return (x.steps==2?0.55:1.0)*v*(1+w[Welim_extra]);
    }
    static int nextWithdrawal(const Game& g){ for(int t=g.turn_i;t<NTURNS;++t) if(withdrawalNumber(t)) return withdrawalNumber(t); return 0; }
    double cityValue(const Game& g,Hex h,Side side) const {
        const auto& v=HEX[h];
        if(!v.city && h!=H5421) return 0.0;
        if(side==RED && v.region==BALTIC && watching(g)) return 0.0;             // 15.2: it would bring Poland into the war
        double val=w[Wcity];
        if(v.city==CITY_RESOURCE || v.city==CITY_RED_RESOURCE){
            val+=w[Wresource];
            if(side==WHITE && g.resources(WHITE)<nextWithdrawal(g)) val*=w[Wwithdrawal_urgency];
        }
        if(v.supply) val+=w[Wsupply_source];
        if(side==RED && g.isRedCity(h)) val+=w[Wred_city_red];
        if(h==MOSCOW) val+=w[Wmoscow]*(w[Wcheck_near]>0?1+w[Wcheck_near]/turnsToCheck(g):1.0);
        if(h==g.goldHex) val+=w[Wresource];
        if(isResource(h)){                               // the resource victory (4.2): every one counts more as Red holds more
            if(side==RED && w[Wresource_drive]) val+=w[Wresource_drive]*redResourceShare(g);
            if(side==WHITE && w[Wresource_deny]) val+=w[Wresource_deny]*redResourceShare(g);
        }
        if(side==RED && h==H1221 && g.poland==PL_WAR && w[Wwarsaw]) val+=w[Wwarsaw];      // 15.4
        if(side==RED && g.turn_i>=18) val*=w[Wred_late_city];
        return val;
    }
    // 15.2: Poland stays neutral as long as 4 supplied Red manpower stand within five hexes of it, no Red holds a Baltic
    // city and no two Reds are in the Baltics
    bool watching(const Game& g) const { return me==RED && w[Wpoland_watch]>0 && g.poland==PL_NEUTRAL; }
    static bool nearPoland(Hex h){ return HEX[h].region!=POLAND && HEX[h].region!=BALTIC && distanceToPoland(h)<=5; }
    bool wakesPoland(const Game& g,Uid u,Hex h) const {
        if(HEX[h].region!=BALTIC || UNIT[u].type==PARTISAN || !watching(g)) return false;
        if(HEX[h].city) return true;
        for(Uid o=0;o<NU;++o) if(o!=u && g.onMap(o) && g.side(o)==RED && UNIT[o].type!=PARTISAN && region(g.loc[o])==BALTIC) return true;
        return false;
    }
    bool wakesPoland(const Game& g,Uid u,const std::vector<Hex>& path) const {
        if(!watching(g)) return false;
        for(std::size_t i=1;i<path.size();++i) if(HEX[path[i]].region==BALTIC && HEX[path[i]].city) return true;
        return wakesPoland(g,u,path.back());
    }
    // turns to play until the next victory check (4.1: the strategic turns, the ones with a letter), 1 = this one
    static int turnsToCheck(const Game& g){
        for(int t=g.turn_i+1;t<NTURNS;++t) if(TURNS[t][0]>='A' && TURNS[t][0]<='Z') return t-g.turn_i;
        return std::max(1,scenarioEnd(g.scenario)-g.turn_i);
    }
    static double redResourceShare(const Game& g){
        int n=0,red=0; for(Hex h:hexLists().resources){ ++n; red+=g.controller(h)==RED; }
        return double(red)/n;
    }

    // ------------------------------------------------------------------ the value map
    struct FieldCache { const Game* g=nullptr; int turn=-1,logN=-1; bool poles=false; std::array<double,NH> f; };
    FieldCache fcache[4];
    // f[h] = the most of val/(1+k*land distance) over the targets. The highest value goes first, and a target is not
    // followed past a hex a higher one is at least as near to: further on that one is as near again, so it counts for as much or more.
    // Targets worth the same go out together: only the nearest of them counts.
    static void spreadValues(std::vector<std::pair<Hex,double>>& targets,double k,std::array<double,NH>& f){
        static const auto roads=[]{                      // over land, not across all-water hexsides (LandDist's steps)
            struct R { std::array<std::array<Hex,6>,NH> to{}; std::array<std::int8_t,NH> n{}; } r;
            for(Hex h=0;h<NH;++h) for(Hex x:neighbours(h)) if(isLand(x) && HEX[x].terrain!=DESERT && !waterSide(h,x)) r.to[std::size_t(h)][std::size_t(r.n[std::size_t(h)]++)]=x;
            return r;
        }();
        std::stable_sort(targets.begin(),targets.end(),[](auto& a,auto& b){ return a.second>b.second; });
        std::array<std::int8_t,NH> nearest; nearest.fill(100);
        Hex q[NH]; std::int8_t dist[NH];
        for(std::size_t i=0;i<targets.size();){
            double val=targets[i].second,by[41]; for(int d=0;d<=40;++d) by[d]=val/(1+k*d);
            int qh=0,qt=0;
            auto reach=[&](Hex h,int d){ if(d<nearest[h]){ nearest[h]=std::int8_t(d); if(by[d]>f[h]) f[h]=by[d]; q[qt]=h; dist[qt++]=std::int8_t(d); } };
            for(;i<targets.size() && targets[i].second==val;++i) reach(targets[i].first,0);
            while(qh<qt){
                Hex h=q[qh]; int d=dist[qh++];
                if(d<40) for(int j=0;j<roads.n[std::size_t(h)];++j) reach(roads.to[std::size_t(h)][std::size_t(j)],d+1);
            }
        }
    }
    const std::array<double,NH>& field(const Game& g,Side side){
        auto& c=fcache[side];
        if(c.g==&g && c.turn==g.turn_i && c.logN==g.logN && c.poles==g.polesAct) return c.f;
        std::vector<std::pair<Hex,double>> targets;
        for(Hex h:hexLists().cities){
            const auto& v=HEX[h];
            if(!g.outOfBounds(h)){
                if(g.controller(h)!=side){
                    double val=cityValue(g,h,side);
                    if(side==WHITE && g.isRedCity(h)) val*=0.8;
                    if(v.region==POLAND && side==WHITE) continue;
                    targets.push_back({h,val});
                } else if(w[Wguard_pull]>0){
                    double need=defNeed(g,h,side);       // our own city in danger: a place to go to, too
                    if(need>0) targets.push_back({h,w[Wguard_pull]*need});
                }
            }
        }
        for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==other(side) && g.dis[u] && isType(u,INF_CAV)) targets.push_back({g.loc[u],0.6*unitValue(g,u)});
        c.f.fill(0.0);
        double k=w[Wpull];
        spreadValues(targets,k,c.f);
        c.g=&g; c.turn=g.turn_i; c.logN=g.logN; c.poles=g.polesAct;
        return c.f;
    }
    double threat(const Game& g,Hex h,Side side) const {
        double t=0.0;
        for(Hex n:neighbours(h)) for(Uid u:g.at[n]) if(g.side(u)==other(side) && isType(u,INF_CAV)) t+=g.manpower(u)+std::max(0,g.modA(u));
        return t;
    }

    // ================================================================== combat odds
    int column(const Game& g,Side side,const std::vector<Uid>& att,const std::vector<Hex>& appr,Hex target,Uid air) const {
        auto dfn=g.defenders(target,side);
        int amp=0,dmp=0;
        for(Uid x:att) amp+=g.manpower(x);
        if(air>=0) amp+=g.manpower(air);
        for(Uid x:dfn) dmp+=g.manpower(x);
        int shifts=0;
        if(HEX[target].terrain==MOUNTAIN) ++shifts;
        if(isCity(target)){
            if(g.isRedCity(target)){ for(Uid d:dfn) if(g.side(d)==RED){ ++shifts; break; } }
            else ++shifts;
        }
        auto lines=riverLinks(target);
        if(!lines.empty()){
            std::vector<Hex> along;
            for(std::size_t i=0;i<att.size();++i) if(riverLink(appr[i],target) && !contains(along,appr[i])) along.push_back(appr[i]);
            if(int(along.size())<(lines.size()>=3?2:1)) ++shifts;
        }
        return std::max(-2,std::min(3,Game::oddsIndex(amp,dmp)-shifts));
    }
    // 15.2: a Red without whom fewer than 4 manpower would watch a neutral Poland
    bool keepsPolandOut(const Game& g,Uid x) const {
        return g.poland==PL_NEUTRAL && g.turn_i>=B_INDEX && g.side(x)==RED && isType(x,INF_CAV) && nearPoland(g.loc[x]) && watchers(g,x)<4;
    }
    double attackEv(Game& g,Side side,const std::vector<Uid>& att,const std::vector<Hex>& appr,Hex target,Uid air=-1){
        auto dfn=g.defenders(target,side);
        if(dfn.empty()) return -99;
        std::vector<Uid> aIds=att; if(air>=0) aIds.push_back(air);
        int amp=0; for(Uid x:aIds) amp+=g.manpower(x);
        int col=column(g,side,att,appr,target,air);
        int na=int(aIds.size()),nd=int(dfn.size());
        int ma=0,md=0; for(Uid x:aIds) ma+=g.modA(x); for(Uid x:dfn) md+=g.modD(x);
        auto bigger=[&](Uid a,Uid b){ int ma_=g.manpower(a),mb=g.manpower(b); if(ma_!=mb) return ma_>mb; return -stepLoss(g,a)>-stepLoss(g,b); };
        Uid bigA=att[0]; for(Uid x:att) if(bigger(x,bigA)) bigA=x;
        std::vector<Uid> candD; for(Uid d:dfn) if(UNIT[d].type!=GARRISON && UNIT[d].type!=NAVAL_FLOTILLA) candD.push_back(d);
        if(candD.empty()) candD=dfn;
        Uid bigD=candD[0]; for(Uid x:candD) if(bigger(x,bigD)) bigD=x;
        std::vector<Hex> hexes; for(Hex a:appr) if(!contains(hexes,a)) hexes.push_back(a);
        std::vector<char> safe(dfn.size());
        for(std::size_t i=0;i<dfn.size();++i){
            Uid d=dfn[i];
            if(UNIT[d].type==GARRISON){ safe[i]=0; continue; }
            if(g.ignoresRetreat(d,att)){ safe[i]=1; continue; }
            auto ends=g.retreatEnds(d,target,{},&hexes);
            safe[i]=0; for(auto& e:ends) if(!e.dies && e.extra==0) safe[i]=1;
        }
        double capture=cityValue(g,target,side)+0.5;
        double risk=w[Wattacker_risk];
        if(side==RED) risk*=g.turn_i>=18?w[Wred_late_risk]:w[Wred_risk];
        PySum sa; for(Uid x:aIds) sa.add(stepLoss(g,x));
        PySum sd; for(Uid x:dfn) sd.add(stepLoss(g,x));
        double lossA=sa.value(),lossD=sd.value(),call=0;
        if(side==WHITE && w[Wcall_poland]>0) for(Uid x:dfn) if(keepsPolandOut(g,x)){ call=w[Wcall_poland]; break; }
        bool anyIgnores=false; for(Uid x:dfn) if(g.ignoresRetreat(x,att)) anyIgnores=true;
        bool allDie=true; for(Uid x:dfn) if(!(g.dis[x] || UNIT[x].steps==1)) allDie=false;
        double total=0.0;
        for(int a=1;a<=6;++a){
            int A=std::max(na,a*na+ma);
            for(int d=1;d<=6;++d){
                int D=std::max(nd,d*nd+md);
                Result r=CRT[crtRow(A-D)][col+2];
                double v=0.0;
                bool hitBig=false,hitAll=false;
                if(hasa(r)) v-=risk*stepLoss(g,bigA);
                if(hasA(r)){ v-=risk*lossA; if(startsA(r) && endsR(r)) v-=risk*0.3*amp; }
                if(hasd(r)){ v+=stepLoss(g,bigD); hitBig=true; }
                if(hasD(r)){ v+=lossD; hitAll=true; }
                if(call>0 && (hitBig || hitAll || (endsR(r) && !startsA(r)))) v+=call;
                if(endsR(r) && !startsA(r)){
                    for(std::size_t i=0;i<dfn.size();++i){
                        Uid x=dfn[i];
                        bool hit=hitAll || (hitBig && x==bigD);
                        if(hit && (g.dis[x] || UNIT[x].steps==1)) continue;
                        if(!safe[i] && !g.ignoresRetreat(x,att)) v+=stepLoss(g,x,hit)*1.5;
                    }
                    if(!anyIgnores) v+=capture;
                } else if(hasD(r) && allDie) v+=capture;
                total+=v;
            }
        }
        return total/36.0;
    }

    // ================================================================== activation
    struct Planned { Hex target; std::vector<Uid> group; std::vector<Hex> appr; double ev; };
    void activate(Game& g,Activation& act) override {
        if(isFront(act.chit)) lastActive[act.chit]=g.turn_i;
        doActivate(g,act);
    }
    void doActivate(Game& g,Activation& act){
        Side side=act.side;
        auto f=field(g,side);                           // a copy: Python keeps the map it started with
        std::vector<Uid> units; for(Uid u:act.units) if(g.onMap(u)) units.push_back(u);
        if(side==WHITE) useMarkers(g,act,f);
        std::array<bool,NU> committed{};
        if(side==RED) for(Uid u:forPoland(g)) if(contains(units,u)){
            if(marchToPoland(g,act,u,f)) committed[u]=true;
        }
        std::vector<Uid> freeUnits; for(Uid u:units) if(!committed[u]) freeUnits.push_back(u);
        auto plans=planAttacks(g,act,freeUnits);
        for(auto& p:plans)
            for(std::size_t i=0;i<p.group.size();++i){
                Uid u=p.group[i];
                if(g.loc[u]!=p.appr[i] && !mayLeave(g,u,p.appr[i])) break;       // the others have left since the plan was made
                if(g.loc[u]!=p.appr[i]) if(!act.move(u,p.appr[i])) break;
                committed[u]=true;
            }
        std::vector<Uid> rest;
        for(Uid u:units) if(!committed[u] && g.onMap(u) && isType(u,COMBAT)) rest.push_back(u);
        std::stable_sort(rest.begin(),rest.end(),[&](Uid a,Uid b){ return -g.manpower(a)<-g.manpower(b); });
        for(Uid u:rest) position(g,act,u,f);
        relieve(g,act,f);
        for(Uid u:units) if(g.onMap(u) && isType(u,SPECIAL_MOVERS) && !committed[u]) follow(g,act,u);
        act.endMovement();
        std::vector<std::size_t> order(plans.size()); for(std::size_t i=0;i<order.size();++i) order[i]=i;
        std::stable_sort(order.begin(),order.end(),[&](std::size_t a,std::size_t b){ return -plans[a].ev<-plans[b].ev; });
        for(std::size_t k:order){
            auto& p=plans[k];
            std::vector<Uid> group; for(Uid u:p.group) if(g.onMap(u) && !act.attacked[u] && g.mayAttack(u,p.target)) group.push_back(u);
            if(group.empty() || g.defenders(p.target,side).empty()) continue;
            std::vector<Hex> appr; for(Uid u:group) appr.push_back(g.loc[u]);
            Uid air=airFor(g,side,group);
            double ev=attackEv(g,side,group,appr,p.target,air);
            if(ev<w[Wattack_threshold]) continue;
            Uid naval=navalFor(g,side,p.target,group);
            act.attack(group,p.target,air,naval);
        }
        finishOff(g,act);
    }
    // 9.7, 9.1: a stack over the limit sends units on, the least first, to the best place they can go
    void relieve(Game& g,Activation& act,const std::array<double,NH>& f){
        for(Hex h:std::vector<Hex>(g.atOrder)){
            if(g.stackingOk(h,act.side)) continue;
            auto o=g.excessUnits(h,act.side);
            std::stable_sort(o.begin(),o.end(),[&](Uid a,Uid b){ return unitValue(g,a)<unitValue(g,b); });
            for(Uid u:o){
                if(g.stackingOk(h,act.side)) break;
                if(pinned(g,u)) continue;
                Reach d=act.destinations(u);
                if(d.order.empty()) continue;
                Game::Lines lines=g.linesOf(u);
                Hex best=-1; double bs=0;
                for(Hex x:d.order) if(x!=h){ double s=posScore(g,u,x,f,lines); if(best<0 || s>bs){ best=x; bs=s; } }
                if(best>=0) act.move(u,best);
            }
        }
    }
    // 11.6.8: units that fell back into an empty hex add nothing to its defence, and any success against it ends them
    void finishOff(Game& g,Activation& act){
        for(Hex t=0;t<NH;++t){
            if(g.at[t].empty() || act.hit[std::size_t(t)] || g.stragglers(t,act.side).empty() || !g.defenders(t,act.side).empty()) continue;
            std::vector<Uid> group,partisans;
            for(Uid u:act.units) if(g.onMap(u) && !act.attacked[u] && g.mayAttack(u,t)) (UNIT[u].type==PARTISAN?partisans:group).push_back(u);
            if(group.empty() && !partisans.empty()) group={partisans[0]};
            if(!group.empty()) act.attack(group,t);
        }
    }

    // ================================================================== White's markers (20.2, 20.4)
    std::vector<Uid> suppliedFoes(const Game& g) const {
        std::vector<Uid> v; for(Uid r=0;r<NU;++r) if(g.onMap(r) && g.side(r)==RED && isType(r,INF_CAV) && !g.ownZone(r) && g.inSupply(r)) v.push_back(r);
        return v;
    }
    // what the enemy loses at the next Logistics (12.9) for want of supply once u has gone along the path
    double cutValue(const Game& g,Uid u,const std::vector<Hex>& path,const std::vector<Uid>& foes) const {
        return g.afterMove(u,path,[&]{
            HexSet blocked=g.supplyBlocked(RED),net=g.supplyNet(F_RED,blocked);
            Game::Lines l{&net,&blocked};
            double s=0; for(Uid r:foes) if(!g.inSupply(r,-1,nullptr,&l)) s+=stepLoss(g,r);
            return s;
        });
    }
    static bool mayCut(const Game& g,const HexSet& net,const std::vector<Hex>& path){
        if(net[std::size_t(path.back())]) return true;
        for(Hex h:path) if(isCity(h) && g.controller(h)==RED) return true;
        return false;
    }
    void useMarkers(Game& g,Activation& act,const std::array<double,NH>& f){
        if(g.mkCavalryRaid && w[Wraid_cut]>0) sendRaider(g,act,f);
        if(g.mkAmphib && w[Wlanding]>0) landForce(g,act,f);
    }
    void sendRaider(Game& g,Activation& act,const std::array<double,NH>& f){
        std::vector<Uid> foes; HexSet net;
        Uid who=-1; Hex to=-1; double best=0;
        for(Uid u:act.units){
            if(!act.canRaid(u) || act.moved[u]) continue;
            if(foes.empty()){ foes=suppliedFoes(g); net=g.supplyNet(F_RED,g.supplyBlocked(RED)); }
            Game::Lines lines=g.linesOf(u);
            double usual=posScore(g,u,g.loc[u],f,lines);
            Reach now=act.destinations(u);
            for(Hex h:now.order) usual=std::max(usual,posScore(g,u,h,f,lines));
            g.raiding[u]=true;                           // as a raider: no enemy ZOC, always supplied
            Reach d=act.destinations(u);
            for(Hex h:d.order){
                auto p=d.pathOf(h);
                double s=f[h]-w[Wdanger]*exposure(g,u,h,WHITE)-usual;
                if(mayCut(g,net,p)) s+=w[Wraid_cut]*cutValue(g,u,p,foes);
                if(s>best){ best=s; who=u; to=h; }
            }
            g.raiding[u]=false;
        }
        if(who<0 || best<=w[Wmarker_wait] || !act.raid(who)) return;
        if(to!=g.loc[who]){ if(shouldGarrison(g,who,g.loc[who])) act.garrison(who,g.loc[who]); act.move(who,to); }
    }
    void landForce(Game& g,Activation& act,const std::array<double,NH>& f){
        std::vector<Uid> foes; HexSet net; bool ready=false;
        std::vector<Uid> who; Hex to=-1; double best=0;
        for(std::size_t i=0;i<act.units.size();++i){
            Uid a=act.units[i];
            auto places=act.landings(a);
            if(places.empty()) continue;
            std::vector<Uid> group{a}; int mp=g.manpower(a);   // with it, all that fits of its kind in the same port
            for(std::size_t j=0;j<act.units.size();++j){
                Uid b=act.units[j];
                if(j==i || g.loc[b]!=g.loc[a] || UNIT[b].type!=UNIT[a].type || act.moved[b] || g.manpower(b)==0 || mp+g.manpower(b)>Activation::landingLimit(a)) continue;
                group.push_back(b); mp+=g.manpower(b);
            }
            if(!ready){ ready=true; foes=suppliedFoes(g); net=g.supplyNet(F_RED,g.supplyBlocked(RED)); }
            Hex from=g.loc[a];
            for(Hex h:places){
                bool all=true; for(Uid b:group) if(b!=a && !contains(act.landings(b),h)) all=false;
                if(!all) continue;
                double hit=0;
                for(Hex n:neighbours(h)){
                    bool may=!g.at[n].empty(); for(Uid b:group) may=may && canAttackFrom(g,b,h,n);
                    if(may) hit=std::max(hit,attackEv(g,WHITE,group,std::vector<Hex>(group.size(),h),n));
                }
                double s=f[h]-f[from]+hit;
                for(Uid b:group) s-=w[Wdanger]*exposure(g,b,h,WHITE);
                if(w[Wraid_cut]>0 && mayCut(g,net,{from,h})) s+=w[Wraid_cut]*cutValue(g,a,{from,h},foes);
                if(s*w[Wlanding]>best){ best=s*w[Wlanding]; who=group; to=h; }
            }
        }
        if(who.empty() || best<=w[Wmarker_wait]) return;
        if(shouldGarrison(g,who[0],g.loc[who[0]])) act.garrison(who[0],g.loc[who[0]]);
        act.land(who,to);
    }
    bool cavalryRaid(Game& g) override {                 // a landing where a city stands open to one, else the raid
        if(me!=WHITE || w[Wlanding]<=0) return true;
        bool horse=false;
        for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==WHITE){
            horse|=UNIT[u].type==CAVALRY && g.inSupply(u);
            int s=HEX[g.loc[u]].port;
            if(!isType(u,INF_CAV) || !s || g.sea[std::size_t(s)]!=WHITE || g.manpower(u)>Activation::landingLimit(u)) continue;
            for(Hex h:hexLists().cities) if(((HEX[h].coast>>s)&1) && g.controller(h)==RED && g.at[h].empty() && g.mayEnter(u,h)) return false;
        }
        return horse && w[Wraid_cut]>0;
    }
    bool endRaid(Game& g,Uid u) override {               // as long as it holds a line cut, it rides on
        if(w[Wraid_cut]<=0 || g.dis[u]) return true;
        std::vector<Uid> all; for(Uid r=0;r<NU;++r) if(g.onMap(r) && g.side(r)==RED && isType(r,INF_CAV) && !g.ownZone(r)) all.push_back(r);
        double with=cutValue(g,u,{g.loc[u]},all);
        Hex at=g.loc[u]; const Stack stack=g.at[at]; const auto held=g.control[at];
        g.at[at].remove(u); if(isCity(at)) g.settle(at);
        HexSet blocked=g.supplyBlocked(RED),net=g.supplyNet(F_RED,blocked); Game::Lines l{&net,&blocked};
        double without=0; for(Uid r:all) if(!g.inSupply(r,-1,nullptr,&l)) without+=stepLoss(g,r);
        g.at[at]=stack; g.control[at]=held;
        return with<=without;
    }
    Uid excess(Game& g,Side whose,const std::vector<Uid>& o) override {        // 9.1, 9.7: the least of ours, the best of theirs
        auto value=[&](Uid u){ return unitValue(g,u)*(g.dis[u]?0.55:1.0); };
        Uid best=o[0]; double bs=value(best);
        for(Uid u:o){ double s=value(u); if(whose==me?s<bs:s>bs){ best=u; bs=s; } }
        return best;
    }
    Uid airFor(const Game& g,Side side,const std::vector<Uid>& group) const {
        for(Uid a=0;a<NU;++a) if(UNIT[a].type==AIRCRAFT && UNIT[a].side==side && g.airOk(a,group)) return a;
        return -1;
    }
    Uid navalFor(const Game& g,Side side,Hex target,const std::vector<Uid>& group) const {
        if(side!=WHITE) return -1;
        for(Uid n=0;n<NU;++n) if(UNIT[n].type==NAVAL_FLOTILLA && g.navalOk(n,target,group)) return n;
        return -1;
    }
    std::pair<Uid,Uid> defendSupport(Game& g,const Plan& plan) override {
        Uid air=airFor(g,me,plan.defenders);
        Uid nav=me==WHITE?navalFor(g,me,plan.target,plan.defenders):Uid(-1);
        return {air,nav};
    }
    std::vector<Planned> planAttacks(Game& g,Activation& act,const std::vector<Uid>& units){
        Side side=act.side;
        std::vector<std::vector<Hex>> dests(units.size());
        for(std::size_t i=0;i<units.size();++i){
            Reach r=act.destinations(units[i]);
            dests[i]=r.order.empty()?std::vector<Hex>{g.loc[units[i]]}:r.order;
            if(watching(g)) std::erase_if(dests[i],[&](Hex h){ return h!=g.loc[units[i]] && wakesPoland(g,units[i],h); });
            if(pinned(g,units[i])) std::erase_if(dests[i],[&](Hex h){ return h!=g.loc[units[i]] && !mayLeave(g,units[i],h); });
        }
        HexSet targets;
        for(std::size_t i=0;i<units.size();++i) for(Hex h:dests[i]) for(Hex n:neighbours(h))
            for(Uid o:g.at[n]){ Side s=g.side(o); if(s==other(side) || (s==NEUTRAL && side==RED)){ targets.set(std::size_t(n)); break; } }
        std::vector<int> freeIdx;
        for(std::size_t i=0;i<units.size();++i) if(isType(units[i],COMBAT|SPECIAL_MOVERS)) freeIdx.push_back(int(i));
        std::map<Hex,int> load;
        std::vector<Planned> plans;
        for(;;){
            bool have=false; Planned best;
            for(Hex t=0;t<NH;++t){
                if(!targets[std::size_t(t)]) continue;
                bool planned=false; for(auto& p:plans) if(p.target==t) planned=true;
                if(planned) continue;
                std::vector<std::pair<Uid,Hex>> cand;
                for(int i:freeIdx) for(Hex a:dests[std::size_t(i)])
                    if(contains(neighbours(a),t) && canAttackFrom(g,units[std::size_t(i)],a,t)) cand.push_back({units[std::size_t(i)],a});
                if(cand.empty()) continue;
                Planned pick;
                if(bestGroup(g,side,t,cand,load,pick) && (!have || pick.ev>best.ev)){ best=pick; best.target=t; have=true; }
            }
            if(!have || best.ev<w[Wattack_threshold]) break;
            plans.push_back(best);
            for(std::size_t k=0;k<best.group.size();++k){
                Uid u=best.group[k];
                for(std::size_t j=0;j<freeIdx.size();++j) if(units[std::size_t(freeIdx[j])]==u){ freeIdx.erase(freeIdx.begin()+long(j)); break; }
                Hex a=best.appr[k];
                if(a!=g.loc[u]) load[a]+=g.manpower(u);
            }
        }
        return plans;
    }
    bool canAttackFrom(Game& g,Uid u,Hex a,Hex t) const {
        Hex src=g.loc[u];
        if(src==a) return g.mayAttack(u,t);
        g.loc[u]=a;                                      // hypothetical: no side effects
        bool ok=g.mayAttack(u,t);
        g.loc[u]=src;
        return ok;
    }
    bool bestGroup(Game& g,Side side,Hex t,const std::vector<std::pair<Uid,Hex>>& cand,const std::map<Hex,int>& load,Planned& out){
        std::vector<Uid> byUnit; std::vector<Hex> byHex; std::vector<std::pair<int,int>> byScore;
        for(auto [u,a]:cand){
            std::pair<int,int> score{riverLink(a,t)?1:0,a==g.loc[u]?1:0};
            auto it=std::find(byUnit.begin(),byUnit.end(),u);
            if(it==byUnit.end()){ byUnit.push_back(u); byHex.push_back(a); byScore.push_back(score); }
            else { std::size_t k=std::size_t(it-byUnit.begin()); if(score>byScore[k]){ byHex[k]=a; byScore[k]=score; } }
        }
        auto hexOfUnit=[&](Uid u){ return byHex[std::size_t(std::find(byUnit.begin(),byUnit.end(),u)-byUnit.begin())]; };
        std::vector<Uid> order=byUnit;
        std::stable_sort(order.begin(),order.end(),[&](Uid a,Uid b){ return -(g.manpower(a)+g.modA(a))<-(g.manpower(b)+g.modA(b)); });
        std::vector<Uid> partisans; for(Uid u:order) if(UNIT[u].type==PARTISAN) partisans.push_back(u);
        std::vector<Uid> group; std::vector<Hex> appr; double bestEv=-99.0;
        std::map<Hex,int> room;
        auto base=[&](Hex a){ auto it=room.find(a); if(it!=room.end()) return it->second; auto l=load.find(a); return (l==load.end()?0:l->second)+g.stackManpower(a,side); };
        for(Uid u:order){
            if(UNIT[u].type==PARTISAN) continue;
            Hex a=hexOfUnit(u);
            if(a!=g.loc[u]){
                int used=base(a);
                if(used+g.manpower(u)>g.stackLimit(a,side)) continue;
                if(isType(u,SPECIAL_MOVERS)){
                    bool ok=false;
                    for(std::size_t i=0;i<group.size();++i) if(appr[i]==a && isType(group[i],INF_CAV)) ok=true;
                    for(Uid o:g.at[a]) if(g.side(o)==side && isType(o,INF_CAV)) ok=true;
                    if(!ok) continue;
                }
            }
            std::vector<Uid> trial=group; trial.push_back(u);
            std::vector<Hex> tappr=appr; tappr.push_back(a);
            double ev=attackEv(g,side,trial,tappr,t);
            if(ev>bestEv+0.05){
                group=trial; appr=tappr; bestEv=ev;
                if(a!=g.loc[u]) room[a]=base(a)+g.manpower(u);
            }
        }
        for(Uid p:partisans){
            Hex a=hexOfUnit(p);
            double ev=attackEv(g,side,{p},{a},t);
            if(ev>bestEv){ group={p}; appr={a}; bestEv=ev; }
        }
        if(group.empty()) return false;
        out.group=group; out.appr=appr; out.ev=bestEv;
        return true;
    }
    // Units that must not leave where they stand: Red's last 4 manpower in a conquered Poland (15.4: the game
    // is lost without them, so this is a rule for the general, not a weight), and Moscow's last defenders
    // while the enemy is near (moscow_min manpower).
    bool pinned(const Game& g,Uid u) const {
        if(!g.onMap(u)) return false;
        Hex h=g.loc[u];
        if(me==WHITE && w[Wwarsaw_guard]>0 && h==H1221 && g.poland==PL_WAR && UNIT[u].faction==F_POLISH && isType(u,INF_CAV)){
            for(Uid x:g.at[h]) if(x!=u && UNIT[x].faction==F_POLISH && isType(x,INF_CAV)) return false;
            for(auto [n,d]:landFrom(h)){                 // 15.4: a Red who only passes through an empty Warsaw conquers Poland
                if(d>w[Wwarsaw_guard]) break;
                for(Uid o:g.at[n]) if(g.side(o)==RED && isType(o,INF_CAV)) return true;
            }
            return false;
        }
        if(me!=RED || g.side(u)!=RED) return false;
        if(watching(g) && g.turn_i>=B_INDEX-1 && isType(u,INF_CAV) && nearPoland(h) && watchers(g,u)<4) return true;
        if(w[Wpoland_hold]>0 && g.poland==PL_CONQUERED && region(h)==POLAND){
            int mp=0; for(Uid x=0;x<NU;++x) if(x!=u && g.onMap(x) && g.side(x)==RED && region(g.loc[x])==POLAND) mp+=g.manpower(x);
            if(mp<4) return true;
        }
        if(w[Wmoscow_min]>0 && h==MOSCOW && isType(u,INF_CAV)){
            int mp=0; for(Uid x:g.at[h]) if(x!=u && g.side(x)==RED && UNIT[x].type!=GARRISON) mp+=g.manpower(x);
            if(mp<w[Wmoscow_min] && dangerAt(g,MOSCOW,RED,6)>0) return true;
        }
        return false;
    }
    // whether a unit that is pinned may still go there: within Poland it still counts (15.4)
    bool mayLeave(const Game& g,Uid u,Hex to) const {
        if(!pinned(g,u)) return true;
        if(me!=RED) return false;
        return region(g.loc[u])==POLAND?region(to)==POLAND:watching(g) && nearPoland(g.loc[u]) && nearPoland(to) && !(g.loc[u]==MOSCOW);
    }
    int watchers(const Game& g,Uid besides=-1) const {
        int mp=0; for(Uid x=0;x<NU;++x) if(x!=besides && g.onMap(x) && g.side(x)==RED && isType(x,INF_CAV) && nearPoland(g.loc[x]) && g.inSupply(x)) mp+=g.manpower(x);
        return mp;
    }
    // Where Red must have manpower because of Poland: in it once Red holds Warsaw (15.4: 4 at every victory check or the
    // game is lost), near it while it is neutral (15.2).
    bool polandCalls(const Game& g,int& need) const {
        if(me!=RED) return false;
        if(w[Wpoland_hold]>0 && (g.poland==PL_CONQUERED || (g.poland==PL_WAR && g.controller(H1221)==RED))){
            need=4; for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==RED && region(g.loc[u])==POLAND) need-=g.manpower(u);
            return need>0;
        }
        if(watching(g) && g.turn_i>=B_INDEX-2){ need=int(std::ceil(w[Wpoland_watch]))-watchers(g); return need>0; }
        return false;
    }
    bool polandGoal(const Game& g,Hex h) const { return watching(g)?nearPoland(h) && distanceToPoland(h)>1 && !g.outOfBounds(h):region(h)==POLAND; }
    int landToPoland(const Game& g,Hex from) const { for(auto [h,d]:landFrom(from)) if(polandGoal(g,h)) return d; return 99; }
    // the units that go there, the nearest first, from any front
    std::vector<Uid> forPoland(const Game& g) const {
        std::vector<Uid> go; int need=0;
        if(!polandCalls(g,need)) return go;
        std::vector<std::pair<int,Uid>> near;
        for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==RED && isType(u,INF_CAV) && UNIT[u].faction!=F_MAKHNO && g.manpower(u)>0 && !polandGoal(g,g.loc[u]) && !pinned(g,u))
            if(int d=landToPoland(g,g.loc[u]);d<99) near.push_back({d+(g.manpower(u)<need?3:0),u});
        std::stable_sort(near.begin(),near.end(),[](auto& a,auto& b){ return a.first<b.first; });
        for(auto [d,u]:near){ if(need<=0) break; go.push_back(u); need-=g.manpower(u); }
        return go;
    }
    bool marchToPoland(Game& g,Activation& act,Uid u,const std::array<double,NH>& f){
        Reach d=act.destinations(u);
        Game::Lines lines=g.linesOf(u);
        Hex cur=g.loc[u],best=-1; int far=landToPoland(g,cur); double bs=0;
        for(Hex h:d.order){
            if(h==cur) continue;
            int x=landToPoland(g,h); if(x>far || wakesPoland(g,u,d.pathOf(h))) continue;
            double s=posScore(g,u,h,f,lines);
            if(x<far || (best>=0 && s>bs)){ best=h; far=x; bs=s; }
        }
        if(best<0) return false;
        if(shouldGarrison(g,u,cur)) act.garrison(u,cur);
        return act.move(u,best);
    }
    void position(Game& g,Activation& act,Uid u,const std::array<double,NH>& f){
        const bool held=pinned(g,u);
        if(held && !watching(g)) return;
        Reach d=act.destinations(u);
        if(held) std::erase_if(d.order,[&](Hex h){ return !mayLeave(g,u,h); });
        if(d.order.empty()) return;
        Hex cur=g.loc[u];
        Game::Lines lines=g.linesOf(u);                  // the board stands still until the move
        double stay=posScore(g,u,cur,f,lines);
        const bool raider=g.raiding[u] && w[Wraid_cut]>0;
        std::vector<Uid> foes; HexSet net;
        if(raider){ foes=suppliedFoes(g); net=g.supplyNet(F_RED,g.supplyBlocked(RED)); }
        Hex bestH=cur; double bestS=stay;
        for(Hex h:d.order){
            if(h==cur) continue;
            double s=posScore(g,u,h,f,lines);
            if(raider){ auto p=d.pathOf(h); if(mayCut(g,net,p)) s+=w[Wraid_cut]*cutValue(g,u,p,foes); }
            if(s>bestS && watching(g) && wakesPoland(g,u,d.pathOf(h))) continue;
            if(s>bestS && s>stay+w[Wmove_margin]+0.02*std::abs(stay)){ bestH=h; bestS=s; }
        }
        if(bestH!=cur){
            if(shouldGarrison(g,u,cur)) act.garrison(u,cur);
            act.move(u,bestH);
        }
    }
    double posScore(Game& g,Uid u,Hex h,const std::array<double,NH>& f,const Game::Lines& lines){
        Side side=g.side(u);
        double s=f[h];
        s+=w[Whold_city]*defNeed(g,h,side,u);
        s-=w[Wdanger]*exposure(g,u,h,side);
        if(side==RED && g.dis[u] && g.redTrain>=0 && (h==g.redTrain || contains(neighbours(g.redTrain),h))) s+=w[Wrally_train];
        if(!g.inSupply(u,h,nullptr,&lines)) s-=2.0;
        if(side==RED && w[Wmakhno_hold] && HEX[h].makhno && HEX[h].city && UNIT[u].faction!=F_MAKHNO && !heldBesides(g,h,u,side))
            s+=w[Wmakhno_hold]*(isResource(h)?1.0:0.5);  // 13.1: neutral again when nobody stays
        if(side==RED && w[Wpoland_hold] && g.poland==PL_CONQUERED && HEX[h].region==POLAND){
            int mp=0; for(Uid x=0;x<NU;++x) if(x!=u && g.onMap(x) && g.side(x)==RED && region(g.loc[x])==POLAND) mp+=g.manpower(x);
            if(mp<4) s+=w[Wpoland_hold];                 // 15.4: 4 manpower in Poland or the game is lost
        }
        return s;
    }
    static bool heldBesides(const Game& g,Hex h,Uid u,Side side){
        for(Uid o:g.at[h]) if(o!=u && g.side(o)==side && UNIT[o].faction!=F_MAKHNO) return true;
        return false;
    }
    // supply networks, made again whenever anything they depend on has changed (AI._nets)
    struct NetsCache {
        bool ready=false,poles=false; const Game* g=nullptr; int turn=-1,withdrawal=-1,poland=-1; Side makhno=NO_SIDE;
        std::array<Hex,NU> loc; std::array<std::int8_t,NH> control; std::array<Side,5> sea;
        std::array<bool,NU> dis,raiding; std::array<bool,NH> terror; Nets nets;
    };
    NetsCache ncache[4];
    const Nets& nets(const Game& g,Side side){
        auto& c=ncache[side];
        if(!(c.ready && c.g==&g && c.poles==g.polesAct && c.turn==g.turn_i && c.withdrawal==g.withdrawal && c.poland==g.poland && c.makhno==g.makhnoSide
             && c.loc==g.loc && c.control==g.control && c.sea==g.sea && c.dis==g.dis && c.raiding==g.raiding && c.terror==g.redTerror)){
            c.ready=true; c.g=&g; c.poles=g.polesAct; c.turn=g.turn_i; c.withdrawal=g.withdrawal; c.poland=g.poland; c.makhno=g.makhnoSide;
            c.loc=g.loc; c.control=g.control; c.sea=g.sea; c.dis=g.dis; c.raiding=g.raiding; c.terror=g.redTerror;
            c.nets=g.supplyNets(side);
        }
        return c.nets;
    }
    double exposure(const Game& g,Uid uid,Hex h,Side side) const {
        std::vector<Uid> enemies;
        for(auto [n,d]:landFrom(h)){
            if(d>4) break;                               // the list is in order of distance
            for(Uid o:g.at[n]) if(g.side(o)==other(side) && isType(o,INF_CAV) && g.manpower(o)>0) enemies.push_back(o);
        }
        if(enemies.empty()) return 0.0;
        std::stable_sort(enemies.begin(),enemies.end(),[&](Uid a,Uid b){ return -(g.manpower(a)+g.modA(a))<-(g.manpower(b)+g.modA(b)); });
        if(enemies.size()>4) enemies.resize(4);
        std::vector<Uid> dfn; for(Uid o:g.at[h]) if(g.side(o)==side && o!=uid && UNIT[o].type!=GARRISON) dfn.push_back(o);
        dfn.push_back(uid);
        int shifts=0;
        if(HEX[h].terrain==MOUNTAIN) ++shifts;
        if(isCity(h) && (!g.isRedCity(h) || side==RED)) ++shifts;
        if(isRiverHex(h)) ++shifts;
        int amp=0,dmp=0; for(Uid o:enemies) amp+=g.manpower(o); for(Uid o:dfn) dmp+=g.manpower(o);
        int col=std::max(-2,std::min(3,Game::oddsIndex(amp,dmp)-shifts));
        int na=int(enemies.size()),nd=int(dfn.size());
        int ma=0,md=0; for(Uid o:enemies) ma+=g.modA(o); for(Uid o:dfn) md+=g.modD(o);
        Uid big=dfn[0]; for(Uid o:dfn) if(g.manpower(o)>g.manpower(big)) big=o;
        PySum sl; for(Uid o:dfn) sl.add(stepLoss(g,o));
        PySum uv; for(Uid o:dfn) uv.add(unitValue(g,o));
        double lossAll=sl.value(),valueAll=uv.value(),lossBig=stepLoss(g,big);
        double total=0.0;
        for(int a=1;a<=6;++a){
            int A=std::max(na,a*na+ma);
            for(int d=1;d<=6;++d){
                int D=std::max(nd,d*nd+md);
                Result r=CRT[crtRow(A-D)][col+2];
                if(startsA(r)) continue;
                if(hasD(r)) total+=lossAll;
                else if(hasd(r)) total+=lossBig;
                if(endsR(r)) total+=0.3*valueAll;
            }
        }
        double share=double(g.manpower(uid))/double(std::max(1,dmp));
        return total/36.0*share;
    }
    bool enemyNear(const Game& g,Hex h,Side side,int r) const {
        for(auto [n,d]:landFrom(h)){
            if(d>r) break;
            for(Uid o:g.at[n]) if(g.side(o)==other(side) && isType(o,INF_CAV)) return true;
        }
        return false;
    }
    bool shouldGarrison(const Game& g,Uid u,Hex h) const {
        if(!isCity(h) || !isType(u,INF_CAV)) return false;
        for(Uid o:g.at[h]) if(o!=u && g.side(o)==g.side(u)) return false;
        if(g.side(u)==RED && w[Wmakhno_hold] && HEX[h].makhno) return true;   // or it goes neutral (13.1)
        return cityValue(g,h,g.side(u))>=w[Wcity]+1 && enemyNear(g,h,g.side(u),4);
    }
    void follow(Game& g,Activation& act,Uid u){
        Side side=act.side;
        Hex here=g.loc[u];
        if(pinned(g,u)) return;
        for(Uid o:g.at[here]) if(g.side(o)==side && isType(o,INF_CAV)) return;
        Reach d=act.destinations(u);
        if(d.order.empty()) return;
        const auto& f=field(g,side);
        Hex best=d.order[0]; double bs=-1e300;
        for(Hex h:d.order){ double s=g.stackManpower(h,side)+f[h]*0.1; if(s>bs && !(watching(g) && wakesPoland(g,u,d.pathOf(h)))){ bs=s; best=h; } }
        act.move(u,best);
    }

    // ================================================================== strategic movement
    void strategic(Game& g,Side side,StrategicMove& sm) override {
        auto f=field(g,side);
        std::array<double,NH> need{}; std::array<bool,NH> hasNeed{};
        for(Hex h=0;h<NH;++h) if(isCity(h) && g.controller(h)==side){ need[h]=f[h]+defNeed(g,h,side)+0.3*dangerAt(g,h,side); hasNeed[h]=true; }
        struct Mv { double gain; Uid u; Hex h; int mode; };
        std::vector<Mv> moves;
        for(Uid u=0;u<NU;++u){
            if(!(g.onMap(u) && g.side(u)==side && isType(u,INF_CAV))) continue;
            if(pinned(g,u)) continue;
            Hex here=g.loc[u];
            if(dangerAt(g,here,side)>0 && threat(g,here,side)) continue;
            if(defNeed(g,here,side)>1.0) continue;
            double base=(hasNeed[here]?need[here]:f[here])+1.0;
            for(int mode:{Game::RAIL,Game::SEAS,Game::RIVERS}){
                HexSet reach=g.stratReach(u,mode);
                for(Hex h=0;h<NH;++h) if(reach[std::size_t(h)]){
                    double gain=(hasNeed[h]?need[h]:0.0)-base;
                    if(gain>0.5) moves.push_back({gain*g.manpower(u),u,h,mode});
                }
            }
        }
        std::stable_sort(moves.begin(),moves.end(),[](const Mv& a,const Mv& b){
            if(-a.gain!=-b.gain) return -a.gain<-b.gain;
            if(UNIT[a.u].rank!=UNIT[b.u].rank) return UNIT[a.u].rank<UNIT[b.u].rank;
            return a.h<b.h; });
        std::array<bool,NU> done{};
        for(Uid u:side==RED?forPoland(g):std::vector<Uid>{}){                    // by rail, if that brings them nearer
            Hex to=-1; int best=landToPoland(g,g.loc[u])-(watching(g)?0:2),by=0;
            for(int mode:{Game::RAIL,Game::SEAS,Game::RIVERS}){
                HexSet reach=g.stratReach(u,mode);
                for(Hex h=0;h<NH;++h) if(reach[std::size_t(h)]) if(int d=landToPoland(g,h);d<best){ best=d; to=h; by=mode; }
            }
            if(to>=0 && sm.byMode(u,to,by)) done[u]=true;
        }
        for(auto& m:moves){ if(done[m.u]) continue; if(sm.byMode(m.u,m.h,m.mode)) done[m.u]=true; }
        if(g.goldSide==side){
            std::vector<Hex> enemies; for(Uid x=0;x<NU;++x) if(g.onMap(x) && g.side(x)==other(side)) enemies.push_back(g.loc[x]);
            std::vector<std::pair<Hex,int>> cities;
            for(Hex h=0;h<NH;++h) if(isCity(h) && g.controller(h)==side){
                int m=99; bool any=false; for(Hex e:enemies){ int d=distance(h,e); if(!any || d<m){ m=d; any=true; } }
                cities.push_back({h,any?m:99});
            }
            std::stable_sort(cities.begin(),cities.end(),[](auto& a,auto& b){ return -a.second<-b.second; });
            for(std::size_t i=0;i<cities.size() && i<5;++i) if(cities[i].first!=g.goldHex && sm.gold(cities[i].first)) break;
        }
    }
    double defNeed(const Game& g,Hex h,Side side,Uid exclude=-1) const {
        if(!isCity(h) || !(g.controller(h)==side || g.controller(h)==NO_SIDE)) return 0.0;
        double danger=dangerAt(g,h,side,side==RED && h==MOSCOW?6:3);
        if(danger<=0) return 0.0;
        int mine=0; for(Uid o:g.at[h]) if(g.side(o)==side && o!=exclude && UNIT[o].type!=GARRISON) mine+=g.manpower(o);
        return cityValue(g,h,side)*std::min(1.0,danger/(2.0+mine));
    }
    double dangerAt(const Game& g,Hex h,Side side,int radius=3) const {
        double n=0.0;
        for(auto [x,d]:landFrom(h)){
            if(d>radius) break;
            for(Uid o:g.at[x]) if(g.side(o)==other(side) && isType(o,INF_CAV)) n+=double(g.manpower(o))/double(1+d);
        }
        return n;
    }
    Hex redTrain(Game& g,const std::vector<Hex>& options) override {
        Hex best=-1; double bs=-1;
        for(Hex h:options){
            int s=0;
            auto count=[&](Hex n){ for(Uid u:g.at[n]) if(g.side(u)==RED && g.dis[u] && isType(u,INF_CAV)) s+=g.manpower(u); };
            count(h); for(Hex n:neighbours(h)) count(n);
            double v=s+0.01*dangerAt(g,h,RED);
            if(v>bs){ best=h; bs=v; }
        }
        return best;
    }

    // ================================================================== chits
    std::array<int,8> lastActive{-100,-100,-100,-100,-100,-100,-100,-100};
    double activity(Game& g,const std::vector<Uid>& group){
        double s=0.0;
        for(Uid u:group){
            if(!g.onMap(u) || !isType(u,COMBAT)) continue;
            Hex h=g.loc[u]; Side side=g.side(u);
            const auto& f=field(g,side);
            s+=dangerAt(g,h,side)+(g.dis[u]?2:0)+f[h];
        }
        return s;
    }
    double frontScore(Game& g,int fr){
        int idle=g.turn_i-(lastActive[fr]==-100?-4:lastActive[fr]);
        double s=activity(g,groupOf(g,fr))+w[Wfront_idle]*idle;
        if(auto go=forPoland(g);!go.empty()) for(Uid u:groupOf(g,fr)) if(contains(go,u)) s+=1000;      // 15.4: they must march
        return s;
    }
    std::vector<int> redChits(Game& g,const std::vector<int>& fronts) override {
        std::vector<double> sc; for(int f:fronts) sc.push_back(frontScore(g,f));
        std::vector<std::size_t> ord(fronts.size()); for(std::size_t i=0;i<ord.size();++i) ord[i]=i;
        std::stable_sort(ord.begin(),ord.end(),[&](std::size_t a,std::size_t b){ return -sc[a]<-sc[b]; });
        std::vector<int> out; for(std::size_t i=0;i<ord.size() && i<2;++i) out.push_back(fronts[ord[i]]);
        return out;
    }
    int firstChit(Game& g,Side,const std::vector<int>& chits) override {
        std::vector<int> cand; for(int c:chits) if(c!=C_FIELD_STAFF) cand.push_back(c);
        if(cand.empty()) cand=chits;
        int best=cand[0]; double bs=0; bool first=true;
        for(int c:cand){ double s=activity(g,groupOf(g,c)); if(first || s>bs){ best=c; bs=s; first=false; } }
        return best;
    }
    int fieldStaff(Game& g,const std::vector<int>& fronts) override {
        if(fronts.empty()) return -1;
        int best=fronts[0]; double bs=0; bool first=true;
        for(int f:fronts){ double s=frontScore(g,f); if(first || s>bs){ best=f; bs=s; first=false; } }
        return best;
    }

    // ================================================================== combat choices
    Uid loss(Game& g,const std::vector<Uid>& choices) override {
        Uid best=choices[0]; double bs=stepLoss(g,best);
        for(Uid u:choices){ double s=stepLoss(g,u); if(s<bs){ best=u; bs=s; } }
        return best;
    }
    Hex retreat(Game& g,Uid uid,const RetreatEnds& ends) override {
        if(ends.empty()) return -1;
        Side side=g.side(uid);
        const auto& f=field(g,side);
        Hex best=-1; double bs=0;
        for(const auto& e:ends){
            double s=double(-100*int(e.dies)-10*e.extra+(g.inSupply(uid,e.end)?5:0))+f[e.end]*0.2;
            int own=0; for(Uid o:g.at[e.end]) if(g.side(o)==side) ++own;
            s+=own;
            if(!g.stackingOk1(e.end,side,uid)) s-=50;    // 11.6.4: what is over the limit there is eliminated
            if(!mayLeave(g,uid,e.end) || wakesPoland(g,uid,e.end)) s-=20;
            if(best<0 || s>bs){ best=e.end; bs=s; }
        }
        return best;
    }
    std::vector<Uid> advance(Game& g,const std::vector<Uid>& surv,Hex target) override {
        if(surv.empty()) return {};
        Side side=g.side(surv[0]);
        if(!isCity(target) && field(g,side)[target]<1.0) return {};
        if(wakesPoland(g,surv[0],target)) return {};
        std::vector<Uid> s=surv;
        std::stable_sort(s.begin(),s.end(),[&](Uid a,Uid b){ return -g.manpower(a)<-g.manpower(b); });
        std::vector<Uid> out; int mp=0;
        for(Uid u:s) if(mp+g.manpower(u)<=6 && isType(u,INF_CAV) && !pinned(g,u)){ out.push_back(u); mp+=g.manpower(u); if(mp>=4) break; }
        return out;
    }

    // ================================================================== other decisions
    Hex reinforce(Game& g,Uid uid,const std::vector<Hex>& hexes) override {
        if(hexes.empty()) return -1;
        Side s=g.side(uid); Side side=(s==RED || s==WHITE)?s:WHITE;
        const auto f=field(g,side);
        Hex best=hexes[0]; double bs=0; bool first=true;
        for(Hex h:hexes){
            double v=h<0?0.0:f[h]+defNeed(g,h,side)+dangerAt(g,h,side)*0.3;
            if(int need=0;h>=0 && side==RED && polandCalls(g,need) && polandGoal(g,h)) v+=1000;
            if(h>=0 && wakesPoland(g,uid,h)) v-=1000;
            if(first || v>bs){ best=h; bs=v; first=false; }
        }
        return best;
    }
    bool tryPeace(Game& g) override {                    // 15.5: peace closes the resource road; only when the Poles are winning
        if(me!=RED || w[Wpeace_ratio]<=0) return true;
        int pol=0,red=0;
        for(Uid u=0;u<NU;++u) if(g.onMap(u) && isType(u,INF_CAV)){
            if(UNIT[u].faction==F_POLISH) pol+=g.manpower(u);
            else if(g.side(u)==RED && distanceToPoland(g.loc[u])<=5) red+=g.manpower(u);
        }
        return pol>=w[Wpeace_ratio]*std::max(1,red);
    }
    std::vector<Uid> replacements(Game& g,Side,const std::vector<Uid>& options,int n) override {
        std::vector<Uid> s=options;
        std::stable_sort(s.begin(),s.end(),[&](Uid a,Uid b){ return -unitValue(g,a)<-unitValue(g,b); });
        if(int(s.size())>n) s.resize(std::size_t(std::max(n,0)));
        return s;
    }
    Uid tsarRally(Game& g,const std::vector<Uid>& o) override {
        if(o.empty()) return -1;
        Uid best=o[0]; for(Uid u:o) if(g.manpower(u)>g.manpower(best)) best=u;
        return best;
    }
    std::vector<Uid> removeGarrisons(Game& g,Side side,const std::vector<Uid>& gars) override {
        for(Uid x=0;x<NU;++x) if(UNIT[x].type==GARRISON && g.loc[x]==P_BOX && UNIT[x].side==side) return {};
        std::vector<Uid> out;
        for(Uid x:gars) if(!enemyNear(g,g.loc[x],side,8)){ out.push_back(x); if(out.size()==2) break; }
        return out;
    }
    template<class T,class K> static T maxBy(const std::vector<T>& o,K key){
        T best=o[0]; auto bs=key(o[0]);
        for(const T& x:o){ auto s=key(x); if(s>bs){ best=x; bs=s; } }
        return best;
    }
    Hex pickHex(Game& g,const char* what,const std::vector<Hex>& o) override {
        if(o.empty()) return -1;
        std::string_view w_(what);
        if(w_=="red_terror_city" && w[Wmakhno_hold])      // Red Terror keeps a Makhno city Red for good (13.1)
            return maxBy(o,[&](Hex h){ return cityValue(g,h,RED)+dangerAt(g,h,RED)*0.2+(HEX[h].makhno?w[Wmakhno_hold]*3:0.0); });
        if(w_=="red_partisan_hex" || w_=="red_terror_city")
            return maxBy(o,[&](Hex h){ return cityValue(g,h,RED)+dangerAt(g,h,RED)*0.2; });
        if(w_=="red_train_hex" || w_=="white_train_hex" || w_=="tank_hex" || w_=="flotilla_hex")
            return maxBy(o,[&](Hex h){ return dangerAt(g,h,me)+g.stackManpower(h,me)*0.3; });
        return o[0];
    }
    Uid pickUnit(Game& g,const char* what,const std::vector<Uid>& o) override {
        if(o.empty()) return -1;
        std::string_view w_(what);
        if(w_=="typhus") return maxBy(o,[&](Uid u){ return std::pair<int,int>{threat(g,g.loc[u],RED)>0,g.manpower(u)}; });
        if(w_=="peace_army"){
            Uid best=o[0]; std::pair<int,int> bs{!g.dis[best],g.manpower(best)};
            for(Uid u:o){ std::pair<int,int> s{!g.dis[u],g.manpower(u)}; if(s<bs){ best=u; bs=s; } }
            return best;
        }
        return o[0];
    }
    int pickPartisan(Game& g,const std::vector<PartisanOption>& o) override {
        if(o.empty()) return -1;
        int best=0; double bs=0;
        for(std::size_t i=0;i<o.size();++i){
            Hex h=o[i].second;
            int rail=isRailHex(h)?1:0; for(Hex n:neighbours(h)) if(isRailHex(n)) ++rail;
            PySum cv; for(Hex n:neighbours(h)) cv.add(cityValue(g,n,WHITE));
            double s=rail+0.3*cv.value();
            if(i==0 || s>bs){ best=int(i); bs=s; }
        }
        return best;
    }
};

}
