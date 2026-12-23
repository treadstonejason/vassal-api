// The Reds! sequence of play in C++: reds_turn.py, function for function. Every choice the rules leave
// open goes through a Player; the base Player takes the first legal option and makes no optional
// moves, as in Python. The rules decide everything else with the game's own (Python-exact) dice.
#pragma once
#include <cstring>
#include <functional>
#include <memory>
#include "game.hpp"

namespace reds {

// chits: 1-6 the fronts (Box), 7 the Field Staff, then the White chits and Logistics
enum Chit { C_FIELD_STAFF=7,C_AFSR=10,C_AIF,C_SIBERIAN,C_NORTH_ISLAMIC,C_NORTHWEST,C_POLISH,C_LOGISTICS=20 };
inline bool isFront(int c){ return c>=1 && c<=6; }

struct Activation;
struct StrategicMove;
using PartisanOption=std::pair<Uid,Hex>;

struct Player {
    virtual ~Player()=default;
    virtual Hex pickHex(Game&,const char* /*what*/,const std::vector<Hex>& o){ return o.empty()?Hex(-1):o[0]; }
    virtual Uid pickUnit(Game&,const char* /*what*/,const std::vector<Uid>& o){ return o.empty()?Uid(-1):o[0]; }
    virtual int pickPartisan(Game&,const std::vector<PartisanOption>& o){ return o.empty()?-1:0; }
    virtual std::vector<int> redChits(Game&,const std::vector<int>& fronts){ return {fronts.begin(),fronts.begin()+std::min<std::size_t>(2,fronts.size())}; }
    virtual int firstChit(Game&,Side,const std::vector<int>& chits){ return chits[0]; }
    virtual int fieldStaff(Game&,const std::vector<int>& fronts){ return fronts.empty()?-1:fronts[0]; }
    virtual bool leaderToFieldStaff(Game&,Uid){ return false; }        // "roll"
    virtual void strategic(Game&,Side,StrategicMove&){}
    virtual Hex redTrain(Game& g,const std::vector<Hex>& o){
        if(std::find(o.begin(),o.end(),g.redTrain)!=o.end() && g.redTrain>=0) return g.redTrain;
        return o.empty()?Hex(-1):o[0];
    }
    virtual void activate(Game&,Activation&){}
    virtual Uid loss(Game&,const std::vector<Uid>& choices){ return choices[0]; }
    virtual Hex retreat(Game& g,Uid u,const RetreatEnds& ends){
        if(ends.empty()) return -1;
        std::vector<std::size_t> order(ends.size());
        for(std::size_t i=0;i<order.size();++i) order[i]=i;
        std::vector<int> unsup(ends.size());
        for(std::size_t i=0;i<ends.size();++i) unsup[i]=!g.inSupply(u,ends[i].end);
        std::stable_sort(order.begin(),order.end(),[&](std::size_t a,std::size_t b){
            const auto &x=ends[a],&y=ends[b];
            if(x.dies!=y.dies) return x.dies<y.dies;
            if(x.extra!=y.extra) return x.extra<y.extra;
            return unsup[a]<unsup[b]; });
        return ends[order[0]].end;
    }
    virtual std::vector<Uid> advance(Game&,const std::vector<Uid>&,Hex){ return {}; }
    virtual std::pair<Uid,Uid> defendSupport(Game&,const Plan&){ return {-1,-1}; }
    virtual Uid tsarRally(Game&,const std::vector<Uid>& o){ return o.empty()?Uid(-1):o[0]; }
    virtual std::vector<Uid> removeGarrisons(Game&,Side,const std::vector<Uid>&){ return {}; }
    virtual Hex reinforce(Game&,Uid,const std::vector<Hex>& hexes){ return hexes.empty()?Hex(-1):hexes[0]; }
    virtual std::vector<Uid> replacements(Game&,Side,const std::vector<Uid>& o,int n){ return {o.begin(),o.begin()+std::min<std::size_t>(std::size_t(std::max(n,0)),o.size())}; }
    virtual bool miracle(Game&){ return true; }
    virtual bool tryPeace(Game&){ return true; }
    virtual bool eventAsLeader(Game&){ return true; }                  // 21.4: a Red event that cannot happen becomes a Red leader
    virtual bool cavalryRaid(Game&){ return true; }                    // raid_or_amphib: "cavalry_raid"
    virtual bool endRaid(Game&,Uid){ return true; }                    // 20.4: take the marker off a raider that is in normal supply
    virtual Uid excess(Game&,Side /*whose units*/,const std::vector<Uid>& o){ return o.back(); }   // 9.1, 9.7, 11.6.4: which of an over-stacked hex goes
};

struct Players {                                         // players[side]; any other side: the base Player
    Player* red=nullptr; Player* white=nullptr; Player base;
    Player& operator[](Side s){ return s==RED?*red:s==WHITE?*white:base; }
};

inline int d6(Game& g){ return g.rng.randint(1,6); }
template<class C,class T> bool contains(const C& c,const T& x){ return std::find(c.begin(),c.end(),x)!=c.end(); }
inline std::string ids(const std::vector<Uid>& v){ std::string s; for(std::size_t i=0;i<v.size();++i){ if(i) s+='+'; s+=UNIT[v[i]].id; } return s; }

inline std::vector<int> activeWhiteChits(const Game& g){
    std::vector<int> c{C_AFSR,C_AIF,C_SIBERIAN,C_NORTH_ISLAMIC};
    if(g.afterB()){ c.push_back(C_NORTHWEST); c.push_back(C_POLISH); }
    if(g.withdrawal>=2) std::erase(c,C_AIF);                                   // 7.6
    if(g.poland==PL_CONQUERED || g.poland==PL_PEACE) std::erase(c,C_POLISH);
    return c;
}
inline bool chitFaction(int chit,int f){
    switch(chit){
    case C_AFSR: return f==F_AFSR; case C_AIF: return f==F_AIF; case C_SIBERIAN: return f==F_SIBERIAN;
    case C_NORTH_ISLAMIC: return f==F_NORTH || f==F_ISLAMIC;
    case C_NORTHWEST: return f==F_NORTHWEST || f==F_ESTONIA || f==F_FREIKORPS;
    case C_POLISH: return f==F_POLISH;
    }
    return false;
}
inline std::vector<Uid> groupOf(const Game& g,int chit){                       // 7.10
    std::vector<Uid> out;
    if(isFront(chit)){
        for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==RED && !g.done[u] && front(g.loc[u])==chit && UNIT[u].type!=GARRISON) out.push_back(u);
        return out;
    }
    for(Uid u=0;u<NU;++u){
        if(!g.onMap(u) || g.side(u)!=WHITE || UNIT[u].type==GARRISON) continue;
        if(chitFaction(chit,g.faction(u))) out.push_back(u);
    }
    for(Uid u=0;u<NU;++u)                                // White special units go with a unit they are with
        if(g.onMap(u) && UNIT[u].side==WHITE && g.faction(u)==F_NONE && !g.used[u]){
            bool with=false; for(Uid o:g.at[g.loc[u]]) if(contains(out,o)) with=true;
            if(with) out.push_back(u);
        }
    return out;
}

void applyResult(Game& g,Plan& plan,Result code,Players& players,const Activation* act=nullptr);
void enforceStacking(Game& g,Side side,Players& players,int movedFront=0);
inline bool withInfCav(const Game& g,Uid u){             // 20.3, 20.12, 20.13: what a train, flotilla or tank has to end with
    for(Uid o:g.at[g.loc[u]]) if(g.side(o)==g.side(u) && isType(o,INF_CAV)) return true;
    return false;
}

// ======================================================================= one activation
struct Activation {
    Game& g; int chit; Players& players;
    std::vector<Uid> units;
    Side side;
    std::array<bool,NU> moved{},attacked{},inUnits{},supplied{};
    HexSet hit;
    std::vector<std::pair<Uid,Hex>> trail;               // the cities each unit began in or entered this step (20.5)
    bool combatStarted=false;
    const std::vector<int>& activatedFronts;
    std::function<void(const std::string&)> record;      // told of every action as it is made (the web page's record)

