// How a game goes, turn by turn: watch <axis plan|-> <games> <net|-|soviet plan>
#include "arena.hpp"
using namespace ava;
struct Row { double n=0,v[14]{}; };
static Row rows[12]; static std::mutex door;
static void record(const General& g,int T){
    Lines ax,so; g.supplyOf(Axis,g.owner,g.zones,ax); g.supplyOf(Soviet,g.owner,g.zones,so);
    double v[14]{};
    for(U i=0;i<N;++i) if(pieces[i].counts && !pieces[i].hq){
        int s=pieces[i].side,o=s==Axis?0:5; bool on=g.pos(i)!=offboard;
        if(!on){ if(s==Axis && g.board[2+3*i]==Eliminated) ++v[10]; continue; }
        ++v[o]; v[o+1]+=!g.flipped(i); v[o+2]+=pieces[i].mech && !g.flipped(i); v[o+3]+=!(s==Axis?ax:so).traced[at(g.pos(i))];
        if(s==Soviet) v[9]+=ground.toSource[Axis][at(g.pos(i))]<12;
    }
    v[4]=g.score(); for(int c=1;c<4;++c) v[10+c]=g.control(ground.town[c])==Axis;
    std::lock_guard l(door); auto& r=rows[T]; ++r.n; for(int i=0;i<14;++i) r.v[i]+=v[i];
}
int main(int c,char** v) try {
    Plan_ p=std::string(v[1])=="-"?Plan_{axisWeights,freshDials()}:loadPlan(v[1]); bool lead=std::string(v[1])!="-";
    int want=std::atoi(v[2]); std::string foe=v[3];
    if(foe=="net"){
        static Card card(look.atlas); auto& a=*new Arena(card,256,12,2,Config{0,1,0,0,1},3);
        std::ifstream f("brain.bin",std::ios::binary); std::vector<float> w(lay.size);
        for(int s:{0,1}){ f.read(reinterpret_cast<char*>(w.data()),w.size()*4); a.update(s,w); }
        int n=0,given=0;
        a.order=[&]{Pairing o;o.seed=79000000+given++;o.slot[1]=-1;o.slot[2]=1;o.rec[1]=o.rec[2]=false;return o;};
        a.setup=[&](LearnGame& g,const Pairing&){ if(lead) g.use(Axis,p); g.onTurn=[](General& q){record(q,q.turns.turn);}; };
        a.done=[&](Finished&& x){ ++n; std::lock_guard l(door); rows[11].n++; rows[11].v[4]+=x.vp; };
        while(n<want) a.step();
    } else {
        Plan_ q=foe=="-"?Plan_{sovietWeights,freshDials()}:loadPlan(foe);
        std::atomic<int> next{0}; std::vector<std::jthread> t;
        for(int k=0;k<12;++k) t.emplace_back([&]{ for(int i;(i=next++)<want;){ General g(79000000+i); if(lead) g.use(Axis,p); if(foe!="-") g.use(Soviet,q); g.onTurn=[](General& q){record(q,q.turns.turn);}; int s=g.playAll(); std::lock_guard l(door); rows[11].n++; rows[11].v[4]+=s; } });
        t.clear();
    }
    std::puts("turn  Axis: units full fullmech cut | Soviet: units full fullmech cut inRear | points dead | Kaunas Riga Tallinn");
    for(int T=1;T<=11;++T) if(auto& r=rows[T];r.n){ auto m=[&](int i){return r.v[i]/r.n;};
        std::printf("%4d        %5.1f %4.1f %5.1f %5.1f |         %5.1f %4.1f %5.1f %5.1f %5.1f | %5.1f %5.1f | %3.0f%% %3.0f%% %3.0f%%\n",T,m(0),m(1),m(2),m(3),m(5),m(6),m(7),m(8),m(9),m(4),m(10),100*m(11),100*m(12),100*m(13)); }
    std::fflush(stdout); ExitProcess(0);
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); std::fflush(stdout); ExitProcess(1); }
