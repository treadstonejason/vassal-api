// climb: makes both sides better at once. In every game both sides play a slightly changed plan, every
// weight turned a little by chance; over a round of thousands of games the score then tells for each
// weight of each side which way it helps and how sure that is, and both plans take a small step that way.
// One game teaches both sides about all their weights, so it needs far fewer games than tune, whose 32
// tries of 160 games differ mostly by luck once a plan is good.
//   climb <rounds> <red out> <white out> <red start> <white start>
// GAMES=n games a round (12000), THREADS=n, STINT=n (1): which games, another number for every run.
// The plans written are the mean of the last third of the rounds.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <random>
#include <thread>
#include "plans.hpp"
using namespace reds;

int main(int argc,char** argv) try {
    if(argc<6){ std::puts("climb <rounds> <red out> <white out> <red start> <white start>"); return 1; }
    const int rounds=std::atoi(argv[1]);
    const char* out[3]{}; out[RED]=argv[2]; out[WHITE]=argv[3];
    Plan_ plan[3]; plan[RED]=loadPlan(argv[4]); plan[WHITE]=loadPlan(argv[5]);
    auto env=[](const char* n,int d){ const char* v=std::getenv(n); return v?std::atoi(v):d; };
    const int games=env("GAMES",12000),threads=env("THREADS",int(std::thread::hardware_concurrency()));
    std::uint64_t seed=2000000000ull+10000000ull*std::uint64_t(env("STINT",1));
    double scale[3][WEIGHTS]{},know[3][WEIGHTS]{},pull[3][WEIGHTS]{};     // know: how much was tried; pull: which way it helped
    Weights mean[3]{}; int kept=0;
    for(Side s:{RED,WHITE}) for(int i=0;i<WEIGHTS;++i) if(onlyFor(i,s)){
        double v=std::max(std::abs(DEFAULT_WEIGHTS[std::size_t(i)]),std::abs(plan[s].w[std::size_t(i)]));
        scale[s][i]=std::max(i==Wattack_threshold || i==Wmove_margin || i==Wdanger || i==Wpull?.05:i==Wguard_pull || i==Wcheck_near?.3:.15,.3*v);
    }
    auto began=std::chrono::steady_clock::now();
    for(int round=1;round<=rounds;++round){
        struct One { std::array<float,WEIGHTS> d[3]; float score; bool red; std::int8_t scenario; };
        std::vector<One> all(std::size_t(games),One{});
        std::atomic<int> next{0};
        {
            std::vector<std::jthread> h;
            for(int t=0;t<threads;++t) h.emplace_back([&]{
                for(int k;(k=next++)<games;){
                    std::uint64_t sd=seed+std::uint64_t(k);
                    std::mt19937_64 r(sd*0x9E3779B97F4A7C15ull); std::normal_distribution<double> gauss;
                    One& o=all[std::size_t(k)];
                    Plan_ p[3]; p[RED]=plan[RED]; p[WHITE]=plan[WHITE];
                    for(Side s:{RED,WHITE}) for(std::size_t i=0;i<WEIGHTS;++i) if(scale[s][i]>0){
                        double v=plan[s].w[i]+std::clamp(gauss(r),-2.5,2.5)*scale[s][i];
                        if(i!=Wattack_threshold) v=std::max(0.0,v);
                        p[s].w[i]=v; o.d[s][i]=float((v-plan[s].w[i])/scale[s][i]);
                    }
                    o.scenario=std::int8_t(scenarioOf(sd));
                    Outcome e=playOne(sd,o.scenario,p[RED],p[WHITE]);
                    o.score=float(e.score); o.red=e.winner==RED;
                }
            });
        }
        seed+=std::uint64_t(games);
        double sum[2]{},n[2]{},won=0,var=0,total=0;
        for(auto& o:all){ int c=o.scenario==S_1918_19; sum[c]+=o.score; ++n[c]; won+=o.red; total+=o.score; }
        for(auto& o:all){ int c=o.scenario==S_1918_19; o.score-=float(sum[c]/std::max(1.0,n[c])); var+=double(o.score)*o.score; }
        const double dev=std::sqrt(var/games);
        std::printf("%5.1f min, round %d: Red wins %.1f%%, score %.1f.",std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count()/60,round,100*won/games,total/games);
        for(Side s:{RED,WHITE}){
            std::printf(" %s:",SIDE_NAME[s]);
            for(int i=0;i<WEIGHTS;++i) if(scale[s][i]>0){
                double m=0,q=0,c=0;
                for(auto& o:all) m+=o.d[s][std::size_t(i)];
                m/=games;
                for(auto& o:all){ double d=o.d[s][std::size_t(i)]-m; q+=d*d; c+=d*o.score; }
                know[s][i]=.7*know[s][i]+q; pull[s][i]=.7*pull[s][i]+(s==RED?c:-c);
                double t=pull[s][i]/(dev*std::sqrt(know[s][i])),sure=std::max(0.0,std::abs(t)-1);   // t: how many standard errors
                double step=.35*sure/(1+sure)*(t<0?-1:1);
                double v=plan[s].w[std::size_t(i)]+step*scale[s][i];
                if(i!=Wattack_threshold) v=std::max(0.0,v);
                plan[s].w[std::size_t(i)]=v;
                if(std::abs(t)>2.5) std::printf(" %s %+.1f",WEIGHT_NAME[i],t);
            }
        }
        std::puts(""); std::fflush(stdout);
        if(round>rounds-std::max(1,rounds/3)){
            ++kept;
            for(Side s:{RED,WHITE}){
                Plan_ p=plan[s];
                for(std::size_t i=0;i<WEIGHTS;++i){ mean[s][i]+=plan[s].w[i]; p.w[i]=mean[s][i]/kept; }
                savePlan(out[s],p,"climb, round "+std::to_string(round));
            }
        }
    }
    for(Side s:{RED,WHITE}){ std::printf("%s:",SIDE_NAME[s]); for(int i=0;i<WEIGHTS;++i) if(scale[s][i]>0) std::printf(" %s %.3g",WEIGHT_NAME[i],mean[s][std::size_t(i)]/kept); std::puts(""); }
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
