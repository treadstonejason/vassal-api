// learn: teaches the judge (AVA's learn.cpp, the same way).
//   learn <out judge> <minutes of games> <minutes of lessons> <red plan> <white plan>
// Games on every core: until a random turn each side plays one of the look-ahead's ideas, a new one each
// turn, then as usual; in a quarter of the games one side plays a changed plan throughout, so the judge
// meets positions its own games would not bring. From that turn on, positions at the start of turns are
// kept with how the game ended (who won, the final score). A tenth of the games is kept apart as the exam.
// THREADS=n, PASSES=n (how often the lessons go through the positions, 8).
#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <random>
#include <thread>
#include "judge.hpp"
#include "think.hpp"
using namespace reds;

struct Sample { std::array<float,Judge::facts> x; float won,score; std::int8_t turn,scenario; bool exam; };

int main(int argc,char** argv) try {
    if(argc<6){ std::puts("learn <out judge> <minutes of games> <minutes of lessons> <red plan> <white plan>"); return 1; }
    std::string out=argv[1]; double playing=std::atof(argv[2]),learning=std::atof(argv[3]);
    Plan_ plan[3]; plan[RED]=loadPlan(argv[4]); plan[WHITE]=loadPlan(argv[5]);
    Thinker ideasRed(RED,plan[RED]),ideasWhite(WHITE,plan[WHITE]);    // the look-ahead's ideas, as ways to play
    const int threads=std::getenv("THREADS")?std::atoi(std::getenv("THREADS")):int(std::thread::hardware_concurrency());
    const double passes=std::getenv("PASSES")?std::atof(std::getenv("PASSES")):8;
    auto began=std::chrono::steady_clock::now();
    auto spent=[&]{ return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count()/60; };
    std::vector<Sample> all; std::mutex lock; std::atomic<std::uint64_t> seed{30000000}; std::atomic<int> games{0};
    {
        std::vector<std::thread> h;
        for(int t=0;t<threads;++t) h.emplace_back([&]{
            std::vector<Sample> mine;
            while(spent()<playing) try {
                std::uint64_t s=seed++;
                std::mt19937 r(std::uint32_t(s*2654435761u));
                int scen=scenarioOf(s);
                Game g(s,scen); g.keepLog=false;
                AI red(RED,plan[RED].w),white(WHITE,plan[WHITE].w);
                Weights usual[3]; usual[RED]=plan[RED].w; usual[WHITE]=plan[WHITE].w;
                if(r()%4==0){                            // one side of another sort for the whole game
                    Side o=r()%2?RED:WHITE; std::normal_distribution<double> n;
                    for(int i=0;i<WEIGHTS;++i) if(onlyFor(i,o)){ double v=usual[o][std::size_t(i)]*std::max(.2,1+.3*n(r)); usual[o][std::size_t(i)]=i==Wattack_threshold?v:std::max(0.0,v); }
                }
                int from=int(r()%std::uint32_t(scenarioEnd(scen)));
                Players p; p.red=&red; p.white=&white;
                std::vector<Sample> kept;
                const bool exam=s%10==9;
                while(!g.winner){
                    if(g.turn_i<from){
                        red.w=r()%2?ideasRed.ideas[r()%ideasRed.ideas.size()]:usual[RED];
                        white.w=r()%2?ideasWhite.ideas[r()%ideasWhite.ideas.size()]:usual[WHITE];
                    } else {
                        red.w=usual[RED]; white.w=usual[WHITE];
                        if(g.turn_i>0 && r()%10<4){ Sample x; Judge::look(g,x.x.data()); x.turn=std::int8_t(g.turn_i); x.scenario=std::int8_t(scen); x.exam=exam; kept.push_back(x); }
                    }
                    playTurn(g,p);
                }
                double sc=redScore(g);
                for(auto& x:kept){ x.won=g.winner==RED; x.score=float(sc/100.0); mine.push_back(x); }
                ++games;
            } catch(const std::exception&){}
            std::lock_guard l(lock); all.insert(all.end(),mine.begin(),mine.end());
        });
        for(auto& x:h) x.join();
    }
    std::vector<Sample*> train,examSet;
    for(auto& s:all) (s.exam?examSet:train).push_back(&s);
    std::printf("%.1f min: %d games, %zu positions to learn from, %zu for the exam\n",spent(),games.load(),train.size(),examSet.size()); std::fflush(stdout);
    constexpr int F=Judge::facts,H1=Judge::H1,H2=Judge::H2;
    Judge j; j.w.assign(Judge::size,0.f);
    for(int i=0;i<F;++i){ double m=0,s=0; for(auto* x:train){ m+=x->x[std::size_t(i)]; s+=double(x->x[std::size_t(i)])*x->x[std::size_t(i)]; } m/=double(train.size()); s=std::sqrt(std::max(0.,s/double(train.size())-m*m)); j.w[std::size_t(i)]=float(m); j.w[std::size_t(F+i)]=s>1e-4?float(1/s):0.f; }
    std::mt19937 r(1); std::normal_distribution<float> n;
    const int W1=2*F,B1=W1+F*H1,W2=B1+H1,B2=W2+H1*H2,W3=B2+H2,B3=W3+2*H2;
    for(int i=0;i<F*H1;++i) j.w[std::size_t(W1+i)]=n(r)*std::sqrt(2.f/F);
    for(int i=0;i<H1*H2;++i) j.w[std::size_t(W2+i)]=n(r)*std::sqrt(2.f/H1);
    for(int i=0;i<2*H2;++i) j.w[std::size_t(W3+i)]=n(r)*.1f/std::sqrt(float(H2));
    { double m=0; for(auto* x:train) m+=x->score; j.w[std::size_t(B3+1)]=float(m/double(train.size())); }
    auto exam=[&](const char* what,std::vector<Sample*>& set){
        double se=0,sum=0,sum2=0,ce=0,hit=0; int c=0;
        struct By { double se=0,s=0,s2=0; int n=0; } by[2][4];
        for(auto* x:set){
            float y[2]; j.think(x->x.data(),y);
            double p=1/(1+std::exp(-double(y[0]))),e=double(y[1])-x->score;
            se+=e*e; sum+=x->score; sum2+=double(x->score)*x->score; ++c;
            ce+=(p-x->won)*(p-x->won); hit+=(p>.5)==(x->won>.5);
            auto& b=by[x->scenario][std::min(3,x->turn/8)]; b.se+=e*e; b.s+=x->score; b.s2+=double(x->score)*x->score; ++b.n;
        }
        double var=sum2/c-(sum/c)*(sum/c);
        double reds=0; for(auto* x:set) reds+=x->won;
    std::printf("%.1f min, %s: explains %.1f%% of the final score (off by %.1f points), right winner %.1f%% (always Red: %.1f%%)\n",spent(),what,100*(1-se/c/var),100*std::sqrt(se/c),100*hit/c,100*std::max(reds,c-reds)/c);
        for(int s=0;s<2;++s){
            std::printf("   %s by turns 1-7, 8-15, 16-23, 24-30:",s?"1918-19":"1918-21");
            for(auto& b:by[s]) if(b.n) std::printf(" %.0f%%",100*(1-b.se/b.n/std::max(1e-9,b.s2/b.n-(b.s/b.n)*(b.s/b.n))));
            std::puts("");
        }
        std::fflush(stdout);
    };
    exam("untaught",examSet);
    // Adam, mini-batches of 2048 shared out over the threads, the learning rate falling as a cosine
    std::vector<float> m1(Judge::size,0),m2(Judge::size,0);
    std::vector<std::vector<float>> grad(std::size_t(threads),std::vector<float>(Judge::size));
    const int batch=2048;
    const long most=std::max<long>(200,long(passes*double(train.size())/batch));
    const double start=spent(),until=start+learning;
    std::vector<std::size_t> pick(batch);
    long step=0;
    for(;step<most && spent()<until;++step){
        for(auto& x:pick) x=((std::size_t(r())<<20)^r())%train.size();
        std::vector<std::thread> h;
        for(int k=0;k<threads;++k) h.emplace_back([&,k]{
            float a0[F],a1[H1],a2[H2],y[2],d2[H2],d1[H1];
            auto& gr=grad[std::size_t(k)];
            std::fill(gr.begin(),gr.end(),0.f);
            for(int b=k;b<batch;b+=threads){
                const Sample& s=*train[pick[std::size_t(b)]];
                j.think(s.x.data(),y,a0,a1,a2);
                float e0=1/(1+std::exp(-y[0]))-s.won,e1=std::clamp(y[1]-s.score,-1.f,1.f);
                for(int i=0;i<H2;++i){ d2[i]=a2[i]>0?e0*j.w[std::size_t(W3+2*i)]+e1*j.w[std::size_t(W3+2*i+1)]:0; gr[std::size_t(W3+2*i)]+=e0*a2[i]; gr[std::size_t(W3+2*i+1)]+=e1*a2[i]; }
                gr[std::size_t(B3)]+=e0; gr[std::size_t(B3+1)]+=e1;
                for(int i=0;i<H2;++i) gr[std::size_t(B2+i)]+=d2[i];
                for(int i=0;i<H1;++i){ float q=0; if(a1[i]>0){ const float* w=&j.w[std::size_t(W2+i*H2)]; float* z=&gr[std::size_t(W2+i*H2)]; float v=a1[i]; for(int m=0;m<H2;++m){ q+=w[m]*d2[m]; z[m]+=v*d2[m]; } } d1[i]=q; }
                for(int i=0;i<H1;++i) gr[std::size_t(B1+i)]+=d1[i];
                for(int i=0;i<F;++i) if(float v=a0[i];v!=0){ float* z=&gr[std::size_t(W1+i*H1)]; for(int m=0;m<H1;++m) z[m]+=v*d1[m]; }
            }
        });
        for(auto& x:h) x.join();
        float lr=2e-3f*float(std::max(.02,.5*(1+std::cos(3.14159*std::min(1.,std::max((spent()-start)/(until-start),double(step)/double(most)))))));
        float c1=1-std::pow(.9f,float(step+1)),c2=1-std::pow(.999f,float(step+1));
        for(int i=2*F;i<Judge::size;++i){
            float q=0; for(int t=0;t<threads;++t) q+=grad[std::size_t(t)][std::size_t(i)];
            q/=batch;
            m1[std::size_t(i)]=.9f*m1[std::size_t(i)]+.1f*q; m2[std::size_t(i)]=.999f*m2[std::size_t(i)]+.001f*q*q;
            j.w[std::size_t(i)]-=lr*(m1[std::size_t(i)]/c1/(std::sqrt(m2[std::size_t(i)]/c2)+1e-7f)+(i<B3?1e-2f*j.w[std::size_t(i)]:0));
        }
        if(step%200==199){ std::printf("  %ld lessons\n",step+1); std::fflush(stdout); }
    }
    std::printf("%ld lessons of %d positions\n",step,batch);
    exam("taught (the exam: games it never saw)",examSet);
    j.save(out);
    std::printf("saved %s\n",out.c_str());
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
