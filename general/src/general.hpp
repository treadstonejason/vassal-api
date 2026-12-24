// The general: shares out the goals over groups of units, above the soldiers (AI_DESIGN.md). It looks only at
// the board, so a copy of the game, the look-ahead and the real game all get the same orders.
#pragma once
#include "soldiers.hpp"

enum Dial {
    // the group for Tallinn: size, when it may leave, how hard it is drawn there
    Tmech,Tfoot,Tnorth,Tturn,Tpull,Tthreat,Tsupply,Thunt,Tleash,Thq,Tkeep,Tworth,
    // the main effort at the river, before we are across: size, pull, which crossing
    Smech,Sfoot,Spull,Sthreat,Shq,Sguard,Sriga,Smid,Seast,Suntil,
    // a raid on a Soviet supply source
    Rmech,Rturn,Rpull,
    // Leningrad once Tallinn is ours
    Lmech,Lpull,
    // attacks: what a mechanized step of our own costs extra, and an enemy mechanized step is worth
    Amech,Afoe,
    // the Axis's care: how much a hex the enemy can hit hard costs, for panzers and for the rest
    Dmech,Dfoot,Dstack,
    // the Soviet general: worth of hurting panzers, of hitting units that stand alone; units for Tallinn;
    // a force that goes for the most exposed panzers; bolder towards the end
    Cmech,Clone,Cgarr,Cgturn,Cgpull,Chunt,Chpull,Chrange,Clate,Cdanger,
    // ... reinforcements by rail behind the Germans: worth of every unit this cuts off, of an empty city, from
    // which turn; and units that walk to the place that cuts off most: how many, how hard drawn, from when
    Crail,Ctown,Crturn,Cdeep,Cdpull,Cdturn,
    // the Axis's rear: from which turn, how many units may stop railways, how firmly they stay, how many units
    // must be in danger, what an empty city counts, how much rather infantry than panzers, reinforcements there;
    // the garrison of Kaunas and from when
    Gturn,Gmany,Gpull,Gleast,Gtown,Gmech,Garrive,Gkaunas,Gkturn,
    // garrisons against Soviets on foot: units that stay in Kaunas, Riga, Tallinn when an enemy is so near
    Gnkaunas,Gnriga,Gntallinn,Gnear,
    // the Axis's HQs never come back (10.8): how much one alone costs, and one the enemy can hit
    Hescort,Hrisk,
    // the Soviet: worth of hitting an HQ, of taking back a city (on foot, and by reinforcements next to it)
    Chq,Cback,
    // the Axis: Leningrad stands open: panzers and infantry that go there together, pull, the HQ's pull, since when
    Omech,Ofoot,Opull,Ohq,Oturn,
    // the reserve (second line): panzers and infantry kept for intruders behind the front, pull, from when; how much
    // the rest of the army cares about them meanwhile; how much bolder the attacks get when time runs out
    Vmech,Vfoot,Vpull,Vturn,Vrest,Vbold,
    // the line: from when, the most units it may keep, how bad a way through must be, how far Soviets are expected to
    // walk, what a city counts, how much rather infantry than panzers
    Lturn,Lmany,Lleast,Ldeep,Ltown,Linf,
    // pockets: what it costs to stand where one Soviet move would cut us off, for panzers and for infantry; how far away
    // the Soviet who could do it may be; from when
    Pmech,Pfoot,Pnear,Pturn,
    // the last turns: from this turn on an HQ may go alone (nobody needs it any more, nobody can answer in time), and
    // how hard the HQs and the panzers are drawn to cities that stand empty
    Hlate,Epull,Emech,
    // the Soviet's line, in the order of the Axis's (Lturn ...)
    Kturn,Kmany,Kleast,Kdeep,Ktown,Kinf,
    // ... his garrisons when an enemy is so near: Leningrad, Riga, Tallinn, Kaunas; how firmly guards stay
    Klen,Kriga,Ktall,Kkaun,Knear,Kpull,
    // ... so many units are enough for Leningrad; the others go to the front: how hard drawn, and how much further
    // than a lost city a German unit counts
    Kenough,Kfront,Kfoe,
    // the Axis takes units off the map (11.2) to send them back in by rail, at full strength: so many may wait, what
    // a reduced panzer and reduced infantry are worth, and every hex the railroad brings it nearer to the goal; what it
    // costs if the enemy is next to it; the least that is worth it
    Bwait,Bmech,Bfoot,Bfar,Bfront,Bleast,
    // how much being cut off matters while this turn's supply check is still to come, and once it is over: the Axis, the Soviet
    Ucome,Uover,Qcome,Qover,
    // the Axis's opening: up to this turn (0: none) these weights count so many times as much as later. Nobody checks its
    // supply before turn 4 (15.1) and the Soviets are few: a time to run
    Xend,Xobj,Xthreat,Xsupply,Xoos,Xzoc,Xterrain,Xstay,Xthreshold,Xloss,Xretreat,Xdefstep,Xadvance,Xcapture,Xclear,Xtrap,Xrear,
    Xhunt,Xcut,Xguard,Xrace,Xleash,Xcare,
    // ... and the same for the last turns, from this one on (10: never)
    Zfrom,Zobj,Zthreat,Zsupply,Zoos,Zzoc,Zterrain,Zstay,Zthreshold,Zloss,Zretreat,Zdefstep,Zadvance,Zcapture,Zclear,Ztrap,Zrear,Zhunt,Zcut,Zguard,Zrace,Zleash,Zcare,
    // the rear in depth (Axis): does a guard the Soviets can knock off count; how weak is weak. Soviet: worth of knocking one off
    Gdepth,Gfrail,Cunlock,
    // ... and where one guard alone changes nothing (two or more routes): shut them all at once (a minimum cut; 1 on,
    // 1.5 and up: even with guards the Soviets could knock off)
    Gcut,
    // the raider (Soviet, the user's 9th game): from this turn, so many units - mobile ones first, by so many hexes - wait
    // next to the German stack whose fall opens most of the rail rear to our trains (the weaker it is, the better), drawn
    // so hard, recruited from so far; then the attack (Cunlock) and the trains (Crail, Ctown) do the rest. 0 units: off
    Jturn,Jmany,Jpull,Jrange,Jmech,
    // Leningrad need not be empty to be worth the way: so much defence in it and next to it still counts as weakly held (Axis)
    Oweak,
    // how much being cut off matters to the groups for Tallinn and for Leningrad (1: as to everybody); may a city be stormed
    // from outside supply (from .5): it costs a step at the next Supply Check at most
    Tcare,Ocare,Astorm,
    DIALS };
