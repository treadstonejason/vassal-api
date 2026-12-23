// tune: makes one side better by itself (AVA's tune.exe, the same method): tries small changes to all
// the weights at once over many games and moves towards what wins, a separable CMA-ES (an evolution
// strategy with a step size per weight). Every round, all 32 tries play the same games (same dice,
// same foes); every 10 rounds the current mean plays 2000 fixed games and is kept if it is the best yet.
//   tune <red|white> <minutes> <out plan> [start plan|-] [foe plans...]
// Foes are the other side's plans, played in turn ("-": the usual weights; none given: "-").
// GAMES=n games per try (160), THREADS=n, STINT=n (1): which games it trains on, another number for every stint.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <numeric>
#include <random>
#include <thread>
#include "plans.hpp"
using namespace reds;

struct Pool {
    int threads;
    explicit Pool(int t):threads(t){}
    // mean score for `side` (higher = better for it) of each plan over the same games
    std::vector<double> play(const std::vector<Plan_>& plans,const std::vector<Plan_>& foes,Side side,int games,std::uint64_t seed,std::vector<double>* winsOut=nullptr){
        std::vector<double> sum(plans.size(),0.0),wins(plans.size(),0.0);
        std::atomic<std::size_t> next{0};
        std::mutex lock;
        std::size_t total=plans.size()*std::size_t(games);
        std::vector<std::jthread> hands;
        for(int t=0;t<threads;++t) hands.emplace_back([&]{
            std::vector<double> mine(plans.size(),0.0),won(plans.size(),0.0);
            for(std::size_t k;(k=next++)<total;){
                std::size_t p=k%plans.size(),s=k/plans.size();
                std::uint64_t sd=seed+s;
                const Plan_& foe=foes[s%foes.size()];
                Outcome o=side==RED?playOne(sd,scenarioOf(sd),plans[p],foe):playOne(sd,scenarioOf(sd),foe,plans[p]);
                mine[p]+=side==RED?o.score:-o.score;
                won[p]+=o.winner==side;
            }
            std::lock_guard l(lock);
            for(std::size_t i=0;i<plans.size();++i){ sum[i]+=mine[i]; wins[i]+=won[i]; }
        });
        hands.clear();
        for(std::size_t i=0;i<plans.size();++i){ sum[i]/=games; wins[i]/=games; }
        if(winsOut) *winsOut=wins;
        return sum;
    }
};

