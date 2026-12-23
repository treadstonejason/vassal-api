// The Reds! rules engine in C++: reds_game.py, function for function, with the same orders of
// iteration, so that a game played here is the same game as in Python, move for move (check.py).
// Section numbers are the rulebook's; RULES_SPEC.md "Rulings" lists where the rulebook leaves room.
#pragma once
#include <algorithm>
#include <cstdio>
#include <functional>
#include <queue>
#include <string>
#include "board.hpp"
#include "pyrandom.hpp"

namespace reds {

// ------------------------------------------------------------------ turn track (5.0)
inline constexpr const char* TURNS[]={"1","A","2","3","4","B","5","6","7","C","8","9","10","D","11","12",
                                  "13","E","14","15","16","F","17","18","19","G","20","21","22","23","24"};
constexpr int NTURNS=31;
constexpr int turnIndex(std::string_view t){ for(int i=0;i<NTURNS;++i) if(std::string_view(TURNS[i])==t) return i; return -1; }
inline const int B_INDEX=turnIndex("B");
inline bool isStrategicTurn(int i){ return TURNS[i][0]>='A' && TURNS[i][0]<='G'; }
inline bool winterTurn(int i){ std::string_view t=TURNS[i]; return t=="4"||t=="5"||t=="13"||t=="14"||t=="22"||t=="23"; }
inline bool marchApril(int i){ std::string_view t=TURNS[i]; return t=="6"||t=="15"||t=="24"; }
inline int withdrawalNumber(int i){ switch(TURNS[i][0]){ case 'C': return 3; case 'D': return 4; case 'E': return 5; case 'F': return 6; case 'G': return 7; } return 0; }
enum Scenario { S_1918_21,S_1918_19 };
inline int scenarioEnd(int s){ return turnIndex(s==S_1918_19?"E":"24"); }

// ------------------------------------------------------------------ combat (11.3, CRT)
inline const char* const COLUMNS[6]={"1-3","1-2","1-1","2-1","3-1","4-1"};
constexpr int CRT_LO[9]={-99,-6,-3,0,1,4,7,10,13},CRT_HI[9]={-7,-4,-1,0,3,6,9,12,99};
enum Result : std::int8_t { R_AR,R_a,R_ad,R_adR,R_dR,R_aDR,R_DR };
inline const char* const RESULT_NAME[7]={"AR","a","ad","adR","dR","aDR","DR"};
constexpr Result CRT[9][6]={
    {R_AR,R_AR,R_AR,R_AR,R_AR,R_a},{R_AR,R_AR,R_AR,R_AR,R_a,R_ad},{R_AR,R_AR,R_AR,R_a,R_ad,R_adR},
    {R_AR,R_AR,R_a,R_ad,R_adR,R_dR},{R_AR,R_a,R_ad,R_adR,R_dR,R_aDR},{R_a,R_ad,R_adR,R_dR,R_aDR,R_DR},
    {R_ad,R_adR,R_dR,R_aDR,R_DR,R_DR},{R_adR,R_dR,R_aDR,R_DR,R_DR,R_DR},{R_dR,R_aDR,R_DR,R_DR,R_DR,R_DR}};
// what a result has in it: 'a', 'A', 'd', 'D', ends in R, starts with A
inline bool hasa(Result r){ return r==R_a||r==R_ad||r==R_adR||r==R_aDR; }
inline bool hasA(Result r){ return r==R_AR; }
inline bool hasd(Result r){ return r==R_ad||r==R_adR||r==R_dR; }
inline bool hasD(Result r){ return r==R_aDR||r==R_DR; }
inline bool endsR(Result r){ return r==R_AR||r==R_adR||r==R_dR||r==R_aDR||r==R_DR; }
inline bool startsA(Result r){ return r==R_AR; }
inline int crtRow(int diff){ for(int i=0;i<9;++i) if(CRT_LO[i]<=diff && diff<=CRT_HI[i]) return i; return 8; }

constexpr int STACK_LIMIT=6,STACK_LIMIT_LEADER=9;
enum Poland : std::int8_t { PL_NEUTRAL,PL_WAR,PL_CONQUERED,PL_PEACE };
inline const int WHITE_CONTROL_AT_START[]={1403,1605,2924,3212,3408,5315,5320,5421};

// FACTION_SOURCES (12.8): the supply kinds a faction draws on (bits of SupplyKind)
constexpr unsigned sup(int k){ return 1u<<k; }
inline unsigned factionSources(int f){
    switch(f){
    case F_AFSR: return sup(SUP_AFSR); case F_SIBERIAN: return sup(SUP_SIBERIAN); case F_NORTH: return sup(SUP_NORTH);
    case F_ISLAMIC: return sup(SUP_ISLAMIC); case F_NORTHWEST: case F_ESTONIA: case F_FREIKORPS: return sup(SUP_NORTHWEST);
    case F_POLISH: return sup(SUP_POLISH); case F_AIF: return sup(SUP_AFSR)|sup(SUP_SIBERIAN)|sup(SUP_NORTH)|sup(SUP_ISLAMIC);
    case F_RED: return sup(SUP_RED);
    }
    return 0;
}
inline const int WHITE_SUPPLY_FACTIONS[]={F_AFSR,F_SIBERIAN,F_NORTH,F_ISLAMIC,F_NORTHWEST,F_ESTONIA,F_FREIKORPS,F_POLISH,F_AIF};

struct Stack {                                           // the units in a hex, in the order they came
    std::uint8_t n=0;
    Uid u[22];
    const Uid* begin() const { return u; }
    const Uid* end() const { return u+n; }
    bool empty() const { return n==0; }
    void add(Uid x){ if(n>=22) throw std::runtime_error("too many units in a hex"); u[n++]=x; }
    void remove(Uid x){ for(int i=0;i<n;++i) if(u[i]==x){ for(int j=i+1;j<n;++j) u[j-1]=u[j]; --n; return; } }
};

struct Game;
struct Nets {                                            // supply_nets(): {faction: (net, blocked)}, filled when asked
    const Game* g=nullptr;
    Side side=NO_SIDE;
    HexSet blocked;
    unsigned allowed=0;                                  // the factions supply_nets() has for this side
    const HexSet* of(int f) const;
};

struct Plan {                                            // combat_plan()
    std::vector<Uid> attackers,defenders;
    Hex target=-1; Side side=NO_SIDE;
    Uid air[2]{-1,-1},naval[2]{-1,-1};                   // by (attacker, defender)
};
struct Resolved { Result result; int column,att,def,diff; };

struct RetreatEnd { Hex end; Hex path[3]; int extra; bool dies; };
using RetreatEnds=std::vector<RetreatEnd>;               // in the order the Python dict has them

struct Reach {                                           // op_reach(): {hex: path}, in insertion order
    struct Step { Hex h; std::int16_t len; std::int32_t from; };   // paths as links back; the hexes only when asked for
    std::vector<Hex> order;
    std::vector<std::int32_t> last;                      // the last step of the path to order[i]
    std::vector<Step> steps;
    std::array<std::int16_t,NH> pos;
    Reach(){ pos.fill(-1); }
    bool has(Hex h) const { return pos[h]>=0; }
    int lengthTo(Hex h) const { return steps[std::size_t(last[std::size_t(pos[h])])].len; }
    std::vector<Hex> pathOf(Hex h) const {
        std::int32_t k=last[std::size_t(pos[h])]; std::vector<Hex> p(static_cast<std::size_t>(steps[std::size_t(k)].len));
        for(std::size_t i=p.size();i-->0;k=steps[std::size_t(k)].from) p[i]=steps[std::size_t(k)].h;
        return p;
    }
    void put(Hex h,std::int32_t step){
        if(pos[h]<0){ pos[h]=std::int16_t(order.size()); order.push_back(h); last.push_back(step); }
        else last[std::size_t(pos[h])]=step;
    }
    void start(Hex h){ steps.push_back({h,1,-1}); put(h,0); }
};

struct ActionPhase {                                     // where an action phase stands (7), so a copy can go on from there
    bool on=false;
    std::vector<int> order;                              // the chits in the order they come
    std::size_t next=0;
    std::vector<int> activated,setAside;
    std::size_t known=1;                                 // the first chits that were chosen, not drawn: everybody knows them
};

struct Game {
    PyRandom rng;
    ActionPhase ap;
    int scenario=S_1918_21;
    int turn_i=0;
    Side initiative=WHITE;                               // 6.1: White on turn 1
    // unit state
    std::array<Hex,NU> loc{};
    std::array<bool,NU> dis{},done{},raiding{},used{},leftBaltic{};
    std::array<char,NU> arriveTurn{};                    // 0: not a reinforcement; '-': '' (optional)
    std::array<Hex,NU> arriveHex{};                      // -1: ''
    Side makhnoSide=WHITE;
    // board
    std::array<std::int8_t,NH> control{};                // city hex (and 5421) -> RED / WHITE; 0 neutral
    std::array<bool,NH> redTerror{};
    std::array<Side,5> sea{NO_SIDE,WHITE,WHITE,WHITE,WHITE};
    Hex goldHex=GOLD_START; Side goldSide=RED;
    Hex redTrain=RED_TRAIN_START;                        // -1 while off the map (20.10)
    bool redVerdun=true;
    std::array<Uid,8> leaders;                           // box -> leader, -1 empty
    int redTerrorLeft=6;
    bool makhnoReplaced=false,vistulaUsed=false;
    int peaceTried=-1;                                   // turn index of the last peace attempt
    bool nwPurgeDue=false;
    Side winner=NO_SIDE;
    std::vector<std::string> log;                        // kept only when keepLog; logN counts always
    int logN=0; bool keepLog=true;
    std::vector<std::string>* trace=nullptr;             // for check.py: every unit put somewhere
    // political state
    bool tsarAlive=false,wrangel=false;
    int withdrawal=0;                                    // 0 none, 1 minor, 2 major (18)
    int poland=PL_NEUTRAL;
    bool freikorps=false;
    bool evAif=false,evCorruption=false,evSemenov=false; // this turn's events
    bool mkAmphib=false,mkCavalryRaid=false;             // the markers of White event 5, while White holds them (20.2, 20.4)
    std::array<bool,NU> fellBack{};                      // retreated in the combat step going on (11.6.8)
    std::array<std::int8_t,NH> grace{};                  // manpower a stack may keep since its front lost its leader (9.7)
    bool polesAct=false;                                 // neutral Poles moving, fighting or supplied by the White player (15.1): see PolesAct
    bool optionalUnits=false;                            // the module author's extra counters: not in the rulebook
    bool optionalRules=true;                             // 21.1-21.4, all four together
    int tsarDie=0;                                       // 3.3: what was rolled for the Tsar
    // Remembered answers (ZOC, blocked hexes, supply networks), good while the board is as it was when
    // they were worked out: every answer is checked against an exact copy of what it depends on.
    struct Stamp {
        std::array<Hex,NU> loc; std::array<std::int8_t,NH> control; std::array<Side,5> sea;
        std::array<bool,NU> raiding; std::array<bool,NH> terror;
        int turn,withdrawal,poland; Side makhno; bool freikorps,poles;
        bool operator==(const Stamp&) const=default;
    };
    struct Memory {
        bool ok=false; Stamp at;
        unsigned zocHave=0,blockedHave=0; std::array<HexSet,4> zoc,blocked;
        std::array<unsigned,4> netHave{}; std::array<std::array<HexSet,FACTIONS>,4> net;
        bool freeHave=false; HexSet freeBlocked,freeNet;                   // for the unit no enemy ZOC stops (8.3)
    };
    mutable Memory memo;
    void remember() const {
        const Stamp& a=memo.at;                          // compared where it stands; copied only when something changed
        if(memo.ok && a.turn==turn_i && a.withdrawal==withdrawal && a.poland==poland && a.makhno==makhnoSide && a.freikorps==freikorps && a.poles==polesAct
           && a.sea==sea && same(a.loc,loc) && same(a.raiding,raiding) && same(a.control,control) && same(a.terror,redTerror)) return;
        memo.ok=true; memo.at={loc,control,sea,raiding,redTerror,turn_i,withdrawal,poland,makhnoSide,freikorps,polesAct}; memo.zocHave=memo.blockedHave=0; memo.netHave.fill(0); memo.freeHave=false;
    }
    const HexSet& zocOf(Side s) const {
        remember();
        if(!(memo.zocHave&(1u<<s))){ memo.zoc[s]=zoc(s); memo.zocHave|=1u<<s; }
        return memo.zoc[s];
    }
    const HexSet& blockedOf(Side s) const {
        remember();
        if(!(memo.blockedHave&(1u<<s))){ memo.blocked[s]=supplyBlocked(s,enemyZoc(s)); memo.blockedHave|=1u<<s; }
        return memo.blocked[s];
    }
    const HexSet& netOf(int f,Side s) const {            // supply_net(f, supply_blocked(s))
        remember();
        if(!(memo.netHave[s]&(1u<<f))){ memo.net[s][std::size_t(f)]=supplyNet(f,blockedOf(s)); memo.netHave[s]|=1u<<f; }
        return memo.net[s][std::size_t(f)];
    }
    struct Lines { const HexSet *net,*blocked; };        // a unit's supply network, good while the board stands still
    Lines linesOf(Uid u) const {
        Side s=side(u);
        if(ownZone(u)){                                  // 8.3 "for all purposes": the 1st Konarmiia's supply too (8.7)
            remember();
            if(!memo.freeHave){ memo.freeBlocked=supplyBlocked(s,HexSet{}); memo.freeNet=supplyNet(F_RED,memo.freeBlocked); memo.freeHave=true; }
            return {&memo.freeNet,&memo.freeBlocked};
        }
        const HexSet& n=netOf(supplyFaction(u),s); return {&n,&blockedOf(s)};
    }

