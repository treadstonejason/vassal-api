// Makes the Axis (or the Soviet) better by itself: tries small changes to all the dials at once over many games and
// moves towards what wins (an evolution strategy with a step size per dial).
//   tune <side 1|2> <minutes> <out file> [start file|-] [foe file|- ...]    (ONLY=dial,dial,...: tune just those)
#ifdef _WIN32
#include "arena.hpp"
#else                                                    // Linux (a cloud session): no graphics card, so no "net:" foe
#include "general.hpp"
}
#include <atomic>
#include <fstream>
#include <mutex>
#include <random>
#include <thread>
#endif
using namespace ava;
struct Score { double good=0,vp=0,won=0; int n=0; };
// What is tuned for: winning, and, as long as that is far away, points.
inline double fine(int vp){ return .5*good(vp)+.5/(1+std::exp(-(vp-40)/8.)); }
// The learned player of the graphics card as the foe. Every round ends when enough games are in.
#ifdef _WIN32
inline int sparGames(){ auto* e=std::getenv("SPAR"); return e?std::atoi(e):96; }
inline int sparSize(){ return std::min(4096,32*sparGames()); }
struct Spar {
    Card card{look.atlas};
    Arena arena;
    const std::vector<Plan_>* plans=nullptr;
    std::vector<Score> got; int side,round=0,given=0,in=0,want=0; U seed=40000000; bool narrow;
    Spar(const std::string& file,int side_,int threads):arena(card,(sparSize()+2)/3,threads,2,Config{0,1,0,0,1},3),side(side_){
        std::ifstream f(file,std::ios::binary);
        std::vector<float> w(lay.size);
        for(int s:{0,1}){ f.read(reinterpret_cast<char*>(w.data()),w.size()*4); if(!f) throw std::runtime_error("no brain in "+file); arena.update(s,w); }
        arena.order=[this]{
            Pairing o; int p=plans?given%int(plans->size()):0;
            o.seed=seed+given/std::max<int>(1,plans?plans->size():1); o.tag=(given<want?round:round+1)*1000+p; ++given;
            o.slot[side]=-1; o.slot[3-side]=2-side; o.rec[1]=o.rec[2]=false;
            return o; };
        arena.setup=[this](LearnGame& g,const Pairing& o){ g.use(side,(*plans)[o.tag%1000]); };
        arena.done=[this](Finished&& f){ if(f.tag/1000!=round) return; auto& m=got[f.tag%1000]; ++in; ++m.n; m.vp+=f.vp; m.won+=f.vp>=goal; m.good+=fine(f.vp); };
    }
    std::vector<Score> play(const std::vector<Plan_>& p,int games){
        plans=&p; got.assign(p.size(),{}); round+=2; in=0; given=0; want=games*int(p.size()); seed+=100000; arena.clear();
        while(in<want) arena.step();
        round+=2;
        auto out=got;
        static Plan_ rest; static std::vector<Plan_> idle(1); idle[0]=p[0]; (void)rest;
        for(auto& s:out){s.good/=s.n;s.vp/=s.n;s.won/=s.n;}
        keep=p; plans=&keep;
        return out;
    }
    std::vector<Plan_> keep;
};
#else
struct Spar { Spar(const std::string&,int,int){ throw std::runtime_error("net: needs the graphics card (Windows)"); } std::vector<Score> play(const std::vector<Plan_>&,int){ return {}; } };
inline int sparGames(){ return 0; }
#endif
struct Pool {                                            // plays a list of (plan, foe, seed)
    int threads;
    std::vector<std::unique_ptr<std::atomic<int>>> bad;
    explicit Pool(int t):threads(t){}
    std::vector<Score> play(const std::vector<Plan_>& plans,const std::vector<Plan_*>& foes,int side,int games,U seed){
        std::vector<Score> out(plans.size());
        std::atomic<size_t> next{0};
        std::mutex lock;
        std::vector<std::jthread> hands;
        size_t total=plans.size()*games;
        for(int t=0;t<threads;++t) hands.emplace_back([&]{
            std::vector<Score> mine(plans.size());
            for(size_t k;(k=next++)<total;){
                size_t p=k%plans.size(),s=k/plans.size();
                try {
                    auto g=std::make_unique<General>(U(seed+s));
                    g->use(side,plans[p]);
                    if(!foes.empty()) if(auto* f=foes[s%foes.size()]){ g->w[3-side]=f->w; g->dial[3-side]=f->d; g->leads[3-side]=true; }
                    int v=g->playAll();
                    auto& m=mine[p]; ++m.n; m.vp+=v; m.won+=v>=goal; m.good+=fine(v);
                } catch(const std::exception& e){ std::lock_guard l(lock); static int said=0; if(said++<5) std::printf("seed %zu: %s\n",seed+s,e.what()); }
            }
            std::lock_guard l(lock);
            for(size_t i=0;i<out.size();++i){out[i].n+=mine[i].n;out[i].vp+=mine[i].vp;out[i].won+=mine[i].won;out[i].good+=mine[i].good;}
        });
        hands.clear();
        for(auto& s:out){s.good/=s.n;s.vp/=s.n;s.won/=s.n;}
        return out;
    }
};
int main(int argc,char** argv) try {
    if(argc<4){std::puts("tune <side> <minutes> <out> [start|-] [foes...]");return 1;}
    int side=std::atoi(argv[1]); double minutes=std::atof(argv[2]); std::string out=argv[3];
    const char* env=std::getenv("THREADS"); Pool pool(env?std::atoi(env):11);
    Plan_ base{side==Axis?axisWeights:sovietWeights,freshDials()};
    if(argc>4 && std::string(argv[4])!="-") base=loadPlan(argv[4]);
    std::vector<std::unique_ptr<Plan_>> keep; std::vector<Plan_*> foes;
    std::unique_ptr<Spar> spar; double share=std::getenv("SHARE")?std::atof(std::getenv("SHARE")):.5;
    for(int i=5;i<argc;++i){ if(std::string(argv[i]).rfind("net:",0)==0){spar=std::make_unique<Spar>(argv[i]+4,side,pool.threads);continue;} if(std::string(argv[i])=="-"){foes.push_back(nullptr);continue;} keep.push_back(std::make_unique<Plan_>(loadPlan(argv[i])));foes.push_back(keep.back().get()); }
    const int D=WEIGHTS+DIALS;
    std::vector<double> scale(D),mean(D),sigma(D,1.),step(D,0.);
    auto get=[&](Plan_& p,int i)->float&{return i<WEIGHTS?p.w[i]:p.d[i-WEIGHTS];};
    for(int i=0;i<D;++i){
        if(i<WEIGHTS){ float v=std::abs((side==Axis?axisWeights:sovietWeights)[i]); scale[i]=std::max(.15f,.3f*v); if(i==Wtargets || i==Wleashrange || i==Wattackleash) scale[i]=1; if(i==Wmanstein || i==Wzhukov) scale[i]=0; }
        else scale[i]=dialOf(side,i-WEIGHTS)?dialInfo[i-WEIGHTS].scale:0;
        mean[i]=get(base,i)/(scale[i]>0?scale[i]:1);
    }
    if(const char* only=std::getenv("ONLY")){          // ONLY=Gmany,Gfrail,...: tune just these dials, keep the rest
        std::string list=std::string(",")+only+",";
        for(int i=0;i<D;++i) if(i<WEIGHTS || list.find(std::string(",")+dialInfo[i-WEIGHTS].name+",")==std::string::npos){ if(scale[i]>0) mean[i]=get(base,i)/scale[i]; scale[i]=0; }
        int n=0; for(int i=0;i<D;++i) n+=scale[i]>0; std::printf("tuning %d dials\n",n);
    }
    auto build=[&](const std::vector<double>& x){
        Plan_ p=base;
        for(int i=0;i<D;++i) if(scale[i]>0){
            double v=x[i]*scale[i];
            if(i>=WEIGHTS) v=std::clamp<double>(v,dialInfo[i-WEIGHTS].low,dialInfo[i-WEIGHTS].high);
            else if(i==Wtargets) v=std::clamp(v,1.,8.);
            else if(i==Wleashrange || i==Wattackleash) v=std::clamp(v,3.,12.);
            else if(i!=Wthreat && i!=Wsupply && i!=Wstack && i!=Wadvance && i!=Wthreshold && i!=Wriverhold && i!=Wbridgehold) v=std::max(0.,v);
            get(p,i)=v;
        }
        return p;
    };
    // separable CMA-ES
    const int lambda=32,mu=10;
    std::vector<double> weight(mu);
    double sum=0,sq=0;
    for(int i=0;i<mu;++i){weight[i]=std::log(mu+.5)-std::log(i+1);sum+=weight[i];}
    for(auto& x:weight){x/=sum;sq+=x*x;}
    double mueff=1/sq,cs=(mueff+2)/(D+mueff+5),ds=1+cs,cc=4./(D+4),c1=(D+2)/3.*2/((D+1.3)*(D+1.3)+mueff),cmu=std::min(1-c1,(D+2)/3.*2*(mueff-2+1/mueff)/((D+2)*(D+2.)+mueff)),size=.6;
    std::vector<double> ps(D,0.),pc(D,0.),C(D,1.);
    std::mt19937_64 rng(side*77+argc);
    std::normal_distribution<double> gauss;
    auto began=std::chrono::steady_clock::now();
    auto spent=[&]{return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count()/60;};
    double top=-1; U seed=10000000;
    int games=std::getenv("GAMES")?std::atoi(std::getenv("GAMES")):192;
    auto report=[&](const Plan_& p,const char* what,int gen){
        auto r=pool.play({p},foes,side,3000,500000000)[0];
        if(spar){
            auto q=spar->play({p},1500)[0];
            std::printf("      v the learned player: wins %.1f%%, VP %.2f\n",100*(side==Axis?q.won:1-q.won),q.vp);
            r.good=(1-share)*r.good+share*q.good;
        }
        std::printf("%5.1f min, round %d, %s: wins %.1f%%, VP %.2f, good %.4f, step %.2f\n",spent(),gen,what,100*(side==Axis?r.won:1-r.won),r.vp,r.good,size);
        std::fflush(stdout);
        return side==Axis?r.good:-r.good;
    };
    top=report(base,"start",0); savePlan(out,base);
    for(int gen=1;spent()<minutes;++gen){
        std::vector<std::vector<double>> z(lambda,std::vector<double>(D)),x=z;
        std::vector<Plan_> plans;
        for(int k=0;k<lambda;++k){
            for(int i=0;i<D;++i){ z[k][i]=k&1?-z[k-1][i]:gauss(rng); x[k][i]=mean[i]+size*std::sqrt(C[i])*z[k][i]; }
            plans.push_back(build(x[k]));
        }
        auto r=pool.play(plans,foes,side,games,seed); seed+=games;
        if(spar){ auto q=spar->play(plans,sparGames()); for(int k=0;k<lambda;++k) r[k].good=(1-share)*r[k].good+share*q[k].good; }
        std::vector<int> order(lambda);
        std::iota(order.begin(),order.end(),0);
        std::sort(order.begin(),order.end(),[&](int a,int b){return side==Axis?r[a].good>r[b].good:r[a].good<r[b].good;});
        double norm=0;
        std::vector<double> zm(D,0.);
        for(int i=0;i<D;++i){
            for(int k=0;k<mu;++k) zm[i]+=weight[k]*z[order[k]][i];
            mean[i]+=size*std::sqrt(C[i])*zm[i];
            ps[i]=(1-cs)*ps[i]+std::sqrt(cs*(2-cs)*mueff)*zm[i];
            norm+=ps[i]*ps[i];
        }
        norm=std::sqrt(norm);
        double chi=std::sqrt(D)*(1-1./(4*D)+1./(21.*D*D));
        for(int i=0;i<D;++i){
            pc[i]=(1-cc)*pc[i]+std::sqrt(cc*(2-cc)*mueff)*std::sqrt(C[i])*zm[i];
            double up=0; for(int k=0;k<mu;++k) up+=weight[k]*C[i]*z[order[k]][i]*z[order[k]][i];
            C[i]=(1-c1-cmu)*C[i]+c1*pc[i]*pc[i]+cmu*up;
        }
        size=std::clamp(size*std::exp(cs/ds*(norm/chi-1)),.1,1.2);
        if(gen%10==0){ auto p=build(mean); double v=report(p,"now",gen); if(v>top){top=v;savePlan(out,p);} }
    }
    auto p=build(mean); if(report(p,"end",-1)>top) savePlan(out,p);
    report(loadPlan(out),"kept",-1);
    for(int i=0;i<D;++i){ Plan_ q=loadPlan(out); if(i>=WEIGHTS && dialOf(side,i-WEIGHTS)) std::printf("%s %.2f  ",dialInfo[i-WEIGHTS].name,get(q,i)); }
    std::puts("");
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
