// Plans against each other, without look-ahead: match <games> <axis plan> <soviet plan> [dial=value ...]  (S:dial=value for the Soviet)
#include "general.hpp"
}
using namespace ava;
int main(int c,char** v) try {
    int games=std::atoi(v[1]); auto plan=[](std::string f,int s){return f=="-"?Plan_{s==Axis?axisWeights:sovietWeights,freshDials()}:loadPlan(f);};
    Plan_ a=plan(v[2],Axis),s=plan(v[3],Soviet);
    for(int i=4;i<c;++i){ std::string x=v[i]; Plan_& p=x.rfind("S:",0)==0?s:a; if(&p==&s) x=x.substr(2); auto e=x.find('='); bool ok=false;
        for(int d=0;d<DIALS;++d) if(x.substr(0,e)==dialInfo[d].name){p.d[d]=std::stof(x.substr(e+1));ok=true;} require(ok,"no such dial"); }
    const char* env=std::getenv("THREADS"); int T=env?std::atoi(env):12;
    std::atomic<int> next{0}; std::mutex lock; double vp=0,won=0,fine=0,cut=0,off=0,starved=0,has[7]{}; int n=0;
    auto t=std::chrono::steady_clock::now();
    std::vector<std::jthread> hands;
    for(int k=0;k<T;++k) hands.emplace_back([&]{ for(int i;(i=next++)<games;) try {
        auto g=std::make_unique<General>(U(300000000+i)); g->use(Axis,a); if(std::string(v[3])!="-" || c>4) g->use(Soviet,s);
        double lost=0; g->onTurn=[&](General& q){ if(q.turns.turn<7) return; Lines x; q.supplyOf(Axis,q.owner,q.zones,x); for(U j=0;j<N;++j) if(q.unit(j) && pieces[j].side==Axis && q.pos(j)!=offboard) lost+=!x.traced[at(q.pos(j))]; };
        int x=g->playAll(); std::lock_guard l(lock); ++n; vp+=x; won+=x>=goal; fine+=good(x); cut+=lost/3; off+=g->withdrawn; starved+=g->starved; for(int j=0;j<7;++j) has[j]+=g->control(ground.town[j])==Axis;
    } catch(const std::exception& e){ std::lock_guard l(lock); static int said=0; if(said++<3) std::printf("seed %d: %s\n",i,e.what()); } });
    hands.clear();
    double sec=std::chrono::duration<double>(std::chrono::steady_clock::now()-t).count();
    std::printf("%5d games: VP %.2f, Axis wins %.1f%%, cut off on turns 7-9 %.1f | Kaunas %.0f%% Riga %.0f%% Tallinn %.0f%%, withdrawn %.1f, steps lost to supply %.1f | %.1f ms a game\n",n,vp/n,100*won/n,cut/n,100*has[1]/n,100*has[2]/n,100*has[3]/n,off/n,starved/n,1000*sec*T/n);
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