    // the same activation, as it stands, in a copy of the game
    Activation(Game& g2,Players& p2,const Activation& o):g(g2),chit(o.chit),players(p2),units(o.units),side(o.side),moved(o.moved),
        attacked(o.attacked),inUnits(o.inUnits),supplied(o.supplied),hit(o.hit),trail(o.trail),combatStarted(o.combatStarted),activatedFronts(g2.ap.activated){}
    Activation(Game& g_,int chit_,Players& p,const std::vector<int>& activated):g(g_),chit(chit_),players(p),activatedFronts(activated){
        if(chit==C_POLISH) g.polesAct=true;              // 15.1: the White player moves neutral Poles; until end()
        g.fellBack.fill(false);
        units=groupOf(g,chit);
        side=isFront(chit)?RED:WHITE;
        Nets nets=g.supplyNets(side);
        for(Uid u:units){ inUnits[u]=true; supplied[u]=g.inSupply(u,-1,&nets); }      // 12.3
        for(Uid u:units) if(isType(u,SPECIAL_MOVERS) && UNIT[u].side==WHITE) g.used[u]=true;   // once a turn (20.3)
    }
    Reach destinations(Uid u){
        if(!inUnits[u] || combatStarted || moved[u]) return {};
        return g.legalDestinations(u,supplied[u]);
    }
    // 9.1: the stacking limits count at the end of the step, so a unit may also go where there is room only once
    // units that have not moved yet have left. What is over the limits when the step ends is eliminated.
    Reach allDestinations(Uid u){
        if(!inUnits[u] || combatStarted || moved[u]) return {};
        std::array<bool,NU> stays; for(Uid x=0;x<NU;++x) stays[x]=!inUnits[x] || moved[x];
        return g.legalDestinations(u,supplied[u],&stays);
    }
    bool move(Uid u,Hex dest){
        Reach d=destinations(u);
        if(!d.has(dest)) d=allDestinations(u);
        if(!d.has(dest)) return false;
        const auto p=d.pathOf(dest);
        for(Hex h:p) if(isCity(h)) trail.push_back({u,h});
        for(std::size_t i=1;i+1<p.size();++i) if(g.at[p[i]].empty()) g.entered(u,p[i]);   // 13.1: cities passed
        g.moveUnit(u,dest);
        moved[u]=true;
        if(record) record(std::string("move ")+UNIT[u].id+" "+label(dest));
        if(side==RED){ int f=front(dest); if(f!=chit && !contains(activatedFronts,f)) g.done[u]=true; }   // 10.9
        g.refreshControl();                              // 13.1: a Red city is Red again the moment the last White unit leaves it
        return true;
    }
    std::vector<Hex> garrisonCities(Uid u) const {       // 20.5: "in each city it begins in or enters"
        std::vector<Hex> out;
        if(!inUnits[u] || combatStarted || !g.onMap(u) || !isType(u,INF_CAV)) return out;
        bool free=false; for(Uid x:garrisons(side==RED?F_RED:g.faction(u))) if(freeGarrison(x)) free=true;
        if(!free) return out;
        auto add=[&](Hex h){ if(isCity(h) && !contains(out,h) && std::none_of(g.at[h].begin(),g.at[h].end(),[](Uid o){return UNIT[o].type==GARRISON;})) out.push_back(h); };
        add(g.loc[u]); for(auto [x,h]:trail) if(x==u) add(h);
        return out;
    }
    bool freeGarrison(Uid x) const { return !g.onMap(x) && g.loc[x]!=P_GONE && !UNIT[x].no_replace; }
    bool garrison(Uid u,Hex city){
        if(!contains(garrisonCities(u),city)) return false;
        for(Uid x:garrisons(side==RED?F_RED:g.faction(u))) if(freeGarrison(x)){
            g.moveUnit(x,city); g.dis[x]=false;
            if(record) record(std::string("garrison ")+UNIT[u].id+(city==g.loc[u]?"":" "+label(city)));
            return true;
        }
        return false;
    }
    std::vector<Hex> overFull() const {                  // what must be put right before the movement step ends (9.1, 9.7)
        std::vector<Hex> v; if(combatStarted) return v;
        for(Hex h:g.atOrder) if(!g.stackingOk(h,side,{},side==RED && front(h)!=chit?g.grace[h]:0)) v.push_back(h);
        return v;
    }
    // ---------------------------------------------------------------- the markers of White event 5
    bool canRaid(Uid u) const {                          // 20.4, 12.9
        return side==WHITE && g.mkCavalryRaid && inUnits[u] && g.onMap(u) && UNIT[u].type==CAVALRY && !g.raiding[u] && g.inSupply(u);
    }
    bool raid(Uid u){
        if(!canRaid(u)) return false;
        g.raiding[u]=true; g.mkCavalryRaid=false;
        g.note(std::string(UNIT[u].id)+" goes raiding (20.4)");
        if(record) record(std::string("raid ")+UNIT[u].id);
        return true;
    }
    std::vector<Hex> landings(Uid u) const {             // 20.2: where the Amphibious Invasion marker can take a unit
        std::vector<Hex> out;
        if(side!=WHITE || !g.mkAmphib || combatStarted || !inUnits[u] || moved[u] || !g.onMap(u) || !isType(u,INF_CAV)) return out;
        int s=HEX[g.loc[u]].port;
        if(!s || g.sea[std::size_t(s)]!=WHITE || (g.winter() && (s==SEA_WHITE || s==SEA_BALTIC)) || g.manpower(u)>landingLimit(u)) return out;
        for(Hex h=0;h<NH;++h) if(((HEX[h].coast>>s)&1) && g.at[h].empty() && g.mayEnter(u,h) && (!supplied[u] || g.inSupply(u,h))) out.push_back(h);
        return out;
    }
    static int landingLimit(Uid u){ return UNIT[u].type==CAVALRY?2:3; }        // "three manpower points of infantry or two of cavalry"
    bool land(const std::vector<Uid>& who,Hex dest){
        if(who.empty() || dest<0) return false;
        int mp=0;
        for(std::size_t i=0;i<who.size();++i){
            Uid u=who[i];
            for(std::size_t j=0;j<i;++j) if(who[j]==u) return false;
            if(!contains(landings(u),dest) || UNIT[u].type!=UNIT[who[0]].type || g.loc[u]!=g.loc[who[0]]) return false;
            mp+=g.manpower(u);
        }
        if(mp>landingLimit(who[0]) || !g.stackingOk(dest,WHITE,who)) return false;
        g.note(ids(who)+" land at "+label(dest)+" (20.2)");
        g.mkAmphib=false;
        for(Uid u:who){
            if(isCity(g.loc[u])) trail.push_back({u,g.loc[u]});
            g.moveUnit(u,dest); moved[u]=true;
        }
        g.refreshControl();
        if(record) record("land "+label(dest)+" "+ids(who));
        return true;
    }
    static std::vector<Uid> garrisons(int fac){
        std::vector<std::string> names;
        if(fac==F_RED) for(int n=1;n<=12;++n) names.push_back("RG"+std::to_string(n));
        else if(fac==F_AFSR) names={"WAG1","WAG2","WAG3","WAG4"};
        else if(fac==F_SIBERIAN) names={"WSG5","WSG6","WSG7","WSG8"};
        else if(fac==F_ISLAMIC) names={"WIG9"};
        else if(fac==F_POLISH) names={"PLG"};
        std::vector<Uid> out; for(auto& n:names) out.push_back(unitOf(n));
        return out;
    }
    void endMovement(){
        if(combatStarted) return;
        if(record && !overFull().empty()) record("stop");      // a choice comes now: the record has to say when
        combatStarted=true;
        enforceStacking(g,side,players,isFront(chit)?chit:0);
        for(Uid u:units) if(g.onMap(u) && isType(u,SPECIAL_MOVERS) && !withInfCav(g,u)) g.eliminate(u);
    }
    bool attack(const std::vector<Uid>& attackers,Hex target,Uid airA=-1,Uid navA=-1,Uid airD=-1,Uid navD=-1,const int* dice=nullptr){
        endMovement();
        for(Uid a:attackers) if(!inUnits[a] || attacked[a]) return false;
        if(hit[std::size_t(target)]) return false;
        Plan plan=g.combatPlan(attackers,target,airA,airD,navA,navD);
        if(!g.planOk(plan)) return false;
        if(record) record("attack "+label(target)+" "+ids(attackers)+" "+(airA>=0?UNIT[airA].id:"-")+" "+(navA>=0?UNIT[navA].id:"-"));
        if(airD<0 && navD<0){
            auto [da,dn]=players[other(side)].defendSupport(g,plan);
            if(da>=0 && g.airOk(da,plan.defenders)) plan.air[1]=da;
            if(dn>=0 && g.navalOk(dn,target,plan.defenders)) plan.naval[1]=dn;
        }
        static const Uid BALTIC_FLOTILLA=unitOf("WNFBAL"),LATVIA=unitOf("NLATV");
        if(contains(plan.defenders,LATVIA) && contains(attackers,WVDG) && g.loc[BALTIC_FLOTILLA]==P_AVAIL && !g.used[BALTIC_FLOTILLA] && !g.winter()){
            if(plan.naval[0]==BALTIC_FLOTILLA) plan.naval[0]=-1;
            plan.naval[1]=BALTIC_FLOTILLA;               // 17.3
        }
        int ad,dd;
        if(dice){ ad=dice[0]; dd=dice[1]; } else { ad=d6(g); dd=d6(g); }
        Resolved r=g.resolve(plan,ad,dd);
        char buf[96];
        std::snprintf(buf,sizeof buf," at %s: %d-%d = %+d, %s",COLUMNS[r.column+2],r.att,r.def,r.diff,RESULT_NAME[r.result]);
        g.note(ids(attackers)+" attack "+label(target)+buf);
        for(Uid a:attackers) attacked[a]=true;
        hit.set(std::size_t(target));
        for(Uid x:{plan.air[0],plan.air[1],plan.naval[0],plan.naval[1]}) if(x>=0) g.used[x]=true;
        applyResult(g,plan,r.result,players,this);
        return true;
    }
    void end(){ endMovement(); enforceStacking(g,side,players); g.fellBack.fill(false); g.polesAct=false; }
};