    // index of the units by hex: at[h], and the hexes in the order the Python dict has its keys
    std::array<Stack,NH> at;
    std::array<bool,NH> inAt{};
    std::vector<Hex> atOrder;

    explicit Game(std::uint64_t seed,int scenario_=S_1918_21,int tsarRoll=0,bool optional=false,bool rules21=true)
        :rng(seed),scenario(scenario_),optionalUnits(optional),optionalRules(rules21){
        leaders.fill(-1);
        setup(tsarRoll);
    }

    // ------------------------------------------------------------------ set-up (3)
    void setup(int tsarRoll){
        for(Uid u=0;u<NU;++u){
            std::string_view s=UNIT[u].setup;
            bool digits=!s.empty() && std::all_of(s.begin(),s.end(),[](char c){return c>='0'&&c<='9';});
            arriveTurn[u]=0; arriveHex[u]=-1;
            if(UNIT[u].optional && !optionalUnits) loc[u]=P_OFF;
            else if(digits) loc[u]=hexOf(std::atoi(std::string(s).c_str()));
            else if(s=="box") loc[u]=P_BOX;
            else if(s=="pool") loc[u]=P_POOL;
            else if(s=="start") loc[u]=P_AVAIL;          // White Sea flotilla: available (3.1)
            else if(s=="optional"){ loc[u]=P_REINF; arriveTurn[u]='-'; }
            else { loc[u]=P_REINF; arriveTurn[u]=s[0]; if(s.size()>1) arriveHex[u]=hexOf(std::atoi(std::string(s.substr(1)).c_str())); }
            dis[u]=UNIT[u].dis_start;
            if(optionalRules && UNIT[u].faction==F_AFSR && UNIT[u].type==INFANTRY && loc[u]>=0) dis[u]=false;   // 21.1
        }
        index();
        tsarDie=tsarRoll?tsarRoll:rng.randint(1,6);
        tsarAlive=tsarDie==1;                            // 3.3
        if(optionalRules){                               // (games begun before 21 was in replay without these lines)
            note("The fate of the Tsar: rolled "+std::to_string(tsarDie)+(tsarAlive?" - the Whites have rescued him; he helps them rally (12.12)":" - the Reds have executed him"));
            note("Optional rules 21.1-21.4 are in play");
        }
        for(Hex h=0;h<NH;++h){
            const auto& v=HEX[h];
            if(!v.city && h!=H5421) continue;
            Side occ=occupantSide(h);
            if(occ) control[h]=occ;
            else if(std::find(std::begin(WHITE_CONTROL_AT_START),std::end(WHITE_CONTROL_AT_START),v.label)!=std::end(WHITE_CONTROL_AT_START)) control[h]=WHITE;
            else if(isRedCityMap(h) && v.region==RUSSIA && !v.west) control[h]=RED;
            else if(v.region==RUSSIA && !v.west && !v.makhno) control[h]=RED;
        }
    }
    void index(){
        for(auto& s:at) s.n=0;
        inAt.fill(false); atOrder.clear();
        for(Uid u=0;u<NU;++u) if(loc[u]>=0) atAdd(loc[u],u);
    }
    void atAdd(Hex h,Uid u){ if(!inAt[h]){ inAt[h]=true; atOrder.push_back(h); } at[h].add(u); }

