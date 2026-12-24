// The game's AI without look-ahead (python/ava_ai.py, Policy) in C++, for both sides. Same judgement, same
// weights; the maps of distances are worked out in a faster way. general.hpp gives it orders.
#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <bitset>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <unordered_map>
#include <fstream>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <sstream>
#include <vector>
#include "core.hpp"
#include "rules.hpp"
#include "extra.inc"

enum Weight { Wobjective,Wterrain,Wstack,Wzoc,Wthreat,Wsupply,Wstay,Wthreshold,Wloss,Wretreat,Wdefstep,Wadvance,Woos,Whqcover,Wreinfhq,
    Whqrescue,Wmanstein,Wzhukov,Whqabandon,Whqexposed,Wleash,Wleashrange,Wlocclear,Wcapture,Wtrap,Wrear,Wtargets,Whunt,Wloccut,Wrailguard,
    Wraid,Wswap,Wcross,Wblock,Wriverhold,Wbridgehold,Wbridgehead,Wrace,Wracefoot,Woosearly,Wattackleash,Wloose,WEIGHTS };
using Weights=std::array<float,WEIGHTS>;
const Weights axisWeights{2.6213f,0.5006f,0.8195f,0.4246f,0.1594f,0.2759f,0.0626f,0.2403f,1.4779f,0.6033f,2.9541f,0.7352f,29.9201f,0.4053f,3.3796f,
    0.4818f,1,0.7809f,0.9805f,3.8959f,1.0792f,6,3.206f,8.4387f,0.6041f,1.5828f,4,0.3575f,1.0237f,1.4547f,0.15f,0.3f,0.8899f,1.339f,0,0,4.6836f,2,1,0.7378f,6,8};
const Weights sovietWeights{1.3057f,0.3308f,1.2394f,0.2204f,0.2662f,0.2297f,1.1382f,1.013f,0.906f,0.5966f,0.5243f,0.2167f,8.3353f,0.2398f,2.8713f,
    0.4589f,0.6186f,1,1.3168f,6.6482f,1.2312f,6,1.1153f,14.8887f,0.6313f,1.9396f,4,1.6604f,1,1,0.3189f,0.3f,1,1.9402f,59.1021f,60,4,0,0,1,6,8};

constexpr int cap=1152;                                  // land hexes, rounded up
constexpr int none=255;
using Near=std::array<std::uint8_t,cap>;
using Far=std::array<float,cap>;

// What never changes about the map.
struct Ground {
    struct Step { short n; std::uint8_t f; };
    struct Crossing { Word a,b; bool bridged; };
    int L=0;
    std::array<short,M> at{};
    std::vector<Word> land;
    std::array<std::array<Step,6>,cap> nb{};
    std::array<std::uint8_t,cap> nbs{};
    std::vector<Near> far,dry;                           // steps over land; the same without crossing the major river
    std::vector<int> part;
    std::array<bool,16> home[3]{};                       // the parts each side's supply comes from
    std::vector<Crossing> crossings;
    Near toSource[3];
    struct Spot { short what; float share; };            // a crossing or a bridge, seen from the Soviet bank
    struct What { Word mine,theirs; bool bridge; };
    std::vector<What> whats;
    std::vector<std::vector<Spot>> spots;
    std::array<Word,7> town{};
    static constexpr int most=512;
    std::vector<short> rail;                             // land hexes with a railway
    std::array<short,cap> railAt;
    std::vector<int> sources[3];                         // the supply sources of each side
    std::vector<std::array<short,7>> railNb;             // -1 ends the list
    std::vector<std::bitset<most>> near6,near7;
    std::vector<int> ends;                               // both sides of every crossing
    std::vector<std::array<float,80>> between;
    static bool major(int f){ return f&Major; }
    static bool bridge(int f){ return f&(Road|Rail); }
    Near walk(int from,bool dryOnly) const {
        Near d; d.fill(none);
        std::array<short,cap> q;
        int end=0;
        q[end++]=from; d[from]=0;
        for(int j=0;j<end;++j) for(int k=0;k<nbs[q[j]];++k){
            auto [n,f]=nb[q[j]][k];
            if(d[n]!=none || (dryOnly && major(f))) continue;
            d[n]=d[q[j]]+1; q[end++]=n;
        }
        return d;
    }
    Ground(){
        at.fill(-1);
        for(Word h=0;h<M;++h) if(terrain[h].land){at[h]=L++;land.push_back(h);}
        require(L<=cap,"too much land");
        for(Word h:land) around(h,[&](Word n,int f){ if(terrain[n].land) nb[at[h]][nbs[at[h]]++]={at[n],std::uint8_t(f)}; });
        for(int i=0;i<L;++i){far.push_back(walk(i,false));dry.push_back(walk(i,true));}
        part.assign(L,-1);
        int parts=0;
        for(int i=0;i<L;++i) if(part[i]<0){ for(int j=0;j<L;++j) if(dry[i][j]!=none) part[j]=parts; ++parts; }
        for(int s:{1,2}){
            toSource[s].fill(none);
            for(int i=0;i<L;++i) if(terrain[land[i]].source==s){ if(part[i]<16) home[s][part[i]]=true; for(int j=0;j<L;++j) toSource[s][j]=std::min(toSource[s][j],far[i][j]); }
            for(auto& x:toSource[s]) if(x==none) x=40;
        }
        for(int i=0;i<L;++i) for(int k=0;k<nbs[i];++k) if(nb[i][k].n>i && major(nb[i][k].f)) crossings.push_back({land[i],land[nb[i][k].n],bridge(nb[i][k].f)});
        spots.resize(L);
        for(auto& c:crossings){
            if(soviet(c.a)==soviet(c.b)) continue;
            Word a=soviet(c.a)?c.a:c.b,b=soviet(c.a)?c.b:c.a;
            if(c.bridged){
                bool known=false;
                for(auto& w:whats) known|=w.bridge && w.mine==a;
                if(known) continue;
                whats.push_back({a,b,true});
                spots[at[a]].push_back({short(whats.size()-1),1});
                continue;
            }
            whats.push_back({a,b,false});
            short w=whats.size()-1;
            spots[at[a]].push_back({w,.7f});
            for(int k=0;k<nbs[at[a]];++k) if(int n=nb[at[a]][k].n;part[n]==part[at[a]]) spots[n].push_back({w,1});
        }
        for(U h=0;h<M;++h) if(cells[h].city!=offboard) town[cells[h].city]=h;
        railAt.fill(-1);
        for(int i=0;i<L;++i){ bool any=false; for(int k=0;k<nbs[i];++k) any|=bool(nb[i][k].f&Rail); if(any || terrain[land[i]].source==Axis){railAt[i]=rail.size();rail.push_back(i);} }
        require(rail.size()<=most,"too many railway hexes");
        for(int i:rail){ std::array<short,7> a; a.fill(-1); int m=0; for(int k=0;k<nbs[i];++k) if(nb[i][k].f&Rail) a[m++]=railAt[nb[i][k].n]; railNb.push_back(a); }
        for(int i=0;i<L;++i) if(int o=terrain[land[i]].source;o==1 || o==2) sources[o].push_back(i);
        near6.resize(L); near7.resize(L);
        for(int i=0;i<L;++i) for(size_t r=0;r<rail.size();++r){ near6[i][r]=far[i][rail[r]]<=railRange; near7[i][r]=far[i][rail[r]]<=railRange+1; }
        for(auto& c:crossings){ends.push_back(at[c.a]);ends.push_back(at[c.b]);}
        require(ends.size()<=80,"too many crossings");
        for(int e:ends){ std::array<float,80> a; a.fill(1e6f); for(size_t k=0;k<ends.size();++k) if(auto y=dry[e][ends[k]];y!=none) a[k]=y; between.push_back(a); }
    }
    Word named(int name) const { for(Word h=0;h<M;++h) if(terrain[h].name==name) return h; throw std::runtime_error("no such hex"); }
    bool soviet(Word h) const { int p=part[at[h]]; return p<16 && home[Soviet][p]; }
};
const Ground ground;
inline int at(Word h){ return ground.at[h]; }
inline int foeOf(int side){ return 3-side; }

