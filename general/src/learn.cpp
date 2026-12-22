// Teaches the judge: learn <out> <minutes of games> <minutes of lessons> <axis plan> [soviet plan|- ...]
#include <barrier>
#ifdef _WIN32
#include "arena.hpp"
namespace ava {
#include "think.hpp"
}
#else                                                    // Linux (a cloud session): no graphics card, so no "net:" foe
#include "think.hpp"
}
#include <atomic>
#include <mutex>
#include <thread>
#endif
using namespace ava;
struct Sample { std::array<float,Judge::facts> x; float good,vp; int turn; };
// Up to a random turn the Axis tries all kinds of plans, from then on it plays as usual: the judge has to
// know positions that do not come up in its own ordinary games.
struct Pupil {
    const std::vector<Plan_>& ideas; std::mt19937 r; U from; std::vector<Sample> seen;
    Pupil(U seed,const std::vector<Plan_>& i):ideas(i),r(seed*31+7),from(1+r()%9){}
    void turn(General& g){
        if(g.turns.turn<from) g.use(Axis,ideas[r()%2?r()%ideas.size():0]);
        else { g.use(Axis,ideas[0]); if(g.turns.turn>1){ Sample s; s.turn=g.turns.turn; Judge::look(g,s.x.data()); seen.push_back(s); } }
    }
};
int main(int argc,char** argv) try {
    std::string out=argv[1]; double playing=std::atof(argv[2]),learning=std::atof(argv[3]);
    Thinker t; t.own=loadPlan(argv[4]); t.prepare();
    std::vector<Plan_> foes;
    std::string brain;
    for(int i=5;i<argc;++i) if(std::string(argv[i]).rfind("net:",0)==0) brain=argv[i]+4; else foes.push_back(std::string(argv[i])=="-"?Plan_{sovietWeights,freshDials()}:loadPlan(argv[i]));
    if(foes.empty()) foes.push_back({sovietWeights,freshDials()});
    double passes=std::getenv("PASSES")?std::atof(std::getenv("PASSES")):8;
    const char* env=std::getenv("THREADS"); int threads=env?std::atoi(env):11;
    auto began=std::chrono::steady_clock::now();
    auto spent=[&]{return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count()/60;};
    size_t examFrom=0; std::vector<Sample> all; std::mutex lock; std::atomic<U> seed{20000000}; std::atomic<int> games{0};
    {
        std::vector<std::jthread> h;
        for(int k=0;k<threads;++k) h.emplace_back([&]{
            std::vector<Sample> mine;
            while(spent()<playing) try {
                U s=seed++;
                auto g=std::make_unique<General>(s);
                Pupil pupil(s,t.ideas);
                g->onTurn=[&](General& q){pupil.turn(q);};
                auto& f=foes[s%foes.size()];
                g->use(Soviet,f);
                std::normal_distribution<float> n;
                if(s%3==0) for(auto& x:g->w[Soviet]) x*=std::max(.2f,1+.25f*n(pupil.r));      // Soviets of all sorts
                g->use(Axis,t.ideas[0]);
                int v=g->playAll(); ++games;
                for(auto& x:pupil.seen){x.good=good(v);x.vp=v;mine.push_back(x);}
            } catch(const std::exception&){}
            std::lock_guard l(lock); all.insert(all.end(),mine.begin(),mine.end());
        });
    }
#ifndef _WIN32
    if(!brain.empty()) throw std::runtime_error("net: needs the graphics card (Windows)");
#else
    if(!brain.empty()){                                  // as long again against the learned player
        double until=spent()+playing;
        static Card card(look.atlas);
        auto& arena=*new Arena(card,256,threads,2,Config{0,1,0,0,1},3);      // its games never end by themselves
        std::ifstream f(brain,std::ios::binary); std::vector<float> w(lay.size);
        for(int s:{0,1}){ f.read(reinterpret_cast<char*>(w.data()),w.size()*4); if(!f) throw std::runtime_error("no brain"); arena.update(s,w); }
        static std::map<int,std::shared_ptr<Pupil>> class_; static std::mutex door; int given=0;
        arena.order=[&]{ Pairing o; o.tag=++given; o.seed=seed++; o.slot[1]=-1; o.slot[2]=1; o.rec[1]=o.rec[2]=false; return o; };
        arena.setup=[&](LearnGame& g,const Pairing& o){ auto p=std::make_shared<Pupil>(o.seed,t.ideas); g.use(Axis,t.ideas[0]); g.onTurn=[p](General& q){p->turn(q);}; std::lock_guard l(door); class_[o.tag]=p; };
        arena.done=[&](Finished&& x){ std::lock_guard l(door); auto p=class_[x.tag]; class_.erase(x.tag); for(auto& s:p->seen){s.good=good(x.vp);s.vp=x.vp;all.push_back(s);} ++games; };
        while(spent()<until) arena.step();
    }
#endif
    std::printf("%.1f min: %d games, %zu positions\n",spent(),games.load(),all.size()); std::fflush(stdout);
    std::mt19937 r(1);
    // a tenth is the exam: whole stretches of games, so that no game is in both
    { std::vector<Sample> a,b; for(size_t i=0;i<all.size();++i) (i/2000%10==9?b:a).push_back(all[i]); const size_t k=a.size(); a.insert(a.end(),b.begin(),b.end()); all.swap(a); examFrom=k; }
    size_t train=examFrom;
    Judge j; j.w.assign(Judge::size,0);
    constexpr int F=Judge::facts,H1=Judge::H1,H2=Judge::H2;
    for(int i=0;i<F;++i){ double m=0,s=0; for(size_t k=0;k<train;++k){m+=all[k].x[i];s+=double(all[k].x[i])*all[k].x[i];} m/=train; s=std::sqrt(std::max(0.,s/train-m*m)); j.w[i]=m; j.w[F+i]=s>1e-4?1/s:0; }
    std::normal_distribution<float> n;
    const int W1=2*F,B1=W1+F*H1,W2=B1+H1,B2=W2+H1*H2,W3=B2+H2,B3=W3+2*H2;
    for(int i=0;i<F*H1;++i) j.w[W1+i]=n(r)*std::sqrt(2.f/F);
    for(int i=0;i<H1*H2;++i) j.w[W2+i]=n(r)*std::sqrt(2.f/H1);
    for(int i=0;i<2*H2;++i) j.w[W3+i]=n(r)*.1f/std::sqrt(float(H2));
    j.w[B3+1]=4.3f;
    auto exam=[&](const char* what){
        std::atomic<size_t> next{train}; double ce=0,base=0,sv=0,sg=0,sg2=0,hit=0; size_t c=0;
        std::vector<std::jthread> h;
        for(int k=0;k<threads;++k) h.emplace_back([&]{
            double a=0,b=0,d=0,e=0,q=0; size_t m=0;
            for(size_t i;(i=next++)<all.size();){ float y[2]; j.think(all[i].x.data(),y); double p=1/(1+std::exp(-y[0]));
                a+=(p-all[i].good)*(p-all[i].good); b+=all[i].good; e+=double(all[i].good)*all[i].good; d+=(y[1]*10-all[i].vp)*(y[1]*10-all[i].vp); q+=(p>.5)==(all[i].vp>=goal); ++m; }
            std::lock_guard l(lock); ce+=a;sg+=b;sg2+=e;sv+=d;hit+=q;c+=m;
        });
        h.clear(); base=sg2/c-sg/c*sg/c;
        std::printf("%.1f min, %s: explains %.1f%% of who wins, off by %.1f points, right winner %.1f%%\n",spent(),what,100*(1-ce/c/base),std::sqrt(sv/c),100*hit/c); std::fflush(stdout);
    };
    exam("untaught");
    std::vector<float> m1(Judge::size,0),m2(Judge::size,0);
    std::vector<std::vector<float>> grad(threads,std::vector<float>(Judge::size));
    const int batch=2048;
    std::vector<size_t> pick(batch);
    bool stop=false; long step=0; double until=spent()+learning;
    const long most=std::max<long>(200,long(passes*train/batch));
    float lr=2e-3f;
    double start=spent();
    auto deal=[&]{ for(auto& x:pick) x=((size_t(r())<<20)^r())%train; };
    deal();
    std::barrier sync(threads,[&]() noexcept {
        ++step;
        float c1=1-std::pow(.9f,float(step)),c2=1-std::pow(.999f,float(step));
        for(int t_=1;t_<threads;++t_) for(int i=2*F;i<Judge::size;++i) grad[0][i]+=grad[t_][i];
        for(int i=2*F;i<Judge::size;++i){ float q=grad[0][i]/batch; m1[i]=.9f*m1[i]+.1f*q; m2[i]=.999f*m2[i]+.001f*q*q; j.w[i]-=lr*(m1[i]/c1/(std::sqrt(m2[i]/c2)+1e-7f)+(i<B3?1e-2f*j.w[i]:0)); }
        lr=2e-3f*float(std::max(.02,.5*(1+std::cos(3.14159*std::min(1.,std::max((spent()-start)/(until-start),double(step)/most))))));
        stop=spent()>until || step>=most;
        deal();
    });
    {
        std::vector<std::jthread> h;
        for(int k=0;k<threads;++k) h.emplace_back([&,k]{
            float a0[F],a1[H1],a2[H2],y[2],d2[H2],d1[H1];
            auto& gr=grad[k];
            while(!stop){
                std::fill(gr.begin(),gr.end(),0.f);
                for(int b=k;b<batch;b+=threads){
                    auto& s=all[pick[b]];
                    j.think(s.x.data(),y,a0,a1,a2);
                    float e0=1/(1+std::exp(-y[0]))-s.good,e1=.3f*std::clamp(y[1]-s.vp*.1f,-1.f,1.f);
                    for(int i=0;i<H2;++i){ d2[i]=a2[i]>0?e0*j.w[W3+2*i]+e1*j.w[W3+2*i+1]:0; gr[W3+2*i]+=e0*a2[i]; gr[W3+2*i+1]+=e1*a2[i]; }
                    gr[B3]+=e0; gr[B3+1]+=e1;
                    for(int i=0;i<H2;++i) gr[B2+i]+=d2[i];
                    for(int i=0;i<H1;++i){ float q=0; if(a1[i]>0){ const float* w=&j.w[W2+i*H2]; float* z=&gr[W2+i*H2]; float v=a1[i]; for(int m=0;m<H2;++m){q+=w[m]*d2[m];z[m]+=v*d2[m];} } d1[i]=q; }
                    for(int i=0;i<H1;++i) gr[B1+i]+=d1[i];
                    for(int i=0;i<F;++i) if(float v=a0[i];v!=0){ float* z=&gr[W1+i*H1]; for(int m=0;m<H1;++m) z[m]+=v*d1[m]; }
                }
                sync.arrive_and_wait();
            }
        });
    }
    std::printf("%ld lessons of %d\n",step,batch);
    exam("taught");
    j.save(out);
    for(int T=2;T<=9;++T){ double e=0,b=0,q=0; size_t c=0; for(size_t i=train;i<all.size();++i) if(all[i].turn==T){ float y[2]; j.think(all[i].x.data(),y); double p=1/(1+std::exp(-y[0])); e+=(p-all[i].good)*(p-all[i].good); b+=all[i].good; q+=double(all[i].good)*all[i].good; ++c; } std::printf("turn %d: explains %.0f%%, average %.2f\n",T,100*(1-e/c/(q/c-b/c*b/c)),b/c); }
#ifdef _WIN32
    std::fflush(stdout); ExitProcess(0);                 // the card's games are left where they are
#else
    std::fflush(stdout); std::_Exit(0);
#endif
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
