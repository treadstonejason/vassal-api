// climb: makes both sides better at once (from Reds!, where it found far more than tune). In every game both sides play
// a slightly changed plan, every weight and dial turned a little by chance; over a round of thousands of games the score
// then tells for each of them which way it helps and how sure that is, and both plans take a small step that way.
//   climb <minutes> <german out> <soviet out> <german start> <soviet start>
// GAMES=games a round (12000), THREADS, STINT=n: which games; TURN=how far the weights are turned (.5 of their scale);
// GERMANS="a.txt b.txt", SOVIETS="s.txt": other plans that also take part (OTHERS=share of the games, .3) and stay as they are;
// LEARN=1|2: only this side learns; START="file.pos ..." TURNS=56: every game goes on from one of these recorded positions, taken
// at the start of turn 5 or 6, instead of from the beginning.
// The plans written are the mean of the last third of the rounds so far.
#include "pos.hpp"
}
#include <atomic>
#include <fstream>
#include <mutex>
#include <random>
#include <sstream>
#include <thread>
#include <deque>
using namespace ava;
static double worth(int vp){ return .7*good(vp)+.3/(1+std::exp(-(vp-48)/6.)); }
constexpr int D=WEIGHTS+DIALS;
static float& at_(Plan_& p,int i){ return i<WEIGHTS?p.w[i]:p.d[i-WEIGHTS]; }
static float clampOf(int i,double v){
    if(i>=WEIGHTS) return std::clamp<double>(v,dialInfo[i-WEIGHTS].low,dialInfo[i-WEIGHTS].high);
    if(i==Wtargets) return std::clamp(v,1.,8.);
    if(i==Wleashrange || i==Wattackleash) return std::clamp(v,3.,12.);
    if(i!=Wthreat && i!=Wsupply && i!=Wstack && i!=Wadvance && i!=Wthreshold && i!=Wriverhold && i!=Wbridgehold) return std::max(0.,v);
    return v;
}
static const char* names[WEIGHTS]={"objective","terrain","stack","zoc","threat","supply","stay","threshold","loss","retreat","defstep","advance","oos","hqcover","reinfhq",
    "hqrescue","manstein","zhukov","hqabandon","hqexposed","leash","leashrange","locclear","capture","trap","rear","targets","hunt","loccut","railguard",
    "raid","swap","cross","block","riverhold","bridgehold","bridgehead","race","racefoot","oosearly","attackleash","loose"};