    void note(const std::string& text){
        ++logN;
        if(keepLog) log.push_back("["+std::string(TURNS[turn_i])+"] "+text);
        if(trace) trace->push_back("L ["+std::string(TURNS[turn_i])+"] "+text);
    }
    static std::string placeName(Hex l){
        if(l>=0) return label(l);
        switch(l){ case P_BOX: return "box"; case P_POOL: return "pool"; case P_AVAIL: return "avail"; case P_REINF: return "reinf";
                   case P_ELIM: return "elim"; case P_GONE: return "gone"; case P_OFF: return "off"; case P_WINTER: return "winter"; }
        return BOX_NAME[P_LEADERBOX-l];
    }
    void moveUnit(Uid u,Hex dest){                       // move_unit: no rule checks
        Hex src=loc[u];
        if(src>=0) at[src].remove(u);
        if(src>=0 && dest>=0 && UNIT[u].faction==F_NORTHWEST && HEX[src].region==BALTIC && HEX[dest].region!=BALTIC) leftBaltic[u]=true;   // 10.11
        loc[u]=dest;
        if(trace) trace->push_back("M "+std::string(UNIT[u].id)+">"+placeName(dest));
        if(dest>=0){ atAdd(dest,u); entered(u,dest); }
    }

    // ------------------------------------------------------------------ turn track
    const char* turn() const { return TURNS[turn_i]; }
    bool afterB() const { return turn_i>=B_INDEX; }
    bool after(std::string_view letter) const { return turn_i>=turnIndex(letter); }
    bool winter() const { return winterTurn(turn_i); }

    // ------------------------------------------------------------------ who is who
    Side side(Uid u) const {
        int f=UNIT[u].faction;
        if(f==F_MAKHNO) return makhnoSide;
        if(f==F_POLISH && poland==PL_NEUTRAL) return polesAct?WHITE:NEUTRAL;     // 15.1
        return Side(UNIT[u].side);
    }
    int faction(Uid u) const {
        int f=UNIT[u].faction;
        if(f==F_MAKHNO) return makhnoSide==RED?F_RED:F_AFSR;     // 16.3
        return f;
    }
    bool onMap(Uid u) const { return loc[u]>=0; }
    std::vector<Uid> unitsAt(Hex h) const { return {at[h].begin(),at[h].end()}; }
    std::vector<Uid> unitsAt(Hex h,Side s) const { std::vector<Uid> v; for(Uid u:at[h]) if(side(u)==s) v.push_back(u); return v; }
    Side occupantSide(Hex h) const {
        bool r=false,w=false,any=false;
        for(Uid u:at[h]){ Side s=side(u); r|=s==RED; w|=s==WHITE; any=true; }
        return r?RED:w?WHITE:any?NEUTRAL:NO_SIDE;
    }
    int manpower(Uid u) const { const auto& x=UNIT[u]; return orZero(dis[u] && x.steps==2?x.mp_d:x.mp); }
    int modA(Uid u) const { const auto& x=UNIT[u]; return orZero(dis[u] && x.steps==2?x.att_d:x.att); }
    int modD(Uid u) const { const auto& x=UNIT[u]; return orZero(dis[u] && x.steps==2?x.def_d:x.def); }

    // ------------------------------------------------------------------ control (13)
    bool isRedCity(Hex h) const { return isRedCityMap(h) || redTerror[h]; }
    Side controller(Hex h) const { return Side(control[h]); }
    void entered(Uid u,Hex h){                           // 13.1
        const auto& v=HEX[h];
        Side s=side(u);
        int raw=UNIT[u].faction;
        if(raw==F_NATIONALIST) return;
        if(s==NEUTRAL){ if(raw==F_POLISH) control[h]=0; return; }
        if(raw==F_POLISH && (v.city || h==H5421)){
            bool other=false;
            for(Uid o:at[h]) if(UNIT[o].faction!=F_POLISH && side(o)==WHITE) other=true;
            if(!other) control[h]=0;
            return;
        }
        if(raw==F_FREIKORPS && !freikorps) return;       // 13.6
        if(raw==F_MAKHNO) return;
        if(v.city || h==H5421) control[h]=s;
        if(h==goldHex) goldSide=s;                       // 20.6
        if(h==RED_VERDUN && s==WHITE) redVerdun=false;   // 20.11
        if(h==redTrain && s==WHITE) redTrain=-1;         // 20.10
    }
    bool takesCities(Uid u) const {
        int f=UNIT[u].faction;
        if(f==F_MAKHNO || f==F_NATIONALIST || f==F_POLISH || side(u)==NEUTRAL) return false;
        return !(f==F_FREIKORPS && !freikorps);
    }
    void settle(Hex h){                                  // one city, by who stands in it now
        const auto& v=HEX[h];
        bool r=false,w=false;
        for(Uid u:at[h]) if(takesCities(u)){ Side s=side(u); r|=s==RED; w|=s==WHITE; }
        if(r!=w){ control[h]=r?RED:WHITE; return; }
        bool anyOcc=false,whiteOcc=false;
        for(Uid u:at[h]){ int f=UNIT[u].faction; if(f==F_MAKHNO || f==F_NATIONALIST) continue; anyOcc=true; whiteOcc|=side(u)==WHITE; }
        if(isRedCity(h) && !whiteOcc)
            if(v.region==RUSSIA && (!v.west || afterB() || redTerror[h])) control[h]=RED;
        if(v.makhno && !anyOcc && !redTerror[h]) control[h]=0;
    }
    void refreshControl(){ for(Hex h:hexLists().cities) settle(h); takeSeas(); }
    void takeSeas(bool quiet=false){                     // 13.3: at the Major Withdrawal "or any time after"
        if(withdrawal<2) return;
        for(int s:{SEA_BALTIC,SEA_WHITE,SEA_CASPIAN}) if(sea[std::size_t(s)]!=RED)
            for(Hex h:hexLists().ports) if(HEX[h].port==s && control[h]==RED){
                sea[std::size_t(s)]=RED; if(!quiet) note(std::string("the Reds take control of the ")+SEA_LABEL[s]+" Sea (13.3)"); break;
            }
    }
    bool countsAsResource(Hex h) const { static const Hex riga=byName("Riga"); return isResource(h) && !(h==riga && poland==PL_PEACE); }   // 15.5
    int resources(Side s) const {                        // 13.5
        int n=0;
        for(Hex h:hexLists().resources) if(control[h]==s && countsAsResource(h)) ++n;
        if(goldSide==s && goldHex>=0) ++n;
        return n;
    }