// Means of every combat column: losses and retreats of both sides.
struct Odds {
    float own[11]{},loss[11]{},back[11]{},leave[11]{};
    Odds(){ for(int c=0;c<11;++c) for(int d=0;d<6;++d){auto& r=crt[11*d+c];own[c]+=r.own/6.f;loss[c]+=r.loss/6.f;back[c]+=r.back/6.f;leave[c]+=(r.back>0)/6.f;} }
};
const Odds odds;
inline int columnOf(int strength,int guard,int shift){
    if(strength<=0) return -1;
    int col=10;
    if(guard){ if(strength<2*guard) return -1; col=strength<3*guard?0:strength<4*guard?1:std::min(10,strength/(2*guard)); }
    return col-shift;
}

struct Lines { Near d; std::array<std::uint8_t,cap> traced; };    // d: 0 on the railway (Axis) or steps; traced: an LOC reaches it
struct Maps {
    int side=0,median=0;
    Hash held=0;
    Far objective,race;
    Near enemy,hunt,lost;
    const Near* supply=nullptr;
    Lines sup;
    bool hasHunt=false,hasLost=false,hasRace=false,hasTargets=false;
    float oos=1,due=1;                                   // how much being cut off matters now
    struct Post { Word h; int n; float val; bool engaged; };
    std::vector<Post> friends;                           // hexes with our units
    std::vector<std::pair<Word,Word>> hqs;               // piece, hex
    std::vector<std::pair<Word,float>> openers;
    std::bitset<M> blockers;
    // guarding the railway (Axis), cutting it (Soviet)
    bool hasGuard=false,hasRaid=false,hasRiver=false;
    std::array<short,cap> dangerAt;
    std::vector<float> danger;
    std::vector<int> guards;
    Far raid;
    std::vector<float> spotValue;
    std::vector<int> spotHeld;
};
// What the general wants of one piece: a goal of its own instead of the nearest city.
struct Task { const Far* way=nullptr; float pull=0,threat=0,supply=0,hunt=0,leash=0,care=1; };     // care: how much being cut off matters to it

struct Soldiers:PlayerGame {
    Weights w[3]{ {},axisWeights,sovietWeights };
    std::array<Task,N> task{};
    Word actHQ=offboard;
    Maps now,later;
    explicit Soldiers(U seed):PlayerGame(seed,false,false){}