// 9.1: over-stacked units at the end of a step are eliminated, the owner choosing. 9.7: stacks a lost leader allowed
// may stay until the movement step of their own front (movedFront) ends; what is still over then goes by White's choice.
inline void enforceStacking(Game& g,Side side,Players& players,int movedFront){
    std::vector<Hex> hexes=g.atOrder;
    for(Hex h:hexes){
        int keep=0; bool late=false;
        if(side==RED && g.grace[h]){
            int mp=g.stackManpower(h,RED);
            late=front(h)==movedFront;
            g.grace[h]=late || mp<=STACK_LIMIT?std::int8_t(0):std::min(g.grace[h],std::int8_t(mp));
            keep=g.grace[h];
        }
        while(!g.stackingOk(h,side,{},keep)){
            auto o=g.excessUnits(h,side,keep);
            if(o.empty()) break;
            Uid u=players[late?WHITE:side].excess(g,side,o);
            if(!contains(o,u)) u=o.back();
            g.note(std::string(UNIT[u].id)+" over the stacking limit at "+label(h));
            g.eliminate(u);
        }
    }
}
inline void leaderGone(Game& g,int box){                 // 9.7: his front's big stacks have until its next movement step
    for(Hex h:g.atOrder) if(front(h)==box){ int mp=g.stackManpower(h,RED); if(mp>STACK_LIMIT) g.grace[h]=std::int8_t(mp); }
}
inline void specialsLast(std::vector<Uid>& v){ std::stable_partition(v.begin(),v.end(),[](Uid u){ return !isType(u,SPECIAL_MOVERS); }); }

// 11.6.2: units "must end their retreat in supply if possible"; trains, flotillas and tanks with infantry or cavalry
// (20.3, 20.12, 20.13). What is left of the ends a unit could retreat to. paid: the stack has taken its extra disorder.
inline RetreatEnds bindingEnds(const Game& g,Uid u,const RetreatEnds& ends,bool paid){
    bool last=g.dis[u] || UNIT[u].steps==1,gap=g.leavesGap(u);
    auto lives=[&](const RetreatEnd& e){ return !e.dies && !(e.extra && !paid && last); };
    auto narrow=[](const RetreatEnds& from,auto ok){ RetreatEnds v; for(const auto& e:from) if(ok(e)) v.push_back(e); return v.empty()?from:v; };
    RetreatEnds v=ends;
    if(isType(u,SPECIAL_MOVERS)) v=narrow(v,[&](const RetreatEnd& e){
        for(Uid o:g.at[e.end]) if(g.side(o)==g.side(u) && isType(o,INF_CAV)) return lives(e);
        return false; });
    return narrow(v,[&](const RetreatEnd& e){ return lives(e) && (gap?g.suppliedAfter(u,{g.loc[u],e.end}):g.inSupply(u,e.end)); });
}

inline void applyResult(Game& g,Plan& plan,Result code,Players& players,const Activation* act){   // 11.5-11.8
    const std::vector<int>& activated=act?act->activatedFronts:g.ap.activated;
    auto on=[&](int f){ return (act && act->chit==f) || contains(activated,f); };
    auto crossed=[&](Uid u,int from,int to){ if(g.side(u)==RED && from!=to && on(from) && !on(to)) g.done[u]=true; };   // 10.9
    std::vector<Uid> att=plan.attackers,dfn=plan.defenders;
    Side attSide=plan.side,defSide=other(plan.side);
    Hex target=plan.target;
    Uid airA=plan.air[0],airD=plan.air[1];
    auto single=[&](const std::vector<Uid>& units){
        auto ch=g.singleLossChoices(units);
        if(!ch.empty()) g.disorder(players[g.side(ch[0])].loss(g,ch));
    };
    if(hasd(code) || hasD(code) || (endsR(code) && !startsA(code)))
        for(Uid u:g.stragglers(target,attSide)) g.eliminate(u);        // 11.6.8
    if(hasa(code)) single(att);
    if(hasA(code)){
        std::vector<Uid> v=att; if(airA>=0) v.push_back(airA);
        for(Uid u:v) if(g.onMap(u) || u==airA){ if(u==airA) g.eliminate(u); else g.disorder(u); }
    }
    if(hasd(code)) single(dfn);
    if(hasD(code)){
        std::vector<Uid> v=dfn; if(airD>=0) v.push_back(airD);
        for(Uid u:v){ if(u==airD) g.eliminate(u); else if(g.onMap(u)) g.disorder(u); }
    }
    bool anyDef=false; for(Uid u:dfn) if(g.onMap(u)) anyDef=true;
    if(!anyDef) for(Uid u:g.unitsAt(target)) if(g.side(u)==defSide && UNIT[u].type==GARRISON) g.eliminate(u);
    if(endsR(code)){
        bool a=startsA(code);
        std::vector<Uid> retreating; for(Uid u:a?att:dfn) if(g.onMap(u)) retreating.push_back(u);
        const std::vector<Uid>& enemies=a?dfn:att;
        Side side=a?attSide:defSide;
        if(!a) for(Uid u:g.unitsAt(target)) if(g.side(u)==defSide && UNIT[u].type==GARRISON) g.eliminate(u);
        Player& owner=players[side];
        bool extraPaid=false;
        specialsLast(retreating);                        // they have to end with infantry or cavalry
        for(Uid u:retreating){
            if(!g.onMap(u) || UNIT[u].type==GARRISON || g.ignoresRetreat(u,plan.attackers)) continue;
            Hex src=g.loc[u];
            RetreatEnds ends=bindingEnds(g,u,g.retreatEnds(u,src,enemies),extraPaid);
            Hex pick=owner.retreat(g,u,ends);
            auto it=std::find_if(ends.begin(),ends.end(),[&](const RetreatEnd& e){return e.end==pick;});
            if(pick<0 || it==ends.end()){ g.eliminate(u); continue; }
            RetreatEnd e=*it;
            g.moveUnit(u,pick);
            g.fellBack[u]=true;
            crossed(u,front(src),front(pick));
            if(e.extra && !extraPaid){ for(int i=0;i<e.extra;++i) g.disorder(u); extraPaid=true; }   // 11.6.5
            if(e.dies && g.onMap(u)) g.eliminate(u);
        }
        enforceStacking(g,side,players);
        for(Uid u:retreating) if(g.onMap(u) && g.fellBack[u] && isType(u,SPECIAL_MOVERS) && !withInfCav(g,u)) g.eliminate(u);
    }
    bool defLeft=false; for(Uid u:g.unitsAt(target)) if(g.side(u)==defSide) defLeft=true;
    if(!defLeft){
        std::vector<Uid> surv; for(Uid u:att) if(g.onMap(u)) surv.push_back(u);
        auto go=players[attSide].advance(g,surv,target); specialsLast(go);
        for(Uid u:go) if(contains(surv,u) && g.advanceOk(u,target,act?int(act->supplied[u]):-1) && g.stackingOk1(target,attSide,u)){
            Hex src=g.loc[u];
            g.moveUnit(u,target); crossed(u,front(src),front(target));
        }
        for(Uid u:go) if(g.onMap(u) && g.loc[u]==target && isType(u,typeBit(ARMORED_TRAIN)|typeBit(TANK)) && !withInfCav(g,u)) g.eliminate(u);   // 20.3, 20.13
    }
    g.refreshControl();
}