    // ------------------------------------------------------------------ territory (3.4, 10.10-10.13)
    static const HexSet& oob(){ static const HexSet o=[]{ HexSet s; for(Hex h=0;h<NH;++h) if(HEX[h].west || HEX[h].region==TRANSCAUCASUS) s.set(std::size_t(h)); return s; }(); return o; }
    bool outOfBounds(Hex h) const { return turn_i<B_INDEX && oob()[std::size_t(h)]; }
    bool crossesLine(Hex a,Hex b) const { return turn_i<B_INDEX && occupationLine(a,b); }

    // ------------------------------------------------------------------ stacking (9)
    int stackManpower(Hex h,Side s) const {
        int n=0; for(Uid u:at[h]) if(side(u)==s && !isType(u,NO_STACK)) n+=manpower(u); return n;
    }
    int stackLimit(Hex h,Side s) const {
        if(s==RED){ int f=HEX[h].front; if(f && leaders[f]>=0 && leaderHexOk(h,f)) return STACK_LIMIT_LEADER; }
        return STACK_LIMIT;
    }
    bool leaderHexOk(Hex h,int f) const {                // 9.7
        int n=orZero(UNIT[leaders[f]].leader_stacking);
        int found=0;
        for(Hex x:atOrder){
            if(found>=n) return false;
            if(HEX[x].front==f && stackManpower(x,RED)>STACK_LIMIT){ if(x==h) return true; ++found; }
        }
        return found<n;
    }
    bool stackingOk(Hex h,Side s,std::span<const Uid> extra={},int allowed=0) const {
        Uid ids[32]; int k=0;
        for(Uid u:at[h]) if(side(u)==s) ids[k++]=u;
        for(Uid u:extra) ids[k++]=u;
        return togetherOk(h,s,ids,k,allowed);
    }
    // 9.1: the limits count at the end of the step. May u go to h, if all that can still leave h (not stays[]) do?
    bool stackingLater(Hex h,Side s,Uid u,const std::array<bool,NU>& stays) const {
        Uid ids[32]; int k=0; bool leaving=false;
        for(Uid x:at[h]) if(side(x)==s){ if(stays[x]) ids[k++]=x; else leaving=true; }
        ids[k++]=u;
        return leaving && togetherOk(h,s,ids,k);
    }
    bool togetherOk(Hex h,Side s,const Uid* ids,int k,int allowed=0) const {   // allowed: manpower a stack may keep for now (9.7)
        int mp=0; for(int i=0;i<k;++i) if(!isType(ids[i],NO_STACK)) mp+=manpower(ids[i]);
        if(mp>STACK_LIMIT && mp>allowed && mp>stackLimit(h,s)) return false;
        unsigned seen=0;
        for(int i=0;i<k;++i) if(isType(ids[i],NO_STACK)){ unsigned b=typeBit(UNIT[ids[i]].type); if(seen&b) return false; seen|=b; }
        for(int i=0;i<k;++i) if(isType(ids[i],typeBit(PARTISAN)) && k>1) return false;
        if(s==WHITE){
            int fac=-1;
            for(int i=0;i<k;++i){
                int raw=UNIT[ids[i]].faction;
                if(raw==F_AIF || raw==F_NONE || !isType(ids[i],COMBAT)) continue;
                int f=faction(ids[i]);
                if(fac<0) fac=f; else if(fac!=f) return false;
            }
        }
        return true;
    }
    bool stackingOk1(Hex h,Side s,Uid extra) const { return stackingOk(h,s,std::span<const Uid>(&extra,1)); }
    std::vector<Uid> excessUnits(Hex h,Side s,int allowed=0) const {              // 9: the units one of which has to go
        std::vector<Uid> here,out; for(Uid u:at[h]) if(side(u)==s && UNIT[u].type!=GARRISON) here.push_back(u);
        int mp=0,partisans=0; for(Uid u:here){ if(!isType(u,NO_STACK)) mp+=manpower(u); partisans+=UNIT[u].type==PARTISAN; }
        bool over=mp>STACK_LIMIT && mp>allowed && mp>stackLimit(h,s);
        int fac=-1; bool mixed=false;                    // different White factions (9.5)
        auto counts=[&](Uid u){ int raw=UNIT[u].faction; return s==WHITE && raw!=F_AIF && raw!=F_NONE && isType(u,COMBAT); };
        for(Uid u:here) if(counts(u)){ if(fac<0) fac=faction(u); else if(fac!=faction(u)) mixed=true; }
        for(Uid u:here){
            bool twin=false; if(isType(u,NO_STACK)) for(Uid o:here) if(o!=u && UNIT[o].type==UNIT[u].type) twin=true;
            if(twin || (over && !isType(u,NO_STACK) && manpower(u)>0) || (mixed && counts(u)) || (partisans && here.size()>1)) out.push_back(u);
        }
        return out.empty()?here:out;
    }

    // ------------------------------------------------------------------ ZOC (8)
    bool hasZoc(Uid u) const { return onMap(u) && isType(u,INF_CAV) && !raiding[u]; }
    bool ownZone(Uid u) const { return UNIT[u].ignores_zoc && UNIT[u].faction!=F_MAKHNO; }      // 8.3: the 1st Konarmiia
    HexSet zocAgainst(Uid u) const {                     // 8.3: the enemy ZOC that counts for this unit, moving or retreating
        if(raiding[u] || ownZone(u)) return {};
        static const HexSet district=[]{ HexSet s; for(Hex h=0;h<NH;++h) if(HEX[h].makhno) s.set(std::size_t(h)); return s; }();
        HexSet z=enemyZoc(side(u));
        return UNIT[u].faction==F_MAKHNO?z&~district:z;  // Makhno: "for ZOC within the Makhno District"
    }
    bool zocCrosses(Uid u,Hex a,Hex b) const {
        int w=waterSide(a,b);
        if(w==WATER_SEA || (w==WATER_LAKE && !winter())) return false;
        if(crossesLine(a,b) || outOfBounds(b)) return false;
        if(poland==PL_NEUTRAL && afterB() && (HEX[a].region==POLAND)!=(HEX[b].region==POLAND)) return false;
        if(UNIT[u].faction==F_ESTONIA && HEX[b].region!=BALTIC) return false;
        return true;
    }
    HexSet zoc(Side s) const {
        HexSet out;
        for(Hex h:atOrder) for(Uid u:at[h]) if(side(u)==s && hasZoc(u))
            for(Hex n:neighbours(h)) if(zocCrosses(u,h,n)) out.set(std::size_t(n));
        return out;
    }
    HexSet enemyZoc(Side s) const { return zocOf(other(s))|zocOf(NEUTRAL); }
    bool negated(Hex h,Side s) const { for(Uid u:at[h]) if(side(u)==s) return true; return false; }

