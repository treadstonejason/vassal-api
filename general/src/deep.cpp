// Games with the look-ahead on one side: deep <side> <games> <tries per decision> <own plan|-> [foe plan|-] [first seed]
#include "think.hpp"
}
using namespace ava;
int main(int argc,char** argv) try {
    int side=std::atoi(argv[1]),games=std::atoi(argv[2]),budget=std::atoi(argv[3]);
    auto plan=[&](int k,int s){ return argc>k && std::string(argv[k])!="-"?loadPlan(argv[k]):Plan_{s==Axis?axisWeights:sovietWeights,freshDials()}; };
    Plan_ own=plan(4,side),foe=plan(5,3-side);
    std::vector<Plan_> expect;                           // EXPECT: plan files of the enemies it thinks about, - = the shipped one
    if(const char* e=std::getenv("EXPECT")){ std::istringstream s(e); for(std::string f;s>>f;) expect.push_back(f=="-"?Plan_{side==Axis?sovietWeights:axisWeights,freshDials()}:loadPlan(f)); }
    if(expect.empty()) expect.push_back(foe);
    std::vector<Plan_> more;                             // MORE: other plans of its own
    if(const char* e=std::getenv("MORE")){ std::istringstream s(e); for(std::string f;s>>f;) more.push_back(loadPlan(f)); }
    // OPEN: plan, judge, expected enemies ... for when Leningrad is open (other plans of its own after a +)
    Plan_ openOwn; std::vector<Plan_> openMore,openFoes; Judge openJudge;
    if(const char* e=std::getenv("OPEN")){ std::istringstream s(e); std::string f,j; s>>f>>j; openOwn=loadPlan(f); openJudge.load(j); while(s>>f) if(f[0]=='+') openMore.push_back(loadPlan(f.substr(1))); else openFoes.push_back(f=="-"?Plan_{side==Axis?sovietWeights:axisWeights,freshDials()}:loadPlan(f)); }
    // RIVAL: tries per decision of the other side, then the enemies it expects
    int rivalTries=0; std::vector<Plan_> rivalFoes;
    if(const char* e=std::getenv("RIVAL")){ std::istringstream s(e); s>>rivalTries; for(std::string f;s>>f;) rivalFoes.push_back(loadPlan(f)); if(rivalFoes.empty()) rivalFoes.push_back(own); }
    bool foeLeads=argc>5 && std::string(argv[5])!="-";
    int first=argc>6?std::atoi(argv[6]):700000;
    Judge judge; int ahead=2;
    if(const char* f=std::getenv("JUDGE")) judge.load(f);
    if(const char* a=std::getenv("AHEAD")) ahead=std::atoi(a);
    const char* env=std::getenv("THREADS");
    int threads=env?std::atoi(env):11;
    std::atomic<int> next{0};
    std::mutex lock;
    double vp=0,sq=0,won=0,has[7]{},sure=0,mech=0; int n=0;
    std::vector<int> bySeed(games,-1);                   // for comparing two runs game by game (same seeds, same dice)
    auto began=std::chrono::steady_clock::now();
    auto now=[&]{return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count();};
    std::vector<std::jthread> hands;
    for(int t=0;t<threads;++t) hands.emplace_back([&]{
        for(int k;(k=next++)<games;) try {
            auto g=std::make_unique<General>(U(first+k));
            g->w[3-side]=foe.w; g->dial[3-side]=foe.d; g->leads[3-side]=foeLeads;
            Thinker mind;
            mind.side=side; mind.own=own; mind.more=more; mind.foes=expect; mind.budget=budget; mind.judge=judge.ready()?&judge:nullptr; mind.ahead=ahead; mind.dice=U(first+k)*1000ull; { auto on=[](const char* n){ const char* e=std::getenv(n); return e?std::atoi(e):0; }; mind.along=on("ALONG"); mind.merge=on("MERGE"); mind.hold=on("HOLD"); mind.raids=on("RAIDS"); }     // as installed: all four 1, AHEAD=3 mind.prepare();
            Thinker other;
            if(openJudge.ready()){ other.side=side; other.own=openOwn; other.more=openMore; other.foes=openFoes; other.budget=budget; other.judge=&openJudge; other.ahead=ahead; other.dice=U(first+k)*1000ull+500; other.prepare(); mind.open=&other; }
            Thinker second;
            if(rivalTries){ second.side=3-side; second.own=foe; second.foes=rivalFoes; second.budget=rivalTries; second.judge=mind.judge; second.ahead=ahead; second.dice=U(first+k)*1000ull+900; second.prepare(); mind.rival=&second; }
            int v=mind.play(*g);
            std::lock_guard l(lock);
            ++n; vp+=v; sq+=double(v)*v; won+=v>=goal; sure+=good(v); bySeed[k]=v;
            for(int c=0;c<7;++c) has[c]+=g->control(ground.town[c])==Axis;
            for(U i=0;i<N;++i) mech+=pieces[i].side==Axis && pieces[i].mech && g->pos(i)!=offboard && !g->flipped(i);
            std::printf("%d ",v); std::fflush(stdout);
        } catch(const std::exception& e){ std::lock_guard l(lock); std::printf("seed %d: %s\n",first+k,e.what()); }
    });
    hands.clear();
    double m=vp/n;
    std::printf("\n%d games, %d tries: VP %.1f +-%.1f, Axis wins %.1f%% +-%.1f, good %.3f, mech %.1f |",n,budget,m,std::sqrt((sq/n-m*m)/n),100*won/n,100*std::sqrt(won/n*(1-won/n)/n),sure/n,mech/n);
    for(int c=0;c<7;++c) std::printf(" %04d:%.0f%%",terrain[ground.town[c]].name,100*has[c]/n);
    std::printf("  %.0f s\nby seed from %d:",now(),first);
    for(int v:bySeed) std::printf(" %d",v);
    std::printf("\n");
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