    bool unit(U i) const { return pieces[i].counts && !pieces[i].hq; }
    int speed(U i) const { return flipped(i)?stats[i].rmp:stats[i].mp; }
    // ---------------------------------------------------------------- supply
    void supplyOf(int side,const Field& own,const Field& zone,Lines& s) const {
        struct Last { Field own,zone; Lines s; bool any=false; };
        static thread_local Last last_[3];               // the same board is asked for again and again
        auto& l=last_[side];
        if(l.any && l.own==own && l.zone==zone){ s=l.s; return; }
        findSupply(side,own,zone,s);
        l.own=own; l.zone=zone; l.s=s; l.any=true;
    }
    void findSupply(int side,const Field& own,const Field& zone,Lines& s) const {
        int foe=foeOf(side);
        auto open=[&](int i){Word h=ground.land[i];return own[h]!=foe && (!(zone[h]&foe) || own[h]==side);};
        s.d.fill(none); s.traced.fill(0);
        std::array<short,cap> q;
        int end=0;
        for(int i:ground.sources[side]) if(open(i)){q[end++]=i;s.d[i]=0;}
        auto flood=[&](int limit){
            for(int j=0;j<end;++j){
                int i=q[j];
                if(s.d[i]>=limit) continue;
                for(int k=0;k<ground.nbs[i];++k){
                    auto [n,f]=ground.nb[i][k];
                    if(s.d[n]!=none || (side==Soviet && (f&Line)) || !open(n)) continue;
                    s.d[n]=s.d[i]+1;
                    q[end++]=n;
                }
            }
        };
        if(side==Axis) for(int j=0;j<end;++j) if(int r=ground.railAt[q[j]];r>=0) for(short y:ground.railNb[r]){ if(y<0) break; int n=ground.rail[y]; if(s.d[n]==none && open(n)){s.d[n]=0;q[end++]=n;} }
        flood(side==Axis?railRange:none-1);
        for(int i=0;i<ground.L;++i){
            if(s.d[i]!=none){ s.traced[i]=1; continue; }
            Word h=ground.land[i];
            if((zone[h]&foe) && own[h]!=foe) for(int k=0;k<ground.nbs[i];++k) if(s.d[ground.nb[i][k].n]!=none){ s.traced[i]=1; break; }
        }
    }
    // ---------------------------------------------------------------- distances
    static void nearest(Near& out,const List& hexes){
        out.fill(none);
        for(Word h:hexes){ const auto& r=ground.far[at(h)]; for(int i=0;i<cap;++i) out[i]=std::min(out[i],r[i]); }
        for(int i=0;i<cap;++i) out[i]=out[i]==none?40:out[i];
    }
    using Goals=std::vector<std::pair<Word,float>>;
    // The way to some hexes with the major river in it: `cross` steps more without a bridge, `block` where the enemy bars it.
    void route(int side,const Goals& goals,float cross,float block,Far& out) const {
        auto& c=ground.crossings;
        const int n=ground.ends.size();
        alignas(32) std::array<float,80> d,was;
        d.fill(1e6f);
        for(int e=0;e<n;++e) for(auto [g,x]:goals) if(auto y=ground.dry[ground.ends[e]][at(g)];y!=none) d[e]=std::min(d[e],x+y);
        std::array<float,40> price;
        for(int e=0;e<n;e+=2){
            auto& x=c[e/2];
            bool shut=ez(x.a,side) || ez(x.b,side) || owner[x.a]==foeOf(side) || owner[x.b]==foeOf(side);
            price[e/2]=x.bridged?1:1+(shut?block:cross);
        }
        std::array<bool,80> root{};                      // reached over the river here, not by land from another crossing
        for(;;){
            bool more=false;
            for(int e=0;e<n;e+=2){
                float cost=price[e/2];
                if(d[e]+cost<d[e+1]-1e-4f){d[e+1]=d[e]+cost;root[e+1]=more=true;}
                if(d[e+1]+cost<d[e]-1e-4f){d[e]=d[e+1]+cost;root[e]=more=true;}
            }
            if(!more) break;
            was=d;
            for(int e=0;e<n;++e){
                float low=1e6f; auto& row=ground.between[e];
                for(int k=0;k<80;++k) low=std::min(low,was[k]+row[k]);
                if(low<d[e]-1e-4f){d[e]=low;root[e]=false;}
            }
        }
        out.fill(1e6f);
        auto spread=[&](int from,float base){ const auto& r=ground.dry[from]; for(int i=0;i<cap;++i){float v=r[i]==none?1e6f:base+r[i]; out[i]=std::min(out[i],v);} };
        for(auto [h,x]:goals) spread(at(h),x);
        for(int e=0;e<n;++e) if(root[e]) spread(ground.ends[e],d[e]);
        for(int i=0;i<cap;++i) out[i]=out[i]>1e5f?40:out[i];
    }
    // ---------------------------------------------------------------- the situation
    virtual void phase(int){}                            // a way of playing may differ from turn to turn
    void maps(int side,Maps& f,bool sameEnemy=false){
        phase(side);
        auto& W=w[side];
        int foe=foeOf(side);
        f.side=side; f.supply=&ground.toSource[side];
        f.hasGuard=f.hasRaid=f.hasRiver=f.hasRace=false;
        f.friends.clear(); f.hqs.clear(); f.openers.clear(); f.blockers.reset();
        List enemies;
        std::bitset<M> seen;
        static thread_local std::array<int,M> slot;
        for(U i=0;i<N;++i){
            Word h=pos(i);
            if(h==offboard || !pieces[i].counts) continue;
            if(pieces[i].side==foe){ if(!seen[h]){seen[h]=true;enemies.push_back(h);} continue; }
            if(pieces[i].hq){f.hqs.push_back({Word(i),h});continue;}
            if(!seen[h]){seen[h]=true;slot[h]=f.friends.size();f.friends.push_back({h,0,0,false});}
            auto& p=f.friends[slot[h]];
            ++p.n; p.val+=1+attack(i)/3.f;
        }
        List lost;                                       // strong units nobody commands
        for(auto& p:f.friends) around(p.h,[&](Word n,int){p.engaged|=owner[n]==foe;});
        for(U i=0;i<N;++i) if(unit(i) && pieces[i].side==side && pos(i)!=offboard && attack(i)>=5){
            bool near=false;
            for(auto& q:f.hqs) near|=distance(q.second,pos(i))<=int(radius);
            if(!near) lost.push_back(pos(i));
        }
        f.hasLost=!lost.empty(); if(f.hasLost) nearest(f.lost,lost);
        if(!sameEnemy) nearest(f.enemy,enemies);
        supplyOf(side,owner,zones,f.sup);
        Goals goals;
        Hash held=0;
        for(Word h:towns){ held=held*3+control(h); if(side==Axis?control(h)!=Axis:control(h)==Soviet) goals.push_back({h,0.f}); }
        bool same=sameEnemy && held==f.held;
        f.held=held;
        f.hasTargets=!goals.empty();
        if(same); else if(f.hasTargets) route(side,goals,W[Wcross],W[Wblock],f.objective); else f.objective.fill(40);
        openers(side,f,enemies);
        if(side==Axis) for(int i=0;i<ground.L;++i) if(f.sup.d[i]==0) for(int k=0;k<ground.nbs[i];++k){      // who stops the railway
            auto [n,e]=ground.nb[i][k];
            if(!(e&Rail) || f.sup.d[n]==0) continue;
            if(owner[ground.land[n]]==foe) f.blockers[ground.land[n]]=true;
            for(int j=0;j<ground.nbs[n];++j) if(Word m=ground.land[ground.nb[n][j].n];owner[m]==foe) f.blockers[m]=true;
        }
        std::vector<int> far;                            // the middle of the army; whoever is behind it is hunted
        for(auto& p:f.friends) for(int k=0;k<p.n;++k) far.push_back((*f.supply)[at(p.h)]);
        std::sort(far.begin(),far.end());
        f.median=far.empty()?0:far[far.size()/2];
        List behind;
        for(Word h:enemies){
            bool open=(*f.supply)[at(h)]<f.median;
            for(auto& o:f.openers) open|=o.first==h;
            if(open) behind.push_back(h);
        }
        f.hasHunt=!behind.empty(); if(f.hasHunt) nearest(f.hunt,behind);
        if(W[Wriverhold]!=0 || W[Wbridgehold]!=0){
            f.hasRiver=true;
            auto& q=ground.whats;
            f.spotValue.assign(q.size(),0); f.spotHeld.assign(q.size(),0);
            for(size_t k=0;k<q.size();++k){
                int d=std::min(f.enemy[at(q[k].theirs)],f.enemy[at(q[k].mine)]);
                f.spotValue[k]=d<=3?1:d<=6?.7f:d<=10?.4f:.15f;
            }
            for(auto& p:f.friends) for(auto& s:ground.spots[at(p.h)]) f.spotHeld[s.what]+=p.n;
        }
        f.oos=side==Axis && g.turn<=2?W[Woosearly]:1;
        f.due=cutOffNow(side);
        if(side==Axis && (W[Wrace]!=0 || W[Wracefoot]!=0)){
            int over=0;
            for(auto& p:f.friends) if(ground.soviet(p.h)) over+=p.n;
            if(over<5){
                Goals ends;
                for(auto& c:ground.crossings) if(c.bridged){
                    Word h=ground.soviet(c.a)?c.a:c.b;
                    int guard=0;
                    for(U i=0;i<N;++i) if(pos(i)==h && pieces[i].counts && pieces[i].side==Soviet) guard+=defense(i);
                    float v=.5f*guard*(1+terrain[h].shift);
                    bool known=false;
                    for(auto& e:ends) if(e.first==h){known=true;e.second=v;}
                    if(!known) ends.push_back({h,v});
                }
                if(!ends.empty()){f.hasRace=true;if(!same) route(side,ends,4,8,f.race);}
            }
        }
    }
    // Enemy units that cut our supply line, and how many of ours each one cuts off.
    void openers(int side,Maps& f,const List& enemies){
        int foe=foeOf(side);
        List cut;
        for(auto& p:f.friends) if(!f.sup.traced[at(p.h)]) for(int k=0;k<p.n;++k) cut.push_back(p.h);
        for(auto& q:f.hqs) if(!f.sup.traced[at(q.second)]) cut.push_back(q.second);
        if(cut.empty()) return;
        std::bitset<M> rail;
        if(side==Axis) for(int i=0;i<ground.L;++i) if(f.sup.d[i]==0){rail[ground.land[i]]=true;for(int k=0;k<ground.nbs[i];++k) rail[ground.land[ground.nb[i][k].n]]=true;}
        List cands;
        for(Word e:enemies){
            bool touch=false,close=rail[e];
            around(e,[&](Word n,int){ if(!terrain[n].land) return; touch|=f.sup.traced[at(n)]; close|=rail[n]; });
            if(!touch) continue;
            for(Word h:cut) close|=distance(e,h)<=2;
            if(close) cands.push_back(e);
        }
        if(cands.empty()) return;
        auto regained=[&](const List& gone){
            Field own=owner,zone=zones;
            for(Word e:gone) own[e]=0;
            for(Word e:gone) around(e,[&](Word n,int){ bool still=false; around(n,[&](Word m,int){still|=own[m]==foe;}); if(!still) zone[n]&=~foe; });
            Lines s;
            findSupply(side,own,zone,s);                 // a board that does not exist: not worth remembering
            int n=0;
            for(Word h:cut) n+=s.traced[at(h)];
            return n;
        };
        if(cands.size()>12) cands.resize(12);
        for(Word e:cands) if(int n=regained({e})) f.openers.push_back({e,float(n)});
        if(f.openers.empty() && cands.size()>1) if(int n=regained(cands)) for(Word e:cands) f.openers.push_back({e,float(n)/cands.size()});
    }
    // Hexes near the Axis railway where one Soviet unit would cut off `n` Axis units.
    struct Pocket { int lost; std::bitset<Ground::most> alive; };     // a cut: how many units it starves, the railway left after it
    std::vector<std::pair<Word,int>> cuts(const Lines& s,const Near& close,int most,std::vector<Pocket>* keep=nullptr) const {
        struct Last { Near d,close; Field own; std::array<Word,N> at_; int most=-1; std::vector<std::pair<Word,int>> out; };
        static thread_local Last l;
        std::array<Word,N> stand; for(U u=0;u<N;++u) stand[u]=pieces[u].counts && pieces[u].side==Axis?pos(u):offboard;
        if(!keep && l.most==most && l.at_==stand && l.d==s.d && l.own==owner && l.close==close) return l.out;
        auto out=findCuts(s,close,most,keep);
        if(!keep){ l.d=s.d; l.close=close; l.own=owner; l.at_=stand; l.most=most; l.out=out; }
        return out;
    }
    std::vector<std::pair<Word,int>> findCuts(const Lines& s,const Near& close,int most,std::vector<Pocket>* keep) const {
        std::vector<std::pair<Word,int>> out;
        using Set=std::bitset<Ground::most>;
        auto& G=ground;
        const int n=G.rail.size();
        std::array<std::uint8_t,Ground::most> on{};      // the railway in use now
        Set use;
        std::array<short,64> start; int starts=0;
        bool any=false;
        for(int r=0;r<n;++r) if(s.d[G.rail[r]]==0){on[r]=1;use[r]=any=true;if(terrain[G.land[G.rail[r]]].source==Axis && starts<64) start[starts++]=r;}
        if(!any) return out;
        struct Reach { Set r; int one; };                // the railway a unit can draw on, and one hex of it
        std::vector<Reach> reachOf;
        for(U u=0;u<N;++u) if(pieces[u].counts && pieces[u].side==Axis && pos(u)!=offboard && s.traced[at(pos(u))]){
            auto r=(ez(pos(u),Axis)?G.near7:G.near6)[at(pos(u))]&use;
            if(r.any()) reachOf.push_back({r,int(r._Find_first())});
        }
        if(reachOf.size()<2) return out;
        std::bitset<cap> cand;
        for(int r=0;r<n;++r) if(on[r]){int i=G.rail[r];cand[i]=true;for(int k=0;k<G.nbs[i];++k) cand[G.nb[i][k].n]=true;}
        // The railway as it is, as a tree from the sources: taking a hex away can only cut off what hangs below it.
        static thread_local std::array<Set,Ground::most> below;
        std::array<short,Ground::most> q,up;
        Set whole; int all=0;
        for(int k=0;k<starts;++k) if(!whole[start[k]]){ whole[start[k]]=true; up[start[k]]=-1; q[all++]=start[k]; }
        for(int j=0;j<all;++j) for(short y:G.railNb[q[j]]){ if(y<0) break; if(on[y] && !whole[y]){ whole[y]=true; up[y]=q[j]; q[all++]=y; } }
        for(int j=0;j<all;++j){ below[q[j]].reset(); below[q[j]][q[j]]=true; }
        for(int j=all-1;j>=0;--j) if(up[q[j]]>=0) below[up[q[j]]]|=below[q[j]];
        struct Known { std::array<short,7> gone; int lost; };
        std::vector<Known> known; known.reserve(256);
        std::array<short,2048> table; table.fill(-1);    // known sets by hash; more places than there are hexes
        for(int c=cand._Find_first();c<cap;c=cand._Find_next(c)) if(close[c]<=most && !owner[G.land[c]]){
            Known x; x.gone.fill(-1); x.lost=0;
            int m=0;
            if(int r=G.railAt[c];r>=0 && on[r]) x.gone[m++]=r;
            for(int k=0;k<G.nbs[c];++k) if(int h=G.nb[c][k].n;G.railAt[h]>=0 && on[G.railAt[h]] && owner[G.land[h]]!=Axis && m<7) x.gone[m++]=G.railAt[h];
            if(!m) continue;
            std::sort(x.gone.begin(),x.gone.begin()+m);
            bool seen=false;
            unsigned key=0; for(int k=0;k<m;++k) key=key*521u+unsigned(x.gone[k])+1u;
            key=(key^(key>>11))&2047;
            while(table[key]>=0){ auto& y=known[table[key]]; if(y.gone==x.gone){x.lost=y.lost;seen=true;break;} key=(key+1)&2047; }
            if(!seen){
                Set loose; for(int k=0;k<m;++k) if(whole[x.gone[k]]) loose|=below[x.gone[k]];
                Set alive=whole&~loose; int end=0;
                for(int k=0;k<m;++k) loose[x.gone[k]]=false;
                for(int y=loose._Find_first();y<Ground::most;y=loose._Find_next(y)) for(short z:G.railNb[y]){ if(z<0) break; if(alive[z]){ q[end++]=y; break; } }
                for(int j=0;j<end;++j){ loose[q[j]]=false; alive[q[j]]=true; }          // another way round still reaches these
                for(int j=0;j<end;++j) for(short y:G.railNb[q[j]]){ if(y<0) break; if(loose[y]){ loose[y]=false; alive[y]=true; q[end++]=y; } }
                for(auto& r:reachOf) if(!alive[r.one]) x.lost+=(r.r&alive).none();
                table[key]=short(known.size()); known.push_back(x);
                if(keep && x.lost) keep->push_back({x.lost,alive});
            }
            if(x.lost>=2) out.push_back({G.land[c],x.lost});
        }
        return out;
    }
    void railway(Maps& f){
        if(f.side==Axis && w[Axis][Wrailguard]!=0){
            auto spots=cuts(f.sup,f.enemy,9);
            f.hasGuard=!spots.empty();
            if(!f.hasGuard) return;
            f.dangerAt.fill(-1); f.danger.clear(); f.guards.clear();
            std::bitset<cap> threat;
            for(U u=0;u<N;++u) if(unit(u) && pieces[u].side==Soviet && pos(u)!=offboard){
                int best=999;
                for(auto& s:spots) best=std::min(best,distance(pos(u),s.first));
                if(best>2*speed(u)) continue;
                ways(u,pos(u),speed(u));
                for(int i:reached) threat[i]=true;
            }
            for(auto& [h,n]:spots){
                f.dangerAt[at(h)]=f.danger.size();
                f.danger.push_back(n*(threat[at(h)]?1.f:f.enemy[at(h)]<=5?.3f:.1f));
                int held=0;
                for(auto& p:f.friends) if(distance(p.h,h)<=1) held+=p.n;
                f.guards.push_back(held);
            }
        }
        if(f.side==Soviet && w[Soviet][Wraid]!=0){
            List mine;
            for(auto& p:f.friends) mine.push_back(p.h);
            if(mine.empty()) return;
            Near close; nearest(close,mine);
            Lines s; supplyOf(Axis,owner,zones,s);
            auto spots=cuts(s,close,8);
            f.hasRaid=!spots.empty();
            if(!f.hasRaid) return;
            f.raid.fill(0);
            for(auto& [h,n]:spots){ auto& r=ground.far[at(h)]; for(int i=0;i<cap;++i){float v=r[i]<=6?n*(1-r[i]/7.f):0; f.raid[i]=std::max(f.raid[i],v);} }
        }
    }
    // ---------------------------------------------------------------- where a unit can go: cost in half movement points
    Near cost; std::vector<short> reached;
    void ways(U i,Word start,int mp){
        int side=pieces[i].side,s=at(start);
        bool mech=pieces[i].mech;
        cost.fill(none); reached.clear();
        static thread_local std::array<std::vector<short>,40> ring;
        for(int c=0;c<=mp;++c) ring[c].clear();
        cost[s]=0; ring[0].push_back(s);
        for(int c=0;c<=mp;++c) for(size_t j=0;j<ring[c].size();++j){
            int h=ring[c][j];
            if(cost[h]!=c*2) continue;
            reached.push_back(h);
            bool zh=ez(ground.land[h],side);
            for(int k=0;k<ground.nbs[h];++k){
                auto [n,f]=ground.nb[h][k];
                Word m=ground.land[n];
                if(owner[m]==3-side || (side==Soviet && (f&Line))) continue;
                int x=mech?terrain[m].mech:terrain[m].foot;
                if(x==255) continue;
                bool zn=ez(m,side);
                if(f&Road) x=1;
                if(!(f&(Road|Rail))){
                    if(f&Minor) x+=minorMP;
                    if(f&Major){ if(h!=s || zh || zn) continue; x=mp; }
                }
                x+=zocMP*(zh+zn);
                int y=c+x;
                if(y>mp || 2*y>=cost[n]) continue;
                cost[n]=2*y; ring[y].push_back(n);
            }
        }
        // along roads only, half a point a hex, never next to the enemy (9.3)
        if(ez(start,side)) return;
        std::array<short,cap> q; std::array<std::uint8_t,cap> d;
        std::bitset<cap> seen;
        int end=0;
        q[end++]=s; seen[s]=true; d[s]=0;
        for(int j=0;j<end;++j){
            int h=q[j];
            if(d[h]>=2*mp) continue;
            for(int k=0;k<ground.nbs[h];++k){
                auto [n,f]=ground.nb[h][k];
                Word m=ground.land[n];
                if(seen[n] || !(f&Road) || owner[m]==3-side || ez(m,side) || (side==Soviet && (f&Line))) continue;
                seen[n]=true; d[n]=d[h]+1; q[end++]=n;
                if(cost[n]==none){cost[n]=d[n];reached.push_back(n);}
            }
        }
    }
    std::vector<std::pair<Word,Word>>* trail=nullptr;    // the moves as they were made, for the real board
    void go(U i,Word dest,char mode='M'){
        Word start=pos(i);
        int side=pieces[i].side,mp=speed(i);
        List path;
        for(Word h:towns) if(h!=start && h!=dest && control(h)!=side && owner[h]!=3-side && distance(start,h)+distance(h,dest)<=2*mp){
            path=passedCities(i,start,dest,mp,routes(i,start,mp,false),routes(i,start,2*mp,true));
            break;
        }
        act(Move,i,dest,path,mode);
        ++moves;
        if(trail) trail->push_back({Word(i),dest});
    }
    // ---------------------------------------------------------------- what a hex is worth to a piece
    float hqScore(U i,Word h,const Maps& f) const {
        auto& W=w[f.side];
        Word from=pos(i);
        float cover=0,abandon=0;
        for(auto& p:f.friends){
            bool in=distance(p.h,h)<=int(radius),was=from!=offboard && distance(p.h,from)<=int(radius);
            if(!in && !was) continue;
            bool other=false;
            for(auto& q:f.hqs) if(q.first!=i && distance(q.second,p.h)<=int(radius)){other=true;break;}
            if(in) cover+=p.val*(other?.4f:1)*(p.engaged?1.5f:1);
            else if(!other) abandon+=p.val;
        }
        float s=W[Whqcover]*cover-W[Whqabandon]*abandon;
        if(f.hasLost) s-=W[Whqrescue]*f.lost[at(h)];
        if(ez(h,f.side)) s-=W[Wzoc]*2;
        bool exposed=false;
        around(h,[&](Word n,int){exposed|=owner[n]==foeOf(f.side);});
        if(exposed) s-=W[Whqexposed];
        auto& t=task[i];
        if(!f.sup.traced[at(h)]) s-=W[Woos]*f.due*(t.way?t.care:1);
        s-=t.way?t.pull*(*t.way)[at(h)]:.15f*W[Wobjective]*f.objective[at(h)];
        if(h==from) s+=W[Wstay];
        return s+extraHQ(i,h);
    }
    float guardValue(Word from,Word h,const Maps& f) const {
        float sum=0;
        auto add=[&](int i,float share){
            int k=f.dangerAt[i];
            if(k<0) return;
            int others=f.guards[k];
            if(from!=offboard && distance(from,ground.land[i])<=1) --others;
            sum+=f.danger[k]*share/(1+2.f*std::max(0,others));
        };
        int x=at(h);
        add(x,1);
        for(int k=0;k<ground.nbs[x];++k) add(ground.nb[x][k].n,.6f);
        return sum;
    }
    float riverValue(Word from,Word h,const Maps& f) const {
        float sum=0;
        for(auto& s:ground.spots[at(h)]){
            int others=f.spotHeld[s.what];
            if(from!=offboard) for(auto& m:ground.spots[at(from)]) if(m.what==s.what){--others;break;}
            others=std::max(0,others);
            float v=f.spotValue[s.what]*s.share;
            sum+=ground.whats[s.what].bridge?w[f.side][Wbridgehold]*v/(1+others):w[f.side][Wriverhold]*v/(1+2.f*others);
        }
        return sum;
    }
    float value(U i,Word h,const Maps& f) const {
        if(pieces[i].hq) return hqScore(i,h,f);
        auto& W=w[f.side];
        auto& t=task[i];
        Word from=pos(i);
        int x=at(h);
        float s=W[Wterrain]*terrain[h].shift-(ez(h,f.side)?W[Wzoc]:0);
        if(t.way) s-=t.pull*(*t.way)[x]+t.threat*f.enemy[x]+t.supply*(*f.supply)[x];
        else s-=W[Wobjective]*f.objective[x]+W[Wthreat]*f.enemy[x]+W[Wsupply]*(*f.supply)[x];
        if(stack[h]>0 && owner[h]==f.side) s+=W[Wstack];
        if(!f.sup.traced[x]) s-=W[Woos]*f.oos*f.due*(t.way?t.care:1);
        if(f.hasRace && !t.way) s-=(pieces[i].mech?W[Wrace]:W[Wracefoot])*f.race[x];
        if(actHQ!=offboard){ int over=distance(h,actHQ)-int(W[Wleashrange]); if(over>0) s-=(t.way?t.leash:W[Wleash])*over; }
        if(f.hasHunt && from!=offboard && (*f.supply)[at(from)]<=f.median) s-=(t.way?t.hunt:W[Whunt]*(f.side==Axis?huntShare():1))*f.hunt[x];
        if(f.hasGuard) s+=W[Wrailguard]*guardValue(from,h,f);
        if(f.hasRaid) s+=W[Wraid]*f.raid[x];
        if(f.hasRiver) s+=riverValue(from,h,f);
        if(h==from) s+=W[Wstay];
        return s+extraPlace(i,h);
    }
    Word chooseMove(U i,const Maps& f){
        ways(i,pos(i),speed(i));
        Word best=pos(i);
        float top=value(i,best,f);
        for(int x:reached){
            Word h=ground.land[x];
            if(h==pos(i) || !room(h,f.side)) continue;
            float s=value(i,h,f);
            if(s>top){top=s;best=h;}
        }
        return best;
    }
    // ---------------------------------------------------------------- what an attack is worth
    struct Fighter { Word i,h; };
    virtual float threshold(int side) const { return w[side][Wthreshold]; }
    virtual float extraPlace(U,Word) const { return 0; }  // ... and what a hex means to it
    virtual float extraWorth(Word,int,float) const { return 0; }      // the general's own interest in a hex
    float worth(Word target,const std::vector<Fighter>& who,const Maps& f,bool noRivers,const std::array<bool,N>* tired=nullptr) const {
        auto& W=w[f.side];
        int strength=0,guard=fort[target],steps=0;
        std::array<Word,32> spots; int ns=0;
        for(auto& a:who){
            bool river=false;
            around(a.h,[&](Word n,int e){if(n==target) river=e&(Major|Minor);});
            strength+=attack(a.i)*(river && !noRivers?1:2);
            if(ns<32) spots[ns++]=a.h;
        }
        for(U i=0;i<N;++i) if(pos(i)==target && pieces[i].counts){ if(!tired || !(*tired)[i]) guard+=defense(i); steps+=flipped(i)?1:2; }
        int col=columnOf(strength,guard,terrain[target].shift);
        if(col<0) return -1e9f;
        float ev,leave;
        if(fort[target]){
            int total=fort[target]+steps;
            ev=leave=0;
            for(int d=0;d<6;++d){ auto& r=crt[11*d+col]; ev+=(W[Wdefstep]*std::min(r.fort,total)-W[Wloss]*r.own)/6; leave+=(r.fort>=total)/6.f; }
        } else {
            ev=W[Wdefstep]*odds.loss[col]+W[Wretreat]*odds.back[col]-W[Wloss]*odds.own[col];
            leave=odds.leave[col];
        }
        if(cells[target].city!=offboard && control(target)!=f.side) ev+=W[Wcapture]*leave;
        if(W[Wbridgehead]!=0 && ground.soviet(target)) for(auto& c:ground.crossings) if(c.bridged && (c.a==target || c.b==target)){ev+=W[Wbridgehead]*leave;break;}
        if(f.blockers[target]) ev+=W[Wlocclear]*leave;
        for(auto& o:f.openers) if(o.first==target) ev+=W[Wloccut]*leave*o.second;
        bool escape=false;
        around(target,[&](Word n,int){
            if(escape || !terrain[n].land || owner[n]==f.side || (zones[n]&f.side)) return;
            for(int k=0;k<ns;++k) if(distance(spots[k],n)<=1) return;
            escape=true;
        });
        if(!escape) ev+=W[Wtrap]*leave*steps;
        if(!f.friends.empty() && (*f.supply)[at(target)]<f.median) ev+=W[Wrear]*leave;
        return ev+extraWorth(target,col,leave);
    }
    bool onLeash(Word from,Word dest,const Maps& f) const {
        int limit=int(w[f.side][Wattackleash]);
        if(!limit || f.hqs.empty() || dest==from) return true;
        auto near=[&](Word h){for(auto& q:f.hqs) if(distance(q.second,h)<=limit) return true;return false;};
        return near(dest) || !near(from);
    }
    // ---------------------------------------------------------------- bring units into place for the best attacks
    struct Walker { Word i; Near cost; bool used; Near wide; };     // wide: the places out of supply too, for storming a city
    virtual bool storms(int) const { return false; }     // may a city be stormed from where there is no supply? A step at the next check, for a city
    std::vector<Walker> walkers;
    void planAttacks(const List& active,const Maps& f,std::array<bool,N>& done){
        auto& W=w[f.side];
        int side=f.side,foe=foeOf(side);
        const bool anywhere=storms(side);
        walkers.clear();
        for(auto i:active) if(!pieces[i].hq && pos(i)!=offboard){
            ways(i,pos(i),speed(i));
            walkers.push_back({i,cost,false,{}});
            auto& c=walkers.back().cost;
            int own=at(pos(i));
            const bool still=bound(i);
            if(anywhere){ walkers.back().wide=cost; if(still) for(int x=0;x<cap;++x) if(x!=own) walkers.back().wide[x]=none; }
            for(int x=0;x<cap;++x) if((still || !f.sup.traced[x]) && x!=own) c[x]=none;
        }
        std::stable_sort(walkers.begin(),walkers.end(),[&](auto& a,auto& b){return attack(a.i)>attack(b.i);});
        List targets;
        std::bitset<M> seen;
        for(Word h:ground.land) if(owner[h]==foe){
            bool near=false;                             // can anybody get next to it at all?
            around(h,[&](Word n,int){ if(!near && terrain[n].land && owner[n]!=foe) for(auto& u:walkers) if(u.cost[at(n)]!=none || (anywhere && cells[h].city!=offboard && u.wide[at(n)]!=none)){near=true;break;} });
            if(near) targets.push_back(h);
        }
        struct Best { float val; Word t; std::vector<Fighter> who; List out; } best;
        std::vector<Fighter> who;
        for(int turn=0;turn<int(W[Wtargets]);++turn){
            best.val=-1e9f; best.t=offboard; best.out.clear();
            for(Word t:targets){
                if(seen[t]) continue;
                struct Place { Word h; int room,wide; bool river; } places[6];
                int np=0;
                around(t,[&](Word n,int e){ if(terrain[n].land && owner[n]!=foe && !(side==Soviet && (e&Line))) places[np++]={n,2-stack[n],2-stack[n],bool(e&(Major|Minor))}; });
                if(!np) continue;
                bool town=cells[t].city!=offboard;
                who.clear();
                bool parked=false;
                for(auto& u:walkers) if(!u.used){
                    Word own=pos(u.i);
                    int pick=-1; std::pair<int,int> key{9,999};
                    for(int k=0;k<np;++k){
                        auto& p=places[k];
                        if(p.h==own){parked=true;++p.wide;}
                        int c=(anywhere && town?u.wide:u.cost)[at(p.h)];
                        if(c==none || (p.room<=0 && p.h!=own) || !(town || onLeash(own,p.h,f))) continue;
                        std::pair<int,int> q{p.river,c};
                        if(q<key){key=q;pick=k;}
                    }
                    if(pick<0) continue;
                    if(places[pick].h!=own) --places[pick].room;
                    who.push_back({u.i,places[pick].h});
                }
                float val=who.empty()?-1e9f:worth(t,who,f,false);
                if(val>threshold(side)+.3f && val>best.val){best.val=val;best.t=t;best.who=who;best.out.clear();}
                if(!parked || W[Wswap]<0) continue;
                who.clear();                             // the same with our weaker units out of the way
                for(auto& u:walkers) if(!u.used && attack(u.i)){
                    Word own=pos(u.i);
                    int pick=-1; std::tuple<int,int,int> key{9,9,999};
                    for(int k=0;k<np;++k){
                        auto& p=places[k];
                        int c=(anywhere && town?u.wide:u.cost)[at(p.h)];
                        if(p.wide<=0 || c==none || !(town || onLeash(own,p.h,f))) continue;
                        std::tuple<int,int,int> q{p.river,p.h!=own,c};
                        if(q<key){key=q;pick=k;}
                    }
                    if(pick<0) continue;
                    --places[pick].wide;
                    who.push_back({u.i,places[pick].h});
                }
                List out;
                bool ok=true;
                auto isPlace=[&](Word h){for(int k=0;k<np;++k) if(places[k].h==h) return true;return false;};
                for(auto& u:walkers) if(!u.used && isPlace(pos(u.i))){
                    bool in=false;
                    for(auto& x:who) in|=x.i==u.i;
                    if(in) continue;
                    out.push_back(u.i);
                    bool exit=false;
                    for(int x=0;x<ground.L && !exit;++x) exit=u.cost[x]!=none && room(ground.land[x],side) && !isPlace(ground.land[x]);
                    ok&=exit;
                }
                if(out.empty() || !ok || who.empty()) continue;
                float v=worth(t,who,f,false);
                if(v>threshold(side)+.3f && (val<-1e8f || v>val+W[Wswap]) && v>best.val){best.val=v;best.t=t;best.who=who;best.out=out;}
            }
            if(best.t==offboard) return;
            seen[best.t]=true;
            auto mark=[&](Word i){done[i]=true;for(auto& u:walkers) if(u.i==i) u.used=true;};
            std::sort(best.out.begin(),best.out.end(),[&](Word a,Word b){return attack(a)<attack(b);});
            for(Word i:best.out){
                ways(i,pos(i),speed(i));
                Word dest=offboard; float top=-1e9f;
                for(int x:reached){
                    Word h=ground.land[x];
                    if(h==pos(i) || !room(h,side) || !f.sup.traced[x]) continue;
                    bool keep=false;
                    for(auto& o:best.who) keep|=o.h==h;
                    if(keep) continue;
                    float s=value(i,h,f);
                    if(s>top){top=s;dest=h;}
                }
                if(dest==offboard) continue;
                go(i,dest); mark(i);
            }
            auto wait=best.who;
            while(!wait.empty()){
                size_t k=0;
                while(k<wait.size() && pos(wait[k].i)!=wait[k].h && !room(wait[k].h,side)) ++k;
                if(k==wait.size()) break;
                auto x=wait[k]; wait.erase(wait.begin()+k);
                mark(x.i);
                if(pos(x.i)!=x.h) go(x.i,x.h);
            }
        }
    }
    // ---------------------------------------------------------------- combat
    bool strike(Word target,const List& attackers,bool opening,std::array<bool,N>& tired){
        int strength=0,guard=fort[target];
        List defenders;
        for(auto i:attackers) around(pos(i),[&](Word n,int e){if(n==target) strength+=attack(i)*((!opening && (e&(Major|Minor)))?1:2);});
        for(Word i=0;i<N;++i) if(pos(i)==target && pieces[i].counts){defenders.push_back(i);if(!tired[i]) guard+=defense(i);}
        int col=columnOf(strength,guard,terrain[target].shift);
        if(col<0 || defenders.empty()) return false;
        ++fights;
        auto die=rng.below(6,nullptr);
        const auto& r=crt[11*die+col];
        int losses=fort[target]?r.fort:r.loss,back=fort[target]?0:r.back;
        while(losses && fort[target]){act(Absorb,0,target);--losses;}
        lose(defenders,losses);
        if(back) for(auto i:defenders) if(pos(i)!=offboard){retreat(i,back);tired[i]=true;}
        if(r.own){ List a=attackers; lossOrder(a); lose(a,r.own); }
        return true;
    }
    float loose(U i,Word dest,Word from,const Maps& f) const {
        if(f.hqs.empty() || pieces[i].hq || cells[dest].city!=offboard) return 0;
        auto led=[&](Word h){for(auto& q:f.hqs) if(distance(q.second,h)<=int(radius)) return true;return false;};
        return led(from) && !led(dest)?w[f.side][Wloose]:0;
    }
    void advance(const List& attackers,Word target,int side){
        if(stack[target]) return;
        bool any=false;
        for(auto i:attackers) any|=pos(i)!=offboard;
        if(!any) return;
        auto& f=later;
        maps(side,f);
        orders(side);
        float bias=w[side][Wadvance];
        for(auto i:attackers){
            if(pos(i)==offboard || pos(i)==target) continue;
            if(!room(target,side)) return;
            int edge=0; Word from=pos(i);
            around(from,[&](Word n,int e){if(n==target) edge=e;});
            float gain=value(i,target,f)-value(i,from,f)-loose(i,target,from,f);
            if(gain+bias<=0) continue;
            act(Move,i,target,{},'V');
            if(!pieces[i].mech || pieces[i].hq || advanceCap[target] || (edge&(Major|Minor))) continue;
            float top=-1e9f; Word on=offboard;
            float here=value(i,target,f);
            around(target,[&](Word n,int e){
                if(!terrain[n].land || cells[n].water || owner[n]==foeOf(side) || !room(n,side) || (side==Soviet && (e&Line)) || noAdvance(e)) return;
                float s=value(i,n,f)-here-loose(i,n,target,f);
                if(s>top){top=s;on=n;}
            });
            if(on!=offboard && top+bias>0) act(Move,i,on,{},'W');
        }
    }
    struct Fight {                                       // one combat segment
        int side=0; bool opening=false;
        List active;
        std::array<bool,N> used{},tired{};
        std::bitset<M> tried;
    };
    void oneAttack(Fight& x,Word target,const List& who){
        x.tried[target]=true;
        if(!strike(target,who,x.opening,x.tired)) return;
        for(auto i:who) x.used[i]=true;
        advance(who,target,x.side);
    }
    void attacksOn(Fight& x){                            // all further attacks of this segment
        int side=x.side;
        struct Plan { float v; Word t; };
        std::vector<Plan> plans;
        auto& f=now;
        std::bitset<M> seen;
        std::vector<Fighter> who;
        bool any=false;
        for(auto i:x.active) if(!any && !x.used[i] && pos(i)!=offboard) around(pos(i),[&](Word n,int){
            if(any || owner[n]!=foeOf(side) || !terrain[n].land || seen[n] || x.tried[n]) return;
            seen[n]=true;
            int strength=0,guard=fort[n];
            for(auto j:x.active) if(!x.used[j] && pos(j)!=offboard && touching(pos(j),n)) strength+=2*attack(j);
            for(U j=0;j<N;++j) if(pos(j)==n && pieces[j].counts && !x.tired[j]) guard+=defense(j);
            any|=columnOf(strength,guard,terrain[n].shift)>=0;
        });
        if(!any) return;
        seen.reset();
        maps(side,f);
        fighting=true; orders(side); fighting=false;
        auto gather=[&](Word t){
            who.clear();
            for(auto i:x.active) if(!x.used[i] && pos(i)!=offboard) around(pos(i),[&](Word n,int e){if(n==t && !(side==Soviet && (e&Line))) who.push_back({i,pos(i)});});
            return !who.empty();
        };
        for(auto i:x.active) if(pos(i)!=offboard) around(pos(i),[&](Word n,int){
            if(owner[n]!=foeOf(side) || !terrain[n].land || seen[n] || x.tried[n]) return;
            seen[n]=true;
            if(!gather(n)) return;
            float v=worth(n,who,f,x.opening);
            if(v>threshold(side)) plans.push_back({v,n});
        });
        std::sort(plans.begin(),plans.end(),[](auto& a,auto& b){return a.v!=b.v?a.v>b.v:a.t<b.t;});
        for(auto& p:plans){
            if(owner[p.t]!=foeOf(side) || !gather(p.t)) continue;
            if(worth(p.t,who,f,x.opening,&x.tired)<=threshold(side)) continue;
            List a;
            for(auto& y:who) a.push_back(y.i);
            oneAttack(x,p.t,a);
        }
    }
    // ---------------------------------------------------------------- one activation
    virtual void lossOrder(List&) const {}
    virtual void orders(int){}                           // the general gives out goals here
    void command(U code){ Fight x; if(movement(code,x)) attacksOn(x); actHQ=offboard; }
    bool movement(U code,Fight& x){                      // everything before the first attack
        Word hq=offboard;
        for(Word i=0;i<N;++i) if(hqCodes[i]==code && pos(i)!=offboard){hq=i;break;}
        if(hq==offboard) return false;
        int side=pieces[hq].side;
        List active{hq};
        for(Word i=0;i<N;++i) if(unit(i) && pieces[i].side==side && pos(i)!=offboard && reach.contains(pos(hq),pos(i))) active.push_back(i);
        actHQ=pos(hq);
        std::array<bool,N> done{};
        auto& f=now;
        maps(side,f);
        orders(side);
        int before=moves;
        planAttacks(active,f,done);
        if(moves!=before){ maps(side,f,true); orders(side); }
        railway(f);
        moreRaid(f);
        List rest;
        for(auto i:active) if(!done[i] && pos(i)!=offboard) rest.push_back(i);
        std::stable_sort(rest.begin(),rest.end(),[&](Word a,Word b){
            auto key=[&](Word i){return std::tuple(int(pieces[i].hq),-attack(i),-speed(i));};
            return key(a)<key(b);
        });
        bool fresh=!careful(side);
        for(auto i:rest){
            if(pieces[i].hq && !fresh){ maps(side,f,true); fresh=true; }      // the HQs follow the units: where are they now?
            Word from=pos(i),dest=chooseMove(i,f);
            if(dest==from) continue;
            go(i,dest);
            if(pieces[i].hq) continue;
            if(f.hasRiver){ for(auto& s:ground.spots[at(from)]) --f.spotHeld[s.what]; for(auto& s:ground.spots[at(dest)]) ++f.spotHeld[s.what]; }
            if(f.hasGuard) for(int x=0;x<ground.L;++x) if(int k=f.dangerAt[x];k>=0) f.guards[k]+=(distance(dest,ground.land[x])<=1)-(distance(from,ground.land[x])<=1);
        }
        x=Fight{side,false,active,{},{},{}};
        return true;
    }
    // The same activation along a given list of moves; what is no longer possible is left out.
    using Steps=std::vector<std::pair<Word,Word>>;
    bool follow(U code,const Steps& steps,Fight& x){
        Word hq=offboard;
        for(Word i=0;i<N;++i) if(hqCodes[i]==code && pos(i)!=offboard){hq=i;break;}
        if(hq==offboard) return false;
        int side=pieces[hq].side;
        List active{hq};
        for(Word i=0;i<N;++i) if(unit(i) && pieces[i].side==side && pos(i)!=offboard && reach.contains(pos(hq),pos(i))) active.push_back(i);
        actHQ=pos(hq);
        for(auto [i,h]:steps) if(pos(i)!=offboard && pos(i)!=h && room(h,side)){
            ways(i,pos(i),speed(i));
            if(cost[at(h)]!=none) go(i,h);
        }
        x=Fight{side,false,active,{},{},{}};
        return true;
    }
    // ---------------------------------------------------------------- reinforcements
    virtual void arriving(int){}                         // before each reinforcement is placed
    virtual float arriveWorth(int,Word) const { return 0; }
    virtual void moreRaid(Maps&){}                       // the general's own places worth reaching behind the front
    bool fighting=false;                                 // only attacks are left in this activation: nobody moves any more
    virtual float huntShare() const { return 1; }        // how much those without an order care about enemies behind the front
    virtual float extraHQ(U,Word) const { return 0; }    // the general's care for an HQ
    virtual bool careful(int) const { return false; }    // is there a general who wants the HQs to see where the units went?
    virtual bool bound(U) const { return false; }        // does this unit have to stay where it is (it may still fight from there)?
    virtual Word arrivalAt(int,Word,const List&,Word usual){ return usual; }     // a thinking player may choose another place
    void arrive(int side){
        auto& q=g.queues[side];
        U due=side==Axis?allowance[g.turn].axis:allowance[g.turn].soviet;
        std::array<bool,N> first{};
        for(size_t j=0;j<std::size(track);j+=2) if(track[j]==g.turn && std::find(q.begin(),q.end(),track[j+1])!=q.end()){++due;first[track[j+1]]=true;}
        if(side==Soviet) for(auto i:q) if(pieces[i].hq && std::find(armies.begin(),armies.end(),hqCodes[i])!=armies.end()){first[i]=true;break;}
        std::sort(q.begin(),q.end(),[&](Word a,Word b){
            if(first[a]!=first[b]) return first[a]>first[b];
            int x=attack(a)+defense(a),y=attack(b)+defense(b);
            return x!=y?x>y:stats[a].rank<stats[b].rank;
        });
        if(!due || q.empty()) return;
        auto rail=trace(side,1);
        List choices;
        for(Word h:ground.land) if(rail[h]!=farAway) choices.push_back(h);
        auto& W=w[side];
        auto& f=now;
        maps(side,f);
        if(side==Axis) railway(f);
        for(U k=0;k<due && !q.empty();++k){
            Word dest=offboard; float top=-1e9f;
            arriving(side);
            for(Word h:choices) if(room(h,side)){
                int x=at(h);
                float s=-W[Wobjective]*f.objective[x]-W[Wsupply]*(*f.supply)[x];
                if(f.hasGuard) s+=W[Wrailguard]*guardValue(offboard,h,f);
                if(f.hasRiver) s+=riverValue(offboard,h,f);
                if(!f.hqs.empty()){ int d=999; for(auto& p:f.hqs) d=std::min(d,distance(p.second,h)); s+=W[Wreinfhq]*(d<=int(radius)?1:-.25f*(d-int(radius))); }
                s+=arriveWorth(side,h);
                if(s>top){top=s;dest=h;}
            }
            if(dest==offboard) break;
            Word i=q.front();
            dest=arrivalAt(side,i,choices,dest);
            act(Deploy,i,dest); ++placed;
            if(pieces[i].hq){f.hqs.push_back({i,dest});continue;}
            if(f.hasRiver) for(auto& s:ground.spots[at(dest)]) ++f.spotHeld[s.what];
            if(f.hasGuard) for(int x=0;x<ground.L;++x) if(int d=f.dangerAt[x];d>=0) f.guards[d]+=distance(dest,ground.land[x])<=1;
        }
    }
    // ---------------------------------------------------------------- the game
    void eventOf(int e){                                 // one step of the turn order
        if(e==AxisInterrupt || e==AxisEnd) command(4);
        else if(e==SovietInterrupt || e==SovietEnd) arrive(Soviet);
        else if(e==Draw){
            auto c=turns.drawn;
            if(c==supply){ supplyCheck(); withdrawals(); }
            else if(c==reinforcement || c==10) arrive(c==10?Axis:Soviet);
            else command(c);
        }
    }
    void openingFight(Fight& x){                         // 15.1
        x=Fight{Axis,true,{},{},{},{}};
        for(Word i=0;i<N;++i) if(stats[i].opening && pos(i)!=offboard) x.active.push_back(i);
    }
    void opening(){ Fight x; openingFight(x); attacksOn(x); }
    std::array<bool,20> gone{},back{},met{};             // chits drawn this turn, put back by an interrupt, seen at any time
    void note(int e){
        if(e==Ready){gone.fill(false);back.fill(false);newTurn();}
        else if(e==Draw){gone[turns.drawn]=met[turns.drawn]=true;back[turns.drawn]=false;}
        else if(e==AxisInterrupt || e==SovietInterrupt) back[turns.drawn]=met[turns.drawn]=true;
    }
    void takeOver(int side){                             // put the drawn chit back and play the held one (7.3, 18.1)
        (side==Axis?turns.axis:turns.soviet)=0;
        U c=turns.cup[0];
        turns.drawn=c; back[c]=met[c]=true;
        std::move(turns.cup+1,turns.cup+turns.size,turns.cup);
        --turns.size;
        U to=rng.below(turns.size+1,nullptr);
        std::move_backward(turns.cup+to,turns.cup+turns.size,turns.cup+turns.size+1);
        turns.cup[to]=c;
        ++turns.size;
    }
    // The Supply Check of the last turn ends the game. Whoever is behind, still holds an interrupt chit (7.3, 18.1) and
    // has something left in the cup puts it back and plays on.
    int lastChance(){
        if(turns.turn!=last || turns.phase!=Draw || !turns.size || turns.cup[0]!=supply) return -1;
        const int side=turns.axis && score()<goal?Axis:turns.soviet && score()>=goal?Soviet:0;
        if(!side) return -1;
        bool more=side==Soviet;                          // Zhukov brings reinforcements in any case
        for(U i=1;i<turns.size;++i) more=more || ((turns.cup[i]&1)?Soviet:Axis)==side;
        if(!more) return -1;
        takeOver(side);
        return side==Axis?AxisInterrupt:SovietInterrupt;
    }
    // The look-ahead compares choices by the same luck: every chit of every turn has its own dice, whatever was rolled
    // before it. 0: one stream of dice for the whole game.
    U luck=0;
    void sameLuck(){ if(luck) rng=fresh(luck+turns.turn*1009u+turns.size*31u+(turns.phase==Ready?7u:0u)); }
    // Plays on to the end, or until turn `stop` has just begun (then -1).
    int finish(U stop=99){
        for(int step=0;step<400;++step){
            sameLuck();
            int e=lastChance(); if(e<0) e=next();
            require(e>=0 && e!=NeedRandom,"scheduler error");
            if(e==Over) return score();
            if(e==Ready && turns.turn>=stop) return -1;
            note(e);
            eventOf(e);
            if(turns.phase==Over) return score();
        }
        throw std::runtime_error("game failed to terminate");
    }
    virtual void newTurn(){}
    virtual float cutOffNow(int) const { return 1; }     // dearer while this turn's supply check is still to come
    virtual void withdrawals(){}                         // 11.2, after the losses of a supply check
    int playAll(){ opening(); return finish(); }
    virtual ~Soldiers()=default;
};