// ======================================================================= phases
inline void initiative(Game& g){                         // 6.1
    if(g.turn_i==0){ g.initiative=WHITE; return; }
    for(;;){
        int r=d6(g)+(g.leaders[FIELD_STAFF]>=0?1:0),w=d6(g);
        if(r!=w){ g.initiative=r>w?RED:WHITE; return; }
    }
}
inline std::vector<Uid> suppliedInfCav(Game& g,Side side,std::initializer_list<int> factions={},bool raidingOk=false){
    std::vector<Uid> out;
    Nets nets=g.supplyNets(side);
    for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==side && isType(u,INF_CAV)){
        if(factions.size() && !contains(factions,g.faction(u))) continue;
        if(g.raiding[u] && !raidingOk) continue;
        if(g.inSupply(u,-1,&nets)) out.push_back(u);
    }
    return out;
}
inline std::vector<Uid> available(const Game& g,std::initializer_list<const char*> names){
    std::vector<Uid> v; for(auto n:names){ Uid u=unitOf(n); if(g.loc[u]==P_BOX) v.push_back(u); } return v;
}
inline std::vector<Hex> sortedUnique(std::vector<Hex> v){ std::sort(v.begin(),v.end()); v.erase(std::unique(v.begin(),v.end()),v.end()); return v; }
inline bool hasType(const Game& g,Hex h,int t){ for(Uid o:g.at[h]) if(UNIT[o].type==t) return true; return false; }

inline void placeLeader(Game& g,Players& players,int forcedBox=0){
    std::vector<Uid> pool; for(Uid u=0;u<NU;++u) if(UNIT[u].type==LEADER && g.loc[u]==P_POOL) pool.push_back(u);
    if(pool.empty()) return;
    Uid lid=g.rng.choice(pool);
    int box=forcedBox?forcedBox:(players[RED].leaderToFieldStaff(g,lid)?int(FIELD_STAFF):d6(g));
    Uid old=g.leaders[box];
    if(old>=0) g.moveUnit(old,P_POOL);
    g.leaders[box]=lid;
    g.moveUnit(lid,leaderPlace(box));
    if(old>=0) leaderGone(g,box);
    g.note(std::string("Red leader ")+UNIT[lid].id+" to "+BOX_NAME[box]);
}
inline std::vector<Hex> flotillaHexes(Game& g,Side side){
    std::vector<Hex> hexes;
    for(Uid u:suppliedInfCav(g,side)){
        Hex l=g.loc[u];
        if(!isRiverHex(l)) continue;
        if(side==RED){ bool vis=false; for(Hex n:neighbours(l)) if(riverLink(l,n)==VISTULA) vis=true; if(vis) continue; }
        if(hasType(g,l,RIVER_FLOTILLA)) continue;
        hexes.push_back(l);
    }
    return sortedUnique(hexes);
}
inline std::vector<Uid> freeFlotillas(const Game& g,Side side){ return side==RED?available(g,{"RRF1","RRF2","RRF3"}):available(g,{"WRF1","WRF2","WRF3"}); }
inline void placeFlotilla(Game& g,Side side,Players& players){
    auto free=freeFlotillas(g,side);
    std::vector<Hex> hexes=flotillaHexes(g,side);
    Hex h=players[side].pickHex(g,"flotilla_hex",hexes);
    if(!free.empty() && h>=0) g.moveUnit(free[0],h);
}
inline void redeployFlotillas(Game& g,Side side,Players& players){            // 19.2, 20.12
    std::vector<Uid> v; for(Uid u=0;u<NU;++u) if(g.loc[u]==P_WINTER && UNIT[u].side==side) v.push_back(u);
    for(Uid u:v){ g.loc[u]=P_BOX; placeFlotilla(g,side,players); }
}
inline void redEvent(Game& g,int roll,Players& players){
    Player& p=players[RED];
    // 21.4: an event that cannot happen may be taken as a Red leader. True when that settled it.
    auto cannot=[&](bool possible){
        if(!g.optionalRules || possible) return false;
        bool any=false; for(Uid u=0;u<NU;++u) if(UNIT[u].type==LEADER && g.loc[u]==P_POOL) any=true;
        if(any && p.eventAsLeader(g)){ g.note("the event cannot happen: a Red leader instead (21.4)"); placeLeader(g,players); }
        return true;
    };
    if(roll==2){ if(!cannot(g.initiative==WHITE && g.turn_i!=0)) if(g.initiative==WHITE) g.initiative=RED; }   // 6.1, 21.4: not on turn 1
    else if(roll==3 || roll==10 || roll==12) placeLeader(g,players);
    else if(roll==4){
        std::vector<Hex> cands; HexSet wz;
        bool wzReady=false;
        for(Hex h=0;h<NH;++h){
            const auto& v=HEX[h];
            if(!(v.city && g.controller(h)==WHITE && g.at[h].empty() && !v.krug && !v.supply)) continue;
            if(!wzReady){ wz=g.zoc(WHITE); wzReady=true; }
            if(!wz[std::size_t(h)]) cands.push_back(h);
        }
        auto free=available(g,{"RP1","RP2"});
        if(cannot(!free.empty() && !cands.empty())) return;
        Hex h=p.pickHex(g,"red_partisan_hex",cands);
        if(!free.empty() && h>=0){ g.moveUnit(free[0],h); g.dis[free[0]]=false; }
    }
    else if(roll==5) g.evCorruption=true;
    else if(roll==6) g.evSemenov=true;
    else if(roll==7){
        auto free=available(g,{"RAT1","RAT2","RAT3","RAT4","RAT5"});
        std::vector<Hex> hexes;
        for(Uid u:suppliedInfCav(g,RED)){ Hex l=g.loc[u]; if(isRailHex(l) && !hasType(g,l,ARMORED_TRAIN)) hexes.push_back(l); }
        if(cannot(!free.empty() && !hexes.empty())) return;
        Hex h=p.pickHex(g,"red_train_hex",sortedUnique(hexes));
        if(!free.empty() && h>=0) g.moveUnit(free[0],h);
    }
    else if(roll==8){
        std::vector<Hex> cands;
        for(Hex h=0;h<NH;++h){
            const auto& v=HEX[h];
            bool whiteSrc=v.supply==SUP_AFSR||v.supply==SUP_SIBERIAN||v.supply==SUP_NORTH||v.supply==SUP_NORTHWEST||v.supply==SUP_POLISH||v.supply==SUP_ISLAMIC;
            if(v.city && g.controller(h)==RED && !g.isRedCity(h) && !v.krug && !whiteSrc && v.region!=BALTIC && v.region!=POLAND) cands.push_back(h);
        }
        if(cannot(!cands.empty() && g.redTerrorLeft>0)) return;
        Hex h=p.pickHex(g,"red_terror_city",cands);
        if(h>=0 && g.redTerrorLeft>0){ g.redTerror[h]=true; --g.redTerrorLeft; }
    }
    else if(roll==9){
        if(cannot(!g.winter() && !freeFlotillas(g,RED).empty() && !flotillaHexes(g,RED).empty())) return;
        if(!g.winter()) placeFlotilla(g,RED,players);
    }
    else if(roll==11){ auto free=available(g,{"RAIR1","RAIR2"}); if(cannot(!free.empty())) return; if(!free.empty()) g.moveUnit(free[0],P_AVAIL); }
}

struct WhitePartisan { const char* id; int faction; int front; };
inline const WhitePartisan WHITE_PARTISANS[3]={{"WSIBP",F_SIBERIAN,EAST_FRONT},{"WSRP",F_AFSR,SOUTH_FRONT},{"WBASM",F_ISLAMIC,CASIA_FRONT}};

