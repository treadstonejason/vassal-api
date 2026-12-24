// loss <games> <german plan> <soviet plan> [first seed] [dial=value ...] : plain games; where the points come from, won and lost side by side
#include "think.hpp"
}
using namespace ava;
struct Sum { double n=0,vp=0,town[7]{},src=0,srcIn=0,mech=0,dead=0,cutTown=0; };
int main(int argc,char** argv) try {
    int games=std::atoi(argv[1]); Plan_ own=loadPlan(argv[2]),foe=loadPlan(argv[3]); int first=argc>4?std::atoi(argv[4]):900000;
    for(int k=5;k<argc;++k){ std::string s=argv[k]; auto e=s.find('='); std::string n=s.substr(0,e); float v=std::stof(s.substr(e+1)); bool ok=false;
        Plan_* p=&own; if(n[0]=='~'){p=&foe;n=n.substr(1);}
        for(int i=0;i<DIALS;++i) if(n==dialInfo[i].name){p->d[i]=v;ok=true;}
        if(!ok){ std::printf("no dial %s\n",n.c_str()); return 1; } }
    std::atomic<int> next{0}; std::mutex lock; Sum s[2]; std::map<std::string,std::array<int,2>> sets;
    { std::vector<std::jthread> hands; for(int t=0;t<11;++t) hands.emplace_back([&]{ for(int k;(k=next++)<games;) try {
        auto g=std::make_unique<General>(U(first+k)); g->w[Soviet]=foe.w; g->dial[Soviet]=foe.d; g->leads[Soviet]=true; g->use(Axis,own);
        int v=g->playAll(); auto d=g->trace(Axis); Sum x; x.n=1; x.vp=v; std::string key;
        for(int c=0;c<7;++c){ Word h=ground.town[c]; bool a=g->control(h)==Axis; x.town[c]=a; key+=a?'1':'0'; x.cutTown+=a && d[h]>=farAway; }
        for(Word h:g->sources) if(cells[h].city==offboard && g->sourceControl(h)==Axis){ x.src=1; if(d[h]<farAway) x.srcIn=1; }
        for(U i=0;i<N;++i) if(pieces[i].counts && pieces[i].mech){ if(pieces[i].side==Axis) x.mech+=g->pos(i)!=offboard && !g->flipped(i); else x.dead+=g->board[2+3*i]==Eliminated; }
        key+=x.srcIn?'S':x.src?'s':'-'; std::lock_guard l(lock); auto& r=s[v>=goal]; r.n+=1;r.vp+=v;r.src+=x.src;r.srcIn+=x.srcIn;r.mech+=x.mech;r.dead+=x.dead;r.cutTown+=x.cutTown; for(int c=0;c<7;++c) r.town[c]+=x.town[c]; sets[key][v>=goal]++;
    } catch(const std::exception& e){ std::lock_guard l(lock); std::printf("%d %s\n",first+k,e.what()); } }); }
    double n=s[0].n+s[1].n; std::printf("%.0f games, won %.1f%% +-%.1f, %.2f points\n",n,100*s[1].n/n,100*std::sqrt(s[1].n/n*(1-s[1].n/n)/n),(s[0].vp+s[1].vp)/n);
    for(int w:{0,1}) if(auto& r=s[w];r.n){ std::printf("%s %5.0f: %.1f points; ",w?"won ":"lost",r.n,r.vp/r.n); for(int c=0;c<7;++c) std::printf("%04d %.0f%% ",terrain[ground.town[c]].name,100*r.town[c]/r.n); std::printf("| source %.0f%% (in supply %.0f%%) | full panzers %.1f | dead Soviet mech %.1f | cities cut off %.2f\n",100*r.src/r.n,100*r.srcIn/r.n,r.mech/r.n,r.dead/r.n,r.cutTown/r.n); }
    std::vector<std::pair<int,std::string>> a; for(auto& [k,v]:sets) a.push_back({-v[0]-v[1],k}); std::sort(a.begin(),a.end());
    for(size_t k=0;k<a.size() && k<10;++k){ auto v=sets[a[k].second]; std::printf("   %s %5.1f%% of games, won %.0f%%\n",a[k].second.c_str(),-100.*a[k].first/n,100.*v[1]/(v[0]+v[1])); }
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
