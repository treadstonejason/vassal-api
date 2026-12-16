// Many games at once: lab <games> [threads] [first seed]
#include "soldiers.hpp"
}
using namespace ava;
struct Trial:Soldiers {
    using Soldiers::Soldiers;
    bool riga5=false;
    void newTurn() override { if(g.turn==5) riga5=control(ground.named(1419))==Axis; }
};
int main(int argc,char** argv) try {
    int games=argc>1?std::atoi(argv[1]):200,threads=argc>2?std::atoi(argv[2]):6,first=argc>3?std::atoi(argv[3]):1;
    std::atomic<int> next{0};
    std::mutex lock;
    double vp=0,sq=0,won=0,has[7]{},riga5=0,fights=0,mech=0; int n=0;
    auto began=std::chrono::steady_clock::now();
    std::vector<std::jthread> hands;
    for(int t=0;t<threads;++t) hands.emplace_back([&]{
        for(int k;(k=next++)<games;) try {
            auto g=std::make_unique<Trial>(U(first+k));
            int v=g->playAll();
            std::lock_guard l(lock);
            ++n; vp+=v; sq+=double(v)*v; won+=v>=goal; riga5+=g->riga5; fights+=g->fights;
            for(int c=0;c<7;++c) has[c]+=g->control(ground.town[c])==Axis;
            for(U i=0;i<N;++i) mech+=pieces[i].side==Axis && pieces[i].mech && g->pos(i)!=offboard && !g->flipped(i);
        } catch(const std::exception& e){ std::lock_guard l(lock); std::printf("seed %d: %s\n",first+k,e.what()); }
    });
    hands.clear();
    double s=std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count(),m=vp/n;
    std::printf("%d games: VP %.1f +-%.1f, Axis wins %.1f%%, Riga at T5 %.0f%%, fights %.1f, mech %.1f |",n,m,std::sqrt((sq/n-m*m)/n),100*won/n,100*riga5/n,fights/n,mech/n);
    for(int c=0;c<7;++c) std::printf(" %04d:%.0f%%",terrain[ground.town[c]].name,100*has[c]/n);
    std::printf("\n%.1f s, %.1f ms a game on one core\n",s,1000*s*threads/n);
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
