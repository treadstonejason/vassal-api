#include "arena.hpp"
using namespace ava;
int main(int c,char** v) try {                           // how fast, and how well does a plan do against the learned Soviet?
    Card card(look.atlas); Arena a(card,c>3?std::atoi(v[3]):256,12,2,Config{0,1,0,0,1},3);
    std::ifstream f("brain.bin",std::ios::binary); std::vector<float> w(lay.size);
    for(int s:{0,1}){ f.read(reinterpret_cast<char*>(w.data()),w.size()*4); a.update(s,w); }
    Plan_ p=std::string(v[1])=="-"?Plan_{axisWeights,freshDials()}:loadPlan(v[1]); bool lead=std::string(v[1])!="-";
    int want=std::atoi(v[2]),n=0,given=0; double vp=0,won=0; long ch=0;
    a.order=[&]{Pairing o;o.seed=77000000+given++;o.tag=given<=want;o.slot[1]=-1;o.slot[2]=1;o.rec[1]=o.rec[2]=false;return o;};
    a.setup=[&](LearnGame& g,const Pairing&){ if(lead) g.use(Axis,p); };
    a.done=[&](Finished&& x){ if(!x.tag) return; ++n; vp+=x.vp; won+=x.vp>=goal; ch+=x.decisions; };
    auto t=Clock::now(); while(n<want) a.step();
    std::printf("playing %.0f%%, packing %.0f%%, waiting for the card %.0f%%\n",100*a.playing/since(t),100*a.packing/since(t),100*a.waiting/since(t));
    std::printf("%d games: Axis VP %.1f, wins %.1f%%, %.0f games a minute, %ld choices a game\n",n,vp/n,100*won/n,given*60/since(t),ch/n);
    std::fflush(stdout); ExitProcess(0);
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); std::fflush(stdout); ExitProcess(1); }
