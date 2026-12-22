// One thread, fixed seeds: speed and a fingerprint of every result (must stay the same after a speed change).
//   bench <games> <axis plan> <soviet plan> [judge]
#include "think.hpp"
}
using namespace ava;
int main(int argc,char** argv) try {
    const int games=std::atoi(argv[1]); Plan_ a=loadPlan(argv[2]),s=loadPlan(argv[3]); Judge judge; if(argc>4) judge.load(argv[4]);
    auto now=[]{return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();};
    std::uint64_t print=1469598103934665603ull; double vp=0;
    auto mix=[&](std::uint64_t v){ print=(print^v)*1099511628211ull; };
    auto g=std::make_unique<General>(1); double t=now();
    for(int k=0;k<games;++k){
        auto h=std::make_unique<General>(U(5000+k)); h->use(Axis,a); h->use(Soviet,s); h->opening();
        int v=h->finish(99); vp+=v; mix(v); for(auto b:h->g.board) mix(b);
    }
    double plain=now()-t;
    std::printf("%d games %.2f ms each, VP %.2f, fingerprint %016llx\n",games,1000*plain/games,vp/games,(unsigned long long)print);
    if(judge.ready()){
        t=now(); double sum=0; const int n=games*4;
        for(int k=0;k<n;++k){ float x[Judge::facts],y[2]; auto h=std::make_unique<General>(U(5000+k%games)); Judge::look(*h,x); judge.think(x,y); sum+=y[0]; }
        std::printf("judge %.3f ms, sum %.6f\n",1000*(now()-t)/n,sum);
    }
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