using Dials=std::array<float,DIALS>;
struct DialInfo { const char* name; float start,scale,low,high; };
constexpr DialInfo dialInfo[DIALS]={
    {"Tmech",6,2,0,14},{"Tfoot",3,2,0,16},{"Tnorth",4,2,0,12},{"Tturn",4,1,1,9},{"Tpull",2.6f,.8f,0,12},{"Tthreat",0,.2f,-2,2},{"Tsupply",0,.2f,-2,2},{"Thunt",0,.2f,-1,2},{"Tleash",.5f,.4f,0,6},{"Thq",1.5f,.6f,0,10},{"Tkeep",2,1,0,6},{"Tworth",1,1.5f,-5,15},
    {"Smech",0,3,0,14},{"Sfoot",0,3,0,16},{"Spull",2.6f,.8f,0,12},{"Sthreat",.1f,.2f,-2,2},{"Shq",1,.6f,0,10},{"Sguard",1,.5f,0,5},{"Sriga",0,3,-15,15},{"Smid",0,3,-15,15},{"Seast",0,3,-15,15},{"Suntil",5,2,0,12},
    {"Rmech",0,1.5f,0,6},{"Rturn",6,1,3,9},{"Rpull",3,.8f,0,12},
    {"Lmech",0,3,0,14},{"Lpull",2.6f,.8f,0,12},
    {"Amech",.3f,.4f,-1,5},{"Afoe",.3f,.4f,-1,5},
    {"Dmech",.3f,.4f,0,8},{"Dfoot",.1f,.2f,0,5},{"Dstack",0,.4f,-2,5},
    {"Cmech",1,.8f,-1,8},{"Clone",.5f,.8f,-2,8},{"Cgarr",1,1.2f,0,6},{"Cgturn",4,1,1,9},{"Cgpull",3,1,0,12},{"Chunt",4,2,0,14},{"Chpull",1.5f,.8f,0,10},{"Chrange",8,2,2,20},{"Clate",0,.4f,-3,3},{"Cdanger",0,.2f,0,4},
    {"Crail",0,.4f,0,4},{"Ctown",0,3,0,30},{"Crturn",5,1.2f,4,9},{"Cdeep",0,1.2f,0,8},{"Cdpull",2,.8f,0,10},{"Cdturn",4,1.2f,1,9},
    {"Gturn",3,1,1,9},{"Gmany",2,1,0,10},{"Gpull",5,1.5f,0,20},{"Gleast",4,1.5f,1,20},{"Gtown",5,2,0,25},{"Gmech",6,2,-5,20},{"Garrive",5,3,0,40},{"Gkaunas",0,.8f,0,3},{"Gkturn",4,1.2f,1,9},
    {"Gnkaunas",0,.8f,0,3},{"Gnriga",0,.8f,0,3},{"Gntallinn",0,.8f,0,3},{"Gnear",5,1.5f,1,14},
    {"Hescort",40,8,20,120},{"Hrisk",10,3,3,60},{"Chq",0,1.5f,0,15},{"Cback",0,1.5f,0,15},
    {"Omech",0,2,0,12},{"Ofoot",0,1.5f,0,8},{"Opull",3,1,0,12},{"Ohq",2,.8f,0,12},{"Oturn",4,1,4,9},
    {"Vmech",0,1.5f,0,6},{"Vfoot",0,1.5f,0,8},{"Vpull",3,1,0,14},{"Vturn",3,1,2,9},{"Vrest",1,.3f,0,2},{"Vbold",0,.4f,-3,3},
    {"Lturn",2,1,1,9},{"Lmany",0,2,0,14},{"Lleast",5,1.5f,1,20},{"Ldeep",6,1.5f,2,14},{"Ltown",8,2,0,25},{"Linf",8,2,0,25},
    {"Pmech",0,1,0,12},{"Pfoot",0,1,0,12},{"Pnear",4,1,1,8},{"Pturn",4,1,2,9},
    {"Hlate",9,.6f,8,10},{"Epull",4,1,0,14},{"Emech",0,1.5f,0,8},
    {"Kturn",2,1,1,9},{"Kmany",0,2,0,20},{"Kleast",5,1.5f,1,20},{"Kdeep",7,1.5f,2,14},{"Ktown",8,2,0,25},{"Kinf",4,2,0,25},
    {"Klen",0,1,0,8},{"Kriga",0,.8f,0,4},{"Ktall",0,.8f,0,4},{"Kkaun",0,.8f,0,4},{"Knear",9,2,1,30},{"Kpull",5,1.5f,0,20},
    {"Kenough",40,4,0,40},{"Kfront",2,.8f,0,10},{"Kfoe",3,1.5f,0,15},
    {"Bwait",0,1,0,8},{"Bmech",8,2,0,20},{"Bfoot",3,1.5f,0,20},{"Bfar",.5f,.3f,0,4},{"Bfront",4,1.5f,0,20},{"Bleast",5,1.5f,1,20},
    {"Ucome",1,.4f,0,6},{"Uover",1,.3f,0,3},{"Qcome",1,.4f,0,6},{"Qover",1,.3f,0,3},
    {"Xend",0,.7f,0,6},{"Xobj",1,.4f,0,8},{"Xthreat",1,.4f,-3,6},{"Xsupply",1,.4f,-3,6},{"Xoos",1,.4f,0,4},{"Xzoc",1,.4f,-2,6},{"Xterrain",1,.4f,-2,6},{"Xstay",1,.4f,-3,6},{"Xthreshold",1,.6f,-9,9},
    {"Xloss",1,.3f,0,5},{"Xretreat",1,.4f,0,8},{"Xdefstep",1,.3f,0,5},{"Xadvance",1,.4f,-3,6},{"Xcapture",1,.4f,0,8},{"Xclear",1,.4f,0,6},{"Xtrap",1,.4f,0,6},{"Xrear",1,.4f,0,6},
    {"Xhunt",1,.4f,0,6},{"Xcut",1,.4f,0,6},{"Xguard",1,.4f,0,6},{"Xrace",1,.4f,0,8},{"Xleash",1,.4f,0,6},{"Xcare",1,.4f,0,6},
    {"Zfrom",10,.7f,6,10},{"Zobj",1,.4f,0,8},{"Zthreat",1,.4f,-3,6},{"Zsupply",1,.4f,-3,6},{"Zoos",1,.4f,0,4},{"Zzoc",1,.4f,-2,6},{"Zterrain",1,.4f,-2,6},{"Zstay",1,.4f,-3,6},{"Zthreshold",1,.6f,-9,9}, {"Zloss",1,.3f,0,5},{"Zretreat",1,.4f,0,8},{"Zdefstep",1,.3f,0,5},{"Zadvance",1,.4f,-3,6},{"Zcapture",1,.4f,0,8},{"Zclear",1,.4f,0,6},{"Ztrap",1,.4f,0,6},{"Zrear",1,.4f,0,6}, {"Zhunt",1,.4f,0,6},{"Zcut",1,.4f,0,6},{"Zguard",1,.4f,0,6},{"Zrace",1,.4f,0,8},{"Zleash",1,.4f,0,6},{"Zcare",1,.4f,0,6},
    {"Gdepth",1,.4f,0,2},{"Gfrail",3,.6f,1.5f,8},{"Cunlock",.5f,.3f,0,4},{"Gcut",1,.4f,0,2},
    {"Jturn",3,1,1,9},{"Jmany",0,1.5f,0,8},{"Jpull",3,1,0,12},{"Jrange",12,3,2,30},{"Jmech",3,1.5f,0,12},
    {"Oweak",0,2.5f,0,40},{"Tcare",1,.3f,0,1.5f},{"Ocare",1,.3f,0,1.5f},{"Astorm",0,.3f,0,1}};
constexpr bool dialOf(int side,int i){ return side==Axis?i<Cmech || (i>=Gturn && i<Chq) || (i>=Omech && i<Kturn) || (i>=Bwait && i<Qcome) || (i>=Xend && i<Cunlock) || i==Gcut || (i>=Oweak && i<=Astorm):(i>=Cmech && i<Gturn) || i==Chq || i==Cback || (i>=Kturn && i<Bwait) || (i>=Qcome && i<Xend) || i==Cunlock || (i>=Jturn && i<=Jmech); }
inline Dials freshDials(){ Dials d; for(int i=0;i<DIALS;++i) d[i]=dialInfo[i].start; return d; }

const Word RIGA=ground.named(1419),TALLINN=ground.named(1704),KAUNAS=ground.named(1231);
// The railways as the Soviets may use them for reinforcements (12.1): never across the start line.
struct RedRail {
    std::vector<std::array<short,7>> nb;                 // by railway hex (ground.rail), -1 ends the list
    std::vector<short> from;                             // the supply sources on it
    std::bitset<Ground::most> source;                    // the same as a set
    RedRail(){
        for(size_t r=0;r<ground.rail.size();++r){
            int i=ground.rail[r],m=0; std::array<short,7> a; a.fill(-1);
            for(int k=0;k<ground.nbs[i];++k) if(auto [n,f]=ground.nb[i][k];(f&Rail) && !(f&Line)) a[m++]=ground.railAt[n];
            nb.push_back(a);
            if(terrain[ground.land[i]].source==Soviet){ from.push_back(r); source[r]=true; }
        }
    }
};
const RedRail redRail;
const std::array<Word,3> LENINGRAD{ground.named(3602),ground.named(3603),ground.named(3702)};

struct Plan_ { Weights w; Dials d; };                    // everything that makes one way of playing
struct General:Soldiers {
    Dials dial[3]{freshDials(),freshDials(),freshDials()};
    bool leads[3]{false,false,false};                    // who has a general
    Far way[4];                                          // to Tallinn, the crossing, a supply source, Leningrad
    Word aim=offboard;                                   // where a won fight is worth more
    explicit General(U seed):Soldiers(seed){}
    std::function<void(General&,int)> onStep;            // for tests: after every step of a whole game (fullGame)
    std::function<void(General&)> onTurn;                // called when a turn begins
    void newTurn() override { if(onTurn) onTurn(*this); }
    std::function<Word(General&,Word)> onFort;           // the thinking Soviet chooses the site
    Word fortSite(Word usual) override { return onFort?onFort(*this,usual):usual; }
    std::array<std::function<Word(General&,Word,const List&,Word)>,3> onArrival;     // ... either side the place of a reinforcement
    Word arrivalAt(int side,Word i,const List& hexes,Word usual) override { return onArrival[side]?onArrival[side](*this,i,hexes,usual):usual; }
    std::function<List(General&)> onWithdraw;            // ... and the Axis who leaves the map to be made up (11.2)
    void use(int side,const Plan_& p){ w[side]=p.w; dial[side]=p.d; leads[side]=true; if(side==Axis) early=0; }
    int early=0; Weights usual; float care=1;       // in the opening w[Axis] holds the opening's weights, `usual` the others
    void phase(int side) override {
        if(side!=Axis || !leads[Axis]) return;
        auto& D=dial[Axis];
        const int now=g.turn<=int(D[Xend]+.5f)?1:g.turn>=int(D[Zfrom]+.5f)?2:0;
        if(now==early) return;
        auto& W=w[Axis];
        if(early) W=usual; else usual=W;
        care=1;
        if(now){
            static constexpr std::pair<Weight,Dial> of[]={{Wobjective,Xobj},{Wthreat,Xthreat},{Wsupply,Xsupply},{Woos,Xoos},{Wzoc,Xzoc},{Wterrain,Xterrain},{Wstay,Xstay},{Wthreshold,Xthreshold},{Wloss,Xloss},{Wretreat,Xretreat},
                {Wdefstep,Xdefstep},{Wadvance,Xadvance},{Wcapture,Xcapture},{Wlocclear,Xclear},{Wtrap,Xtrap},{Wrear,Xrear},{Whunt,Xhunt},{Wloccut,Xcut},{Wrailguard,Xguard},{Wrace,Xrace},{Wracefoot,Xrace},{Wleash,Xleash}};
            const int by=now==2?Zobj-Xobj:0;
            for(auto& [a,b]:of) W[a]*=D[b+by];
            care=D[Xcare+by];
        }
        early=now;
    }