inline void placeWhitePartisan(Game& g,Players& players){                     // 20.8
    std::vector<Hex> whites; for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==WHITE) whites.push_back(g.loc[u]);
    HexSet rz=g.zoc(RED);
    std::vector<PartisanOption> options;
    for(const auto& wp:WHITE_PARTISANS){
        Uid uid=unitOf(wp.id);
        if(g.loc[uid]!=P_BOX) continue;
        bool any=false; for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.faction(u)==wp.faction && isType(u,INF_CAV)) any=true;
        if(!any) continue;
        for(Hex h=0;h<NH;++h){
            const auto& v=HEX[h];
            if(v.front!=wp.front || !isLand(h) || !g.at[h].empty() || g.isRedCity(h) || v.supply || v.krug) continue;
            if(rz[std::size_t(h)] || g.outOfBounds(h) || v.terrain==DESERT) continue;
            bool far=true; for(Hex w:whites) if(distance(h,w)<4){ far=false; break; }
            if(far) options.push_back({uid,h});
        }
    }
    int k=players[WHITE].pickPartisan(g,options);
    if(k>=0){ g.moveUnit(options[std::size_t(k)].first,options[std::size_t(k)].second); g.dis[options[std::size_t(k)].first]=false; }
}
inline void whiteEvent(Game& g,int roll,Players& players){
    Player& p=players[WHITE];
    if(roll==2){ if(g.afterB()){ g.freikorps=true; g.refreshControl(); } }
    else if(roll==3){
        std::vector<Uid> c; for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==RED && isType(u,INF_CAV) && !g.dis[u]) c.push_back(u);
        Uid u=p.pickUnit(g,"typhus",c);
        if(u>=0) g.disorder(u);
    }
    else if(roll==4){
        if(g.afterB() && g.withdrawal<2){
            auto free=available(g,{"WTANK1","WTANK2"});
            std::vector<Hex> hexes;
            for(Uid u:suppliedInfCav(g,WHITE,{F_AIF,F_AFSR,F_NORTHWEST,F_POLISH})) if(!hasType(g,g.loc[u],TANK)) hexes.push_back(g.loc[u]);
            Hex h=p.pickHex(g,"tank_hex",sortedUnique(hexes));
            if(!free.empty() && h>=0) g.moveUnit(free[0],h);
        }
    }
    else if(roll==5){                                    // 20.2, 20.4: a marker that is held, or on a raider, cannot be had twice
        bool raid=!g.mkCavalryRaid && std::find(g.raiding.begin(),g.raiding.end(),true)==g.raiding.end(),amphib=!g.mkAmphib;
        if(raid && amphib) raid=p.cavalryRaid(g);
        if(raid){ g.mkCavalryRaid=true; g.note("the Whites take the Cavalry Raid marker (20.4)"); }
        else if(amphib){ g.mkAmphib=true; g.note("the Whites take the Amphibious Invasion marker (20.2)"); }
    }
    else if(roll==6) g.evAif=true;
    else if(roll==7){
        auto free=available(g,{"WAT1","WAT2","WAT3","WAT4","WAT5"});
        std::vector<Hex> hexes;
        for(Uid u:suppliedInfCav(g,WHITE,{F_AFSR,F_SIBERIAN,F_POLISH,F_AIF})){ Hex l=g.loc[u]; if(isRailHex(l) && !hasType(g,l,ARMORED_TRAIN)) hexes.push_back(l); }
        Hex h=p.pickHex(g,"white_train_hex",sortedUnique(hexes));
        if(!free.empty() && h>=0) g.moveUnit(free[0],h);
    }
    else if(roll==8) placeWhitePartisan(g,players);
    else if(roll==9){ if(!g.winter()) placeFlotilla(g,WHITE,players); }
    else if(roll==10){ if(g.withdrawal<2){ auto free=available(g,{"WAIR1","WAIR2","WAIR3"}); if(!free.empty()) g.moveUnit(free[0],P_AVAIL); } }
    else if(roll==11){
        std::vector<int> boxes;                          // sorted(g.leaders): by the boxes' names
        static const int byName[7]={CASIA_FRONT,EAST_FRONT,FIELD_STAFF,NORTH_FRONT,SOUTH_FRONT,SOUTHWEST_FRONT,WEST_FRONT};
        for(int b:byName) if(g.leaders[b]>=0) boxes.push_back(b);
        if(!boxes.empty()){
            int box=g.rng.choice(boxes);
            Uid l=g.leaders[box]; g.leaders[box]=-1;
            g.moveUnit(l,P_POOL);
            leaderGone(g,box);
        }
        if(g.initiative==RED) g.initiative=WHITE;
    }
    else if(roll==12){ if(g.after("C")) g.wrangel=true; }
}
inline void randomEvents(Game& g,Players& players){                           // 6.3
    g.evAif=g.evCorruption=g.evSemenov=false;
    for(Side side:{other(g.initiative),g.initiative}){
        if(marchApril(g.turn_i)) redeployFlotillas(g,side,players);
        int roll=d6(g); roll+=d6(g);
        g.note(std::string(SIDE_NAME[side])+" random event "+std::to_string(roll));
        if(side==RED) redEvent(g,roll,players); else whiteEvent(g,roll,players);
    }
}
inline void makhnoAllegiance(Game& g){                   // 16.1-16.2
    if(!g.afterB() || !g.onMap(MAKHNO)) return;
    Hex m=g.loc[MAKHNO];
    int dr=99,dw=99;
    std::array<bool,NH> seen{}; seen[m]=true;
    std::vector<Hex> frontier{m};
    int d=0;
    while(!frontier.empty() && d<40 && (dr==99 || dw==99)){
        ++d;
        std::vector<Hex> nxt;
        for(Hex h:frontier) for(Hex n:neighbours(h)){
            if(seen[n] || waterSide(h,n)==WATER_SEA) continue;
            seen[n]=true; nxt.push_back(n);
            for(Uid u:g.at[n]){
                Side s=g.side(u);
                if(u==MAKHNO) continue;
                if(s==RED && dr==99) dr=d;
                if(s==WHITE && dw==99) dw=d;
            }
        }
        frontier=std::move(nxt);
    }
    Side nw=dw<=dr?RED:WHITE;
    if(nw!=g.makhnoSide){ g.makhnoSide=nw; g.note(std::string("Makhno joins the ")+SIDE_NAME[nw]+"s"); }
}

struct StrategicMove {                                   // 10.2-10.5
    Game& g; Side side;
    std::function<void(const std::string&)> record;      // told of every move as it is made (the web page's record)
    int railMp=0,afsrMp=0,sibMp=0;
    int seaMp[5]{};
    std::array<bool,NU> moved{};
    bool goldMoved=false;
    StrategicMove(Game& g_,Side s):g(g_),side(s){}
    bool railOk(Uid u) const {
        int mp=g.manpower(u);
        if(side==RED) return railMp+mp<=9;
        int f=g.faction(u);
        if(f==F_AFSR) return afsrMp+mp<=2;
        if(f==F_SIBERIAN) return sibMp+mp<=2;
        return false;
    }
    std::vector<Hex> overFull() const {                  // what must be put right before the step ends (9.1)
        std::vector<Hex> v; for(Hex h:g.atOrder) if(!g.stackingOk(h,side,{},side==RED?g.grace[h]:0)) v.push_back(h);
        return v;
    }
    HexSet reach(Uid u,int mode) const {                 // with the cities that have room only once others have left (9.1)
        std::array<bool,NU> stays; for(Uid x=0;x<NU;++x) stays[x]=moved[x] || !isType(x,INF_CAV);
        return g.stratReach(u,mode,false,&stays);
    }
    bool go(Uid u,Hex dest,int mode){
        if(moved[u] || g.side(u)!=side || dest<0 || !(g.stratReach(u,mode)[std::size_t(dest)] || reach(u,mode)[std::size_t(dest)])) return false;
        int mp=g.manpower(u);
        if(mode==Game::RAIL || mode==Game::RIVERS){
            if(!railOk(u)) return false;
            if(side==RED) railMp+=mp; else if(g.faction(u)==F_AFSR) afsrMp+=mp; else sibMp+=mp;
        } else {
            int s=HEX[g.loc[u]].port;
            if(seaMp[s]+mp>4) return false;
            seaMp[s]+=mp;
        }
        g.moveUnit(u,dest);
        moved[u]=true;
        g.refreshControl();
        if(record) record(std::string(mode==Game::RAIL?"rail ":mode==Game::RIVERS?"river ":"sea ")+UNIT[u].id+" "+label(dest));
        return true;
    }
    bool rail(Uid u,Hex d){ return go(u,d,Game::RAIL); }
    bool river(Uid u,Hex d){ return go(u,d,Game::RIVERS); }
    bool sea(Uid u,Hex d){ return go(u,d,Game::SEAS); }
    bool byMode(Uid u,Hex d,int mode){ return go(u,d,mode); }
    bool gold(Hex dest){                                 // 20.6
        if(goldMoved || g.goldSide!=side) return false;
        bool ok=dest>=0 && g.stratReach(-1,Game::BOTH,true)[std::size_t(dest)];
        if(ok){ g.goldHex=dest; goldMoved=true; if(record) record("gold "+label(dest)); }
        return ok;
    }
};

inline void redTrainStep(Game& g,Players& players){     // 20.10
    if(g.turn_i==0) return;
    HexSet ez=g.enemyZoc(RED);
    auto bad=[&](Hex h){ for(Uid u:g.at[h]) if(g.side(u)==WHITE) return true; return ez[std::size_t(h)] && !g.negated(h,RED); };
    if(bad(MOSCOW) || g.controller(MOSCOW)!=RED) return;
    std::array<bool,NH> seen{}; seen[MOSCOW]=true;
    std::vector<Hex> q{MOSCOW};
    while(!q.empty()){
        Hex h=q.back(); q.pop_back();
        for(Hex n:railLinks(h)) if(!seen[n] && !bad(n) && !g.outOfBounds(n)){ seen[n]=true; q.push_back(n); }
    }
    std::vector<Hex> opts; for(Hex h=0;h<NH;++h) if(seen[h]) opts.push_back(h);
    Hex c=players[RED].redTrain(g,opts);
    if(c>=0 && seen[c]) g.redTrain=c;
}

