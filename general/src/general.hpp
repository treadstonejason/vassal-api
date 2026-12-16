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
    {"Gturn",3,1,1,9},{"Gmany",2,1,0,6},{"Gpull",5,1.5f,0,20},{"Gleast",4,1.5f,1,20},{"Gtown",5,2,0,25},{"Gmech",6,2,-5,20},{"Garrive",5,3,0,40},{"Gkaunas",0,.8f,0,3},{"Gkturn",4,1.2f,1,9},
    {"Gnkaunas",0,.8f,0,3},{"Gnriga",0,.8f,0,3},{"Gntallinn",0,.8f,0,3},{"Gnear",5,1.5f,1,14}};
constexpr bool dialOf(int side,int i){ return side==Axis?i<Cmech || i>=Gturn:i>=Cmech && i<Gturn; }
inline Dials freshDials(){ Dials d; for(int i=0;i<DIALS;++i) d[i]=dialInfo[i].start; return d; }

const Word RIGA=ground.named(1419),TALLINN=ground.named(1704),KAUNAS=ground.named(1231);
// The railways as the Soviets may use them for reinforcements (12.1): never across the start line.
struct RedRail {
    std::vector<std::array<short,7>> nb;                 // by railway hex (ground.rail), -1 ends the list
    std::vector<short> from;                             // the supply sources on it
    RedRail(){
        for(size_t r=0;r<ground.rail.size();++r){
            int i=ground.rail[r],m=0; std::array<short,7> a; a.fill(-1);
            for(int k=0;k<ground.nbs[i];++k) if(auto [n,f]=ground.nb[i][k];(f&Rail) && !(f&Line)) a[m++]=ground.railAt[n];
            nb.push_back(a);
            if(terrain[ground.land[i]].source==Soviet) from.push_back(r);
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
    std::function<void(General&)> onTurn;                // called when a turn begins
    void newTurn() override { if(onTurn) onTurn(*this); }
    void use(int side,const Plan_& p){ w[side]=p.w; dial[side]=p.d; leads[side]=true; }

    void orders(int side) override {
        task.fill({});
        aim=offboard;
        hit=false;
        anchor.fill(offboard);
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
        if(anchor[i]!=offboard) return -dial[Axis][Gpull]*ground.far[at(anchor[i])][at(h)];
        if(!hit || pieces[i].hq) return 0;
        int side=pieces[i].side; auto& D=dial[side];
        int x=at(h);
        int mates=stack[h]-(pos(i)==h);                  // alone or with somebody, and who stands next to it
        around(h,[&](Word n,int){mates+=owner[n]==side && n!=pos(i);});
        float risk=peril[x]/((1+.5f*terrain[h].shift)*(1+.35f*std::min(mates,4)));
        return side==Axis?-(pieces[i].mech?D[Dmech]:D[Dfoot])*risk+D[Dstack]*std::min(mates,3)*.3f:-D[Cdanger]*risk;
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
    float worst(int* where=nullptr,Row* came=nullptr) const {
        std::bitset<Ground::most> seen; Row q; int end=0; float top=0;
        for(short r:redRail.from) if(!cover[r]){seen[r]=true;q[end++]=r;if(came) (*came)[r]=-1;}
        for(int j=0;j<end;++j){
            int r=q[j];
            if(harm[r]>top){top=harm[r];if(where) *where=r;}
            for(short n:redRail.nb[r]){ if(n<0) break; if(seen[n] || cover[n]) continue; seen[n]=true; q[end++]=n; if(came) (*came)[n]=r; }
        }
        return top;
    }
    void harmOf(float perUnit,float town,bool everywhere) const {
        harm.fill(0);
        Near near; near.fill(none);
        for(size_t r=0;r<ground.rail.size();++r) near[ground.rail[r]]=0;
        Lines s; supplyOf(Axis,owner,zones,s);
        for(auto& [h,n]:cuts(s,near,0)) harm[ground.railAt[at(h)]]+=perUnit*n;
        for(Word c:ground.town) if(control(c)==Axis && (everywhere || !stack[c]) && ground.railAt[at(c)]>=0) harm[ground.railAt[at(c)]]+=town;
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
    // The fewest guards that keep arrivals harmless: first those who stand right already, then new ones.
    void rear(std::array<bool,N>* given){
        auto& D=dial[Axis];
        int left=int(D[Gmany]);
        if(left<1 || g.turn<D[Gturn]) return;
        cover.fill(0);
        harmOf(1,D[Gtown],false);
        if(worst()<D[Gleast]) return;                    // nothing to lose even if nobody stops them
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
            if(on) coverBy(a[k].h,1);
        }
        std::sort(a.begin(),a.begin()+n,[](auto& x,auto& y){return x.key>y.key;});
        auto post=[&](Word i,Word h){
            if(!given) return;
            (*given)[i]=true; anchor[i]=h; task[i]={&idle,0,0,0,0,0};
        };
        for(int k=0;k<n;++k) if(a[k].rail){              // can it leave?
            coverBy(a[k].h,-1);
            if(worst()<D[Gleast]) continue;
            coverBy(a[k].h,1);
            if(left<=0) continue;                        // too few guards: it goes, and nobody takes its place
            --left; post(a[k].who,a[k].h); a[k].rail=false;
            a[k].who=offboard;
        }
        arrival.fill(0);
        while(left-->0){
            int at_=-1; Row came;
            float before=worst(&at_,&came);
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
            std::sort(c.begin(),c.begin()+m,[](auto& x,auto& y){return x.cost!=y.cost?x.cost<y.cost:x.h<y.h;});
            int best=-1; float low=before*.8f;
            for(int k=0;k<m;++k){
                coverBy(c[k].h,1);
                float s=worst();
                coverBy(c[k].h,-1);
                if(s<low){low=s;best=k;}
                if(s<D[Gleast]){ if(given) break; arrival[at(c[k].h)]=D[Garrive]; }
            }
            if(!given || best<0 || c[best].who==offboard) return;
            post(c[best].who,c[best].h);
            coverBy(c[best].h,1);
        }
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
    }
    float arriveWorth(int,Word h) const override { return arrival[at(h)]; }
    Far toTallinn,toPrey,toCut;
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