    // ------------------------------------------------------------------ supply (12)
    std::vector<Hex> supplySources(int f) const {
        static const Hex batum=byName("Batum");
        unsigned kinds=factionSources(f);
        Side s=f==F_RED?RED:WHITE;
        static const std::vector<Hex> sources=[]{ std::vector<Hex> v; for(Hex h=0;h<NH;++h) if(HEX[h].supply) v.push_back(h); return v; }();
        std::vector<Hex> out;
        for(Hex h:sources){
            const auto& v=HEX[h];
            if(!(kinds&sup(v.supply))) continue;
            if(f==F_AIF && (v.region==POLAND || v.region==BALTIC)) continue;
            if(withdrawal>=2 && h==batum) continue;
            if(control[h]==other(s)) continue;
            if(occupantSide(h)==other(s)) continue;
            out.push_back(h);
        }
        return out;
    }
    HexSet supplyBlocked(Side s) const { return blockedOf(s); }
    HexSet supplyBlocked(Side s,const HexSet& ezoc) const {
        HexSet blocked;
        for(Hex h:atOrder){
            bool whiteHere=false;
            if(s==WHITE) for(Uid x:at[h]) if(side(x)==WHITE){ whiteHere=true; break; }
            for(Uid u:at[h]) if(side(u)!=s){
                if(s==WHITE && u==NUKR && whiteHere) continue;     // 12.7 exception
                blocked.set(std::size_t(h));
            }
        }
        forEach(ezoc,[&](Hex h){ if(!negated(h,s)) blocked.set(std::size_t(h)); });
        for(Hex h:hexLists().cities) if(control[h] && control[h]==other(s)) blocked.set(std::size_t(h));
        static const std::vector<Hex> makhnoCities=[]{ std::vector<Hex> v; for(Hex h=0;h<NH;++h) if(HEX[h].makhno && HEX[h].city) v.push_back(h); return v; }();
        for(Hex h:makhnoCities) if(at[h].empty() && !(s==RED && redTerror[h])) blocked.set(std::size_t(h));
        if(turn_i<B_INDEX) blocked|=oob();
        return blocked;
    }
    HexSet supplyNet(int f,const HexSet& blocked,Hex only=-1) const {              // only: from this source alone (14.1, 14.4)
        Side s=f==F_RED?RED:WHITE;
        Hex ports[5][16]; int nPorts[5]={};
        for(Hex h:hexLists().ports){ int p=HEX[h].port; if(sea[std::size_t(p)]==s && !blocked[std::size_t(h)]) ports[p][nPorts[p]++]=h; }
        bool line=!afterB();
        auto spread=[&](const HexSet& starts,bool rail){
            HexSet seen=starts;
            Hex q[NH]; int qh=0,qt=0;
            forEach(starts,[&](Hex h){ q[qt++]=h; });
            auto visit=[&](Hex h,Hex n){ if(!seen[std::size_t(n)] && !blocked[std::size_t(n)] && !(line && occupationLine(h,n))){ seen.set(std::size_t(n)); q[qt++]=n; } };
            while(qh<qt){
                Hex h=q[qh++];
                if(rail){ for(Hex n:railLinks(h)) visit(h,n); }
                else {
                    for(Hex n:riverLinks(h)) visit(h,n);
                    int p=HEX[h].port;
                    if(p && std::find(ports[p],ports[p]+nPorts[p],h)!=ports[p]+nPorts[p]) for(int i=0;i<nPorts[p];++i) visit(h,ports[p][i]);
                }
            }
            return seen;
        };
        HexSet src;
        for(Hex h:supplySources(f)) if(!blocked[std::size_t(h)] && (only<0 || h==only)) src.set(std::size_t(h));
        HexSet rail1=spread(src,true),river1=spread(src,false);
        return rail1|river1|spread(river1&hexLists().rail,true)|spread(rail1&hexLists().riverOrPort,false);
    }
    int supplyFaction(Uid u) const {
        int f=faction(u);
        if(UNIT[u].side==WHITE && f==F_NONE){
            for(Uid o:at[loc[u]]) if(side(o)==WHITE && isType(o,INF_CAV)) return faction(o);
            return F_AIF;
        }
        return f;
    }
    bool inSupply(Uid u,Hex atHex=-1,const Nets* nets=nullptr,const Lines* lines=nullptr) const {
        const auto& x=UNIT[u];
        Hex h=atHex>=0?atHex:loc[u];
        if(h<0) throw std::logic_error("in_supply off the map");
        Side s=side(u);
        if(x.type==PARTISAN || x.type==GARRISON || raiding[u]) return true;          // 12.10
        if(x.krug && HEX[h].krug==x.krug) return true;                                 // Cossacks at home
        if(s==WHITE && withdrawal>=2 && HEX[h].region==TRANSCAUCASUS) return false;    // 18.4
        for(int k=1;k<=4;++k) if((HEX[h].coast>>k)&1) if(sea[k]==s) return true;     // 12.6
        (void)nets;                                      // the remembered networks are the same ones
        Lines own; if(!lines){ own=linesOf(u); lines=&own; }
        const HexSet *net=lines->net,*blocked=lines->blocked;
        if((*net)[std::size_t(h)]) return true;
        for(Hex n:neighbours(h))
            if((*net)[std::size_t(n)] && !(*blocked)[std::size_t(n)] && waterSide(h,n)!=WATER_SEA && !crossesLine(h,n)) return true;
        return false;
    }
    // The answer of f() once u has gone along `path`: a city it leaves goes back to whom 13.1 gives it, and the empty
    // cities on its way are its side's.
    template<class F> auto afterMove(Uid u,const std::vector<Hex>& path,F f) const {
        Game& g=const_cast<Game&>(*this);                // put back as it was before this returns
        Hex from=loc[u],to=path.back();
        const Stack sf=at[from],st=at[to]; const auto held=control; const auto seas=sea;
        bool known=inAt[to];
        g.at[from].remove(u); g.loc[u]=to; g.atAdd(to,u);
        if(takesCities(u)) for(std::size_t i=1;i<path.size();++i) if(at[path[i]].empty() || path[i]==to) if(isCity(path[i]) || path[i]==H5421) g.control[path[i]]=side(u);
        for(Hex h:path) if(isCity(h)) g.settle(h);
        g.takeSeas(true);
        auto answer=f();
        g.at[from]=sf; g.at[to]=st; g.loc[u]=from; g.control=held; g.sea=seas;
        if(!known){ g.inAt[to]=false; g.atOrder.pop_back(); }
        return answer;
    }
    // 12.3: in supply once u has gone along `path`? The ZOC it held off where it stood counts again.
    bool suppliedAfter(Uid u,const std::vector<Hex>& path) const {
        const HexSet ez=ownZone(u)?HexSet{}:enemyZoc(side(u));
        return afterMove(u,path,[&]{
            HexSet blocked=supplyBlocked(side(u),ez),net=supplyNet(supplyFaction(u),blocked);
            Lines l{&net,&blocked};
            return inSupply(u,path.back(),nullptr,&l);
        });
    }
    Nets supplyNets(Side s) const {
        Nets out; out.g=this; out.side=s; out.blocked=blockedOf(s);
        if(s==RED) out.allowed=1u<<F_RED;
        else for(int f:WHITE_SUPPLY_FACTIONS) out.allowed|=1u<<f;
        return out;
    }