// ======================================================================= logistics (12)
inline int rallyNumber(const Game& g,Uid u){
    static const Hex warsaw=byName("Warsaw");
    const auto& x=UNIT[u];
    Side side=g.side(u); int fac=g.faction(u);
    int n;
    if(side==RED){
        Hex rt=g.redTrain;
        if(rt>=0 && (g.loc[u]==rt || contains(neighbours(rt),g.loc[u])))
            if(!(g.poland==PL_WAR && g.controller(warsaw)==NO_SIDE && distance(g.loc[u],H1221)<=6)) return 6;
        n=2;
    } else if(fac==F_AIF) n=3;
    else if(fac==F_POLISH){
        if(g.poland==PL_NEUTRAL) n=1;
        else {
            n=2;
            bool reds=false; for(Uid r=0;r<NU;++r) if(g.onMap(r) && g.side(r)==RED && region(g.loc[r])==POLAND) reds=true;
            if(reds && (g.loc[u]==H1221 || contains(neighbours(g.loc[u]),H1221))) n=3;
        }
    } else n=g.withdrawal>=2?1:2;
    int mod=0;
    if(fac==F_AFSR && g.wrangel) mod-=1;
    if(g.evSemenov && fac==F_SIBERIAN && (x.type==INFANTRY || x.type==CAVALRY)) mod+=1;
    if(g.evCorruption && (fac==F_AFSR||fac==F_SIBERIAN||fac==F_NORTH||fac==F_NORTHWEST) && (x.type==INFANTRY || x.type==CAVALRY)) mod+=1;
    return n-mod;
}
void makePeace(Game& g,Players& players);

inline void logistics(Game& g,Players& players){         // 12.2
    for(Side side:{WHITE,RED}){
        Player& p=players[side];
        if(side==WHITE && g.nwPurgeDue){                 // 18.4
            for(Uid u=0;u<NU;++u) if(g.onMap(u) && UNIT[u].faction==F_NORTHWEST && region(g.loc[u])==BALTIC) g.moveUnit(u,P_GONE);
            g.nwPurgeDue=false;
        }
        if(side==WHITE) for(Uid u=0;u<NU;++u) if(g.raiding[u]){                // 20.4: "may remove the marker" when in normal supply
            g.raiding[u]=false; bool normal=g.inSupply(u); g.raiding[u]=true;
            if(normal && p.endRaid(g,u)) g.raiding[u]=false;
        }
        std::vector<std::pair<Uid,bool>> supplied;
        for(Uid u=0;u<NU;++u) if(g.onMap(u)){
            PolesAct poles(g,side==WHITE && UNIT[u].faction==F_POLISH);        // 15.1, 15.3: the White player's while neutral, too
            if(g.side(u)==side) supplied.push_back({u,g.inSupply(u)});
        }
        for(auto [u,ok]:supplied) if(!ok && g.onMap(u)){ g.disorder(u); g.note(std::string(UNIT[u].id)+" out of supply"); }   // 12.9
        if(side==WHITE && g.tsarAlive && g.withdrawal<2){
            std::vector<Uid> opts;
            for(auto [u,ok]:supplied) if(ok && g.onMap(u) && g.dis[u] && (g.faction(u)==F_AFSR || g.faction(u)==F_SIBERIAN) && UNIT[u].type==INFANTRY) opts.push_back(u);
            Uid pick=p.tsarRally(g,opts);
            if(pick>=0 && contains(opts,pick)) g.dis[pick]=false;
        }
        if(side==WHITE && g.poland==PL_WAR && !g.vistulaUsed){                 // 15.3
            bool near=false; for(Uid r=0;r<NU;++r) if(g.onMap(r) && g.side(r)==RED && distance(g.loc[r],H1221)<=3 && g.inSupply(r)) near=true;
            bool redIn=false; for(Uid o:g.at[H1221]) if(g.side(o)==RED) redIn=true;
            if(near && (g.controller(H1221)==NO_SIDE || g.controller(H1221)==WHITE) && !redIn && p.miracle(g)){
                g.vistulaUsed=true;
                g.note("the Miracle of the Vistula (15.3)");
                for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.faction(u)==F_POLISH && (g.loc[u]==H1221 || contains(neighbours(g.loc[u]),H1221))) g.dis[u]=false;
                std::vector<Uid> dead; for(Uid u=0;u<NU;++u) if(UNIT[u].faction==F_POLISH && UNIT[u].type==INFANTRY && g.loc[u]==P_ELIM && g.stackingOk1(H1221,WHITE,u)) dead.push_back(u);
                if(!dead.empty()){ Uid u=p.pickUnit(g,"miracle_army",dead); if(u>=0){ g.moveUnit(u,H1221); g.dis[u]=false; } }
                auto add=[&](const char* what,std::vector<Uid> free,int type,bool rail){       // "one White tank and armored train unit each"
                    std::vector<Hex> hexes;
                    for(Uid u:suppliedInfCav(g,WHITE,{F_POLISH})){ Hex l=g.loc[u]; if(region(l)==POLAND && (!rail || isRailHex(l)) && !hasType(g,l,type)) hexes.push_back(l); }
                    if(free.empty() || hexes.empty()) return;
                    Hex h=p.pickHex(g,what,sortedUnique(hexes));
                    if(h>=0) g.moveUnit(free[0],h);
                };
                add("miracle_tank",available(g,{"WTANK1","WTANK2"}),TANK,false);
                add("miracle_train",available(g,{"WAT1","WAT2","WAT3","WAT4","WAT5"}),ARMORED_TRAIN,true);
            }
        }
        for(auto [u,ok]:supplied){
            if(!g.onMap(u) || !g.dis[u] || UNIT[u].steps!=2) continue;
            if(!ok && UNIT[u].type!=PARTISAN) continue;
            if(g.raiding[u]) continue;
            if(d6(g)<=rallyNumber(g,u)) g.dis[u]=false;
        }
        std::vector<Uid> gars;
        for(Uid u=0;u<NU;++u) if(g.onMap(u) && (g.side(u)==side || (side==WHITE && UNIT[u].faction==F_POLISH)) && UNIT[u].type==GARRISON && UNIT[u].faction!=F_NATIONALIST) gars.push_back(u);
        for(Uid u:p.removeGarrisons(g,side,gars)) if(contains(gars,u)) g.moveUnit(u,P_BOX);
        if(side==RED && g.poland==PL_WAR && g.peaceTried!=g.turn_i && p.tryPeace(g)){
            bool redsBaltic=false; for(Uid r=0;r<NU;++r) if(g.onMap(r) && g.side(r)==RED && region(g.loc[r])==BALTIC) redsBaltic=true;
            bool polesOut=false;
            for(Uid x=0;x<NU;++x) if(g.onMap(x) && g.faction(x)==F_POLISH && region(g.loc[x])!=POLAND && region(g.loc[x])!=BALTIC && g.inSupply(x)){ polesOut=true; break; }
            if(!redsBaltic && !polesOut){
                g.peaceTried=g.turn_i;
                if(d6(g)<=3) makePeace(g,players);
            }
        }
    }
    g.refreshControl();
}
inline void makePeace(Game& g,Players& players){         // 15.5
    g.poland=PL_PEACE;
    for(Uid u=0;u<NU;++u) if(UNIT[u].faction==F_POLISH) g.moveUnit(u,P_GONE);
    std::vector<Uid> armies,west;
    for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==RED && isType(u,INF_CAV) && UNIT[u].size==5) armies.push_back(u);
    for(Uid u:armies){ int f=front(g.loc[u]); if(f==WEST_FRONT || f==SOUTHWEST_FRONT) west.push_back(u); }
    Uid pick=players[RED].pickUnit(g,"peace_army",west.empty()?armies:west);
    if(pick>=0) g.moveUnit(pick,P_GONE);
    g.note("peace with Poland");
}
inline int distanceToPoland(Hex h){
    static const auto t=[]{ std::array<std::int16_t,NH> d; for(Hex x=0;x<NH;++x){ int m=1000; for(Hex p=0;p<NH;++p) if(HEX[p].region==POLAND) m=std::min(m,distance(x,p)); d[x]=std::int16_t(m); } return d; }();
    return t[h];
}
inline void polandCheck(Game& g){                        // 15.2
    if(g.poland!=PL_NEUTRAL || !g.afterB()) return;
    int redsBaltic=0;
    for(Uid r=0;r<NU;++r) if(g.onMap(r) && g.side(r)==RED && UNIT[r].type!=PARTISAN && region(g.loc[r])==BALTIC) ++redsBaltic;
    bool redBalticCity=false;
    for(Hex h=0;h<NH;++h) if(HEX[h].region==BALTIC && HEX[h].city && g.controller(h)==RED) redBalticCity=true;
    int near=0;
    for(Uid r=0;r<NU;++r) if(g.onMap(r) && g.side(r)==RED && isType(r,INF_CAV) && distanceToPoland(g.loc[r])<=5 && g.inSupply(r)) near+=g.manpower(r);
    if(redsBaltic>=2 || redBalticCity || near<4 || (g.withdrawal>=2 && g.initiative==WHITE)){ g.poland=PL_WAR; g.note("Poland enters the war"); }
}
inline void polandConquest(Game& g){                     // 15.4
    if(g.poland==PL_WAR && g.controller(H1221)==RED){
        g.poland=PL_CONQUERED;
        for(Uid u=0;u<NU;++u) if(UNIT[u].faction==F_POLISH) g.moveUnit(u,P_GONE);
        g.note("Poland conquered");
    }
}

