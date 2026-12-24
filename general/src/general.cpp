// general.dll: the door for the game (ava_general.py). The board comes in, the orders go out as text.
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define NOGDI
#define NOUSER
#include <windows.h>
#undef near
#undef far
#define API extern "C" __declspec(dllexport)
static void behindVassal(){ SetThreadPriority(GetCurrentThread(),THREAD_PRIORITY_BELOW_NORMAL); }
#else                                                    // general.so for Linux (cloud sessions, tests): `bash build.sh general.so`
#define API extern "C" __attribute__((visibility("default")))
static void behindVassal(){}
#endif
#include "think.hpp"
}
using namespace ava;
struct Desk { General game{1}; Thinker mind,open; Judge judge,openJudge; std::string said; bool leads=false; double planTime=3,fightTime=1; };
static std::string trouble;

API int pieceCount(){ return int(N); }
API int hexCount(){ return int(M); }
API int hexName(int h){ return terrain[h].name; }
// For tests: the neighbours of a hex and what is on the side between (road 1, railroad 2, start line 4, minor 8, major river 16).
API int hexSides(int h,int* to,int* what){ int n=0; around(Word(h),[&](Word t,int f){ to[n]=t; what[n++]=f; }); return n; }
API int sources(int* out){ int n=0; for(Word h=0;h<M;++h) if(terrain[h].source==Soviet) out[n++]=h; return n; }
API const char* lastTrouble(){ return trouble.c_str(); }
// side 1 Axis, 2 Soviet; plan files ("-" or "" = the shipped weights; several, with | between them: of its own the
// first is how it plays on in its thoughts, the others are tried too), the judge's file ("" = play to the end)
API Desk* openDesk(int side,const char* own,const char* foe,const char* judge,int ahead,int threads,double planTime,double fightTime){
    try {
        auto d=std::make_unique<Desk>();
        auto plan=[](const char* f,int s){ std::string n=f?f:""; return n.empty() || n=="-"?Plan_{s==Axis?axisWeights:sovietWeights,freshDials()}:loadPlan(n); };
        d->mind.side=side;
        std::istringstream mine(own?own:"");
        bool first=true;
        for(std::string f;std::getline(mine,f,'|');first=false){ if(first) d->mind.own=plan(f.c_str(),side); else d->mind.more.push_back(plan(f.c_str(),side)); }
        if(first) d->mind.own=plan("",side);
        d->mind.foes.clear();
        std::istringstream list(foe?foe:"");
        for(std::string f;std::getline(list,f,'|');) d->mind.foes.push_back(plan(f.c_str(),3-side));
        if(d->mind.foes.empty()) d->mind.foes.push_back(plan("",3-side));
        d->mind.onThread=behindVassal;                   // VASSAL goes first
        d->mind.threads=std::max(1,threads); d->mind.ahead=ahead;
        d->planTime=planTime; d->fightTime=fightTime;
        if(judge && *judge){ d->judge.load(judge); d->mind.judge=&d->judge; }
        if(side==Axis){ d->mind.along=d->mind.merge=d->mind.raids=d->mind.prizes=true; d->mind.hold=1; d->mind.wanted=0; }     // see think.hpp; measured for the Germans only
        d->mind.dice=std::random_device{}();
        d->mind.prepare();
        return d.release();
    } catch(const std::exception& e){ trouble=e.what(); return nullptr; }
}
// Another way to think, for when the enemy has left Leningrad open (leningradOpen in think.hpp): the same kinds of files.
API int openSecond(Desk* d,const char* own,const char* foe,const char* judge){
    try {
        auto& m=d->open;
        const int side=d->mind.side;
        auto plan=[](const std::string& n,int s){ return n.empty() || n=="-"?Plan_{s==Axis?axisWeights:sovietWeights,freshDials()}:loadPlan(n); };
        m.side=side; m.threads=d->mind.threads; m.ahead=d->mind.ahead; m.onThread=d->mind.onThread; m.dice=d->mind.dice+1;
        m.more.clear(); m.foes.clear();
        std::istringstream mine(own),list(foe);
        bool first=true;
        for(std::string f;std::getline(mine,f,'|');first=false){ if(first) m.own=plan(f,side); else m.more.push_back(plan(f,side)); }
        for(std::string f;std::getline(list,f,'|');) m.foes.push_back(plan(f,3-side));
        require(!first && !m.foes.empty(),"a second way to think needs a plan and an enemy");
        d->openJudge.load(judge); m.judge=&d->openJudge;
        m.along=d->mind.along; m.merge=d->mind.merge; m.hold=d->mind.hold; m.raids=m.prizes=side==Axis; m.wanted=d->mind.wanted;
        m.prepare();
        d->mind.open=&m;
        return 1;
    } catch(const std::exception& e){ trouble=e.what(); return 0; }
}
// For tests: always the same number of tries with the same dice, instead of the time.
API void fixDesk(Desk* d,int budget,unsigned dice){ d->planTime=d->fightTime=0; d->mind.budget=d->open.budget=budget; d->mind.dice=d->open.dice=dice; }
// How much of the time for an activation goes to the second look (0: none), and the turns it plays ahead.
API void lookTwice(Desk* d,double share,int ahead){ d->mind.share=d->open.share=float(share); d->mind.lookAhead=d->open.lookAhead=ahead; }
// After the plan is chosen, single units are tried in other places (think.hpp, polish): how long, or how many tries
// when a test counts tries instead of time (fixDesk), and in how many rounds.
API void moveUnits(Desk* d,double seconds,int tries,int rounds){ for(auto* m:{&d->mind,&d->open}){ m->unitSeconds=seconds; m->unitTries=tries; m->unitRounds=std::max(1,rounds); } }
// Before the plan is chosen: which of the enemy's ways to play would hurt most now (think.hpp, findDanger)? `each`
// variations of every plan in `plans` are looked at; `part` of the games are then played against the worst of them.
API int expectWorst(Desk* d,const char* plans,int each,double part){
    try {
        std::vector<Plan_> bases; std::istringstream list(plans?plans:"");
        for(std::string f;std::getline(list,f,'|');) bases.push_back(loadPlan(f));
        for(auto* m:{&d->mind,&d->open}){ m->replies.clear(); m->danger.clear(); if(!bases.empty()) m->expectReplies(bases,each,177); m->fear=float(part); }
        return 1;
    } catch(const std::exception& e){ trouble=e.what(); return 0; }
}
API void closeDesk(Desk* d){ delete d; }
// table: the board, then the three queues of N pieces each (eliminated, Axis, Soviet; 65535 = empty).
// order: turn, phase, total, Axis chit held, Soviet chit held, number of armies, armies...,
// then, each as a number of entries and the entries: chits drawn this turn, chits ever drawn, chits put
// back this turn, the owner of every Soviet supply source, the cup; then for what 2 and 3 the combat
// segment, again counted lists: active pieces, pieces that have fought, pieces that have retreated, hexes attacked.
// what: 0 the surprise attack: which pieces may fight   1 activate HQ `arg`: the moves
//       2 the next attack (arg 1: surprise attack, rivers do not count)
//       3 advance: after the segment a counted list of attackers; arg = the hex
//       4 play the held chit instead of the first one in the cup?
//       6 which units to take off the map after a supply check (11.2)
//       7 the Soviet's chits for this turn (the board as the turn begins, its new army already chosen)
//       8 where the Soviet builds its fortress step, in the middle of a supply check; arg = the usual site
//       5 where piece `arg` arrives; after the segment a counted list of hexes to choose from
API const char* ask(Desk* d,const Word* table,const int* order,int orderSize,int what,int arg){
    auto& m=d->game;
    std::ostringstream out;
    try {
        std::copy_n(table,width,m.board.begin());
        table+=width;
        for(auto& line:m.g.queues){line.clear();for(U i=0;i<N;++i,++table) if(*table!=offboard) line.push_back(*table);}
        int at_=0;
        auto take=[&]{require(at_<orderSize,"short order");return order[at_++];};
        m.g.turn=m.turns.turn=take(); m.turns.last=last; m.turns.phase=take(); m.turns.total=take();
        m.turns.axis=take(); m.turns.soviet=take(); m.turns.drawn=0;
        m.armies.resize(take());
        for(auto& a:m.armies) a=take();
        for(auto* set:{&m.gone,&m.met,&m.back}){ set->fill(false); for(int n=take();n>0;--n) (*set)[take()]=true; }
        require(take()==int(m.sources.size()),"the supply sources");
        for(auto h:m.sources) m.sourceOwner[h]=take();
        m.turns.size=take();
        require(m.turns.size<capacity,"too many chits");
        for(U i=0;i<m.turns.size;++i) m.turns.cup[i]=take();
        m.refresh();
        m.actHQ=offboard;
        auto& mind=d->mind.fit(m);
        m.use(mind.side,mind.own); m.use(3-mind.side,mind.foes[0]);
        General::Fight f; f.side=mind.side; f.opening=arg==1 && what==2;
        std::vector<int> extra;
        if(what>=2){
            for(int n=take();n>0;--n) f.active.push_back(take());
            for(int n=take();n>0;--n) f.used[take()]=true;
            for(int n=take();n>0;--n) f.tired[take()]=true;
            for(int n=take();n>0;--n) f.tried[take()]=true;
            if(what==3 || what==5) for(int n=take();n>0;--n) extra.push_back(take());
        }
        if(what==0){ m.openingFight(f); out<<"F"; for(auto i:f.active) out<<" "<<i; }
        else if(what==1){
            mind.seconds=d->planTime;
            General::Steps trail;
            mind.chooseMoves(m,arg,trail);
            for(auto& [i,h]:trail) out<<"M "<<i<<" "<<h<<"\n";
            out<<"P "<<std::round(1000*mind.expected)/1000<<" "<<mind.lastTried<<" "<<mind.why;
        } else if(what==2){
            mind.seconds=d->fightTime;
            auto a=mind.chooseAttack(m,f);
            if(a.target==offboard) out<<"S"; else { out<<"A "<<a.target; for(auto i:a.who) out<<" "<<i; }
        } else if(what==3){
            List who(extra.begin(),extra.end());
            std::vector<Word> was;
            for(auto i:who) was.push_back(m.pos(i));
            m.advance(who,arg,mind.side);
            for(size_t k=0;k<who.size();++k) if(m.pos(who[k])!=was[k] && m.pos(who[k])!=offboard){ out<<"V "<<who[k]<<" "<<arg<<"\n"; if(m.pos(who[k])!=arg) out<<"V "<<who[k]<<" "<<m.pos(who[k])<<"\n"; }
        } else if(what==4){
            mind.seconds=d->fightTime;
            out<<(mind.chooseInterrupt(m)?"Y":"N");
        } else if(what==5){
            mind.seconds=d->fightTime;
            auto h=mind.chooseArrival(m,Word(arg),extra);
            out<<"H "<<h;
        } else if(what==6){
            mind.seconds=d->fightTime;
            out<<"W"; for(auto i:mind.chooseWithdrawals(m)) out<<" "<<i;
        } else if(what==7){
            mind.seconds=d->planTime;
            m.turns.phase=Ready; m.turns.axis=m.turns.soviet=0;
            out<<"C"; for(auto c:mind.chooseChits(m)) out<<" "<<c;
        } else if(what==8){
            mind.seconds=d->fightTime;
            out<<"B "<<mind.chooseFort(m,Word(arg));
        } else if(what==9){                              // for checking: how open the Axis rear is to arrivals by rail
            float now_=0,open=0; m.railDanger(now_,open);
            int where=-1; General::Row came{}; float top=m.worst(&where,&came);
            out<<"R "<<now_<<" "<<open<<" "<<top;
            for(int r=where,s=0;r>=0 && s<90;r=came[r],++s) out<<" "<<ground.land[ground.rail[r]];
            m.arriving(Axis);                            // where it wants the next reinforcements, as guards
            std::vector<std::pair<float,Word>> want;
            for(int x=0;x<ground.L;++x) if(m.arrival[x]>0) want.push_back({-m.arrival[x],ground.land[x]});
            std::sort(want.begin(),want.end());
            out<<"\nG"; for(size_t k=0;k<std::min<size_t>(want.size(),8);++k) out<<" "<<want[k].second<<":"<<-want[k].first;
            m.findUnlock();                              // and what knocking off each Axis stack would open (Soviet view)
            out<<"\nU"; for(Word h=0;h<M;++h) if(m.unlock[h]>0) out<<" "<<h<<":"<<m.unlock[h];
        }
    } catch(const std::exception& x){ out<<"ERROR "<<x.what(); }
    d->said=out.str();
    return d->said.c_str();
}