int main(int argc,char** argv) try {
    if(argc<6){ std::puts("climb <minutes> <german out> <soviet out> <german start> <soviet start>"); return 1; }
    const double minutes=std::atof(argv[1]);
    const char* out[3]{}; out[Axis]=argv[2]; out[Soviet]=argv[3];
    Plan_ plan[3]; plan[Axis]=loadPlan(argv[4]); plan[Soviet]=loadPlan(argv[5]);
    auto env=[](const char* n,double d){ const char* v=std::getenv(n); return v?std::atof(v):d; };
    const int games=int(env("GAMES",12000)),threads=int(env("THREADS",11)),learn=int(env("LEARN",0));
    const double turn=env("TURN",.5),others=env("OTHERS",.3);
    std::vector<Plan_> pool[3];
    for(int s:{1,2}) if(const char* e=std::getenv(s==Axis?"GERMANS":"SOVIETS")){ std::istringstream f(e); for(std::string x;f>>x;) pool[s].push_back(loadPlan(x)); }
    std::vector<std::string> starts;
    if(const char* e=std::getenv("START")){
        const std::string turns=std::getenv("TURNS")?std::getenv("TURNS"):"56"; std::istringstream f(e);
        for(std::string x;f>>x;){ std::ifstream q(x); for(std::string l;std::getline(q,l);){ l=l.substr(l.find(' ')+1); if(turns.find(l[0])!=std::string::npos) starts.push_back(l); } }
        std::printf("%d starting positions\n",int(starts.size())); require(!starts.empty(),"no positions");
    }
    U seed=U(1000000000)+U(20000000)*U(env("STINT",1));
    std::vector<double> scale[3],know[3],pull[3];
    for(int s:{1,2}){ scale[s].assign(D,0); know[s]=pull[s]=scale[s]; if(learn && learn!=s) continue;
        for(int i=0;i<D;++i){
            if(i<WEIGHTS){ float v=std::max(std::abs((s==Axis?axisWeights:sovietWeights)[i]),std::abs(plan[s].w[i])); scale[s][i]=std::max(.15f,.3f*v); if(i==Wtargets || i==Wleashrange || i==Wattackleash) scale[s][i]=1; if(i==Wmanstein || i==Wzhukov) scale[s][i]=0; }
            else scale[s][i]=dialOf(s,i-WEIGHTS)?dialInfo[i-WEIGHTS].scale:0; } }
    std::deque<std::array<Plan_,3>> past;
    auto began=std::chrono::steady_clock::now();
    auto spent=[&]{ return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count()/60; };
    for(int round=1;spent()<minutes;++round){
        struct One { std::array<float,D> d[3]; float score=0; bool ok=false,won=false; signed char kind=0; };
        std::vector<One> all(games);
        std::atomic<int> next{0};
        { std::vector<std::jthread> h;
          for(int t=0;t<threads;++t) h.emplace_back([&]{
            for(int k;(k=next++)<games;) try {
                std::mt19937_64 r((seed+k)*0x9E3779B97F4A7C15ull); std::normal_distribution<double> gauss; auto& o=all[k];
                Plan_ p[3]; p[1]=plan[1]; p[2]=plan[2];
                // who plays: both learn, or one of them against another plan
                double x=r()/18446744073709551616.0;
                if(x<others && (pool[1].size() || pool[2].size())){
                    int s=(k&1)?1:2; if(pool[s].empty()) s=3-s;            // this side is played by one of the pool
                    p[s]=pool[s][r()%pool[s].size()]; o.kind=s;
                }
                for(int s:{1,2}) if(o.kind!=s) for(int i=0;i<D;++i) if(scale[s][i]>0){
                    // what stands at its limit can only be turned one way: seldom, or every game would be played worse
                    if(clampOf(i,at_(p[s],i)-1e-3*scale[s][i])==at_(p[s],i) || clampOf(i,at_(p[s],i)+1e-3*scale[s][i])==at_(p[s],i)) if(r()%8) continue;
                    float& v=at_(p[s],i); const float was=v; v=clampOf(i,was+std::clamp(gauss(r),-2.5,2.5)*turn*scale[s][i]); o.d[s][i]=float((v-was)/scale[s][i]);
                }
                auto g=std::make_unique<General>(U(seed+k)); g->w[Soviet]=p[2].w; g->dial[Soviet]=p[2].d; g->leads[Soviet]=true; g->use(Axis,p[1]);
                int v; if(starts.empty()) v=g->playAll(); else { unpack(*g,starts[(k/2)%starts.size()],U(seed+k)); v=g->finish(99); }
                o.score=float(worth(v)); o.won=v>=goal; o.ok=true;
            } catch(const std::exception&){}
          }); }
        seed+=games;
        double sum[3]{},n[3]{},won[3]{},var=0,cnt=0;
        for(auto& o:all) if(o.ok){ sum[int(o.kind)]+=o.score; ++n[int(o.kind)]; won[int(o.kind)]+=o.won; }
        for(auto& o:all) if(o.ok){ o.score-=float(sum[int(o.kind)]/n[int(o.kind)]); var+=double(o.score)*o.score; ++cnt; }
        const double dev=std::sqrt(var/cnt);
        std::printf("%5.1f min, round %d: Axis wins %.1f%% (worth %.3f)",spent(),round,100*won[0]/std::max(1.,n[0]),sum[0]/std::max(1.,n[0]));
        if(n[2]) std::printf(", v other Soviets %.1f%% (%.3f)",100*won[2]/n[2],sum[2]/n[2]);
        if(n[1]) std::printf(", other Germans %.1f%% (%.3f)",100*won[1]/n[1],sum[1]/n[1]);
        for(int s:{1,2}){
            if(learn && learn!=s) continue;
            std::printf(" | %s:",s==Axis?"Axis":"Soviet"); int said=0;
            std::vector<double> m(D,0),q(D,0),c(D,0); double z=0;
            for(auto& o:all) if(o.ok && o.kind!=s){ ++z; for(int i=0;i<D;++i) m[i]+=o.d[s][i]; }
            for(auto& x:m) x/=z;
            for(auto& o:all) if(o.ok && o.kind!=s) for(int i=0;i<D;++i){ double d=o.d[s][i]-m[i]; q[i]+=d*d; c[i]+=d*o.score; }
            for(int i=0;i<D;++i) if(scale[s][i]>0 && q[i]>0){
                know[s][i]=.7*know[s][i]+q[i]; pull[s][i]=.7*pull[s][i]+(s==Axis?c[i]:-c[i]);
                double t=pull[s][i]/(dev*std::sqrt(know[s][i])),sure=std::max(0.0,std::abs(t)-1);
                double step=.35*sure/(1+sure)*(t<0?-1:1)*std::min(1.,turn/.5);
                float& v=at_(plan[s],i); v=clampOf(i,v+step*scale[s][i]);
                if(std::abs(t)>3.5 && said<12){ ++said; std::printf(" %s %+.1f",i<WEIGHTS?names[i]:dialInfo[i-WEIGHTS].name,t); }
            }
        }
        std::puts(""); std::fflush(stdout);
        past.push_back({plan[0],plan[1],plan[2]});
        while(past.size()>std::max<size_t>(1,(round+2)/3)) past.pop_front();
        for(int s:{1,2}){ Plan_ p=plan[s]; for(int i=0;i<D;++i){ double a=0; for(auto& x:past) a+=at_(x[s],i); at_(p,i)=float(a/past.size()); } savePlan(out[s],p); }
    }
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