// ======================================================================= action phase (7)
inline void startActionPhase(Game& g,Players& players){
    std::vector<int> redAuto{C_FIELD_STAFF},freeFronts;
    for(int b=1;b<=6;++b){ if(g.leaders[b]>=0) redAuto.push_back(b); else freeFronts.push_back(b); }
    std::vector<int> pick=players[RED].redChits(g,freeFronts),reds=redAuto,picked;
    for(int f:pick) if(contains(freeFronts,f) && int(picked.size())<2){ reds.push_back(f); picked.push_back(f); }
    std::string shown; for(int c:reds) shown+=(shown.empty()?"":", ")+std::string(BOX_NAME[c]);
    g.note("Red's chits this turn (7.7): "+shown);       // "must be revealed to the White player"
    std::vector<int> whites=activeWhiteChits(g);
    Side ini=g.initiative;
    const std::vector<int>& mine=ini==RED?reds:whites;
    const std::vector<int>& theirs=ini==RED?whites:reds;
    int first=players[ini].firstChit(g,ini,mine);
    if(!contains(mine,first)) first=mine[0];
    std::vector<int> chosen{first};
    if(g.optionalRules && g.turn_i==0 && ini==WHITE){    // 21.2: the Whites get the first two action phases of turn 1
        std::vector<int> others; for(int c:mine) if(c!=first) others.push_back(c);
        if(!others.empty()){ int second=players[ini].firstChit(g,ini,others); chosen.push_back(contains(others,second)?second:others[0]); }
    }
    std::vector<int> pool;
    for(int c:mine) if(!contains(chosen,c)) pool.push_back(c);
    for(int c:theirs) pool.push_back(c);
    pool.push_back(C_LOGISTICS);
    g.rng.shuffle(pool);
    auto& ap=g.ap;
    ap.on=true; ap.next=0;
    ap.order=chosen; ap.known=chosen.size(); ap.order.insert(ap.order.end(),pool.begin(),pool.end());
    ap.activated.clear(); ap.setAside.clear();
}
inline void afterActivation(Game& g,int chit){
    if(chit==C_POLISH) polandConquest(g);
    g.refreshControl();
}
// The chits from where the phase stands to its end. A player's activate() may copy the game and play
// on in the copy (the look-ahead): the copy then goes on from here too.
inline void runActionPhase(Game& g,Players& players){
    auto& ap=g.ap;
    while(ap.next<ap.order.size()){
        if(g.winner) return;
        int chit=ap.order[ap.next++];
        if(contains(ap.setAside,chit)) continue;
        if(chit==C_LOGISTICS){ logistics(g,players); continue; }
        if(chit==C_FIELD_STAFF){
            std::vector<int> options; for(int f=1;f<=6;++f) if(!contains(ap.activated,f)) options.push_back(f);
            int f=players[RED].fieldStaff(g,options);
            if(!contains(options,f)) continue;
            ap.setAside.push_back(f);
            chit=f;
        }
        if(isFront(chit)){ if(contains(ap.activated,chit)) continue; ap.activated.push_back(chit); }
        if(chit==C_POLISH) polandCheck(g);
        Activation act(g,chit,players,ap.activated);
        players[act.side].activate(g,act);
        act.end();
        afterActivation(g,chit);
    }
    g.done.fill(false);                                  // 5.1 V.D
    g.used.fill(false);
    ap.on=false;
}
inline void actionPhase(Game& g,Players& players){ startActionPhase(g,players); runActionPhase(g,players); }

