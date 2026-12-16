// A player that learns A Victory Awaits (Leningrad) by playing itself.
// Every choice the rules leave open becomes a list of options; a small network gives each option
// a chance and one is drawn. Nothing here says what is good: the inputs are facts about the board.
#pragma once
#include <cmath>
#include <cstring>
#include <sstream>
#include <atomic>
#include <memory>
#include <algorithm>
#include <array>
#include <bitset>
#include <cstdio>
#include <fstream>
#include <functional>
#include <map>
#include <mutex>
#include <random>
#include <vector>
#include "mind.hpp"
#include "general.hpp"
enum Kind { KMove,KTarget,KSet,KAdvance,KSecond,KPiece,KPlace,KChit,KArmy,KInterrupt,KFort,KFast };
struct Geo {
    std::array<std::array<Word,12>,M> ring{};            // the 12 hexes two away
    std::array<std::array<std::uint8_t,7>,M> toCity{};
    std::array<Word,7> city{};
    std::array<float,11> own{},loss{},back{};            // mean CRT result per column
    Geo(){
        for(U h=0;h<M;++h) if(cells[h].city!=offboard) city[cells[h].city]=h;
        for(U h=0;h<M;++h){
            for(int c=0;c<7;++c) toCity[h][c]=std::min(255,distance(h,city[c]));
            ring[h].fill(offboard);
            int k=0;
            for(auto a:adj[h].ids){
                if(a==offboard) break;
                for(auto b:adj[a].ids){
                    if(b==offboard) break;
                    if(distance(h,b)==2 && std::find(ring[h].begin(),ring[h].end(),b)==ring[h].end()) ring[h][k++]=b;
                }
            }
        }
        for(int c=0;c<11;++c) for(int d=0;d<6;++d){
            auto& r=crt[11*d+c];
            own[c]+=r.own/6.f; loss[c]+=r.loss/6.f; back[c]+=r.back/6.f;
        }
    }
};
const Geo geo;
// Pieces that are the same in every way are one kind (44 with their reduced sides); every HQ is its own.
struct Kinds {
    std::array<std::uint8_t,N> base{};
    Atlas atlas;
    Kinds(){
        std::vector<std::array<int,12>> seen;
        for(U i=0;i<N;++i){
            auto& p=pieces[i];
            auto& s=stats[i];
            std::array<int,12> k{p.side,kinds[i],p.counts,p.mech,p.hq,s.a,s.d,s.mp,s.ra,s.rd,s.rmp,p.hq?int(hqCodes[i]):0};
            auto it=std::find(seen.begin(),seen.end(),k);
            if(it==seen.end()){seen.push_back(k);it=seen.end()-1;}
            base[i]=2*(it-seen.begin());
            for(int f:{0,1}) atlas.kind[base[i]+f]={p.side==Axis?1.f:-1.f,(f?s.ra:s.a)*.2f,(f?s.rd:s.d)*.2f,(f?s.rmp:s.mp)*.12f*p.counts,
                                                    p.mech*1.f,p.hq*1.f,kinds[i]==1?1.f+f:0.f,kinds[i]==2?1.f:0.f};
        }
        require(2*seen.size()<NOTYPE,"too many kinds of piece");
        require(M+3<NOHEX && N<=U(TOKS),"the map is too big for the brain");
        atlas.spots=M;
        for(U h=0;h<M;++h){atlas.qr[2*h]=terrain[h].q-28;atlas.qr[2*h+1]=terrain[h].r;}
        for(int j=0;j<VIEWS-1;++j) atlas.city[j]=geo.city[j];
    }
};
const Kinds look;
enum Away { OwnPool=M,FoePool,Lost };                    // where a piece is when it is not on the map

// Everything one game leaves behind to learn from.
struct Data {
    std::vector<Ask> ask;
    std::vector<Fact> fact;
    std::vector<int> count,chosen;
    std::vector<std::uint8_t> side;
    std::vector<float> logp,adv,ret,want;                // want: the chances a teacher gives, one per option
    void clear(){ want.clear(); ask.clear(); fact.clear(); count.clear(); chosen.clear(); side.clear(); logp.clear(); adv.clear(); ret.clear(); }
};
// A game somebody else has played: every choice with what they thought of each option.
struct Script { int n=0; const int *size=nullptr,*pick=nullptr; const float *value=nullptr,*score=nullptr; };
struct Step { float v,vp; int rec; };
struct Config { float eps,lambda,bonus,keep,temp,lure=0; };
struct Fast {
    std::uint64_t s;
    std::uint64_t next(){
        s+=0x9E3779B97F4A7C15ULL;
        auto z=s;
        z=(z^(z>>30))*0xBF58476D1CE4E5B9ULL;
        z=(z^(z>>27))*0x94D049BB133111EBULL;
        return z^(z>>31);
    }
    float u(){return (next()>>40)*(1.f/16777216.f);}
};

struct LearnGame:General {
    const float* nets[3];                                // whose choices a brain makes
    bool rec[3];
    Config cfg;
    Data* data;
    Fast luck;
    std::vector<Step> steps[3];
    Field sup[3]{},through[3]{},near[3]{},nearHQ[3]{},power[3]{},guardOf{},pot{};
    int cut[3]{},onMap[3]{},vpNow=0,left=0;
    Word hqHex=offboard;
    U acting=0;
    std::vector<Fact> opts;
    std::array<bool,N> canFight{};
    enum Job:std::uint8_t { Idle,ToAct,Done,Self };
    std::array<std::uint8_t,N> job{};                    // what each piece can still do
    Word focus=offboard;                                 // the hex the choice is about
    std::array<bool,20> gone{};                          // chits drawn so far this turn
    std::array<bool,20> back{};                          // drawn this turn and put back by an interrupt: surely in the cup
    std::array<bool,20> met{};                           // chits drawn at any time: the armies everybody knows of
    Ask ask;
    std::vector<float> scores;
    float value=0;
    int asking=0;
    void (*pause)(void*)=nullptr;                        // set when somebody else answers (arena.hpp)
    void* seat=nullptr;
    const Script* script=nullptr;                        // set when this game follows somebody else's
    int line=0,word=0;
    long decisions=0;
    int slotOf(const int* slot) const { return slot[asking]; }
    LearnGame(U seed,const float* a,const float* s,bool ra,bool rs,Config c,Data* d,bool log=false):
        General(seed),nets{nullptr,a,s},rec{false,ra,rs},cfg(c),data(d),luck{seed*0x9E3779B97F4A7C15ULL+77}{}

