// What gives a kind of Soviet away? signs <games> <axis plan> <soviet plan ...>: by turn, what anybody can see on the board
#include "general.hpp"
}
using namespace ava;
int main(int c,char** v) try {
    int games=std::atoi(v[1]); Plan_ a=loadPlan(v[2]);
    for(int f=3;f<c;++f){
        bool own=std::string(v[f])=="-"; Plan_ s=own?Plan_{sovietWeights,freshDials()}:loadPlan(v[f]);
        std::vector<std::array<int,4>> seen[10]; std::mutex lock; std::atomic<int> next{0};
        { std::vector<std::jthread> h; for(int t=0;t<3;++t) h.emplace_back([&]{ for(int i;(i=next++)<games;) try {
            auto g=std::make_unique<General>(U(600000000+i)); g->use(Axis,a); if(!own) g->use(Soviet,s);
            std::vector<std::pair<int,std::array<int,4>>> mine;
            g->onTurn=[&](General& q){ std::array<int,4> x{};
                for(U j=0;j<N;++j) if(q.unit(j) && pieces[j].side==Soviet && q.pos(j)!=offboard){ int h_=at(q.pos(j)),l=99; for(Word k:LENINGRAD) l=std::min(l,int(ground.far[at(k)][h_])); x[0]+=l<=2; x[1]+=l<=6; x[2]+=ground.toSource[Axis][h_]<12; }
                for(Word k:LENINGRAD) x[3]+=!q.stack[k];
                mine.push_back({q.turns.turn,x}); };
            g->playAll(); std::lock_guard l(lock); for(auto& [t_,x]:mine) if(t_<10) seen[t_].push_back(x);
        } catch(const std::exception&){} }); }
        std::printf("%s\n turn: units <=2 of Leningrad, <=6, in the German rear, empty Leningrad hexes (average | share of games with 2+ empty, 3 empty, 4+ in rear)\n",v[f]);
        for(int t=3;t<10;++t) if(!seen[t].empty()){ double m[4]{},e2=0,e3=0,r=0; for(auto& x:seen[t]){for(int k=0;k<4;++k) m[k]+=x[k]; e2+=x[3]>=2;e3+=x[3]==3;r+=x[2]>=4;} double n=seen[t].size(); std::printf("  %d: %.1f %.1f %.1f %.1f | %.0f%% %.0f%% %.0f%%\n",t,m[0]/n,m[1]/n,m[2]/n,m[3]/n,100*e2/n,100*e3/n,100*r/n); }
    }
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); }
