// match: games between two plans on every core, and how they ended.
//   match <games> <red plan|-> <white plan|-> [first seed] [1918-21|1918-19|mix]
// "-" is the usual weights. THREADS=n sets the number of threads.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <thread>
#include "plans.hpp"
using namespace reds;

int main(int argc,char** argv) try {
    if(argc<4){ std::puts("match <games> <red plan|-> <white plan|-> [first seed] [1918-21|1918-19|mix]"); return 1; }
    int games=std::atoi(argv[1]);
    Plan_ red=loadPlan(argv[2]),white=loadPlan(argv[3]);
    std::uint64_t first=argc>4?std::stoull(argv[4]):1000;
    std::string scen=argc>5?argv[5]:"mix";
    int threads=std::getenv("THREADS")?std::atoi(std::getenv("THREADS")):int(std::thread::hardware_concurrency());
    std::atomic<int> next{0};
    std::mutex lock;
    int redWins=0,n=0,major=0,ends[NTURNS]{}; double score=0,sq=0;
    struct By { int n=0,red=0,redEarly=0,whiteEarly=0,whiteEnd=0; double cities=0,res=0; } by[2];
    auto t0=std::chrono::steady_clock::now();
    std::vector<std::jthread> hands;
    for(int t=0;t<threads;++t) hands.emplace_back([&]{
        for(int k;(k=next++)<games;){
            std::uint64_t seed=first+std::uint64_t(k);
            int s=scen=="mix"?scenarioOf(seed):scen=="1918-19"?S_1918_19:S_1918_21;
            Outcome o=playOne(seed,s,red,white);
            std::lock_guard l(lock);
            ++n; redWins+=o.winner==RED; major+=o.withdrawal>=2; ++ends[o.turn]; score+=o.score; sq+=o.score*o.score;
            auto& b=by[o.scenario]; ++b.n;
            if(o.winner==RED){ ++b.red; b.redEarly+=o.early; }
            else if(o.early) ++b.whiteEarly;
            else { ++b.whiteEnd; b.cities+=o.cities; b.res+=o.resources; }
        }
    });
    hands.clear();
    double secs=std::chrono::duration<double>(std::chrono::steady_clock::now()-t0).count();
    double m=score/n,se=std::sqrt(std::max(0.0,sq/n-m*m)/n);
    std::printf("%d games (%s): Red wins %d (%.1f%%), White %d; Red score %.2f +- %.2f; major withdrawal %d\n",n,scen.c_str(),redWins,100.0*redWins/n,n-redWins,m,se,major);
    std::printf("  ends:"); for(int i=0;i<NTURNS;++i) if(ends[i]) std::printf(" %s:%d",TURNS[i],ends[i]);
    std::printf("\n");
    for(int sc:{S_1918_21,S_1918_19}){
        auto& b=by[sc]; if(!b.n) continue;
        std::printf("  %s: %d games, Red wins %.1f%% (%d before the last turn); White wins early %d (Moscow or resources lost), at the end %d",
            sc==S_1918_21?"1918-21":"1918-19",b.n,100.0*b.red/b.n,b.redEarly,b.whiteEarly,b.whiteEnd);
        if(b.whiteEnd) std::printf(" (Red then held %.0f%% of the cities, %.0f%% of the resource cities)",100*b.cities/b.whiteEnd,100*b.res/b.whiteEnd);
        std::printf("\n");
    }
    std::printf("  %.1f s, %.1f games a second on %d threads\n",secs,n/secs,threads);
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
