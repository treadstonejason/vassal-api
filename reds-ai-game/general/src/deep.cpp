// deep: games with the look-ahead on one side, against the plain AI, and the same games (same seeds)
// with the plain AI on both sides, compared game by game.
//   deep <red|white> <games> <budget> [own plan|-] [foe plan|-] [first seed] [ideas]
// Games run side by side on every core (THREADS=n); each thinks on one thread. SCEN=1918-21|1918-19
// for one scenario only (default: two in three 1918-21). JUDGE=file: copies play AHEAD turns (2) and the
// judge says how they stand, instead of playing to the end. BOTH=1: the other side thinks too (with the
// same budget, ideas and judge), as in a game of the general against the general.
#include <chrono>
#include <cstdio>
#include "think.hpp"
using namespace reds;

int main(int argc,char** argv) try {
    if(argc<4){ std::puts("deep <red|white> <games> <budget> [own plan|-] [foe plan|-] [first seed] [ideas]"); return 1; }
    Side side=std::string(argv[1])=="white"?WHITE:RED;
    int games=std::atoi(argv[2]),budget=std::atoi(argv[3]);
    Plan_ own=loadPlan(argc>4?argv[4]:"-"),foe=loadPlan(argc>5?argv[5]:"-");
    std::uint64_t first=argc>6?std::stoull(argv[6]):700000000;
    int nIdeas=argc>7?std::atoi(argv[7]):16;
    const char* sc=std::getenv("SCEN");
    Judge judge; bool judged=false;
    if(const char* f=std::getenv("JUDGE")){ judge.load(f); judged=true; }
    const int ahead=std::getenv("AHEAD")?std::atoi(std::getenv("AHEAD")):2;
    const bool both=std::getenv("BOTH")&&std::string(std::getenv("BOTH"))=="1";
    std::atomic<long> thinkMicros{0};
    int threads=std::getenv("THREADS")?std::atoi(std::getenv("THREADS")):int(std::thread::hardware_concurrency());
    std::atomic<int> next{0};
    std::mutex lock;
    struct Row { double think,plain; bool wonThink,wonPlain; };
    std::vector<Row> rows;
    long decisions=0,tries=0;
    std::vector<long> chosen;
    std::vector<std::string> names;
    auto t0=std::chrono::steady_clock::now();
    std::vector<std::jthread> hands;
    for(int t=0;t<threads;++t) hands.emplace_back([&]{
        for(int k;(k=next++)<games;){
            std::uint64_t seed=first+std::uint64_t(k);
            int scen=sc?(std::string(sc)=="1918-19"?S_1918_19:S_1918_21):scenarioOf(seed);
            Outcome plain=side==RED?playOne(seed,scen,own,foe):playOne(seed,scen,foe,own);
            Game g(seed,scen); g.keepLog=false;
            Thinker me(side,own,nIdeas); me.budget=budget; me.foes={foe}; me.dice=seed;
            if(judged){ me.judge=&judge; me.ahead=ahead; }
            auto t1=std::chrono::steady_clock::now();
            AI them(other(side),foe.w);
            Thinker foeThinks(other(side),foe,nIdeas); foeThinks.budget=budget; foeThinks.foes={own}; foeThinks.dice=seed*7+1;
            if(judged){ foeThinks.judge=&judge; foeThinks.ahead=ahead; }
            Player* other_=both?static_cast<Player*>(&foeThinks):static_cast<Player*>(&them);
            Players p; if(side==RED){ p.red=&me; p.white=other_; } else { p.red=other_; p.white=&me; }
            playGame(g,p);
            thinkMicros+=long(std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-t1).count());
            double s=redScore(g);
            std::lock_guard l(lock);
            rows.push_back({side==RED?s:-s,side==RED?plain.score:-plain.score,g.winner==side,plain.winner==side});
            decisions+=me.decisions+(both?foeThinks.decisions:0); tries+=me.tries+(both?foeThinks.tries:0);
            if(chosen.empty()){ chosen.assign(me.chosen.size(),0); names=me.names; }
            for(std::size_t i=0;i<me.chosen.size();++i) chosen[i]+=me.chosen[i];
            double secs=std::chrono::duration<double>(std::chrono::steady_clock::now()-t0).count();
            std::printf("game %d (seed %llu, %s): thinking %s %.1f, plain %s %.1f   [%.0f s]\n",int(rows.size()),(unsigned long long)seed,scen==S_1918_19?"1918-19":"1918-21",
                g.winner==side?"won":"lost",side==RED?s:-s,plain.winner==side?"won":"lost",side==RED?plain.score:-plain.score,secs);
            std::fflush(stdout);
        }
    });
    hands.clear();
    int n=int(rows.size()); double st=0,sp=0,d=0,dd=0; int wt=0,wp=0;
    for(auto& r:rows){ st+=r.think; sp+=r.plain; wt+=r.wonThink; wp+=r.wonPlain; d+=r.think-r.plain; dd+=(r.think-r.plain)*(r.think-r.plain); }
    double md=d/n,se=std::sqrt(std::max(0.0,dd/n-md*md)/n);
    std::printf("\n%s with look-ahead (budget %d, %d ideas, %s) v %s, %d games:\n",SIDE_NAME[side],budget,nIdeas,
        judged?("judge, "+std::to_string(ahead)+" turns ahead").c_str():"copies played to the end",both?"the other side with look-ahead too":"the plain AI",n);
    std::printf("  thinking: wins %.1f%%, score %.2f    plain on the same seeds: wins %.1f%%, score %.2f\n",100.0*wt/n,st/n,100.0*wp/n,sp/n);
    std::printf("  difference, game by game: %+.2f +- %.2f; %ld decisions, %.0f tries each, %.2f s a decision on one thread\n",md,se,decisions,
        decisions?double(tries)/decisions:0.0,decisions?thinkMicros.load()/1e6/double(decisions):0.0);
    std::printf("  ideas taken:"); for(std::size_t i=0;i<chosen.size();++i) if(chosen[i]) std::printf(" %s %ld,",names[i].c_str(),chosen[i]);
    std::puts("");
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
