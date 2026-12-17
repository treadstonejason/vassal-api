// Where the points are lost, turn by turn: why, same arguments and settings as deep.cpp: deep <side> <games> <tries per decision> <own plan|-> [foe plan|-] [first seed]
#include "think.hpp"
}
using namespace ava;
struct Row { double n=0,v[26]{}; };
static Row rows[12]; static std::mutex door;
static void record(const General& g,int T){
    Lines ax,so; g.supplyOf(Axis,g.owner,g.zones,ax); g.supplyOf(Soviet,g.owner,g.zones,so);
    double v[26]{}; int near=40,hqNear=40;
    for(U i=0;i<N;++i) if(pieces[i].counts){
        Word h=g.pos(i); bool mine=pieces[i].side==Axis;
        if(pieces[i].hq){ if(mine && h!=offboard) ++v[16]; if(!mine && h!=offboard) ++v[17]; if(mine && h!=offboard) hqNear=std::min(hqNear,int(distance(h,TALLINN))); continue; }
        if(h==offboard){ if(mine && g.board[2+3*i]==Eliminated) ++v[10]; continue; }
        int d=distance(h,TALLINN);
        if(mine){ ++v[0]; v[1]+=pieces[i].mech; v[2]+=pieces[i].mech && !g.flipped(i); v[3]+=!ax.traced[at(h)]; if(d<near) near=d; if(d<=6) ++v[5+pieces[i].mech]; v[18]+=ground.soviet(h); v[19]+=ground.soviet(h) && pieces[i].mech; }
        else { ++v[7]; v[22]+=!so.traced[at(h)]; v[23]+=g.flipped(i); v[8]+=d<=1; v[9]+=d<=5; }
    }
    v[4]=near; v[20]=g.g.queues[Soviet].size(); for(U i=0;i<N;++i) v[21]+=pieces[i].counts && pieces[i].side==Soviet && !pieces[i].hq && g.board[2+3*i]==Eliminated && g.pos(i)==offboard; v[11]=g.control(KAUNAS)==Axis; v[12]=g.control(RIGA)==Axis; v[13]=g.control(TALLINN)==Axis; v[14]=g.score(); v[15]=g.fort[TALLINN];
    std::lock_guard l(door); auto& r=rows[T]; ++r.n; for(int i=0;i<26;++i) r.v[i]+=v[i];
}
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
    auto began=std::chrono::steady_clock::now();
    auto now=[&]{return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count();};
    std::vector<std::jthread> hands;
    for(int t=0;t<threads;++t) hands.emplace_back([&]{
        for(int k;(k=next++)<games;) try {
            auto g=std::make_unique<General>(U(first+k));
            g->w[3-side]=foe.w; g->dial[3-side]=foe.d; g->leads[3-side]=foeLeads;
            Thinker mind;
            mind.side=side; mind.own=own; mind.more=more; mind.foes=expect; mind.budget=budget; mind.judge=judge.ready()?&judge:nullptr; mind.ahead=ahead; mind.dice=U(first+k)*1000ull; mind.prepare();
            Thinker other;
            if(openJudge.ready()){ other.side=side; other.own=openOwn; other.more=openMore; other.foes=openFoes; other.budget=budget; other.judge=&openJudge; other.ahead=ahead; other.dice=U(first+k)*1000ull+500; other.prepare(); mind.open=&other; }
            Thinker second;
            if(rivalTries){ second.side=3-side; second.own=foe; second.foes=rivalFoes; second.budget=rivalTries; second.judge=mind.judge; second.ahead=ahead; second.dice=U(first+k)*1000ull+900; second.prepare(); mind.rival=&second; }
            g->onTurn=[](General& q){ record(q,q.turns.turn); };
            g->use(side,own); int v=budget?mind.play(*g):g->playAll(); record(*g,10);
            std::lock_guard l(lock);
            ++n; vp+=v; sq+=double(v)*v; won+=v>=goal; sure+=good(v);
            for(int c=0;c<7;++c) has[c]+=g->control(ground.town[c])==Axis;
            for(U i=0;i<N;++i) mech+=pieces[i].side==Axis && pieces[i].mech && g->pos(i)!=offboard && !g->flipped(i);
            std::printf("%d ",v); std::fflush(stdout);
        } catch(const std::exception& e){ std::lock_guard l(lock); std::printf("seed %d: %s\n",first+k,e.what()); }
    });
    hands.clear();
    std::puts("\nturn | Axis units mech full cut HQs | beyond the Daugava: all mech | nearest to Tallinn, foot and mech within 6 | dead | Soviets all HQs, in/next to Tallinn, within 5, fort | Kaunas Riga Tallinn | points | Soviets waiting, dead for good, cut off now, reduced");
    for(int T=1;T<=10;++T) if(auto& r=rows[T];r.n){ auto a=[&](int i){return r.v[i]/r.n;};
        std::printf("%4d | %4.1f %4.1f %4.1f %4.1f %3.1f | %4.1f %4.1f | %4.1f %4.1f %4.1f | %4.1f | %4.1f %3.1f %4.1f %4.1f %3.1f | %3.0f%% %3.0f%% %3.0f%% | %4.1f | %4.1f %4.1f %4.1f %4.1f\n",T,a(0),a(1),a(2),a(3),a(16),a(18),a(19),a(4),a(5),a(6),a(10),a(7),a(17),a(8),a(9),a(15),100*a(11),100*a(12),100*a(13),a(14),a(20),a(21),a(22),a(23)); }
    double m=vp/n;
    std::printf("\n%d games, %d tries: VP %.1f +-%.1f, Axis wins %.1f%% +-%.1f, good %.3f, mech %.1f |",n,budget,m,std::sqrt((sq/n-m*m)/n),100*won/n,100*std::sqrt(won/n*(1-won/n)/n),sure/n,mech/n);
    for(int c=0;c<7;++c) std::printf(" %04d:%.0f%%",terrain[ground.town[c]].name,100*has[c]/n);
    std::printf("  %.0f s\n",now());
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