int main(int argc,char** argv) try {
    if(argc<4){ std::puts("tune <red|white> <minutes> <out plan> [start plan|-] [foe plans...]"); return 1; }
    Side side=std::string(argv[1])=="white"?WHITE:RED;
    double minutes=std::atof(argv[2]); std::string out=argv[3];
    Pool pool(std::getenv("THREADS")?std::atoi(std::getenv("THREADS")):int(std::thread::hardware_concurrency()));
    Plan_ base=argc>4?loadPlan(argv[4]):Plan_{};
    std::vector<Plan_> foes; for(int i=5;i<argc;++i) foes.push_back(loadPlan(argv[i]));
    if(foes.empty()) foes.push_back(Plan_{});
    const int D=WEIGHTS;
    std::vector<double> scale(D),mean(D);
    for(int i=0;i<D;++i){
        scale[std::size_t(i)]=onlyFor(i,side)?std::max(0.15,0.3*std::abs(DEFAULT_WEIGHTS[std::size_t(i)])):0.0;
        if(onlyFor(i,side)) switch(i){                   // the general's own weights start at 0: steps of their own size
            case Wpeace_ratio: case Wmakhno_hold: case Wpoland_hold: case Wmoscow_min: scale[std::size_t(i)]=1.0; break;
            case Wresource_drive: case Wresource_deny: scale[std::size_t(i)]=2.0; break;
            case Wwarsaw: scale[std::size_t(i)]=3.0; break;
            case Wraid_cut: case Wlanding: case Wmarker_wait: scale[std::size_t(i)]=0.7; break;
        }
        mean[std::size_t(i)]=0.0;                         // tries are offsets from the start, in steps of scale
    }
    auto build=[&](const std::vector<double>& x){
        Plan_ p=base;
        for(int i=0;i<D;++i) if(scale[std::size_t(i)]>0){
            double v=base.w[std::size_t(i)]+x[std::size_t(i)]*scale[std::size_t(i)];
            if(i!=Wattack_threshold) v=std::max(0.0,v);
            p.w[std::size_t(i)]=v;
        }
        return p;
    };
    // separable CMA-ES, as in AVA's tune.cpp
    const int lambda=32,mu=10;
    int n=0; for(int i=0;i<D;++i) n+=scale[std::size_t(i)]>0;
    std::vector<double> weight(mu);
    double sum=0,sq=0;
    for(int i=0;i<mu;++i){ weight[std::size_t(i)]=std::log(mu+.5)-std::log(i+1); sum+=weight[std::size_t(i)]; }
    for(auto& x:weight){ x/=sum; sq+=x*x; }
    double mueff=1/sq,cs=(mueff+2)/(n+mueff+5),ds=1+cs,cc=4./(n+4),c1=(n+2)/3.*2/((n+1.3)*(n+1.3)+mueff),
           cmu=std::min(1-c1,(n+2)/3.*2*(mueff-2+1/mueff)/((n+2)*(n+2.)+mueff)),size=.6;
    std::vector<double> ps(D,0.),pc(D,0.),C(D,1.);
    std::mt19937_64 rng(std::uint64_t(side)*77+std::uint64_t(argc));
    std::normal_distribution<double> gauss;
    auto began=std::chrono::steady_clock::now();
    auto spent=[&]{ return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count()/60; };
    int games=std::getenv("GAMES")?std::atoi(std::getenv("GAMES")):160;
    const std::uint64_t stint=std::getenv("STINT")?std::stoull(std::getenv("STINT")):1;
    std::uint64_t seed=10000000*stint; rng.seed(rng()+stint);        // other games and other tries in every stint
    double top=-1e9;
    auto report=[&](const Plan_& p,const char* what,int gen){
        std::vector<double> w;
        double v=pool.play({p},foes,side,2000,500000000,&w)[0];
        std::printf("%5.1f min, round %d, %s: %s wins %.1f%%, score %.2f, step %.2f\n",spent(),gen,what,SIDE_NAME[side],100*w[0],v,size);
        std::fflush(stdout);
        return v;
    };
    top=report(base,"start",0);
    savePlan(out,base,"start");
    for(int gen=1;spent()<minutes;++gen){
        std::vector<std::vector<double>> z(lambda,std::vector<double>(D,0.)),x=z;
        std::vector<Plan_> plans;
        for(int k=0;k<lambda;++k){
            for(int i=0;i<D;++i){
                if(scale[std::size_t(i)]<=0) continue;
                z[std::size_t(k)][std::size_t(i)]=k&1?-z[std::size_t(k-1)][std::size_t(i)]:gauss(rng);
                x[std::size_t(k)][std::size_t(i)]=mean[std::size_t(i)]+size*std::sqrt(C[std::size_t(i)])*z[std::size_t(k)][std::size_t(i)];
            }
            plans.push_back(build(x[std::size_t(k)]));
        }
        auto r=pool.play(plans,foes,side,games,seed); seed+=std::uint64_t(games);
        std::vector<int> order(lambda);
        std::iota(order.begin(),order.end(),0);
        std::sort(order.begin(),order.end(),[&](int a,int b){ return r[std::size_t(a)]>r[std::size_t(b)]; });
        double norm=0;
        std::vector<double> zm(D,0.);
        for(int i=0;i<D;++i){
            if(scale[std::size_t(i)]<=0) continue;
            for(int k=0;k<mu;++k) zm[std::size_t(i)]+=weight[std::size_t(k)]*z[std::size_t(order[std::size_t(k)])][std::size_t(i)];
            mean[std::size_t(i)]+=size*std::sqrt(C[std::size_t(i)])*zm[std::size_t(i)];
            ps[std::size_t(i)]=(1-cs)*ps[std::size_t(i)]+std::sqrt(cs*(2-cs)*mueff)*zm[std::size_t(i)];
            norm+=ps[std::size_t(i)]*ps[std::size_t(i)];
        }
        norm=std::sqrt(norm);
        double chi=std::sqrt(n)*(1-1./(4*n)+1./(21.*n*n));
        for(int i=0;i<D;++i){
            if(scale[std::size_t(i)]<=0) continue;
            pc[std::size_t(i)]=(1-cc)*pc[std::size_t(i)]+std::sqrt(cc*(2-cc)*mueff)*std::sqrt(C[std::size_t(i)])*zm[std::size_t(i)];
            double up=0; for(int k=0;k<mu;++k){ double zz=z[std::size_t(order[std::size_t(k)])][std::size_t(i)]; up+=weight[std::size_t(k)]*C[std::size_t(i)]*zz*zz; }
            C[std::size_t(i)]=(1-c1-cmu)*C[std::size_t(i)]+c1*pc[std::size_t(i)]*pc[std::size_t(i)]+cmu*up;
        }
        size=std::clamp(size*std::exp(cs/ds*(norm/chi-1)),.1,1.2);
        std::printf("%5.1f min, round %d: best try %.2f, worst %.2f\n",spent(),gen,r[std::size_t(order[0])],r[std::size_t(order[lambda-1])]);
        std::fflush(stdout);
        if(gen%10==0){ auto p=build(mean); double v=report(p,"now",gen); if(v>top){ top=v; savePlan(out,p,"round "+std::to_string(gen)); } }
    }
    auto p=build(mean);
    if(report(p,"end",-1)>top) savePlan(out,p,"end");
    Plan_ kept=loadPlan(out);
    report(kept,"kept",-1);
    for(int i=0;i<D;++i) if(scale[std::size_t(i)]>0) std::printf("%s %.3g  ",WEIGHT_NAME[i],kept.w[std::size_t(i)]);
    std::puts("");
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