    void orders(int side) override {
        task.fill({});
        aim=offboard;
        hit=false;
        anchor.fill(offboard);
        pockets=0;
        if(side==Axis && leads[Axis]){ if(!fighting) findPockets(); axisOrders(); }
        if(side==Soviet && leads[Soviet]){ findUnlock(); sovietOrders(); }
        if(leads[side]) danger(side);
    }
    // How hard the enemy could hit every hex with his next move: the attack strength that can get next to
    // it (units that stand up to their move away over land), against an average defence.
    bool hit=false; Far peril;
    void danger(int side){
        auto& D=dial[side];
        if(side==Soviet && D[Cdanger]<=0) return;
        hit=true;
        peril.fill(0);
        for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==3-side && pos(i)!=offboard){
            int far=std::min(speed(i),8)-(ez(pos(i),3-side)?2:0)+1; float a=attack(i)*.1f;
            const auto& r=ground.far[at(pos(i))];
            for(int x=0;x<cap;++x) peril[x]+=r[x]<=far?a:0;
        }
    }
    // Where would one Soviet move cut us off? The worst few cuts, each with the railway that would be left.
    std::array<Pocket,4> pocket; int pockets=0;
    void findPockets(){
        pockets=0;
        auto& D=dial[Axis];
        if((D[Pmech]<=0 && D[Pfoot]<=0) || g.turn<D[Pturn]) return;
        List who; for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard) who.push_back(pos(i));
        if(who.empty()) return;
        Near close; nearest(close,who);
        Lines s; supplyOf(Axis,owner,zones,s);
        static thread_local std::vector<Pocket> all; all.clear();
        cuts(s,close,int(D[Pnear]),&all);
        std::sort(all.begin(),all.end(),[](auto& a,auto& b){return a.lost>b.lost;});
        for(auto& p:all){ if(pockets==4) break; bool twin=false; for(int k=0;k<pockets;++k) twin|=pocket[k].alive==p.alive; if(!twin) pocket[pockets++]=p; }
    }
    float pocketRisk(U i,Word h) const {
        float s=0;
        for(int k=0;k<pockets;++k) s+=(ground.near7[at(h)]&pocket[k].alive).none();
        return s*(pieces[i].mech?dial[Axis][Pmech]:dial[Axis][Pfoot]);
    }
    bool careful(int side) const override { return leads[side] && side==Axis; }
    float extraHQ(U i,Word h) const override {
        const int side=pieces[i].side;
        if(side!=Axis || !leads[side] || int(g.turn)>=int(dial[Axis][Hlate]+.5f)) return 0;
        auto& D=dial[side];
        int close=0,near=0; float guard=1;
        for(U j=0;j<N;++j) if(unit(j) && pieces[j].side==side && pos(j)!=offboard){
            int d=distance(pos(j),h);
            close+=d<=1; near+=d<=3;
            if(d==0) guard+=defense(j);
        }
        float s=0;
        if(!close) s-=D[Hescort];
        if(near<3) s-=D[Hescort]*.25f*(3-near);
        if(hit) s-=D[Hrisk]*std::min(1.f,10*peril[at(h)]/(2*guard*(1+.5f*terrain[h].shift)));       // peril: attack / 10
        return s;
    }
    float extraPlace(U i,Word h) const override {
        if(anchor[i]!=offboard) return -dial[pieces[i].side][pieces[i].side==Axis?Gpull:Kpull]*ground.far[at(anchor[i])][at(h)];
        if(pieces[i].hq) return 0;
        int side=pieces[i].side; auto& D=dial[side];
        const float caught=side==Axis && pockets?pocketRisk(i,h):0;
        if(!hit) return -caught;
        int x=at(h);
        int mates=stack[h]-(pos(i)==h);                  // alone or with somebody, and who stands next to it
        around(h,[&](Word n,int){mates+=owner[n]==side && n!=pos(i);});
        float risk=peril[x]/((1+.5f*terrain[h].shift)*(1+.35f*std::min(mates,4)));
        return -caught+(side==Axis?-care*(pieces[i].mech?D[Dmech]:D[Dfoot])*risk+D[Dstack]*std::min(mates,3)*.3f:-D[Cdanger]*risk);
    }
    // ---------------------------------------------------------------- railways behind the front
    // Reinforcements arrive by rail wherever nobody stands in the way. What would an arrival do, and who stops it?
    std::array<Word,N> anchor=[]{std::array<Word,N> a;a.fill(offboard);return a;}();     // the place a guard belongs to
    bool bound(U i) const override { return anchor[i]!=offboard; }
    Far idle=[]{Far f;f.fill(0);return f;}();
    std::array<float,cap> arrival{};                     // worth of every hex for the next reinforcement
    using Row=std::array<short,Ground::most>;
    mutable std::array<std::uint8_t,Ground::most> cover;         // how many Axis stacks stop the railway in this hex
    mutable std::array<float,Ground::most> harm;                 // how bad a Soviet arrival there would be
    void coverBy(Word h,int change) const {
        if(int r=ground.railAt[at(h)];r>=0) cover[r]+=change;
        around(h,[&](Word n,int){ if(terrain[n].land) if(int r=ground.railAt[at(n)];r>=0) cover[r]+=change; });
    }
    mutable float harmTop=0;                             // the greatest harm anywhere: once found, no need to look further
    float worst(int* where=nullptr,Row* came=nullptr,std::bitset<Ground::most>* reach=nullptr) const {
        if(!reach && harmTop<=0) return 0;
        std::bitset<Ground::most> seen; Row q; int end=0; float top=0;
        for(short r:redRail.from) if(!cover[r]){seen[r]=true;q[end++]=r;if(came) (*came)[r]=-1;}
        for(int j=0;j<end;++j){
            int r=q[j];
            if(harm[r]>top){top=harm[r];if(where) *where=r; if(!reach && top>=harmTop) return top;}
            for(short n:redRail.nb[r]){ if(n<0) break; if(seen[n] || cover[n]) continue; seen[n]=true; q[end++]=n; if(came) (*came)[n]=r; }
        }
        if(reach) *reach=seen;
        return top;
    }
    // Would taking the stack at h away open anything? Only if a railway hex that it alone shuts is a source or lies next
    // to what the trains reach now (`reach` from worst()). If not, worst() stays the same: no need to work it out again.
    bool opens(Word h,const std::bitset<Ground::most>& reach) const {
        bool yes=false;
        auto check=[&](int r){
            if(yes || r<0 || cover[r]!=1) return;
            if(redRail.source[r]){ yes=true; return; }
            for(short n:redRail.nb[r]){ if(n<0) break; if(reach[n]){ yes=true; return; } }
        };
        check(ground.railAt[at(h)]);
        around(h,[&](Word x,int){ if(terrain[x].land) check(ground.railAt[at(x)]); });
        return yes;
    }
    mutable Lines supNow;                                // the Axis lines as harmOf found them (rear() uses them too)
    void harmOf(float perUnit,float town,bool everywhere) const {
        harm.fill(0);
        Near near; near.fill(none);
        for(size_t r=0;r<ground.rail.size();++r) near[ground.rail[r]]=0;
        Lines& s=supNow; supplyOf(Axis,owner,zones,s);
        for(auto& [h,n]:cuts(s,near,0)) harm[ground.railAt[at(h)]]+=perUnit*n;
        for(Word c:ground.town) if(control(c)==Axis && (everywhere || !stack[c]) && ground.railAt[at(c)]>=0) harm[ground.railAt[at(c)]]+=town;
        harmTop=*std::max_element(harm.begin(),harm.end());
    }
    // For the judge: the worst an arrival by rail could do now, and if nobody stood in the way.
    void railDanger(float& now_,float& open) const {
        cover.fill(0);
        harmOf(1,5,false);
        open=worst();
        std::bitset<M> seen;
        for(U i=0;i<N;++i) if(pieces[i].counts && !pieces[i].hq && pieces[i].side==Axis && pos(i)!=offboard && !seen[pos(i)]){seen[pos(i)]=true;coverBy(pos(i),1);}
        now_=worst();
    }
    // The fewest railway hexes that shut every Soviet route (12.1) to the hexes where an arrival harms at least `thr`:
    // a minimum cut, every hex counting one; of several such cuts the one nearest those hexes, so deep in the rear.
    // Gives its size, -1 if no route is open, -2 if more than `most` hexes would be needed.
    int railCut(float thr,int most,std::vector<short>& out) const {
        const int R=int(ground.rail.size()),S=2*R,T=2*R+1,V=2*R+2,big=1<<20;
        struct Edge { int to,cap; };
        static thread_local std::vector<Edge> e; static thread_local std::vector<std::vector<int>> adj; static thread_local std::vector<int> prev,q;
        e.clear(); adj.assign(V,{}); prev.assign(V,-1);
        auto link=[&](int a,int b,int c){ adj[a].push_back(int(e.size())); e.push_back({b,c}); adj[b].push_back(int(e.size())); e.push_back({a,0}); };
        bool any=false;
        for(int r=0;r<R;++r) if(!cover[r]){             // every railway hex an in- and an out-half, one train wide
            link(2*r,2*r+1,1);
            for(short n:redRail.nb[r]){ if(n<0) break; if(!cover[n]) link(2*r+1,2*n,big); }
            if(harm[r]>=thr){ link(2*r+1,T,big); any=true; }
        }
        if(!any) return -1;
        for(short r:redRail.from) if(!cover[r]) link(S,2*r,big);
        int flow=0;
        for(;;){
            std::fill(prev.begin(),prev.end(),-1); prev[S]=-2; q.assign(1,S);
            for(size_t j=0;j<q.size() && prev[T]==-1;++j) for(int id:adj[q[j]]) if(e[id].cap>0 && prev[e[id].to]==-1){ prev[e[id].to]=id; q.push_back(e[id].to); }
            if(prev[T]==-1) break;
            if(++flow>most) return -2;
            for(int x=T;x!=S;x=e[prev[x]^1].to){ e[prev[x]].cap-=1; e[prev[x]^1].cap+=1; }
        }
        if(!flow) return -1;
        std::vector<char> reach(V,0); reach[T]=1; q.assign(1,T);    // what still gets to the harm: the cut lies just before it
        for(size_t j=0;j<q.size();++j) for(int id:adj[q[j]]){ int y=e[id].to; if(!reach[y] && e[id^1].cap>0){ reach[y]=1; q.push_back(y); } }
        out.clear();
        for(int r=0;r<R;++r) if(!cover[r] && reach[2*r+1] && !reach[2*r]) out.push_back(short(r));
        return flow;
    }
    // The fewest guards that keep arrivals harmless: first those who stand right already, then new ones.
    // With Gdepth a guard the Soviets can knock off before their trains come does not count for sure: the rear
    // has to stay shut even if any one weak guard falls (out of supply, or open to an attack at Gfrail to one
    // from the units that can get next to it) - so a weak guard gets a second unit, or a guard further back.
    void rear(std::array<bool,N>* given){
        auto& D=dial[Axis];
        int left=int(D[Gmany]);
        if(left<1 || g.turn<D[Gturn]) return;
        cover.fill(0);
        harmOf(1,D[Gtown],false);
        if(worst()<D[Gleast]) return;                    // nothing to lose even if nobody stops them
        const Lines& sup=supNow;                         // worked out by harmOf just now, on the same board
        struct Post { Word h; float def; };
        std::vector<Post> posts;                         // the hexes that hold the railway shut, and their defence
        std::array<float,cap> strike; strike.fill(-1);
        auto frail=[&](const Post& p){
            if(!sup.traced[at(p.h)]) return true;        // out of supply: it loses a step at the next check
            float& s=strike[at(p.h)];
            if(s<0){
                s=0;
                for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard){
                    int reach=std::min(speed(i),8)-(ez(pos(i),Soviet)?2:0)+1;
                    if(distance(pos(i),p.h)<=reach) s+=attack(i);
                }
            }
            return s>=D[Gfrail]*std::max(p.def,.5f)*(1+.5f*terrain[p.h].shift);
        };
        auto robust=[&](int* where=nullptr,Row* came=nullptr){
            std::bitset<Ground::most> reach;
            float top=worst(where,came,&reach);
            if(D[Gdepth]<1) return top;
            for(auto& p:posts) if(frail(p) && opens(p.h,reach)){
                coverBy(p.h,-1);
                int w2=-1; Row c2; float v=worst(&w2,came?&c2:nullptr);
                coverBy(p.h,1);
                if(v>top){ top=v; if(where) *where=w2; if(came) *came=c2; }
            }
            return top;
        };
        auto find=[&](Word h){ return std::find_if(posts.begin(),posts.end(),[&](const Post& p){return p.h==h;}); };
        struct Stack { Word h,who; float key; bool rail; };
        std::array<Stack,40> a; int n=0;
        for(Word i=0;i<N;++i) if(unit(i) && pieces[i].side==Axis && pos(i)!=offboard){
            // the guard of a stack: the weakest; kept longest: infantry far from the enemy
            float v=attack(i)+20.f*pieces[i].mech;
            int k=0; while(k<n && a[k].h!=pos(i)) ++k;
            if(k==n){ if(n==40) continue; a[n++]={pos(i),i,v,false}; }
            else if(v<a[k].key){a[k].key=v;a[k].who=i;}
        }
        for(int k=0;k<n;++k){
            bool on=ground.railAt[at(a[k].h)]>=0;
            around(a[k].h,[&](Word x,int){on|=terrain[x].land && ground.railAt[at(x)]>=0;});
            a[k].rail=on;
            a[k].key+=.3f*ground.toSource[Axis][at(a[k].h)];
            if(on){
                coverBy(a[k].h,1);
                float d=0; for(U i=0;i<N;++i) if(pos(i)==a[k].h && pieces[i].counts && pieces[i].side==Axis) d+=defense(i);
                posts.push_back({a[k].h,d});
            }
        }
        std::sort(a.begin(),a.begin()+n,[](auto& x,auto& y){return x.key>y.key;});
        auto post=[&](Word i,Word h){
            if(!given) return;
            (*given)[i]=true; anchor[i]=h; task[i]={&idle,0,0,0,0,0};
        };
        float with=0; bool known=false;                  // the rear as it stands, worked out again only when it changed
        for(int k=0;k<n;++k) if(a[k].rail){              // can it leave? Yes if the rear is no worse without it
            if(D[Gdepth]>=1 && !known){ with=robust(); known=true; }
            coverBy(a[k].h,-1);
            auto it=find(a[k].h); Post was=*it; posts.erase(it);
            float without=robust();
            if(without<D[Gleast] || (D[Gdepth]>=1 && without<=with+.01f)){ known=false; continue; }
            coverBy(a[k].h,1);
            if(left<=0){ posts.push_back(was); continue; }   // too few guards: it goes, and nobody takes its place
            --left; post(a[k].who,a[k].h); a[k].rail=false; known=false;
            posts.push_back({a[k].h,D[Gdepth]>=1?defense(a[k].who):was.def});   // only the guard is sure to stay
            a[k].who=offboard;
        }
        // Two or more routes: one guard alone changes nothing. Then the fewest railway hexes that shut them all
        // (railCut), each held from itself or a neighbour by the nearest free unit - if there are units enough.
        // With Gdepth a second try counts no weak guard as shut.
        auto group=[&](float before,int slots)->bool{
            for(int pass=0;pass<(D[Gdepth]>=1?4:2);++pass){
                std::vector<Post> weak;
                if(pass>=2) for(auto& p:posts) if(frail(p)){ weak.push_back(p); coverBy(p.h,-1); }
                std::vector<short> cut;
                int size=railCut(pass%2?before*.8f:D[Gleast],slots,cut);
                for(auto& p:weak) coverBy(p.h,1);
                if(size<1) continue;
                std::bitset<Ground::most> open; for(short r:cut) open[r]=true;
                std::vector<std::pair<Word,Word>> plan;     // hex, unit
                std::array<bool,N> taken{};
                bool ok=true;
                while(open.any() && ok){
                    int top=0; float low=1e9f; Word bh=offboard,bw=offboard;
                    std::bitset<cap> tried;
                    auto consider=[&](int y){
                        if(tried[y]) return;
                        tried[y]=true;
                        Word h=ground.land[y];
                        if(owner[h]==Soviet || (owner[h]==Axis && !room(h,Axis))) return;
                        int k=0;
                        if(int r=ground.railAt[y];r>=0) k+=open[r];
                        around(h,[&](Word x,int){ if(terrain[x].land) if(int r=ground.railAt[at(x)];r>=0) k+=open[r]; });
                        if(!k) return;
                        float cost=1e9f; Word who=offboard;      // the nearest free unit (for a reinforcement: who comes)
                        for(int j=0;j<n;++j) if(Word i=a[j].who;i!=offboard && !taken[i] && !(given && (*given)[i])){
                            float v=ground.far[at(a[j].h)][y]+(pieces[i].mech?D[Gmech]:0);
                            if(v<cost){cost=v;who=i;}
                        }
                        if(given && who==offboard) return;
                        if(k>top || (k==top && cost<low)){ top=k; low=cost; bh=h; bw=who; }
                    };
                    for(short r:cut) if(open[r]){ int x=ground.rail[r]; consider(x); for(int k=0;k<ground.nbs[x];++k) consider(ground.nb[x][k].n); }
                    if(bh==offboard){ ok=false; break; }
                    plan.push_back({bh,bw}); if(bw!=offboard) taken[bw]=true;
                    if(int r=ground.railAt[at(bh)];r>=0) open[r]=false;
                    around(bh,[&](Word x,int){ if(terrain[x].land) if(int r=ground.railAt[at(x)];r>=0) open[r]=false; });
                }
                if(!ok || int(plan.size())>slots) continue;
                for(auto [h,who]:plan){ coverBy(h,1); posts.push_back({h,who!=offboard?float(defense(who)):2.f}); }
                float s=D[Gcut]>=1.5f?worst():robust();          // 1.5 and up: guards the Soviets could knock off count too
                for(auto it=plan.rbegin();it!=plan.rend();++it){ posts.pop_back(); coverBy(it->first,-1); }
                if(s>=before*.8f) continue;
                if(!given){
                    for(auto [h,who]:plan) arrival[at(h)]=std::max(arrival[at(h)],D[Garrive]*(before-s)/before/float(plan.size()));
                    return false;
                }
                for(auto [h,who]:plan){ post(who,h); posts.push_back({h,float(defense(who))}); coverBy(h,1); }
                left-=int(plan.size())-1;
                return true;
            }
            return false;
        };
        arrival.fill(0);
        while(left-->0){
            int at_=-1; Row came;
            float before=robust(&at_,&came);
            if(before<D[Gleast] || at_<0) return;
            struct Place { float cost; Word h,who; };
            std::array<Place,256> c; int m=0;
            std::bitset<cap> seen;
            auto add=[&](int x){
                if(m==256 || seen[x]) return;
                seen[x]=true;
                Word h=ground.land[x];
                if(owner[h]==Soviet || (owner[h]==Axis && !room(h,Axis))) return;
                Place p{1e9f,h,offboard};
                for(int k=0;k<n;++k) if(Word i=a[k].who;i!=offboard && !(given && (*given)[i])){
                    float v=ground.far[at(a[k].h)][x]+(pieces[i].mech?D[Gmech]:0);
                    if(v<p.cost){p.cost=v;p.who=i;}
                }
                c[m++]=p;
            };
            int steps=0;
            for(int r=at_;r>=0 && steps<30;r=came[r],++steps){ int x=ground.rail[r]; add(x); for(int k=0;k<ground.nbs[x];++k) add(ground.nb[x][k].n); }
            if(D[Gdepth]>=1) for(auto& p:posts) if(frail(p)) add(at(p.h));          // or make a weak guard stronger
            std::sort(c.begin(),c.begin()+m,[](auto& x,auto& y){return x.cost!=y.cost?x.cost<y.cost:x.h<y.h;});
            if(given && m>80) m=80;
            int best=-1; float low=before*.8f;
            for(int k=0;k<m;++k){
                float plus=c[k].who!=offboard?defense(c[k].who):2;
                auto it=find(c[k].h); bool fresh=it==posts.end();
                if(fresh){ coverBy(c[k].h,1); posts.push_back({c[k].h,plus}); } else it->def+=plus;
                float s=worst();                          // robust() is never less: if this is too much already, so is that
                if(s<std::max({low,D[Gleast],before*.8f})) s=robust();
                if(fresh){ posts.pop_back(); coverBy(c[k].h,-1); } else find(c[k].h)->def-=plus;
                if(s<low){low=s;best=k;}
                if(s<D[Gleast]){ if(given) break; arrival[at(c[k].h)]=D[Garrive]; }
                else if(!given && D[Gdepth]>=1 && s<before*.8f) arrival[at(c[k].h)]=std::max(arrival[at(c[k].h)],D[Garrive]*(before-s)/before);
            }
            if(best<0 && D[Gcut]>=1 && group(before,left+1)) continue;
            if(!given || best<0 || c[best].who==offboard) return;
            post(c[best].who,c[best].h);
            float plus=defense(c[best].who);
            auto it=find(c[best].h);
            if(it!=posts.end()) it->def+=plus; else { posts.push_back({c[best].h,plus}); coverBy(c[best].h,1); }
        }
    }
    // Soviet: gather next to an Axis stack whose fall opens the railway behind the front (the user's way, 2026-12-17)
    void moreRaid(Maps& f) override {
        if(f.side!=Soviet || !leads[Soviet] || dial[Soviet][Cunlock]<=0) return;
        bool any=false; for(Word h=0;h<M && !any;++h) any=unlock[h]>0;
        if(!any) return;
        if(!f.hasRaid){ f.raid.fill(0); f.hasRaid=true; }
        for(Word h=0;h<M;++h) if(unlock[h]>0){
            auto& r=ground.far[at(h)];
            float u=dial[Soviet][Cunlock]*unlock[h];
            for(int i=0;i<cap;++i) if(r[i]>=1 && r[i]<=6) f.raid[i]=std::max(f.raid[i],u*(1-r[i]/7.f));
        }
    }
    // Soviet: what knocking an Axis stack off would open to arrivals by rail (units cut off, towns), for the attack choice.
    std::array<float,M> unlock{};
    void findUnlock(){
        unlock.fill(0);
        if((dial[Soviet][Cunlock]<=0 && dial[Soviet][Jmany]<1) || g.turn<3) return;
        cover.fill(0);
        harmOf(1,5,false);
        std::bitset<M> seen;
        for(U i=0;i<N;++i) if(pieces[i].counts && !pieces[i].hq && pieces[i].side==Axis && pos(i)!=offboard && !seen[pos(i)]){seen[pos(i)]=true;coverBy(pos(i),1);}
        std::bitset<Ground::most> reach;
        float base=worst(nullptr,nullptr,&reach);
        for(Word h=0;h<M;++h) if(seen[h] && opens(h,reach)){ coverBy(h,-1); unlock[h]=std::max(0.f,worst()-base); coverBy(h,1); }
    }
    void arriving(int side) override {
        arrival.fill(0);
        if(!leads[side]) return;
        auto& D=dial[side];
        if(side==Axis){
            rear(nullptr);
            if(D[Gkaunas]>=1 && g.turn>=D[Gkturn] && control(KAUNAS)==Axis && !stack[KAUNAS]) arrival[at(KAUNAS)]+=D[Garrive];
        } else if(g.turn>=D[Crturn] && (D[Crail]>0 || D[Ctown]>0)){
            harmOf(D[Crail],D[Ctown],false);
            for(size_t r=0;r<ground.rail.size();++r) arrival[ground.rail[r]]=harm[r];
        }
        if(side==Soviet && D[Kenough]<39.5f){            // enough in Leningrad already? Then arrive nearer to the front
            int have=0;
            for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard){ int d=99; for(Word h:LENINGRAD) d=std::min<int>(d,ground.far[at(h)][at(pos(i))]); have+=d<=3; }
            if(have>=int(D[Kenough]) && frontOrder()) for(int x=0;x<ground.L;++x) if(homeIsLeningrad(ground.land[x])) arrival[x]+=w[Soviet][Wobjective]*now.objective[x]-D[Kfront]*toFront[x];
        }
        if(side==Soviet && (D[Chq]>0 || D[Cback]>0)) weakSpots([&](Word h,float v){
            for(int x=0;x<ground.L;++x) if(int d=ground.far[at(h)][x];d>=1 && d<=3) arrival[x]=std::max(arrival[x],v*(1.2f-.2f*d));
        });
    }
    // Lone HQs and weakly held cities of the Axis: what hitting them is worth.
    template<class F> void weakSpots(F&& tell) const {
        auto& D=dial[Soviet];
        std::array<float,M> guard; guard.fill(0);
        for(U i=0;i<N;++i) if(pieces[i].counts && pieces[i].side==Axis && pos(i)!=offboard) guard[pos(i)]+=defense(i);
        for(U i=0;i<N;++i) if(pieces[i].counts && pieces[i].hq && pieces[i].side==Axis && pos(i)!=offboard) tell(pos(i),D[Chq]*6/(2+guard[pos(i)]));
        for(Word c:ground.town) if(control(c)==Axis && terrain[c].source!=Axis) tell(c,D[Cback]*4/(2+guard[c]));
    }
    float arriveWorth(int,Word h) const override { return arrival[at(h)]; }
    Far toTallinn,toPrey,toCut,toRaid;
    // ---------------------------------------------------------------- units taken off the map (11.2)
    // Whom to withdraw, the most worthwhile first. Only who can trace a line, never who holds a city or a post.
    List toWithdraw(bool all=false){
        List out;
        auto& D=dial[Axis];
        if(!leads[Axis] || g.turn<3 || g.turn>=last) return out;           // reinforcements come from turn 4 (12.0)
        int room_=all?6:int(D[Bwait]+.5f)-int(g.queues[Axis].size());
        if(room_<=0) return out;
        Lines s; supplyOf(Axis,owner,zones,s);
        maps(Axis,now);
        auto rail=trace(Axis,1);
        float by=1e9f;
        for(Word h:ground.land) if(rail[h]!=farAway && room(h,Axis)) by=std::min(by,now.objective[at(h)]);
        if(by>1e8f) return out;                          // no way back in
        orders(Axis);                                    // who guards something?
        std::array<std::pair<float,Word>,40> a; int m=0;
        for(Word i=0;i<N && m<40;++i) if(unit(i) && pieces[i].side==Axis && pos(i)!=offboard && s.traced[at(pos(i))] && anchor[i]==offboard){
            const Word h=pos(i);
            if(cells[h].city!=offboard && stack[h]<2) continue;
            if(g.turn+1>=last && pieces[i].mech && !flipped(i)) continue;      // it might not be back in time, and it is a point
            float v=(flipped(i)?pieces[i].mech?D[Bmech]:D[Bfoot]:0)+D[Bfar]*std::max(0.f,now.objective[at(h)]-by);
            int foes=0; around(h,[&](Word n,int){foes+=owner[n]==Soviet;});
            if(foes) v-=D[Bfront]*foes;
            if(v>(all?.4f*D[Bleast]:D[Bleast])) a[m++]={-v,i};
        }
        std::sort(a.begin(),a.begin()+m);
        for(int k=0;k<std::min(m,room_);++k) out.push_back(a[k].second);
        return out;
    }
    bool storms(int side) const override { return leads[side] && side==Axis && dial[Axis][Astorm]>=.5f; }
    float cutOffNow(int side) const override {           // the Axis is checked from turn 4 (15.1)
        if(!leads[side] || (side==Axis && g.turn<4)) return 1;
        return dial[side][(side==Axis?Ucome:Qcome)+(gone[supply] && !back[supply])];
    }
    int withdrawn=0;
    void withdrawals() override { for(Word i:onWithdraw?onWithdraw(*this):toWithdraw()){ act(Withdraw,i); ++withdrawn; } }
    Far toFront;
    bool homeIsLeningrad(Word h) const {                 // the nearest city we still hold
        int best=999; bool yes=false;
        for(Word c:ground.town) if(control(c)==Soviet) if(int d=ground.far[at(c)][at(h)];d<best){best=d;yes=c==LENINGRAD[0] || c==LENINGRAD[1] || c==LENINGRAD[2];}
        return yes;
    }
    bool frontOrder(){                                   // the way to the lost cities and to the enemy's units
        auto& D=dial[Soviet]; auto& W=w[Soviet];
        if(D[Kenough]>=39.5f || D[Kfront]<=0) return false;
        Goals to;
        for(Word c:ground.town) if(control(c)==Axis && terrain[c].source!=Axis) to.push_back({c,0.f});
        for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==Axis && pos(i)!=offboard) to.push_back({pos(i),D[Kfoe]});
        if(to.empty()) return false;
        route(Soviet,to,W[Wcross],W[Wblock],toFront);
        return true;
    }
    void sovietOrders(){
        auto& D=dial[Soviet]; auto& W=w[Soviet];
        std::array<std::pair<float,Word>,64> a;
        std::array<bool,N> given{};
        auto send=[&](const Far& to,int many,float pull,float most){
            int m=0;
            for(Word i=0;i<N && m<64;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard && !given[i] && to[at(pos(i))]<=most) a[m++]={to[at(pos(i))],i};
            std::sort(a.begin(),a.begin()+m);
            for(int k=0;k<std::min(m,many);++k){ given[a[k].second]=true; task[a[k].second]={&to,pull,0,0,0,0}; }
        };
        // garrisons, as many as a city needs and no more
        for(int c=0;c<4;++c){
            const Word city=c==0?LENINGRAD[0]:c==1?RIGA:c==2?TALLINN:KAUNAS;
            int many=int(D[Klen+c]);
            if(many<1) continue;
            std::array<Word,3> hexes; int hn=0;
            if(c==0){ for(Word h:LENINGRAD) if(control(h)==Soviet) hexes[hn++]=h; } else if(control(city)==Soviet) hexes[hn++]=city;
            if(!hn) continue;
            bool close=false;
            for(U i=0;i<N && !close;++i) close=pieces[i].counts && pieces[i].side==Axis && pos(i)!=offboard && ground.far[at(city)][at(pos(i))]<=D[Knear];
            if(!close) continue;
            many=std::min(many,2*hn);                    // what fits (3.1)
            int m=0;
            for(Word i=0;i<N && m<64;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard && !given[i]) a[m++]={ground.far[at(city)][at(pos(i))]+(pieces[i].mech?D[Kinf]:0),i};
            std::sort(a.begin(),a.begin()+m);
            for(int k=0;k<std::min(m,many);++k) if(a[k].first<=20){
                Word i=a[k].second,h=hexes[k%hn];
                for(int q=0;q<hn;++q) if(pos(i)==hexes[q]) h=hexes[q];
                given[i]=true; anchor[i]=h; task[i]={&idle,0,0,0,0,0};
            }
        }
        if(D[Jmany]>=1 && g.turn>=D[Jturn]){            // the raider: a strike group next to the weak guard that matters most
            Word goal=offboard; float top=0;
            for(Word h=0;h<M;++h) if(unlock[h]>0){
                float def=0; for(U i=0;i<N;++i) if(pos(i)==h && pieces[i].counts && pieces[i].side==Axis) def+=defense(i);
                if(float v=unlock[h]/(1+def*(1+.5f*terrain[h].shift));v>top){top=v;goal=h;}
            }
            if(goal!=offboard){
                route(Soviet,{{goal,0.f}},W[Wcross],W[Wblock],toRaid);
                int m=0;
                for(Word i=0;i<N && m<64;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard && !given[i] && toRaid[at(pos(i))]<=D[Jrange])
                    a[m++]={toRaid[at(pos(i))]-(pieces[i].mech?D[Jmech]:0),i};
                std::sort(a.begin(),a.begin()+m);
                for(int k=0;k<std::min(m,int(D[Jmany]));++k){ given[a[k].second]=true; task[a[k].second]={&toRaid,D[Jpull],W[Wthreat],W[Wsupply],0,0}; }
            }
        }
        if(!fighting) line(given,Soviet);
        if(frontOrder()){                                // Leningrad has enough: the rest go where the enemy is
            int m=0,have=0;
            for(Word i=0;i<N && m<64;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard && homeIsLeningrad(pos(i))){
                float d=99; for(Word h:LENINGRAD) d=std::min<float>(d,ground.far[at(h)][at(pos(i))]);
                if(given[i]) have+=d<=3; else a[m++]={d,i};
            }
            std::sort(a.begin(),a.begin()+m);
            for(int k=std::max(0,int(D[Kenough])-have);k<m;++k){ given[a[k].second]=true; task[a[k].second]={&toFront,D[Kfront],W[Wthreat],W[Wsupply],W[Whunt],W[Wleash]}; }
        }
        if(D[Cgarr]>=1 && g.turn>=D[Cgturn] && control(TALLINN)==Soviet){
            route(Soviet,{{TALLINN,0.f}},W[Wcross],W[Wblock],toTallinn);
            send(toTallinn,int(D[Cgarr]),D[Cgpull],30);
        }
        if(D[Cdeep]>=1 && g.turn>=D[Cdturn]){            // on foot and on tracks to the place that cuts off most
            List mine; for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==Soviet && pos(i)!=offboard) mine.push_back(pos(i));
            if(!mine.empty()){
                Near close; nearest(close,mine);
                Lines s; supplyOf(Axis,owner,zones,s);
                Word best=offboard; float top=0;
                for(auto& [h,n]:cuts(s,close,12)) if(float v=n/(3.f+close[at(h)]);v>top){top=v;best=h;}
                for(Word c:ground.town) if(control(c)==Axis && !stack[c]) if(float v=.5f*D[Ctown]/(3.f+close[at(c)]);v>top){top=v;best=c;}
                if(best!=offboard){ route(Soviet,{{best,0.f}},W[Wcross],W[Wblock],toCut); send(toCut,int(D[Cdeep]),D[Cdpull],25); }
            }
        }
        if(D[Chunt]>=1){
            // the prey: full-strength panzers with few friends around and Soviets near
            Word prey=offboard; float top=0;
            for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==Axis && pieces[i].mech && pos(i)!=offboard){
                Word h=pos(i);
                float gain=0,guard=0; int friends=0,near=0;
                for(U j=0;j<N;++j) if(pieces[j].counts && pos(j)!=offboard){
                    int d=distance(pos(j),h);
                    if(pieces[j].side==Axis){ if(d==0){gain+=pieces[j].mech?1:.3f;guard+=defense(j);} friends+=d>0 && d<=2; }
                    else near+=d<=6 && !pieces[j].hq;
                }
                float s=gain*std::min(near,8)/((guard+1)*(1+.4f*friends)*(1+.5f*terrain[h].shift));
                if(s>top){top=s;prey=h;}
            }
            if(D[Chq]>0 || D[Cback]>0) weakSpots([&](Word h,float v){
                int near=0; for(U j=0;j<N;++j) near+=pieces[j].counts && !pieces[j].hq && pieces[j].side==Soviet && pos(j)!=offboard && distance(pos(j),h)<=6;
                if(float s=.15f*v*std::min(near,8);s>top){top=s;prey=h;}
            });
            if(prey!=offboard){ route(Soviet,{{prey,0.f}},W[Wcross],W[Wblock],toPrey); send(toPrey,int(D[Chunt]),D[Chpull],D[Chrange]); }
        }
    }
    float threshold(int side) const override { return w[side][Wthreshold]+(!leads[side]?0:side==Soviet?dial[side][Clate]*(int(g.turn)-5)*.25f:-dial[side][Vbold]*(int(g.turn)-5)*.25f); }
    bool leningradIsOpen() const;
    // The defence of everything Soviet in Leningrad and next to it, with the fortress steps.
    float leningradGuard() const {
        float all=0;
        for(Word h:LENINGRAD) all+=fort[h];
        for(U i=0;i<N;++i) if(pieces[i].counts && pieces[i].side==Soviet && pos(i)!=offboard){ int d=99; for(Word h:LENINGRAD) d=std::min(d,int(ground.far[at(h)][at(pos(i))])); if(d<=1) all+=defense(i); }
        return all;
    }
    // The line. Which of our stacks stand in the way of a walk to a city or to the railway that feeds us? They stay;
    // everybody else is free to attack. Where a way is open all the same, the nearest free unit closes it.
    struct Walk {
        std::array<std::uint8_t,cap> cover{};
        std::array<float,cap> worth{};
        std::array<short,cap> came;
        std::array<short,64> from; int n=0,deep=6;
        void add(Word h,int c){ int i=at(h); cover[i]+=c; for(int k=0;k<ground.nbs[i];++k) cover[ground.nb[i][k].n]+=c; }
        float worst(int& where){
            std::bitset<cap> seen; std::array<short,cap> q; std::array<std::uint8_t,cap> d; int end=0; float top=0; where=-1;
            for(int k=0;k<n;++k) if(!seen[from[k]]){seen[from[k]]=true;d[from[k]]=0;came[from[k]]=-1;q[end++]=from[k];}
            for(int j=0;j<end;++j){
                int i=q[j];
                if(d[i]){ float v=worth[i]*(1-.5f*d[i]/deep); if(v>top){top=v;where=i;} }
                if(d[i]>=deep) continue;
                for(int k=0;k<ground.nbs[i];++k){ auto [x,f]=ground.nb[i][k]; if(seen[x] || cover[x] || (Ground::major(f) && !Ground::bridge(f))) continue; seen[x]=true; d[x]=d[i]+1; came[x]=i; q[end++]=x; }
            }
            for(int i=0;i<cap;++i) dist[i]=255;
            for(int j=0;j<end;++j) dist[q[j]]=d[q[j]];
            return top;
        }
        // The stack at h has just gone (add(h,-1)). Does a way worth `least` open? Only what is new or nearer now can
        // tell; `dist` is brought up to date if not, and left as it was if so.
        std::array<std::uint8_t,cap> dist;
        bool opens(Word h,float least){
            struct Old { short x; std::uint8_t d; };
            std::array<short,2*cap> q; std::array<Old,2*cap> was; int end=0,m=0; bool yes=false;
            auto enter=[&](int x,int d){
                was[m++]=Old{short(x),dist[x]}; dist[x]=d; q[end++]=x;
                if(worth[x]*(1-.5f*d/deep)>=least) yes=true;
            };
            auto check=[&](int x){
                if(cover[x]) return;
                int low=255;
                for(int k=0;k<ground.nbs[x];++k){ auto [y,f]=ground.nb[x][k]; if(dist[y]<deep && !(Ground::major(f) && !Ground::bridge(f))) low=std::min<int>(low,dist[y]+1); }
                if(low<dist[x]) enter(x,low);
            };
            int i=at(h); check(i); for(int k=0;k<ground.nbs[i] && !yes;++k) check(ground.nb[i][k].n);
            for(int j=0;j<end && !yes;++j){
                int y=q[j]; if(dist[y]>=deep) continue;
                for(int k=0;k<ground.nbs[y] && !yes;++k){ auto [x,f]=ground.nb[y][k]; if(cover[x] || dist[x]<=dist[y]+1 || (Ground::major(f) && !Ground::bridge(f))) continue; if(end>=2*cap-1){ yes=true; break; } enter(x,dist[y]+1); }
            }
            if(yes) while(m) { --m; dist[was[m].x]=was[m].d; }
            return yes;
        }
    };
    void line(std::array<bool,N>& given,int side=Axis){
        const float* D=&dial[side][side==Axis?Lturn:Kturn];
        enum { Turn,Many,Least,Deep,Town,Inf };
        int left=int(D[Many]);
        if(left<1 || g.turn<D[Turn]) return;
        static thread_local Walk W_; Walk& k_=W_; k_.cover.fill(0); k_.worth.fill(0); k_.n=0; k_.deep=std::max(2,int(D[Deep]));
        for(U i=0;i<N && k_.n<64;++i) if(unit(i) && pieces[i].side==3-side && pos(i)!=offboard) k_.from[k_.n++]=at(pos(i));
        if(!k_.n) return;
        if(side==Axis){
            harmOf(1,0,true);
            for(size_t r=0;r<ground.rail.size();++r) k_.worth[ground.rail[r]]=harm[r];
        }
        for(Word c:ground.town) if(control(c)==side) k_.worth[at(c)]+=D[Town];
        struct Stack { Word h,who; float key; bool fixed; };
        std::array<Stack,64> a; int n=0;
        for(Word i=0;i<N;++i) if(unit(i) && pieces[i].side==side && pos(i)!=offboard){
            float v=attack(i)+20.f*pieces[i].mech;
            int k=0; while(k<n && a[k].h!=pos(i)) ++k;
            if(k==n){ if(n==64) continue; a[n++]={pos(i),given[i]?Word(offboard):i,given[i]?99.f:v,bool(given[i])}; k_.add(pos(i),1); }
            else { a[k].fixed|=bool(given[i]); if(!given[i] && v<a[k].key){a[k].key=v;a[k].who=i;} }
        }
        std::sort(a.begin(),a.begin()+n,[](auto& x,auto& y){return x.key>y.key;});
        auto post=[&](Word i,Word h){ given[i]=true; anchor[i]=h; task[i]={&idle,0,0,0,0,0}; };
        int where;
        const float now_=k_.worst(where),least=std::max(D[Least],now_+.5f);        // a way that is open already does not tie anybody down
        for(int k=0;k<n;++k) if(!a[k].fixed && a[k].who!=offboard){
            k_.add(a[k].h,-1);
            if(!k_.opens(a[k].h,least)) continue;        // it can go
            k_.add(a[k].h,1);
            if(left<=0) break;
            --left; post(a[k].who,a[k].h); a[k].who=offboard;
        }
        // and ways that are open
        for(int tries=0;left>0 && tries<4;++tries){
            float before=k_.worst(where);
            if(before<D[Least] || where<0) return;
            Word bestH=offboard,bestWho=offboard; float low=1e9f;
            for(int x=where,steps=0;x>=0 && steps<16;x=k_.came[x],++steps){
                Word h=ground.land[x];
                if(owner[h]==3-side || (owner[h]==side && !room(h,side)) || k_.came[x]<0) continue;
                for(int k=0;k<n;++k) if(Word i=a[k].who;i!=offboard && !given[i]) if(float v=ground.far[at(a[k].h)][x]+(pieces[i].mech?D[Inf]:0)+.3f*steps;v<low){low=v;bestH=h;bestWho=i;}
            }
            if(bestH==offboard || low>14+D[Inf]) return;
            --left; post(bestWho,bestH); k_.add(bestH,1);
        }
    }
    // Where the reserve waits: the railway hex from which Kaunas, Riga, Siauliai and Panevezys are nearest.
    static int hub(){
        static const int best=[]{ int b=0,low=1<<30; for(int i:ground.rail) if(ground.toSource[Axis][i]<30){ int far=0; for(Word h:{KAUNAS,RIGA,ground.named(1025),ground.named(1426)}) far=std::max<int>(far,ground.dry[at(h)][i]==none?99:ground.dry[at(h)][i]); if(far<low){low=far;b=i;} } return b; }();
        return best;
    }
    Far toBreach,toEmpty;
    void reserve(std::array<bool,N>& given){
        auto& D=dial[Axis]; auto& W=w[Axis];
        int mechs=int(D[Vmech]),foot=int(D[Vfoot]);
        if((mechs<1 && foot<1) || g.turn<D[Vturn]) return;
        // the front: how far from home the middle of the army is; whoever of the enemy stands well behind it is an intruder
        std::array<int,64> far; int n=0;
        for(U i=0;i<N && n<64;++i) if(unit(i) && pieces[i].side==Axis && pos(i)!=offboard) far[n++]=ground.toSource[Axis][at(pos(i))];
        if(!n) return;
        std::sort(far.begin(),far.begin()+n);
        const int front=far[n/2];
        Goals to;
        for(U i=0;i<N;++i) if(pieces[i].counts && pieces[i].side==Soviet && pos(i)!=offboard && !ground.soviet(pos(i)) && ground.toSource[Axis][at(pos(i))]<=front) to.push_back({pos(i),0.f});
        for(Word c:{KAUNAS,RIGA}) if(control(c)!=Axis && ground.toSource[Axis][at(c)]<=front) to.push_back({c,0.f});
        if(to.empty()) to.push_back({ground.land[hub()],0.f});
        route(Axis,to,W[Wcross],W[Wblock],toBreach);
        std::array<std::pair<float,Word>,64> a; int m=0;
        for(U i=0;i<N && m<64;++i) if(unit(i) && pieces[i].side==Axis && pos(i)!=offboard && !given[i]) a[m++]={toBreach[at(pos(i))],i};
        std::sort(a.begin(),a.begin()+m);
        for(int k=0;k<m;++k){
            int& left=pieces[a[k].second].mech?mechs:foot;
            if(left<=0) continue;
            --left; given[a[k].second]=true; task[a[k].second]={&toBreach,D[Vpull],0,0,0,0};
        }
        calm=true;                                       // it is being seen to: the others go on
    }
    bool calm=false;
    float huntShare() const override { return calm?dial[Axis][Vrest]:1; }
    void axisOrders(){
        auto& D=dial[Axis]; auto& W=w[Axis];
        std::array<Word,40> units; int n=0,north=0;
        for(Word i=0;i<N && n<40;++i) if(unit(i) && pieces[i].side==Axis && pos(i)!=offboard){units[n++]=i;north+=ground.soviet(pos(i));}
        std::array<bool,N> given{};
        auto pick=[&](const Far& to,int mechs,int foot,Task t,int hqSlot,float hqPull){
            // the units that are closest by road of march; mechanized units count half the way
            std::array<std::pair<float,Word>,40> a; int m=0;
            for(int k=0;k<n;++k) if(!given[units[k]]) a[m++]={to[at(pos(units[k]))],units[k]};
            std::sort(a.begin(),a.begin()+m);
            std::array<Word,40> group; int size=0;
            for(int k=0;k<m;++k){
                int& left=pieces[a[k].second].mech?mechs:foot;
                if(left<=0) continue;
                --left; given[a[k].second]=true; task[a[k].second]=t; group[size++]=a[k].second;
            }
            if(!size || hqPull<=0) return;
            // the HQ that has most of the group near leads it; of equals the panzer HQ, which moves twice
            Word lead=offboard; int top=-1;
            for(Word i=0;i<N;++i) if(pieces[i].counts && pieces[i].hq && pieces[i].side==Axis && pos(i)!=offboard && !given[i]){
                int s=hqCodes[i]==4?3:0;
                for(int k=0;k<size;++k) s+=2*(distance(pos(i),pos(group[k]))<=6);
                if(s>top){top=s;lead=i;}
            }
            if(lead!=offboard){given[lead]=true;task[lead]={&way[hqSlot],hqPull,0,0,0,0,t.care};}
        };
        // the last dash: whoever is fast and near goes for the cities and the supply hexes nobody holds
        if(int(g.turn)>=int(D[Hlate]+.5f) && D[Epull]>0){
            Goals to;
            for(Word h:ground.town) if(control(h)!=Axis && !stack[h] && !fort[h]) to.push_back({h,0.f});
            if(!to.empty()){
                route(Axis,to,W[Wcross],W[Wblock],toEmpty);
                for(Word i=0;i<N;++i) if(pieces[i].counts && pieces[i].hq && pieces[i].side==Axis && pos(i)!=offboard && toEmpty[at(pos(i))]<=2*speed(i)){ given[i]=true; task[i]={&toEmpty,D[Epull],0,0,0,0}; }
                pick(toEmpty,int(D[Emech]),0,{&toEmpty,D[Epull],0,0,0,0},3,0);
            }
        }
        // garrisons: the nearest units, infantry rather than panzers, the weak rather than the strong
        for(int c=0;c<3;++c){
            Word city=c==0?KAUNAS:c==1?RIGA:TALLINN;
            if(control(city)!=Axis) continue;
            int many=c==0 && g.turn>=D[Gkturn]?int(D[Gkaunas]):0;
            if(int more=int(D[Gnkaunas+c]);more>many){
                bool close=false;
                for(U i=0;i<N && !close;++i) close=unit(i) && pieces[i].side==Soviet && pos(i)!=offboard && ground.far[at(city)][at(pos(i))]<=D[Gnear];
                if(close) many=more;
            }
            if(many<1) continue;
            many=std::min(many,2);                       // what fits into a hex (3.1)
            std::array<std::pair<float,Word>,40> a; int m=0;
            for(int k=0;k<n;++k) if(!given[units[k]]) a[m++]={ground.far[at(city)][at(pos(units[k]))]+.1f*attack(units[k])+(pieces[units[k]].mech?D[Gmech]:0),units[k]};
            std::sort(a.begin(),a.begin()+m);
            for(int k=0;k<std::min(m,many);++k){ Word i=a[k].second; given[i]=true; anchor[i]=city; task[i]={&idle,0,0,0,0,0}; }
        }
        if(!fighting) rear(&given);
        if(!fighting) line(given);
        calm=false;
        reserve(given);
        bool riga=control(RIGA)==Axis,tallinn=control(TALLINN)==Axis;
        auto line=[&](Word to,int slot){ route(Axis,{{to,0.f}},W[Wcross],W[Wblock],way[slot]); };
        // one raid on a supply source late in the game
        if(D[Rmech]>=1 && g.turn>=D[Rturn]){
            bool have=false;
            Goals to;
            for(Word h:sources){have|=sourceControl(h)==Axis;to.push_back({h,0.f});}
            route(Axis,to,W[Wcross],W[Wblock],way[2]);
            pick(way[2],have?1:int(D[Rmech]),0,{&way[2],D[Rpull],0,0,0,0},2,have?0:D[Thq]);
        }
        if(riga && D[Tkeep]>=1){                         // the garrison: the weakest units that are there
            int keep=int(D[Tkeep]);
            std::array<std::pair<float,Word>,40> a; int m=0;
            for(int k=0;k<n;++k) if(!given[units[k]] && distance(pos(units[k]),RIGA)<=1) a[m++]={attack(units[k])+20.f*pieces[units[k]].mech,units[k]};
            std::sort(a.begin(),a.begin()+m);
            for(int k=0;k<m && keep-->0;++k) given[a[k].second]=true;      // no task: the nearest city and the railway guide it
        }
        bool gone=D[Omech]>=1 && g.turn>=D[Oturn] && (leningradIsOpen() || leningradGuard()<=D[Oweak]-.5f);
        if(D[Omech]>=1 && !gone) for(Word h:LENINGRAD) gone=gone || control(h)==Axis;      // and there it stays
        if(gone){
            Goals to;
            for(Word h:LENINGRAD) if(control(h)!=Axis || !stack[h]) to.push_back({h,owner[h]==Soviet?2.f:0.f});    // the empty ones first
            if(to.empty()) for(Word h:LENINGRAD) to.push_back({h,0.f});
            route(Axis,to,W[Wcross],W[Wblock],way[3]);
            pick(way[3],int(D[Omech]),int(D[Ofoot]),{&way[3],D[Opull],0,0,0,D[Tleash],D[Ocare]},3,D[Ohq]);
        }
        if(!tallinn && g.turn>=D[Tturn] && (riga || north>=D[Tnorth])){
            line(TALLINN,0);
            aim=TALLINN;
            pick(way[0],int(D[Tmech]),int(D[Tfoot]),{&way[0],D[Tpull],D[Tthreat],D[Tsupply],D[Thunt],D[Tleash],D[Tcare]},0,D[Thq]);
        }
        if(tallinn && !gone && D[Lmech]>=1){
            Goals to;
            for(Word h:LENINGRAD) if(control(h)!=Axis) to.push_back({h,0.f});
            if(!to.empty()){ route(Axis,to,W[Wcross],W[Wblock],way[3]); pick(way[3],int(D[Lmech]),int(D[Lmech]),{&way[3],D[Lpull],0,0,0,D[Tleash]},3,D[Thq]); }
        }
        if(!riga && north<D[Suntil] && (D[Smech]>=1 || D[Sfoot]>=1)){
            // the best bridge to break over the river: near, weakly held, plus a taste of its own
            Word best=offboard; float low=1e9f;
            for(auto& c:ground.crossings) if(c.bridged){
                Word h=ground.soviet(c.a)?c.a:c.b;
                if(!ground.soviet(h)) continue;
                float s=0; int m=0,guard=0;
                for(int k=0;k<n;++k) if(pieces[units[k]].mech){s+=distance(pos(units[k]),h);++m;}
                if(m) s/=m;
                for(U i=0;i<N;++i) if(pieces[i].side==Soviet && pieces[i].counts && pos(i)!=offboard && distance(pos(i),h)<=1) guard+=defense(i);
                s+=D[Sguard]*guard*.5f*(1+.5f*terrain[h].shift);
                int q=terrain[h].name/100;                      // the column: Riga 14, the middle 18-19, the east 22-23
                s+=q<=15?D[Sriga]:q<=20?D[Smid]:D[Seast];
                if(s<low){low=s;best=h;}
            }
            if(best!=offboard){ line(best,1); pick(way[1],int(D[Smech]),int(D[Sfoot]),{&way[1],D[Spull],D[Sthreat],W[Wsupply],W[Whunt],W[Wleash]},1,D[Shq]); }
        }
    }
    // Fights on the way to the goal, and mechanized steps on both sides (each is a point at the end).
    float extraWorth(Word target,int col,float leave) const override {
        if(!leads[now.side]) return 0;
        float s=0;
        if(now.side==Soviet){
            auto& D=dial[Soviet];
            int friends=0;
            for(U i=0;i<N;++i) if(pos(i)!=offboard && pieces[i].side==Axis && pieces[i].counts){
                int d=distance(pos(i),target);
                if(d==0 && pieces[i].mech) s+=D[Cmech]*odds.loss[col]*(flipped(i)?1:1.5f);
                friends+=d>0 && d<=2;
            }
            return s+D[Clone]*leave/(1+friends)+D[Cunlock]*leave*unlock[target];
        }
        auto& D=dial[Axis];
        if(aim!=offboard) s+=D[Tworth]*leave*std::max(0.f,1-way[0][at(target)]/16);
        for(U i=0;i<N;++i) if(pos(i)==target && pieces[i].counts && pieces[i].mech) s+=D[Afoe]*odds.loss[col];
        return s;
    }
    // Losses: the owner decides (10.5). Infantry first, then reduced panzers: a full-strength one is a point.
    void lossOrder(List& a) const override {
        std::stable_sort(a.begin(),a.end(),[&](Word x,Word y){
            auto key=[&](Word i){return std::pair(int(pieces[i].mech)+2*int(pieces[i].hq),attack(i));};
            return key(x)<key(y);
        });
    }
    void copy(const General& o){
        board=o.board;
        for(int k=0;k<3;++k) g.queues[k]=o.g.queues[k];
        g.turn=o.g.turn; turns=o.turns; rng=o.rng; armies=o.armies; sourceOwner=o.sourceOwner;
        owner=o.owner; stack=o.stack; fort=o.fort; zones=o.zones; moves=o.moves; fights=o.fights; placed=o.placed; checks=o.checks;
        gone=o.gone; back=o.back; met=o.met; actHQ=o.actHQ;
        for(int s:{1,2}){w[s]=o.w[s];dial[s]=o.dial[s];leads[s]=o.leads[s];}
        early=o.early; usual=o.usual; care=o.care;
        calm=false; pockets=0; withdrawn=0; starved=0;
    }
};