    // ---------------------------------------------------------------- facts about the position
    // Supply distances, and how many units' supply lines run through each hex.
    void flood(int side){
        Field &d=sup[side],&t=through[side];
        d.fill(farAway); t.fill(0);
        std::array<Word,M> queue,parent;
        U end=0;
        auto open=[&](Word h){
            return terrain[h].land && !cells[h].water && owner[h]!=3-side && (!ez(h,side) || owner[h]==side);
        };
        for(Word h=0;h<M;++h) if(terrain[h].source==side && open(h)){queue[end++]=h;parent[h]=offboard;d[h]=0;}
        auto grow=[&](bool rail,int limit){
            for(U j=0;j<end;++j){
                Word h=queue[j];
                if(d[h]>=limit) continue;
                around(h,[&](Word n,int f){
                    if(d[n]!=farAway || (rail && !(f&Rail)) || (side==Soviet && (f&Line)) || !open(n)) return;
                    d[n]=rail?0:d[h]+1; parent[n]=h; queue[end++]=n;
                });
            }
        };
        if(side==Axis) grow(true,farAway);
        grow(false,side==Axis?railRange:farAway);
        cut[side]=0;
        for(U i=0;i<N;++i){
            Word h=pos(i);
            if(!pieces[i].counts || pieces[i].side!=side || h==offboard) continue;
            if(d[h]!=farAway){++t[h];continue;}
            Word best=offboard;
            int low=farAway;
            if(ez(h,side)) around(h,[&](Word n,int){if(d[n]<low){low=d[n];best=n;}});
            if(best==offboard) ++cut[side]; else ++t[best];
        }
        for(U j=end;j-->0;){Word h=queue[j];if(parent[h]!=offboard) t[parent[h]]+=t[h];}
        for(U j=0;j<end;++j) for(auto h:adj[queue[j]].ids){
            if(h==offboard) break;
            if(d[h]==farAway && terrain[h].land && ez(h,side) && owner[h]!=3-side) d[h]=farAway-1;
        }
    }
    template<class P> void spread(Field& d,P start){
        d.fill(60);
        std::array<Word,M> queue;
        U end=0;
        for(U i=0;i<N;++i)
            if(pieces[i].counts && pos(i)!=offboard && start(i) && d[pos(i)]){d[pos(i)]=0;queue[end++]=pos(i);}
        for(U j=0;j<end;++j) for(auto n:adj[queue[j]].ids){
            if(n==offboard) break;
            if(d[n]==60){d[n]=std::min(59,d[queue[j]]+1);queue[end++]=n;}
        }
    }
    // Only what changed since last time is worked out again: nothing if the board is the same, and
    // the distances to a side's units only if that side's units have moved.
    std::array<Word,width> seen{};
    std::array<Word,N> spots[3]{};
    bool known=false;
    void prepare(){
        if(known && seen==board) return;
        for(int s:{1,2}){
            flood(s);
            std::array<Word,N> now;
            now.fill(offboard);
            for(U i=0;i<N;++i) if(pieces[i].counts && pieces[i].side==s) now[i]=pos(i);
            if(known && now==spots[s]) continue;
            bool hqs=!known;
            for(U i=0;i<N && !hqs;++i) hqs=pieces[i].hq && now[i]!=spots[s][i];
            spots[s]=now;
            spread(near[s],[&](U i){return pieces[i].side==s;});
            if(hqs) spread(nearHQ[s],[&](U i){return pieces[i].side==s && pieces[i].hq;});
        }
        seen=board;
        known=true;
        int vp=0,bonus=0;
        auto& d=sup[Axis];
        for(auto h:towns) if(control(h)==Axis){
            vp+=d[h]<farAway?10:5;
        }
        for(auto h:sources) if(sourceControl(h)==Axis) bonus=std::max(bonus,d[h]<farAway?10:5);
        for(U i=0;i<N;++i){
            Word h=pos(i);
            if(kinds[i]==2 && h!=offboard && control(h)==Axis) vp+=d[h]<farAway?5:2;
            if(!pieces[i].counts || !pieces[i].mech) continue;
            if(pieces[i].side==Axis) vp+=h!=offboard && !flipped(i);
            else vp+=board[2+3*i]==Eliminated;
        }
        vpNow=vp+bonus;
        pull=0;
        if(cfg.lure>0) pull=closeness();
    }
    // A guide for training only: the Axis is paid for having a strong group near Riga and Tallinn, so that
    // it finds out what happens when it goes there. In points; a city taken counts in full.
    float pull=0;
    float closeness() const {
        float sum=0;
        for(int c=0;c<7;++c){
            int name=terrain[geo.city[c]].name;
            if(name!=1419 && name!=1704) continue;
            if(control(geo.city[c])==Axis){sum+=10;continue;}
            std::array<int,N> d;
            int n=0;
            for(U i=0;i<N;++i) if(pieces[i].counts && !pieces[i].hq && pieces[i].side==Axis && pos(i)!=offboard) d[n++]=std::min<int>(30,geo.toCity[pos(i)][c]);
            std::sort(d.begin(),d.begin()+n);
            float s=0;
            for(int k=0;k<6;++k) s+=k<n?d[k]:30;
            sum+=8*(1-s/180);
        }
        return sum;
    }
    void forces(){
        power[1].fill(0); power[2].fill(0); guardOf.fill(0); pot.fill(0);
        onMap[1]=onMap[2]=0;
        for(U i=0;i<N;++i){
            Word h=pos(i);
            if(h==offboard || !pieces[i].counts) continue;
            int s=pieces[i].side,p=attack(i)+defense(i);
            ++onMap[s];
            guardOf[h]+=defense(i);
            auto& w=power[s];
            w[h]+=p;
            for(auto n:adj[h].ids){if(n==offboard) break;w[n]+=p;}
            for(auto n:geo.ring[h]){if(n==offboard) break;w[n]+=p;}
            if(canFight[i]) around(h,[&](Word n,int f){pot[n]+=attack(i)*((f&(Major|Minor))?1:2);});
        }
        for(auto h:towns) guardOf[h]+=fort[h];
    }
    static int column(int strength,int guard,int shift){
        if(strength<=0) return -1;
        int col=10;
        if(guard){
            if(strength<2*guard) return -1;
            col=strength<3*guard?0:strength<4*guard?1:std::min(10,strength/(2*guard));
        }
        return col-shift;
    }
    // ---------------------------------------------------------------- what an option looks like
    static Word place(Word h){return h==offboard?Word(NOHEX):h;}
    Word kindOf(U i) const {return look.base[i]+flipped(i);}
    Fact& option(Word h=offboard){
        opts.emplace_back();
        auto& o=opts.back();
        std::memset(o.f,0,FACTS);
        o.f[FACTS-1]=32;
        o.hex=place(h);
        o.type=NOTYPE;
        return o;
    }
    void hexFacts(Fact& o,Word h,int side,int self=-1){
        int foe=3-side;
        auto& t=terrain[h];
        o.set(0,t.shift*.5f); o.set(1,t.mech==255?2:t.mech*.3f);
        if(cells[h].city!=offboard){ o.set(2,1); o.set(3,control(h)==side?1:-1); }
        o.set(4,ez(h,side)); o.set(5,(zones[h]&side)!=0);
        int mine=0;
        if(owner[h]==side) mine=guardOf[h]-fort[h]-(self>=0 && pos(self)==h?defense(self):0);
        o.set(6,stack[h]*.5f); o.set(7,mine*.1f);
        int friends=0,foes=0,strong=0,weak=99,road=0,rail=0,minor=0,major=0,bridge=0,river=0;
        around(h,[&](Word n,int f){
            road|=!!(f&Road); rail|=!!(f&Rail); minor+=!!(f&Minor); major+=!!(f&Major);
            if((f&Major) && (f&(Road|Rail))) bridge=1;
            if(owner[n]==side) ++friends;
            if(owner[n]==foe){++foes;strong+=guardOf[n];weak=std::min<int>(weak,guardOf[n]);river+=!!(f&(Major|Minor));}
        });
        o.set(8,friends*.3f); o.set(9,foes*.4f); o.set(10,strong*.05f); o.set(11,foes?weak*.1f:0);
        o.set(12,road); o.set(13,rail); o.set(14,minor*.3f); o.set(15,major*.4f); o.set(16,bridge); o.set(17,river*.4f);
        o.set(18,sup[side][h]==farAway?-1:1); o.set(19,std::min<int>(20,sup[side][h])*.05f);
        o.set(20,std::min<int>(through[foe][h],12)*.2f); o.set(21,std::min<int>(through[side][h],12)*.2f);
        o.set(22,near[foe][h]*.08f); o.set(23,near[foe][h]<=3); o.set(24,nearHQ[foe][h]*.08f); o.set(25,near[side][h]*.08f);
        o.set(26,power[side][h]*.03f); o.set(27,power[foe][h]*.03f); o.set(28,fort[h]*.5f);
        int own=60,his=60;
        Word c1=offboard,c2=offboard;
        for(int c=0;c<7;++c){
            int x=geo.toCity[h][c];
            o.set(29+c,std::max(0.f,1.f-x*.08f));
            if(control(geo.city[c])==side){if(x<own){own=x;c1=geo.city[c];}}
            else if(x<his){his=x;c2=geo.city[c];}
        }
        o.set(36,own*.06f); o.set(37,his*.06f);
        o.set(38,c1!=offboard?near[foe][c1]*.08f:2); o.set(39,c2!=offboard?near[foe][c2]*.08f:2);
        if(hqHex!=offboard){o.set(40,reach.contains(hqHex,h));o.set(41,distance(hqHex,h)*.1f);}
        o.set(42,t.source==side?1:t.source==foe?-1:0);
        o.set(43,t.name/100*.03f); o.set(44,t.name%100*.02f);
    }
    void unitFacts(Fact& o,U i){
        o.set(45,attack(i)*.15f); o.set(46,defense(i)*.15f); o.set(47,(flipped(i)?stats[i].rmp:stats[i].mp)*.1f);
        o.set(48,pieces[i].mech); o.set(49,pieces[i].hq); o.set(50,flipped(i));
    }
    void fightFacts(Fact& o,int col,int strength,int guard,int own,int foes){
        int c=std::clamp(col,0,10);
        o.set(58,col*.15f); o.set(59,geo.own[c]); o.set(60,geo.loss[c]); o.set(61,geo.back[c]);
        o.set(62,strength*.03f); o.set(63,guard*.07f); o.set(64,own*.2f); o.set(65,foes*.4f);
    }
    void chitFacts(Fact& o,U code,int side){
        Word h=location(code);
        if(h!=offboard){o.hex=h;hexFacts(o,h,side);}
        o.set(45+(code-5)/2,1);
        o.set(58,count(code)*.1f); o.set(59,h!=offboard);
    }
    void offer(char kind,int unit=-1,size_t skip=0){
        if(!audit) return;
        (*out)<<"o "<<kind;
        if(unit>=0) (*out)<<" "<<unit;
        for(size_t j=skip;j<opts.size();++j) (*out)<<" "<<opts[j].hex;
        (*out)<<"\n";
    }
    // ---------------------------------------------------------------- the network
    // What the side that chooses knows: every piece, the turn, the cities, its own chits, and which
    // chits the other side may still have in the cup.
    void describe(int side,int kind){
        int foe=3-side;
        float d[DENSE]{};
        d[std::max<int>(g.turn,1)-1]=1; d[9]=vpNow*.03f; d[10]=(vpNow-goal)*.06f;
        for(int c=0;c<7;++c){
            Word h=geo.city[c];
            float* x=d+11+5*c;
            x[0]=control(h)==side?1:-1; x[1]=power[side][h]*.03f; x[2]=power[foe][h]*.03f;
            x[3]=near[Axis][h]*.06f; x[4]=sup[side][h]==farAway?0:1;
        }
        d[46]=onMap[side]*.03f; d[47]=onMap[foe]*.03f; d[48]=cut[side]*.2f; d[49]=cut[foe]*.2f;
        d[50]=g.queues[side].size()*.05f; d[51]=g.queues[foe].size()*.05f;
        d[52]=turns.axis!=0; d[53]=turns.soviet!=0; d[54]=turns.size*.1f;
        if(turns.phase==Draw){
            int mine=0,his=0;
            bool toCheck=false;
            for(U i=0;i<turns.size;++i){
                auto c=turns.cup[i];
                if(c==supply) toCheck=true; else if((c&1)==(side==Soviet)) ++mine; else ++his;
            }
            d[55]=mine*.2f; d[56]=his*.2f; d[57]=toCheck;
        }
        d[58+std::min(acting,U(19))]=1; d[78]=left*.05f; d[79]=board[0];
        int hurt[3]{},mechs[3]{},total[3]{};
        for(U i=0;i<N;++i) if(pieces[i].counts){
            int s=pieces[i].side;
            if(pos(i)!=offboard){total[s]+=flipped(i)?1:2;hurt[s]+=flipped(i);mechs[s]+=pieces[i].mech;}
            else if(board[2+3*i]==Eliminated && pieces[i].mech) d[s==side?86:87]+=.1f;
        }
        d[80]=total[side]*.02f; d[81]=total[foe]*.02f; d[82]=hurt[side]*.06f; d[83]=hurt[foe]*.06f;
        d[84]=mechs[side]*.08f; d[85]=mechs[foe]*.08f; d[88]=1;
        d[89+kind]=1;
        for(U i=0;turns.phase==Draw && i<turns.size;++i){
            auto c=turns.cup[i];
            if(c!=supply && (c&1)==(side==Soviet)) d[101+c]=1;
        }
        auto could=[&](U c){if(!gone[c]) d[121+c]=1;};
        if(side==Soviet){for(U c:{4,6,8}) could(c);if(g.turn>=4) could(10);}
        else {
            for(U c:{5,7}) could(c);
            if(g.turn>=2) could(9);
            if(g.turn>=3) could(11);
            if(g.turn>=4) could(reinforcement);
            // 6.1: which armies the Soviet has chosen is a secret until their chits are drawn.
            U chosen=std::clamp<int>(int(g.turn)-3,0,4),known=0;
            for(U c:{13,15,17,19}) known+=met[c];
            for(U c:{13,15,17,19}) if(met[c] || known<chosen) could(c);
        }
        for(U c=0;c<20;++c) d[152+c]=back[c];
        for(size_t i=0;i<sources.size() && i<10;++i) d[142+i]=sourceControl(sources[i])==side?1:-1;
        d[DENSE-1]=1;
        for(int i=0;i<DENSE;++i) ask.dense[i]=Fact::q(d[i]);
        int k=0;
        auto note=[&](U i,U hex,U state){ask.tok[k++]=hex|U(kindOf(i))<<16|state<<24;};
        for(U i=0;i<N;++i) if(Word h=pos(i);h!=offboard)
            note(i,h,job[i]+(pieces[i].counts && sup[pieces[i].side][h]==farAway?4:0));
        ask.info.onMap=k;
        for(U i=0;i<N;++i) if(pieces[i].counts && pos(i)==offboard)
            note(i,board[2+3*i]==Eliminated?Lost:pieces[i].side==side?OwnPool:FoePool,job[i]);
        ask.info.tokens=k;
        while(k<TOKS) ask.tok[k++]=0;
        ask.info.focus=place(focus);
        ask.info.kind=kind;
    }
    // Give every option in `opts` a chance, draw one, and note the choice for the lesson afterwards.
    int decide(int side,int kind){
        int size=opts.size();
        if(size==1) return 0;
        ++decisions;
        describe(side,kind);
        scores.resize(size);
        auto& p=scores;
        if(script){
            require(line<script->n && script->size[line]==size,"the teacher's game went another way");
            value=script->value[line];
            std::copy_n(script->score+word,size,p.data());
        }
        else if(pause){asking=side;pause(seat);}                      // the card answers for many games at once
        else value=think(nets[side],look.atlas,ask,opts.data(),size,p.data());
        float v=value,top=*std::max_element(p.begin(),p.end());
        float sum=0;
        for(auto& x:p){x=std::exp((x-top)/cfg.temp);sum+=x;}
        for(auto& x:p) x=(1-cfg.eps)*x/sum+cfg.eps/size;        // no option's chance ever reaches zero
        float u=luck.u();
        int pick=size-1;
        for(int j=0;j<size;++j){u-=p[j];if(u<0){pick=j;break;}}
        if(script){pick=script->pick[line++];word+=size;}
        if(rec[side]){
            int id=-1;
            if(luck.u()<cfg.keep){
                id=data->side.size();
                data->side.push_back(side);
                data->count.push_back(size); data->chosen.push_back(pick); data->ask.push_back(ask);
                data->logp.push_back(std::log(p[pick])); data->adv.push_back(0); data->ret.push_back(0);
                data->fact.insert(data->fact.end(),opts.begin(),opts.end());
                if(script) data->want.insert(data->want.end(),p.begin(),p.end());
            }
            steps[side].push_back({v,float(vpNow)+(side==Axis?cfg.lure*pull:0),id});
        }
        return pick;
    }
    // ---------------------------------------------------------------- moving
    // First time round a unit may also wait until the others have moved; the second time it stays.
    bool moveChoice(Word i,bool first){
        Word start=pos(i);
        job[i]=Self; focus=start;
        int side=pieces[i].side,foe=3-side,mp=flipped(i)?stats[i].rmp:stats[i].mp;
        auto normal=routes(i,start,mp,false),roads=routes(i,start,2*mp,true);
        forces();
        auto threat=[&](Fact& o,Word at){
            int best=-9;
            around(at,[&](Word e,int f){
                if(owner[e]!=foe || (side==Soviet && (f&Line))) return;
                int s=pot[e]+attack(i)*((f&(Major|Minor))?1:2);
                around(start,[&](Word x,int f2){if(x==e) s-=attack(i)*((f2&(Major|Minor))?1:2);});
                best=std::max(best,column(s,guardOf[e],terrain[e].shift));
            });
            if(best>-9){o.set(51,1);o.set(52,(best+1)*.2f);}
        };
        auto toFoeCity=[&](Word h){
            int x=60;
            for(int c=0;c<7;++c) if(control(geo.city[c])!=side) x=std::min(x,int(geo.toCity[h][c]));
            return x;
        };
        opts.clear();
        auto& stay=option(start);
        hexFacts(stay,start,side,i); unitFacts(stay,i); threat(stay,start); stay.set(53,1); stay.set(54,first);
        int from=toFoeCity(start);
        for(Word h=0;h<M;++h){
            int spent=std::min<int>(normal[h],(roads[h]+1)/2);
            if(h==start || spent>mp || !room(h,side)) continue;
            auto& o=option(h);
            hexFacts(o,h,side,i); unitFacts(o,i); threat(o,h);
            o.set(55,float(spent)/mp); o.set(56,(from-toFoeCity(h))*.15f); o.set(57,(near[foe][start]-near[foe][h])*.15f);
        }
        offer('M',i,1);
        int pick=decide(side,KMove);
        job[i]=first && !pick?ToAct:Done;
        if(!pick) return false;
        Word best=opts[pick].hex;
        act(Move,i,best,passedCities(i,start,best,mp,normal,roads),'M');
        ++moves;
        return true;
    }
    // ---------------------------------------------------------------- fighting
    int strengthOf(const List& a,Word target,bool opening) const {
        int s=0;
        for(auto i:a) around(pos(i),[&](Word n,int f){
            if(n==target) s+=attack(i)*((!opening && (f&(Major|Minor)))?1:2);
        });
        return s;
    }
    void fight(const List& active,int side,bool opening){
        std::array<bool,N> used{},escaped{};
        std::array<bool,M> tried{};
        int foe=3-side;
        struct Plan{Word h;List a,d;int guard,strength,col;};
        for(;;){
            std::vector<Plan> plans;
            for(auto i:active) if(!used[i] && pos(i)!=offboard && attack(i)>0) around(pos(i),[&](Word h,int f){
                if(owner[h]!=foe || tried[h] || !terrain[h].land || (side==Soviet && (f&Line))) return;
                auto it=std::find_if(plans.begin(),plans.end(),[&](auto& p){return p.h==h;});
                if(it==plans.end()){plans.push_back({h,{},{},fort[h],0,0});it=plans.end()-1;}
                it->a.push_back(i);
            });
            for(auto& p:plans){
                for(Word i=0;i<N;++i) if(pos(i)==p.h && pieces[i].counts){
                    p.d.push_back(i);
                    if(!escaped[i]) p.guard+=defense(i);
                }
                p.strength=strengthOf(p.a,p.h,opening);
                p.col=column(p.strength,p.guard,terrain[p.h].shift);
            }
            std::erase_if(plans,[](auto& p){return p.col<0;});
            if(plans.empty()) return;
            canFight.fill(false);
            for(auto i:active){canFight[i]=!used[i] && pos(i)!=offboard;job[i]=used[i]?Done:ToAct;}
            focus=hqHex;
            forces();
            opts.clear();
            option().set(53,1);                                  // fight no more
            for(auto& p:plans){
                auto& o=option(p.h);
                hexFacts(o,p.h,side); fightFacts(o,p.col,p.strength,p.guard,p.a.size(),p.d.size());
            }
            offer('T',-1,1);
            int pick=decide(side,KTarget);
            if(!pick) return;
            auto plan=plans[pick-1];
            Word target=plan.h;
            focus=target;
            for(auto i:plan.a) job[i]=Self;
            // Start with everyone who can join and leave units out one at a time, always in the same
            // order, so that every group the rules allow can be reached in exactly one way.
            for(size_t from=0;plan.a.size()>1 && from<plan.a.size();){
                opts.clear();
                std::vector<size_t> who;
                auto& go=option(target);
                hexFacts(go,target,side); fightFacts(go,plan.col,plan.strength,plan.guard,plan.a.size(),plan.d.size()); go.set(53,1);
                for(size_t j=from;j<plan.a.size();++j){
                    List rest=plan.a;
                    rest.erase(rest.begin()+j);
                    int s=strengthOf(rest,target,opening),c=column(s,plan.guard,terrain[target].shift);
                    if(c<0) continue;
                    auto& o=option(pos(plan.a[j]));              // where the unit stands; the facts are the target's
                    hexFacts(o,target,side); unitFacts(o,plan.a[j]); o.type=kindOf(plan.a[j]); fightFacts(o,c,s,plan.guard,rest.size(),plan.d.size());
                    o.set(66,(plan.col-c)*.3f);
                    who.push_back(j);
                }
                int out_=decide(side,KSet);
                if(!out_) break;
                from=who[out_-1];
                job[plan.a[from]]=ToAct;
                plan.a.erase(plan.a.begin()+from);
                plan.strength=strengthOf(plan.a,target,opening);
                plan.col=column(plan.strength,plan.guard,terrain[target].shift);
            }
            auto& attackers=plan.a;
            tried[target]=true;
            for(auto i:attackers){used[i]=true;job[i]=Done;}
            ++fights;
            auto die=rng.below(6,nullptr);
            const auto& result=crt[11*die+plan.col];
            if(audit){
                (*out)<<"! "<<target<<" "<<die+1<<" "<<plan.col<<" "<<opening;
                for(auto i:attackers) (*out)<<" "<<i;
                (*out)<<"\n";
            }
            int losses=fort[target]?result.fort:result.loss,back=fort[target]?0:result.back;
            while(losses && fort[target]){act(Absorb,0,target);--losses;}
            lose(plan.d,losses);
            if(back) for(auto i:plan.d) if(pos(i)!=offboard){retreat(i,back);escaped[i]=true;}
            lose(attackers,result.own);
            checkpoint();
            prepare();
            if(stack[target]) continue;
            List able;
            for(auto i:attackers) if(pos(i)!=offboard) able.push_back(i);
            for(auto i:able) job[i]=Self;
            while(!able.empty() && room(target,side)){
                forces();
                opts.clear();
                auto& none=option(target);
                hexFacts(none,target,side); none.set(53,1);
                for(auto i:able){
                    auto& o=option(pos(i));
                    hexFacts(o,target,side); unitFacts(o,i); o.type=kindOf(i);
                    Word at=pos(i);                              // the hex it would leave
                    o.set(67,cells[at].city==offboard?0:1); o.set(68,stack[at]*.5f);
                    int foes=0;
                    around(at,[&](Word n,int){foes+=owner[n]==foe;});
                    o.set(69,foes*.4f);
                }
                int who=decide(side,KAdvance);
                if(!who) break;
                Word i=able[who-1],from=pos(i);
                able.erase(able.begin()+who-1);
                int edge=0;
                around(from,[&](Word n,int f){if(n==target) edge=f;});
                act(Move,i,target,{},'V');
                job[i]=Done;
                if(!isMech[i] || advanceCap[target] || (edge&(Major|Minor))) continue;
                job[i]=Self;
                forces();
                opts.clear();
                List next_;
                auto& here=option(target);
                hexFacts(here,target,side,i); unitFacts(here,i); here.set(53,1);
                around(target,[&](Word n,int f){
                    if(!terrain[n].land || cells[n].water || owner[n]==foe || !room(n,side) || (side==Soviet && (f&Line)) || noAdvance(f)) return;
                    auto& o=option(n);
                    hexFacts(o,n,side,i); unitFacts(o,i);
                    next_.push_back(n);
                });
                offer('S',i,1);
                int on=decide(side,KSecond);
                if(on) act(Move,i,next_[on-1],{},'W');
                job[i]=Done;
            }
            for(auto i:able) job[i]=Done;
            prepare();
        }
    }
    void runHQ(U code){
        if(audit) (*out)<<"# "<<code<<"\n";
        Word hq=offboard;
        for(Word i=0;i<N;++i) if(hqCodes[i]==code && pos(i)!=offboard){hq=i;break;}
        if(hq==offboard) return;
        int side=pieces[hq].side,mechs=0;
        List active,wait;
        for(Word i=0;i<N;++i) if(pieces[i].counts && !pieces[i].hq && pieces[i].side==side &&
            pos(i)!=offboard && reach.contains(pos(hq),pos(i))){
            if(side==Axis && pieces[i].mech && ++mechs>maxMech) continue;
            active.push_back(i);
        }
        std::stable_sort(active.begin(),active.end(),[&](Word a,Word b){return attack(a)>attack(b);});
        active.push_back(hq);
        acting=code; left=active.size(); hqHex=pos(hq);
        prepare();
        canFight.fill(false);
        for(auto i:active){canFight[i]=true;job[i]=ToAct;}
        for(auto i:active){
            if(!moveChoice(i,true)) wait.push_back(i); else --left;
            if(i==hq) hqHex=pos(hq);
        }
        for(auto i:wait){moveChoice(i,false);--left;hqHex=pos(hq);}
        prepare();
        fight(active,side,false);
        hqHex=focus=offboard; acting=0; left=0;
        canFight.fill(false);
        job.fill(Idle);
    }
    // ---------------------------------------------------------------- reinforcements
    void arrivals(int side){
        if(audit) (*out)<<"D "<<side<<"\n";
        auto& line=g.queues[side];
        U due=side==Axis?allowance[g.turn].axis:allowance[g.turn].soviet;
        List first;
        for(size_t j=0;j<std::size(track);j+=2)
            if(track[j]==g.turn && std::find(line.begin(),line.end(),track[j+1])!=line.end()){++due;first.push_back(track[j+1]);}
        if(!due || line.empty()) return;
        auto rail=trace(side,1);
        List choices;
        for(Word h=0;h<M;++h) if(rail[h]!=farAway && terrain[h].land) choices.push_back(h);
        prepare();
        acting=side==Axis?10:3;
        for(U k=0;k<due && !line.empty();++k){
            left=due-k;
            forces();
            Word piece;
            if(k<first.size()) piece=first[k];
            else {
                List types;
                opts.clear();
                for(auto i:line){
                    bool same=false;
                    for(auto j:types) same|=!pieces[i].hq && !pieces[j].hq && attack(i)==attack(j) && defense(i)==defense(j) &&
                        stats[i].mp==stats[j].mp && pieces[i].mech==pieces[j].mech;
                    if(same) continue;
                    types.push_back(i);
                    auto& o=option();
                    unitFacts(o,i); o.type=kindOf(i);
                    if(pieces[i].hq){
                        bool mine=hqCodes[i]<13 || std::find(armies.begin(),armies.end(),hqCodes[i])!=armies.end();
                        o.set(58,mine?1:-1);                     // can its chit be picked yet?
                    }
                }
                piece=types[decide(side,KPiece)];
            }
            opts.clear();
            job[piece]=Self;
            for(auto h:choices) if(room(h,side)){auto& o=option(h);hexFacts(o,h,side);unitFacts(o,piece);o.type=kindOf(piece);}
            if(opts.empty()){job[piece]=Idle;break;}
            offer('P');
            Word dest=opts[decide(side,KPlace)].hex;
            auto it=std::find(line.begin(),line.end(),piece);
            std::rotate(line.begin(),it,it+1);
            act(Deploy,piece,dest);
            job[piece]=Idle;
            ++placed;
        }
        acting=0; left=0;
    }
    // ---------------------------------------------------------------- supply check
    void check(){
        if(audit) (*out)<<"$\n";
        ++checks;
        for(int side:{Soviet,Axis}){
            if(side==Axis && g.turn<supplyFrom) continue;
            auto d=trace(side);
            for(Word i=0;i<N;++i)
                if(pieces[i].counts && pieces[i].side==side && pos(i)!=offboard && d[pos(i)]==farAway) lose({i},1,true);
        }
        buildAndClear();
    }
    // The Soviet player's part of the check: a fortress step from turn 4, a Stand Fast marker off from turn 6.
    void buildAndClear(){
        if(g.turn<4) return;
        prepare();
        forces();
        auto d=trace(Soviet);
        int hexes=0,spare=0;
        List where,marks;
        for(U i=0;i<N;++i) if(kinds[i]==1){hexes+=pos(i)!=offboard;spare+=pos(i)==offboard && board[2+3*i]==SovietPool;}
        for(auto h:towns)
            if(control(h)==Soviet && d[h]!=farAway && fort[h]<2 && near[Axis][h]>=2 && (fort[h] || (hexes<3 && spare))) where.push_back(h);
        auto ask=[&](int kind,const List& at){
            opts.clear();
            for(auto h:at){auto& o=option(h);hexFacts(o,h,Soviet);}
            if(kind==KFort) offer('F');
            return at[decide(Soviet,kind)];
        };
        if(!where.empty()){
            Word h=ask(KFort,where);
            if(audit) (*out)<<"F "<<h<<"\n";
            act(Build,0,h);
        }
        if(g.turn>=6){
            for(U i=0;i<N;++i) if(kinds[i]==2 && pos(i)!=offboard && control(pos(i))==Soviet && d[pos(i)]<farAway) marks.push_back(pos(i));
            if(!marks.empty()){
                Word h=ask(KFast,marks);
                if(audit) (*out)<<"R "<<h<<"\n";
                act(ClearMarker,0,h);
            }
        }
    }
    // ---------------------------------------------------------------- chits
    std::vector<U> pickChits(){
        require(g.step({Begin,Word(turns.turn),offboard},{}),"invalid turn start");
        return chooseChits();
    }
    std::vector<U> chooseChits(){
        auto turn=turns.turn;
        prepare();
        forces();
        std::vector<U> picks{4,6,8,2},pool{5,7};                // the Axis has room for all of its chits every turn
        if(turn>=4) picks.push_back(10);
        require(picks.size()<=limits[turn].axis,"the Axis would have to choose its chits");
        if(turn>=2) pool.push_back(9);
        if(turn>=3) pool.push_back(11);
        if(turn>=4 && turn<=7){
            std::vector<U> can;
            opts.clear();
            for(U c:{13,15,17,19}) if(std::find(armies.begin(),armies.end(),c)==armies.end()){can.push_back(c);chitFacts(option(),c,Soviet);}
            armies.push_back(can[decide(Soviet,KArmy)]);
        }
        pool.insert(pool.end(),armies.begin(),armies.end());
        U space=limits[turn].soviet;
        if(turn>=4){picks.push_back(reinforcement);--space;}
        while(space && !pool.empty()){
            int at=0;
            if(pool.size()>space){
                opts.clear();
                for(auto c:pool) chitFacts(option(),c,Soviet);
                at=decide(Soviet,KChit);
            }
            picks.push_back(pool[at]);
            pool.erase(pool.begin()+at);
            --space;
        }
        return picks;
    }
    bool interrupt(int side,U chit){
        bool own=chit!=supply && (chit&1)==(side==Soviet);
        if(!nets[side]) return chit!=supply && !own;
        prepare();
        forces();
        opts.clear();
        acting=chit;
        for(int yes:{0,1}){
            auto& o=option();
            o.set(53,yes);
            if(!yes) continue;
            Word h=side==Axis?location(4):location(chit);
            if(h!=offboard){o.hex=h;focus=h;hexFacts(o,h,side);}
            o.set(53,1); o.set(54,chit==supply); o.set(55,own); o.set(56,chit!=supply && !own);
            o.set(57,float(turns.size)/turns.total); o.set(58,count(side==Axis?4:chit)*.1f);
        }
        bool yes=decide(side,KInterrupt);
        acting=0;
        focus=offboard;
        return yes;
    }
    // Put the drawn chit back and play the held one instead (7.3, 18.1).
    int takeOver(int side){
        (side==Axis?turns.axis:turns.soviet)=0;
        U c=turns.cup[0],at=0;
        turns.drawn=c;
        back[c]=met[c]=true;
        std::move(turns.cup+1,turns.cup+turns.size,turns.cup);
        --turns.size;
        at=rng.below(turns.size+1,nullptr);
        std::move_backward(turns.cup+at,turns.cup+turns.size,turns.cup+turns.size+1);
        turns.cup[at]=c;
        ++turns.size;
        return side==Axis?AxisInterrupt:SovietInterrupt;
    }
    int nextEvent(){
        if(turns.phase==Ready){
            auto picks=nets[Soviet]?pickChits():choose();
            if(audit){(*out)<<"C";for(auto c:picks) (*out)<<" "<<c;(*out)<<" /";for(auto c:armies) (*out)<<" "<<c;(*out)<<"\n";}
            return turns.begin(picks.data(),picks.size(),board[0],rng);
        }
        if(turns.phase==Draw && turns.size) for(int side:{Soviet,Axis})
            if((side==Axis?turns.axis:turns.soviet) && interrupt(side,turns.cup[0])) return takeOver(side);
        return turns.next(-1,-1,&rng);
    }
    void doActivate(U code){ if(nets[(code&1)?Soviet:Axis]) runHQ(code); else command(code); }
    void doArrive(int side){ if(nets[side]) arrivals(side); else arrive(side); }
    void openingFight(){
        List opening;
        for(Word i=0;i<N;++i) if(stats[i].opening && pos(i)!=offboard) opening.push_back(i);
        if(audit) (*out)<<"# 0\n";
        if(!nets[Axis]){Soldiers::opening();return;}
        prepare();
        acting=4;
        fight(opening,Axis,true);
        acting=0;
        focus=offboard;
        canFight.fill(false);
        job.fill(Idle);
    }
    // Carry on from a position kept by starts.py: the board and the queues at the start of a turn.
    static constexpr int positionSize=width+3*N+9;       // then one owner per supply source, and the final score of that game
    void resume(const Word* at){
        std::copy_n(at,width,board.begin());
        at+=width;
        for(auto& line:g.queues){line.clear();for(U i=0;i<N;++i,++at) if(*at!=offboard) line.push_back(*at);}
        U turn=*at++;
        g.turn=turn-1;
        turns.turn=turn; turns.last=last; turns.phase=turns.axis=turns.soviet=turns.drawn=turns.size=0;
        require(turns.phase==Ready,"the turn must be about to start");
        armies.assign(at+1,at+1+*at);
        at+=5;
        for(U c=0;c<20;++c) met[c]=(U(at[0])|U(at[1])<<16)>>c&1;
        at+=2;
        require(*at++==sources.size(),"the supply sources");
        for(auto h:sources) sourceOwner[h]=*at++;
        refresh();
    }
    int playOut(const Word* position=nullptr){
        if(position) resume(position); else openingFight();
        for(int step=0;step<400;++step){
            int e=nextEvent();
            if(e==Ready){gone.fill(false);back.fill(false);newTurn();}
            else if(e==Draw){gone[turns.drawn]=met[turns.drawn]=true;back[turns.drawn]=false;}
            require(e>=0 && e!=NeedRandom,"scheduler error");
            if(audit && e!=Ready) (*out)<<"K "<<e<<" "<<turns.drawn<<"\n";
            if(e==Ready){if(audit) (*out)<<"T "<<g.turn<<"\n";}
            else if(e==AxisInterrupt || e==AxisEnd) doActivate(4);
            else if(e==SovietInterrupt || e==SovietEnd) doArrive(Soviet);
            else if(e==Draw){
                auto c=turns.drawn;
                if(c==supply){if(nets[Soviet]) check(); else supplyCheck();checkpoint();}
                else if(c==reinforcement || c==10) doArrive(c==10?Axis:Soviet);
                else doActivate(c);
            }
            require(map.valid(board,scratch),"illegal stack or terrain");
            if(e==Advance || e==Over){
                int vp=score();
                if(audit) (*out)<<"S "<<g.turn<<" "<<vp<<"\n";
                if(e==Over){lesson(vp);return vp;}
            }
        }
        throw std::runtime_error("game failed to terminate");
    }
    // After the game: how much better or worse than expected did things go after each choice?
    void lesson(int vp){
        for(int side:{1,2}) if(rec[side]){
            float sign=side==Axis?1:-1,adv=0,nextV=0,nextVp=vp+(vp>=goal?10:-10)*cfg.bonus;
            if(side==Axis && cfg.lure>0) nextVp+=cfg.lure*closeness();
            auto& s=steps[side];
            for(size_t j=s.size();j-->0;){
                float delta=sign*(nextVp-s[j].vp)*.1f+nextV-s[j].v;
                adv=delta+cfg.lambda*adv;
                if(s[j].rec>=0){data->adv[s[j].rec]=adv;data->ret[s[j].rec]=adv+s[j].v;}
                nextV=s[j].v;
                nextVp=s[j].vp;
            }
        }
    }
};
