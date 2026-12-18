// How often does the German rail rear hang on one stack the Soviets can knock off? (the user's 9th game: 2226 held the
// railroad into Lithuania alone; 15 against 6 at 2 to 1 opened it, worth 27 to the Soviets)
//   rearstat <games> <axis plan> <soviet plan> [dial=value ... | S:dial=value ...]
// At the start of turns 4-8 of every game: for each German stack, what its fall would open to Soviet trains (findUnlock:
// German units cut off + 5 a city) and the odds the Soviets could bring against it with their next move. Printed per turn:
// the worst opening over all stacks, the worst over stacks open to 2 to 1 or better, and how often that one is 10 or more.
// And the disasters: the share of games in which, at the start of some turn from 5 on, 8+ / 15+ German units are cut off
// from supply at once (game 9: 23 units died of it on turn 8).
// Needs general.hpp with rear_depth.patch (findUnlock). Build: g++ -std=c++20 -O3 -march=native -pthread rearstat.cpp
// from general/src after the patches (copy this file there).
#include "general.hpp"
}
using namespace ava;
int main(int c,char** v) try {
    if(c<4){ std::puts("rearstat <games> <axis plan> <soviet plan> [dial=value | S:dial=value ...]"); return 1; }
    int games=std::atoi(v[1]);
    Plan_ a=loadPlan(v[2]),s=loadPlan(v[3]);
    for(int i=4;i<c;++i){ std::string x=v[i]; Plan_& p=x.rfind("S:",0)==0?s:a; if(&p==&s) x=x.substr(2); auto e=x.find('='); bool ok=false;
        for(int d=0;d<DIALS;++d) if(x.substr(0,e)==dialInfo[d].name){p.d[d]=std::stof(x.substr(e+1));ok=true;} require(ok,"no such dial"); }
    const char* env=std::getenv("THREADS"); int T=env?std::atoi(env):4;
    struct Tally { double n=0,top=0,weak=0,weak10=0,weak20=0; };
    std::array<Tally,10> tally{}; double vp=0,cut8=0,cut15=0; int played=0;
    std::atomic<int> next{0}; std::mutex lock;
    std::vector<std::jthread> hands;
    for(int k=0;k<T;++k) hands.emplace_back([&]{ for(int i;(i=next++)<games;) try {
        auto g=std::make_unique<General>(U(300000000+i)); g->use(Axis,a); g->use(Soviet,s);
        std::array<Tally,10> mine{}; int most=0;
        g->onTurn=[&](General& q){
            int t=q.turns.turn;
            if(t>=5){ Lines x; q.supplyOf(Axis,q.owner,q.zones,x); int off=0;
                for(U j=0;j<N;++j) off+=q.unit(j) && pieces[j].side==Axis && q.pos(j)!=offboard && !x.traced[at(q.pos(j))];
                most=std::max(most,off); }
            if(t<4 || t>8) return;
            auto keep=q.unlock; float was=q.dial[Soviet][Cunlock]; q.dial[Soviet][Cunlock]=1;
            q.findUnlock();
            float top=0,weak=0;
            for(Word h=0;h<M;++h) if(q.unlock[h]>0){
                float def=0,strike=0;
                for(U j=0;j<N;++j) if(q.pos(j)==h && pieces[j].counts && pieces[j].side==Axis) def+=q.defense(j);
                for(U j=0;j<N;++j) if(q.unit(j) && pieces[j].side==Soviet && q.pos(j)!=offboard){
                    int reach=std::min(q.speed(j),8)-(q.ez(q.pos(j),Soviet)?2:0)+1;
                    if(distance(q.pos(j),h)<=reach) strike+=q.attack(j);
                }
                top=std::max(top,q.unlock[h]);
                if(strike>=2*std::max(def,.5f)*(1+.5f*terrain[h].shift)) weak=std::max(weak,q.unlock[h]);
            }
            q.unlock=keep; q.dial[Soviet][Cunlock]=was;
            auto& m=mine[t]; m.n+=1; m.top+=top; m.weak+=weak; m.weak10+=weak>=10; m.weak20+=weak>=20;
        };
        int x=g->playAll();
        std::lock_guard l(lock); ++played; vp+=x; cut8+=most>=8; cut15+=most>=15;
        for(int t=0;t<10;++t){ tally[t].n+=mine[t].n; tally[t].top+=mine[t].top; tally[t].weak+=mine[t].weak; tally[t].weak10+=mine[t].weak10; tally[t].weak20+=mine[t].weak20; }
    } catch(const std::exception& e){ std::lock_guard l(lock); static int said=0; if(said++<3) std::printf("seed %d: %s\n",i,e.what()); } });
    hands.clear();
    std::printf("%d games, VP %.2f, games with 8+ / 15+ German units cut off at once: %.1f%% / %.1f%% | start of turn: worst opening by one stack / by one open to 2-1 / such a stack worth 10+ / 20+\n",played,vp/played,100*cut8/played,100*cut15/played);
    for(int t=4;t<=8;++t){ auto& m=tally[t]; if(!m.n) continue;
        std::printf("  turn %d: %5.1f  %5.1f  %4.1f%%  %4.1f%%\n",t,m.top/m.n,m.weak/m.n,100*m.weak10/m.n,100*m.weak20/m.n); }
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