// ======================================================================= strategic turn (5.2)
inline void victoryCheck(Game& g,bool final=false){      // 4.2-4.5, 15.4
    bool allCities=true,allRes=true;
    for(Hex h=0;h<NH;++h){
        if(HEX[h].city && HEX[h].region!=POLAND && HEX[h].region!=BALTIC && g.controller(h)!=RED) allCities=false;
        if(isResource(h) && g.controller(h)!=RED) allRes=false;
    }
    allRes=allRes && g.poland==PL_CONQUERED;
    if(g.poland==PL_CONQUERED){
        int mp=0; for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==RED && region(g.loc[u])==POLAND) mp+=g.manpower(u);
        if(mp<4){ g.winner=WHITE; return; }
    }
    if(allCities || allRes){ g.winner=RED; return; }
    bool moscow=g.controller(MOSCOW)==RED;
    int otherRes=0; for(Hex h=0;h<NH;++h) if(g.countsAsResource(h) && h!=MOSCOW && g.controller(h)==RED) ++otherRes;
    if(!(moscow && otherRes>=2)){ g.winner=WHITE; return; }
    if(final) g.winner=g.scenario==S_1918_19?(g.withdrawal>=2?RED:WHITE):WHITE;
}
inline void alliedWithdrawal(Game& g){                   // 18.1-18.5
    int need=withdrawalNumber(g.turn_i);
    if(!need || g.withdrawal>=2 || g.resources(WHITE)>=need) return;
    ++g.withdrawal;
    if(g.withdrawal==1){
        for(const char* n:{"AODES","WCZ1","WCZ2"}) g.moveUnit(unitOf(n),P_GONE);
        g.note("Minor Allied Withdrawal");
    } else {
        for(Uid u=0;u<NU;++u){
            const auto& x=UNIT[u];
            if(x.faction==F_AIF || (x.side==WHITE && (x.type==AIRCRAFT || x.type==TANK || x.type==NAVAL_FLOTILLA))) g.moveUnit(u,P_GONE);
        }
        g.nwPurgeDue=true;
        g.note("Major Allied Withdrawal");
        g.takeSeas();
        if(g.scenario==S_1918_19){ victoryCheck(g); if(!g.winner) g.winner=RED; }    // 18.5
    }
}
inline void turnB(Game& g){                              // 13.2
    for(Hex h=0;h<NH;++h) if(HEX[h].west && isRedCityMap(h) && g.at[h].empty()) g.control[h]=RED;
    for(const char* n:{"Reval","Batum","Sevastopol"}) g.control[byName(n)]=WHITE;
}
inline bool traces(const Game&,Hex h,const HexSet& net,const HexSet& blocked){   // 12.4
    if(net[std::size_t(h)]) return true;
    for(Hex n:neighbours(h)) if(net[std::size_t(n)] && !blocked[std::size_t(n)] && waterSide(h,n)!=WATER_SEA) return true;
    return false;
}
inline std::vector<Hex> reinforcementHexes(Game& g,Uid u){                    // 14.1
    const auto& x=UNIT[u];
    Side side=x.faction!=F_MAKHNO?Side(x.side):g.makhnoSide;
    int fac=x.faction;
    if(x.type==NAVAL_FLOTILLA) return {P_AVAIL};
    PolesAct poles(g,fac==F_POLISH);
    std::vector<Hex> cand;
    if(x.krug){ for(Hex h=0;h<NH;++h) if(HEX[h].krug==x.krug) cand.push_back(h); }
    else if(side==RED){
        HexSet blocked=g.supplyBlocked(RED),net=g.supplyNet(F_RED,blocked,MOSCOW);           // "that can trace supply to Moscow"
        for(Hex h=0;h<NH;++h) if(HEX[h].city && g.controller(h)==RED && traces(g,h,net,blocked)) cand.push_back(h);
    }
    else if(fac==F_POLISH){                              // "at Warsaw or any city in Poland in supply to Warsaw"
        HexSet blocked=g.supplyBlocked(WHITE),net=g.supplyNet(F_POLISH,blocked);
        for(Hex h=0;h<NH;++h) if(HEX[h].region==POLAND && HEX[h].city && (h==H1221 || traces(g,h,net,blocked))) cand.push_back(h);
    }
    else {
        int src=-1;
        switch(fac){ case F_AFSR: src=F_AFSR; break; case F_NORTH: src=F_NORTH; break; case F_SIBERIAN: src=F_SIBERIAN; break;
                     case F_NORTHWEST: case F_ESTONIA: case F_FREIKORPS: src=F_NORTHWEST; break; case F_ISLAMIC: src=F_ISLAMIC; break; case F_AIF: src=F_AIF; break; }
        if(src<0){ for(Hex h=0;h<NH;++h) if(HEX[h].city && g.controller(h)==WHITE) cand.push_back(h); }
        else {
            HexSet blocked=g.supplyBlocked(WHITE),net=g.supplyNet(src,blocked);
            for(Hex h=0;h<NH;++h) if(HEX[h].city && g.controller(h)==WHITE && !g.isRedCity(h) && traces(g,h,net,blocked)) cand.push_back(h);
            if(src==F_AFSR){ std::vector<Hex> c2; for(Hex h:cand) if(h!=H2525) c2.push_back(h); if(!c2.empty()) cand=c2; }
        }
    }
    std::vector<Hex> out;
    for(Hex h:cand){
        bool enemy=false; for(Uid o:g.at[h]) if(g.side(o)==other(side)) enemy=true;
        if(enemy || g.controller(h)==other(side)) continue;
        if(!g.mayEnter(u,h) || !g.stackingOk1(h,side,u)) continue;
        out.push_back(h);
    }
    return out;
}
inline void reinforcements(Game& g,Players& players){    // 14.1
    static const char letters[]="ABCDEFG";
    char now=g.turn()[0];
    const char* at=std::strchr(letters,now);
    char nxt=at && at[1]?at[1]:0;
    for(Side side:{WHITE,RED}){
        std::vector<Uid> due;
        for(Uid u=0;u<NU;++u) if(g.arriveTurn[u]==now && g.loc[u]==P_REINF && (UNIT[u].side==side || (UNIT[u].side==NEUTRAL && side==WHITE))) due.push_back(u);
        for(Uid u:due){
            PolesAct poles(g,UNIT[u].faction==F_POLISH);
            Hex want=g.arriveHex[u];
            if(UNIT[u].type==NAVAL_FLOTILLA){ g.moveUnit(u,P_AVAIL); continue; }
            std::vector<Hex> hexes;
            if(want>=0){
                bool foreign=false; for(Uid o:g.at[want]) if(g.side(o)!=g.side(u)) foreign=true;
                if(g.stackingOk1(want,g.side(u),u) && !foreign) hexes={want};
            } else hexes=reinforcementHexes(g,u);
            Hex h=hexes.empty()?Hex(-1):players[side].reinforce(g,u,hexes);
            if(h!=-1 && contains(hexes,h)){ g.moveUnit(u,h); g.dis[u]=false; }
            else if(nxt) g.arriveTurn[u]=nxt;                // 14.1: next strategic turn
        }
    }
}
inline void replacements(Game& g,Players& players){      // 14.2-14.5
    for(Side side:{WHITE,RED}){
        std::vector<Uid> dead;
        for(Uid u=0;u<NU;++u) if(g.loc[u]==P_ELIM && UNIT[u].side==side && !UNIT[u].no_replace && isType(u,INF_CAV) && std::string_view(UNIT[u].setup)!="optional") dead.push_back(u);
        std::vector<Uid> picks;
        auto of=[&](int f){ std::vector<Uid> v; for(Uid u:dead) if(g.faction(u)==f) v.push_back(u); return v; };
        if(side==WHITE){
            for(int fac:{F_AFSR,F_SIBERIAN}) if(g.withdrawal<2){ auto p=players[side].replacements(g,side,of(fac),1); picks.insert(picks.end(),p.begin(),p.end()); }
            auto p=players[side].replacements(g,side,of(F_POLISH),1); picks.insert(picks.end(),p.begin(),p.end());
            bool free=true; for(Uid o:g.at[H1920]) if(g.side(o)!=WHITE) free=false;            // 17.2: it may stand with White units
            if(g.loc[NUKR]==P_BOX && g.controller(H1920)!=RED && free){ g.moveUnit(NUKR,H1920); g.note("the Ukrainian garrison is back in Kiev (14.3)"); }
        } else {
            HexSet blocked=g.supplyBlocked(RED),net=g.supplyNet(F_RED,blocked,MOSCOW);
            auto ok=[&](Hex h){ return traces(g,h,net,blocked); };
            int n=g.controller(MOSCOW)==RED?1:0;
            for(Hex h:{H1611,H2315}) if(g.controller(h)==RED && ok(h)) ++n;
            int others=0;
            for(Hex h=0;h<NH;++h) if(g.countsAsResource(h) && h!=MOSCOW && h!=H1611 && h!=H2315 && g.controller(h)==RED && ok(h)) ++others;
            if(g.goldSide==RED && ok(g.goldHex)) ++others;
            n+=others/3;
            picks=players[side].replacements(g,side,dead,n);
        }
        for(Uid u:picks){
            PolesAct poles(g,UNIT[u].faction==F_POLISH);
            auto hexes=reinforcementHexes(g,u);
            Hex h=hexes.empty()?Hex(-1):players[side].reinforce(g,u,hexes);
            if(h!=-1 && contains(hexes,h)){ g.moveUnit(u,h); g.dis[u]=true; }  // back on the disordered side
        }
    }
    if(!g.makhnoReplaced && g.loc[MAKHNO]==P_BOX){       // 14.5: whichever side he died on; the next Makhno phase decides where he goes
        std::vector<Hex> c; for(Hex h=0;h<NH;++h) if(Game::makhnoDistance(h)<=1 && isLand(h) && g.at[h].empty()) c.push_back(h);
        Hex h=players[RED].pickHex(g,"makhno_hex",c);
        if(h>=0){ g.makhnoSide=RED; g.moveUnit(MAKHNO,h); g.dis[MAKHNO]=true; g.makhnoReplaced=true; g.note("Makhno is back at "+label(h)+" (14.5)"); }
    }
}
inline void strategicTurn(Game& g,Players& players){
    victoryCheck(g);
    if(g.winner) return;
    if(std::string_view(g.turn())=="B") turnB(g);
    alliedWithdrawal(g);
    if(g.winner) return;
    reinforcements(g,players);
    if(!(g.optionalRules && std::string_view(g.turn())=="A")) replacements(g,players);      // 21.3: none on turn A
    if(scenarioEnd(g.scenario)==g.turn_i) victoryCheck(g,true);
}
inline void winterCheck(Game& g){                        // 19.2
    if(g.winter()) for(Uid u=0;u<NU;++u) if(g.onMap(u) && UNIT[u].type==RIVER_FLOTILLA) g.moveUnit(u,P_WINTER);
    if(marchApril(g.turn_i)) for(Uid u=0;u<NU;++u) if(g.onMap(u) && HEX[g.loc[u]].terrain==LAKE) g.eliminate(u);
    g.refreshControl();
}
inline void operationalTurn(Game& g,Players& players){   // 5.1
    initiative(g);
    randomEvents(g,players);
    makhnoAllegiance(g);
    if(g.turn_i!=0){
        for(Side side:{other(g.initiative),g.initiative}){ StrategicMove sm(g,side); players[side].strategic(g,side,sm); enforceStacking(g,side,players); }
        redTrainStep(g,players);
    }
    actionPhase(g,players);
    if(scenarioEnd(g.scenario)==g.turn_i) victoryCheck(g,true);
}
inline void advanceTurn(Game& g){                       // the end of playTurn: on to the next turn
    if(!g.winner){
        if(g.turn_i+1>=NTURNS) victoryCheck(g,true);
        else {
            ++g.turn_i;
            winterCheck(g);
            if(g.redTrain<0 && !isStrategicTurn(g.turn_i)) g.redTrain=g.controller(MOSCOW)==RED?MOSCOW:Hex(-1);   // 20.10
        }
    }
}
inline void playTurn(Game& g,Players& players){
    if(!isStrategicTurn(g.turn_i)) operationalTurn(g,players); else strategicTurn(g,players);
    advanceTurn(g);
}
// A game that stopped in the middle of an action phase (a copy made during an activation, after the
// activation itself was played and ended): finish the phase and the turn, then play on until the turn
// `last` (or the end).
inline void continueGame(Game& g,Players& players,int last=NTURNS){
    if(g.ap.on){
        runActionPhase(g,players);
        if(scenarioEnd(g.scenario)==g.turn_i) victoryCheck(g,true);
        advanceTurn(g);
    }
    while(!g.winner && g.turn_i<=last) playTurn(g,players);
}
inline Side playGame(Game& g,Players& players,int maxTurns=-1){
    for(int n=0;!g.winner && (maxTurns<0 || n<maxTurns);++n) playTurn(g,players);
    return g.winner;
}

}