    // ------------------------------------------------------------------ movement (10)
    static std::array<std::int8_t,NH> landDistances(const std::vector<Hex>& starts){
        std::array<std::int8_t,NH> d; d.fill(99);
        Hex q[NH]; int qh=0,qt=0;
        for(Hex s:starts){ d[s]=0; q[qt++]=s; }
        while(qh<qt){
            Hex h=q[qh++];
            for(Hex n:neighbours(h)) if(d[n]==99 && isLand(n) && waterSide(h,n)!=WATER_SEA){ d[n]=std::int8_t(d[h]+1); q[qt++]=n; }
        }
        return d;
    }
    static int krugDistance(int krug,Hex h){             // 10.12
        static const auto table=[]{
            std::array<std::array<std::int8_t,NH>,7> t{};
            for(int k=1;k<=6;++k){ for(Hex x=0;x<NH;++x) if(HEX[x].krug==k){ t[k]=landDistances({x}); break; } }
            return t;
        }();
        return table[krug][h];
    }
    static int makhnoDistance(Hex h){
        static const auto table=[]{ std::vector<Hex> s; for(Hex x=0;x<NH;++x) if(HEX[x].makhno) s.push_back(x); return landDistances(s); }();
        return table[h];
    }
    bool mayEnter(Uid u,Hex h) const {
        const auto& x=UNIT[u];
        const auto& v=HEX[h];
        int t=v.terrain;
        if(t==DESERT || t==SEA || (t==LAKE && !winter())) return false;
        if(x.type==TANK && (t==FOREST || t==SWAMP)) return false;                 // 20.13
        if(outOfBounds(h)) return false;
        Side s=side(u); int fac=x.faction;
        for(Uid o:at[h]){
            if(o==u) continue;
            Side os=side(o);
            if(os!=s && os!=NEUTRAL) return false;                                 // enemy units
            if(os==NEUTRAL && !(s==WHITE && o==NUKR)) return false;               // 9.6, 17.1-17.2
            if(UNIT[o].faction==F_POLISH && fac!=F_POLISH) return false;           // 15.1
            if(UNIT[o].type==PARTISAN || x.type==PARTISAN) return false;           // 9.4
        }
        int reg=v.region;
        if(reg==POLAND){
            if(fac!=F_POLISH && s==WHITE) return false;                            // 10.10
            if(s==RED && (poland==PL_NEUTRAL || poland==PL_PEACE)) return false;
        }
        if(fac==F_POLISH && poland==PL_NEUTRAL && reg!=POLAND){
            bool near=false; for(Hex n:neighbours(h)) if(HEX[n].region==POLAND) near=true;
            if(!near) return false;
        }
        if(reg==BALTIC){ if(fac==F_AIF || leftBaltic[u]) return false; }        // 10.11
        else if(fac==F_ESTONIA || (fac==F_FREIKORPS && !freikorps)) return false;
        if(x.krug && krugDistance(x.krug,h)>8) return false;                     // 10.12
        if(fac==F_MAKHNO && makhnoDistance(h)>2) return false;                   // 10.13
        return true;
    }
    int moveCost(Uid,Hex a,Hex b) const {                // -1: the hexside forbids it
        int w=waterSide(a,b);
        if(w==WATER_SEA || (w==WATER_LAKE && !winter())) return -1;
        if(crossesLine(a,b)) return -1;
        if(HEX[b].city) return 1;
        switch(HEX[b].terrain){ case CLEAR: case LAKE: return 1; case FOREST: case SWAMP: case MOUNTAIN: return 2; }
        return -1;
    }
    Reach opReach(Uid u,Hex start=-1) const {            // 10.6-10.8, 8.6
        const auto& x=UNIT[u];
        Hex s=start>=0?start:loc[u];
        Side sd=side(u);
        int typ=x.type;
        Reach out;
        if(typ==GARRISON || typ==AIRCRAFT || typ==NAVAL_FLOTILLA || typ==LEADER){ out.start(s); return out; }
        HexSet ezoc=zocAgainst(u);
        bool unlimited=x.move==MOVE_UNLIMITED;
        if(x.move==MOVE_STAR) throw std::logic_error("op_reach for a unit without movement");
        int budget=unlimited?999:orZero(x.move);
        bool beganVolga=isVolgaHex(s);
        std::array<std::int16_t,NH> best[2]; best[0].fill(30000); best[1].fill(30000);
        best[0][s]=0;
        out.steps.reserve(128); out.order.reserve(64); out.last.reserve(64);
        out.start(s);
        // the cheapest first, then the lowest hex, then not yet at the Volga; no two entries are alike in all three
        // (only a strictly cheaper way to the same hex is put in), so the path itself never has to decide
        using E=std::uint64_t;
        auto entry=[](int c,Hex h,bool v,std::int32_t step){ return E(c)<<48|E(h)<<33|E(v)<<32|E(std::uint32_t(step)); };
        std::vector<E> heap; heap.reserve(128);
        heap.push_back(entry(0,s,false,0));
        while(!heap.empty()){
            std::pop_heap(heap.begin(),heap.end(),std::greater<E>()); E top=heap.back(); heap.pop_back();
            struct { int c; Hex h; bool v; std::int32_t step; } e{int(top>>48),Hex(top>>33&0x7fff),bool(top>>32&1),std::int32_t(top&0xffffffffu)};
            if(best[e.v][e.h]<e.c) continue;
            if(e.h!=s && ezoc[std::size_t(e.h)]) continue;                        // 8.6
            for(Hex n:neighbours(e.h)){
                if(typ==ARMORED_TRAIN && !railLink(e.h,n)) continue;
                if(typ==RIVER_FLOTILLA && !riverLink(e.h,n)) continue;
                if(e.v && !railLink(e.h,n)) continue;                              // Volga stop
                if(ezoc[std::size_t(e.h)] && ezoc[std::size_t(n)]) continue;       // never EZOC to EZOC
                if((typ==ARMORED_TRAIN || typ==RIVER_FLOTILLA) && control[n]==other(sd) && isCity(n)) continue;   // 10.7
                int mc=moveCost(u,e.h,n);
                if(mc<0) continue;
                int nc=e.c+(unlimited?0:mc);
                if(nc>budget) continue;
                bool nv=isVolgaHex(n) && !beganVolga;
                if(best[nv][n]<=nc) continue;
                if(!mayEnter(u,n)) continue;                                       // last: it costs most to find out
                best[nv][n]=std::int16_t(nc);
                int len=out.steps[std::size_t(e.step)].len+1;
                std::int32_t step=std::int32_t(out.steps.size()); out.steps.push_back({n,std::int16_t(len),e.step});
                if(!out.has(n) || out.lengthTo(n)>len) out.put(n,step);
                heap.push_back(entry(nc,n,nv,step)); std::push_heap(heap.begin(),heap.end(),std::greater<E>());
            }
        }
        return out;
    }
    // Does the hex u stands in stop its side's supply lines once u has left it (12.7, 13.1)?
    bool leavesGap(Uid u) const {
        Hex h=loc[u]; Side s=side(u);
        bool others=false,white=false; for(Uid o:at[h]) if(o!=u && side(o)==s){ others=true; white|=s==WHITE; }
        if(s==WHITE && isRedCity(h) && !white) return true;                        // reverts to the Reds
        if(others) return false;
        if(HEX[h].makhno && isCity(h) && !(s==RED && redTerror[h])) return true;   // an unoccupied Makhno District city
        return !ownZone(u) && enemyZoc(s)[std::size_t(h)];
    }
    // stays: with it, the hexes that are over the stacking limits only until others leave them are in, too (9.1)
    Reach legalDestinations(Uid u,int suppliedAtStart=-1,const std::array<bool,NU>* stays=nullptr) const {
        Side s=side(u);
        Reach reach=opReach(u);
        bool sup=suppliedAtStart<0?inSupply(u):bool(suppliedAtStart);
        Lines lines{}; HexSet gapBlocked,gapNet;
        // after the Major Withdrawal a Red port left to itself gives Red its sea, and with it the coast (13.3)
        const bool seaToo=sup && withdrawal>=2 && s==WHITE && HEX[loc[u]].port && sea[std::size_t(HEX[loc[u]].port)]==WHITE && leavesGap(u);
        if(sup){
            lines=linesOf(u);
            if((*lines.net)[std::size_t(loc[u])] && leavesGap(u)){             // the lines without the hex it leaves
                gapBlocked=*lines.blocked; gapBlocked.set(std::size_t(loc[u]));
                gapNet=supplyNet(supplyFaction(u),gapBlocked); lines={&gapNet,&gapBlocked};
            }
        }
        auto taken=[&](const std::vector<Hex>& p){       // it takes a city on its way, which may open a line
            if(takesCities(u)) for(std::size_t i=1;i<p.size();++i) if((isCity(p[i]) || p[i]==H5421) && control[p[i]]!=s && at[p[i]].empty()) return true;
            return false;
        };
        Reach out; out.order.reserve(reach.order.size()); out.last.reserve(reach.order.size());
        for(std::size_t i=0;i<reach.order.size();++i){
            Hex h=reach.order[i];
            if(h!=loc[u]){
                if(!stackingOk1(h,s,u) && !(stays && stackingLater(h,s,u,*stays))) continue;
                if(seaToo){ if(!suppliedAfter(u,reach.pathOf(h))) continue; }
                else if(sup && !inSupply(u,h,nullptr,&lines)){
                    auto p=reach.pathOf(h);
                    if(!taken(p) || !suppliedAfter(u,p)) continue;
                }
                if(isType(u,SPECIAL_MOVERS)){
                    bool with=false; for(Uid o:at[h]) if(side(o)==s && isType(o,INF_CAV)) with=true;
                    if(!with) continue;
                }
            }
            out.put(h,reach.last[i]);
        }
        out.steps=std::move(reach.steps);
        return out;
    }