// Has the Soviet left Leningrad? Anybody can see it: from turn 5 all three hexes are empty, or earlier no unit is
// near. Soviets who do this come with everything behind the front instead; all others hold at least one hex.
inline bool leningradOpen(const General& g){
    const int turn=g.turns.turn;
    if(turn<4) return false;
    bool empty=true; int near=0;
    for(Word h:LENINGRAD) empty=empty && !g.stack[h];
    for(U i=0;i<N;++i) if(g.unit(i) && pieces[i].side==Soviet && g.pos(i)!=offboard){ int d=99; for(Word h:LENINGRAD) d=std::min(d,int(ground.far[at(h)][at(g.pos(i))])); near+=d<=2; }
    return (turn>=5 && empty) || (turn<=6 && !near);
}

inline bool General::leningradIsOpen() const { return leningradOpen(*this); }

// How good a final score is for the Axis: mostly whether it wins, with a slope so that near misses count.
inline double good(int vp){ return 1/(1+std::exp(-(vp-53.5)/3.5)); }

inline void savePlan(const std::string& file,const Plan_& p){
    std::ofstream f(file);
    for(float x:p.w) f<<x<<" ";
    f<<"\n";
    for(float x:p.d) f<<x<<" ";
    f<<"\n";
}
inline Plan_ loadPlan(const std::string& file){
    Plan_ p{axisWeights,freshDials()};
    std::ifstream f(file);
    if(!f) throw std::runtime_error("no such plan: "+file);
    for(auto& x:p.w) f>>x;
    for(auto& x:p.d){ float v; if(!(f>>v)) break; x=v; }
    return p;
}
