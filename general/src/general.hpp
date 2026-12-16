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
    {"Cmech",1,.8f,-1,8},{"Clone",.5f,.8f,-2,8},{"Cgarr",1,1.2f,0,6},{"Cgturn",4,1,1,9},{"Cgpull",3,1,0,12},{"Chunt",4,2,0,14},{"Chpull",1.5f,.8f,0,10},{"Chrange",8,2,2,20},{"Clate",0,.4f,-3,3},{"Cdanger",0,.2f,0,4}};
constexpr bool dialOf(int side,int i){ return side==Axis?i<Cmech:i>=Cmech; }
inline Dials freshDials(){ Dials d; for(int i=0;i<DIALS;++i) d[i]=dialInfo[i].start; return d; }

const Word RIGA=ground.named(1419),TALLINN=ground.named(1704);
const std::array<Word,3> LENINGRAD{ground.named(3602),ground.named(3603),ground.named(3702)};

struct Plan_ { Weights w; Dials d; };                    // everything that makes one way of playing
struct General:Soldiers {
    Dials dial[3]{freshDials(),freshDials(),freshDials()};
    bool leads[3]{false,false,false};                    // who has a general
    Far way[4];                                          // to Tallinn, the crossing, a supply source, Leningrad
    Word aim=offboard;                                   // where a won fight is worth more
    explicit General(U seed):Soldiers(seed){}
    std::function<void(General&)> onTurn;                // called when a turn begins
    void newTurn() override { if(onTurn) onTurn(*this); }
    void use(int side,const Plan_& p){ w[side]=p.w; dial[side]=p.d; leads[side]=true; }

    void orders(int side) override {
        task.fill({});
        aim=offboard;
        hit=false;
        if(side==Axis && leads[Axis]) axisOrders();
        if(side==Soviet && leads[Soviet]) sovietOrders();
        if(leads[side]) danger(side);
    }
    // How hard the enemy could hit every hex with his next move: the attack strength that can get next to
    // it (units that stand up to their move away over land), against an average defence.
    bool hit=false; Far peril;
    void danger(int side){
        auto& D=dial[side];
        if(side==Axis?D[Dmech]<=0 && D[Dfoot]<=0:D[Cdanger]<=0) return;
        hit=true;
        peril.fill(0);
        for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==3-side && pos(i)!=offboard){
            int far=std::min(speed(i),8)-(ez(pos(i),3-side)?2:0)+1; float a=attack(i)*.1f;
            const auto& r=ground.far[at(pos(i))];
            for(int x=0;x<cap;++x) peril[x]+=r[x]<=far?a:0;
        }
    }
    float extraPlace(U i,Word h) const override {
        if(!hit || pieces[i].hq) return 0;
        int side=pieces[i].side; auto& D=dial[side];
        int x=at(h);
        int mates=stack[h]-(pos(i)==h);                  // alone or with somebody, and who stands next to it
        around(h,[&](Word n,int){mates+=owner[n]==side && n!=pos(i);});
        float risk=peril[x]/((1+.5f*terrain[h].shift)*(1+.35f*std::min(mates,4)));
        return side==Axis?-(pieces[i].mech?D[Dmech]:D[Dfoot])*risk+D[Dstack]*std::min(mates,3)*.3f:-D[Cdanger]*risk;
    }
    Far toTallinn,toPrey;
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
        if(D[Cgarr]>=1 && g.turn>=D[Cgturn] && control(TALLINN)==Soviet){
            route(Soviet,{{TALLINN,0.f}},W[Wcross],W[Wblock],toTallinn);
            send(toTallinn,int(D[Cgarr]),D[Cgpull],30);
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
            if(prey!=offboard){ route(Soviet,{{prey,0.f}},W[Wcross],W[Wblock],toPrey); send(toPrey,int(D[Chunt]),D[Chpull],D[Chrange]); }
        }
    }
    float threshold(int side) const override { return w[side][Wthreshold]+(side==Soviet && leads[side]?dial[side][Clate]*(int(g.turn)-5)*.25f:0); }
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
            if(lead!=offboard){given[lead]=true;task[lead]={&way[hqSlot],hqPull};}
        };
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
        if(!tallinn && g.turn>=D[Tturn] && (riga || north>=D[Tnorth])){
            line(TALLINN,0);
            aim=TALLINN;
            pick(way[0],int(D[Tmech]),int(D[Tfoot]),{&way[0],D[Tpull],D[Tthreat],D[Tsupply],D[Thunt],D[Tleash]},0,D[Thq]);
        }
        if(tallinn && D[Lmech]>=1){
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
            return s+D[Clone]*leave/(1+friends);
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
    }
};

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