    // strategic movement (10.2-10.5)
    enum Mode { RAIL,RIVERS,SEAS,BOTH };
    HexSet stratReach(Uid u,int mode,bool gold=false,const std::array<bool,NU>* stays=nullptr) const {   // stays: as in legalDestinations
        HexSet out;
        Hex s=gold?goldHex:loc[u];
        Side sd=gold?goldSide:side(u);
        if(turn_i==0) return out;                                                  // 10.2: none on turn 1
        if(!gold){
            if(!isType(u,INF_CAV) || !inSupply(u)) return out;                     // 10.2, 12.9
            if(raiding[u]) return out;
        }
        if(controller(s)!=sd || !isCity(s)) return out;
        if(mode==RIVERS && winter()) return out;                                   // 19.2
        if(mode==SEAS){
            int p=HEX[s].port;
            if(u==WVDG || !p || sea[p]!=sd) return out;
            if(winter() && (p==SEA_WHITE || p==SEA_BALTIC)) return out;
            for(Hex h=0;h<NH;++h)
                if(HEX[h].port==p && h!=s && controller(h)==sd && mayEnter(u,h) && (stackingOk1(h,sd,u) || (stays && stackingLater(h,sd,u,*stays)))) out.set(std::size_t(h));
            return out;
        }
        HexSet ezoc=gold?enemyZoc(sd):zocAgainst(u);     // 8.3, 8.5
        auto passable=[&](Hex h){
            if(control[h] && control[h]==other(sd)) return false;
            for(Uid o:at[h]){
                Side os=side(o);
                if(os==other(sd)) return false;
                if(os==NEUTRAL && !(sd==WHITE && o==NUKR)) return false;
            }
            const auto& v=HEX[h];
            if(v.makhno && v.city && !(occupantSide(h)==sd || (sd==RED && redTerror[h]))) return false;   // 10.3
            if(outOfBounds(h)) return false;
            return gold || mayEnter(u,h);
        };
        HexSet seen; seen.set(std::size_t(s));
        Hex q[NH]; int qh=0,qt=0; q[qt++]=s;
        auto step=[&](Hex h,Hex n){
            if(seen[std::size_t(n)] || !passable(n) || crossesLine(h,n)) return;
            seen.set(std::size_t(n));
            if(isCity(n) && controller(n)==sd && (gold || stackingOk1(n,sd,u) || (stays && stackingLater(n,sd,u,*stays)))) out.set(std::size_t(n));
            if(ezoc[std::size_t(n)] && !negated(n,sd)) return;                    // may end there, not pass
            q[qt++]=n;
        };
        while(qh<qt){
            Hex h=q[qh++];
            if(mode==RAIL || mode==BOTH) for(Hex n:railLinks(h)) step(h,n);
            if(mode==RIVERS || (mode==BOTH && !winter())) for(Hex n:riverLinks(h)) step(h,n);
        }
        return out;
    }

    // ------------------------------------------------------------------ combat (11)
    bool mayAttack(Uid u,Hex target) const {
        const auto& x=UNIT[u];
        if(!onMap(u)) return false;
        Hex h=loc[u];
        bool adj=false; for(Hex n:neighbours(h)) if(n==target) adj=true;
        if(!adj) return false;
        if(x.type==GARRISON || x.type==LEADER || x.type==AIRCRAFT || x.type==NAVAL_FLOTILLA) return false;
        int w=waterSide(h,target);
        if(w==WATER_SEA || (w==WATER_LAKE && !winter()) || crossesLine(h,target)) return false;
        if(HEX[target].terrain==DESERT || HEX[target].terrain==SEA) return false;
        Side s=side(u); int fac=x.faction;
        int nd=0; bool dNeutral=false,dNationalist=false,dPolish=false,allMinor=true;
        for(Uid d:at[target]) if(side(d)!=s){
            ++nd; dNeutral|=side(d)==NEUTRAL;
            dNationalist|=UNIT[d].faction==F_NATIONALIST; dPolish|=UNIT[d].faction==F_POLISH;
            allMinor&=UNIT[d].type==GARRISON || UNIT[d].type==PARTISAN;
        }
        if(!nd) return false;
        int reg=HEX[target].region;
        if(dNationalist && s==WHITE && !(fac==F_FREIKORPS && freikorps && reg==BALTIC)) return false;   // 17.1
        if(s==RED && dPolish && poland==PL_NEUTRAL) return false;                  // 15.1
        if(s==RED && reg==POLAND && (poland==PL_NEUTRAL || poland==PL_PEACE)) return false;
        if(fac==F_POLISH && poland==PL_NEUTRAL && reg!=POLAND){
            bool near=false; for(Hex n:neighbours(target)) if(HEX[n].region==POLAND) near=true;
            if(!near) return false;
        }
        if(fac==F_AIF && !evAif) return false;                                     // 11.2
        if(fac==F_ESTONIA && reg!=BALTIC) return false;                            // 10.11
        if(x.krug && krugDistance(x.krug,target)>8) return false;                  // 10.12
        if(x.type==ARMORED_TRAIN && !railLink(h,target)) return false;             // 20.3
        if(x.type==RIVER_FLOTILLA && !riverLink(h,target)) return false;           // 20.12
        if(x.type==TANK && (HEX[target].terrain==FOREST || HEX[target].terrain==SWAMP)) return false;
        bool loneMinor=allMinor && nd==1;
        if((x.type==PARTISAN && fac!=F_MAKHNO) || raiding[u]) if(!loneMinor) return false;   // 11.2, 20.4, 20.8
        if(dNeutral && !dNationalist && s==WHITE) return false;
        return true;
    }
    // 11.6.8: units that came to the hex by a retreat in this combat step add nothing to its defence
    std::vector<Uid> stragglers(Hex target,Side attSide) const {
        std::vector<Uid> v; for(Uid d:at[target]) if(side(d)!=attSide && fellBack[d]) v.push_back(d); return v;
    }
    std::vector<Uid> defenders(Hex target,Side attSide) const {                    // 11.1
        std::vector<Uid> ids,nonG;
        for(Uid d:at[target]) if(side(d)!=attSide && !fellBack[d]){ ids.push_back(d); if(UNIT[d].type!=GARRISON) nonG.push_back(d); }
        return nonG.empty()?ids:nonG;
    }
    Plan combatPlan(const std::vector<Uid>& attackers,Hex target,Uid airA=-1,Uid airD=-1,Uid navA=-1,Uid navD=-1) const {
        Plan p; p.attackers=attackers; p.target=target; p.side=side(attackers[0]);
        p.defenders=defenders(target,p.side);
        p.air[0]=airA; p.air[1]=airD; p.naval[0]=navA; p.naval[1]=navD;
        return p;
    }
    bool planOk(const Plan& p) const {
        const auto& a=p.attackers;
        if(a.empty()) return false;
        for(Uid x:a) if(side(x)!=side(a[0])) return false;
        for(Uid x:a) if(!mayAttack(x,p.target)) return false;
        if(a.size()>1) for(Uid x:a) if(UNIT[x].type==PARTISAN) return false;     // 11.2
        if(p.air[0]>=0 && !airOk(p.air[0],a)) return false;
        if(p.air[1]>=0 && !airOk(p.air[1],p.defenders)) return false;
        if(p.naval[0]>=0 && !navalOk(p.naval[0],p.target,a)) return false;
        if(p.naval[1]>=0 && !navalOk(p.naval[1],p.target,p.defenders)) return false;
        return !p.defenders.empty() || !stragglers(p.target,p.side).empty();
    }
    std::vector<Uid> participants(const Plan& p,bool attacker) const {
        std::vector<Uid> ids=attacker?p.attackers:p.defenders;
        int k=attacker?0:1;
        if(p.air[k]>=0) ids.push_back(p.air[k]);
        if(p.naval[k]>=0) ids.push_back(p.naval[k]);
        return ids;
    }
    int riverShift(const Plan& p) const {                // 11.4
        auto lines=riverLinks(p.target);
        if(lines.empty()) return 0;
        Hex along[16]; int na=0;
        for(Uid a:p.attackers){ Hex l=loc[a]; if(riverLink(l,p.target) && std::find(along,along+na,l)==along+na) along[na++]=l; }
        int need=lines.size()>=3?2:1;
        return na>=need?0:1;
    }
    int shifts(const Plan& p) const {
        Hex t=p.target; int n=0;
        if(HEX[t].terrain==MOUNTAIN) ++n;
        if(isCity(t)){
            if(isRedCity(t)){ for(Uid d:p.defenders) if(side(d)==RED){ ++n; break; } }
            else ++n;
        }
        return n+riverShift(p);
    }
    static int floorDiv(int a,int b){ int q=a/b; if((a%b!=0) && ((a<0)!=(b<0))) --q; return q; }
    static int oddsIndex(int att,int dfn){               // 11.3 D
        if(dfn<=0) return 9;
        if(att<=0) return -9;
        if(att>=dfn) return floorDiv(att,dfn)-1;
        return -(floorDiv(dfn+att-1,att)-1);
    }
    int oddsColumn(const Plan& p) const {
        int att=0,dfn=0;
        for(Uid x:participants(p,true)) att+=manpower(x);
        for(Uid x:participants(p,false)) dfn+=manpower(x);
        return std::max(-2,std::min(3,oddsIndex(att,dfn)-shifts(p)));
    }
    int strength(const Plan& p,bool attacker,int die) const {   // 11.3 F
        auto ids=participants(p,attacker);
        int n=int(ids.size()),m=0;
        for(Uid x:ids) m+=attacker?modA(x):modD(x);
        return std::max(n,die*n+m);
    }
    Resolved resolve(const Plan& p,int attDie,int defDie) const {
        int a=strength(p,true,attDie),d=strength(p,false,defDie),diff=a-d;
        int col=oddsColumn(p);
        return {CRT[crtRow(diff)][col+2],col,a,d,diff};
    }
    std::string disorder(Uid u){                         // 11.5
        const auto& x=UNIT[u];
        if(x.type==NAVAL_FLOTILLA) return "immune";
        if(x.steps==2 && !dis[u]){ dis[u]=true; return "flipped"; }
        eliminate(u);
        return "eliminated";
    }
    void eliminate(Uid u){
        const auto& x=UNIT[u];
        dis[u]=false; done[u]=false; raiding[u]=false; fellBack[u]=false;
        if((x.type==AIRCRAFT && x.side==WHITE) || (x.type==ARMORED_TRAIN && x.side==WHITE)) moveUnit(u,P_GONE);   // 20.1, 20.3
        else if(x.type==ARMORED_TRAIN || x.type==RIVER_FLOTILLA || x.type==AIRCRAFT || x.type==PARTISAN || x.type==GARRISON || x.type==TANK) moveUnit(u,P_BOX);
        else moveUnit(u,P_ELIM);
    }
    std::vector<Uid> singleLossChoices(const std::vector<Uid>& units) const {
        std::vector<Uid> cand;
        for(Uid u:units) if(onMap(u) && UNIT[u].type!=GARRISON && UNIT[u].type!=NAVAL_FLOTILLA) cand.push_back(u);
        if(cand.empty()) return {};
        int top=-1000; for(Uid u:cand) top=std::max(top,manpower(u));
        std::vector<Uid> out; for(Uid u:cand) if(manpower(u)==top) out.push_back(u);
        return out;
    }
    RetreatEnds retreatEnds(Uid u,Hex from,const std::vector<Uid>& enemies,const std::vector<Hex>* enemyHexes=nullptr) const {   // 11.6
        Side s=side(u);
        HexSet ezoc=zocAgainst(u);
        std::vector<Hex> eh;
        if(enemyHexes) eh=*enemyHexes;
        else for(Uid e:enemies) if(onMap(e) && std::find(eh.begin(),eh.end(),loc[e])==eh.end()) eh.push_back(loc[e]);
        RetreatEnds out;
        for(Hex a:neighbours(from)){
            if(!retreatStep(u,from,a)) continue;
            for(Hex b:neighbours(a)){
                if(b==from || distance(b,from)!=2 || !retreatStep(u,a,b)) continue;
                bool close=false; for(Hex e:eh) if(distance(b,e)<2) close=true;
                if(close) continue;
                int cost=ezoc[std::size_t(a)] && !negated(a,s)?1:0;
                bool dies=ezoc[std::size_t(b)] && !negated(b,s);
                auto it=std::find_if(out.begin(),out.end(),[&](const RetreatEnd& r){return r.end==b;});
                if(it==out.end()) out.push_back({b,{from,a,b},cost,dies});
                else if(cost<it->extra) *it={b,{from,a,b},cost,dies};
            }
        }
        return out;
    }
    bool retreatStep(Uid u,Hex a,Hex b) const {
        int typ=UNIT[u].type;
        if(typ==ARMORED_TRAIN && !railLink(a,b)) return false;
        if(typ==RIVER_FLOTILLA && !riverLink(a,b)) return false;
        if(moveCost(u,a,b)<0) return false;
        return mayEnter(u,b);
    }
    bool airOk(Uid air,const std::vector<Uid>& units) const {                     // 20.1
        if(air<0 || loc[air]!=P_AVAIL || used[air]) return false;
        Side s=Side(UNIT[air].side);
        for(Uid u:units){
            int f=faction(u);
            if(side(u)==s && (f==F_RED||f==F_AFSR||f==F_NORTHWEST||f==F_POLISH||f==F_AIF) && UNIT[u].type!=PARTISAN && !raiding[u] && inSupply(u)) return true;
        }
        return false;
    }
    bool navalOk(Uid fl,Hex target,const std::vector<Uid>& units) const {          // 20.7
        if(fl<0 || loc[fl]!=P_AVAIL || used[fl]) return false;
        int s=UNIT[fl].sea;
        if(winter() && (s==SEA_WHITE || s==SEA_BALTIC)) return false;
        if(!((HEX[target].coast>>s)&1)) return false;
        for(Uid u:units) if(side(u)==WHITE) return true;
        return false;
    }
    bool ignoresRetreat(Uid u,const std::vector<Uid>& attackers) const {          // 11.7, 20.11, 20.1
        if(UNIT[u].type==AIRCRAFT) return true;
        if(loc[u]==RED_VERDUN && redVerdun && side(u)==RED && UNIT[u].type!=GARRISON){
            for(Uid a:attackers) if(UNIT[a].type==TANK) return false;
            return true;
        }
        return false;
    }
    bool advanceOk(Uid u,Hex target,int supplied=-1) const {                     // 11.8
        Hex h=loc[u];
        for(Uid o:at[target]) if(side(o)!=side(u)) return false;
        if(UNIT[u].type==ARMORED_TRAIN && !railLink(h,target)) return false;
        if(UNIT[u].type==RIVER_FLOTILLA && !riverLink(h,target)) return false;
        if(!mayEnter(u,target)) return false;
        bool sup=supplied<0?inSupply(u):bool(supplied);  // as the movement step began (12.3)
        return !sup || suppliedAfter(u,{h,target});
    }
};

// While one of these lives, neutral Poles count as White units: the White player moves them and attacks with
// them (15.1), checks their supply and places their reinforcements. At war they are White anyway.
struct PolesAct {
    Game& g; bool was;
    explicit PolesAct(Game& g_,bool on=true):g(g_),was(g_.polesAct){ if(on) g.polesAct=true; }
    ~PolesAct(){ g.polesAct=was; }
    PolesAct(const PolesAct&)=delete;
};

inline const HexSet* Nets::of(int f) const {
    if(!(allowed&(1u<<f))) return nullptr;
    return &g->netOf(f,side);                            // a Nets is used only while the board stands still
}

}
