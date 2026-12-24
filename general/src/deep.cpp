// Whole games with the look-ahead on one side, or on both: deep <side> <games> <tries per decision> <own plan|-> [foe plan|-] [first seed]
//   JUDGE, AHEAD, ALONG, MERGE, HOLD, RAIDS: the settings (the Germans as installed: AHEAD=3, the others 1); EXPECT: the enemies it
//   thinks about; MORE: other plans of its own; OPEN: "plan judge enemies ... +other plan" for when Leningrad is open;
//   RIVAL: "tries enemy plan ...": the other side thinks too (its way: RIVALAHEAD=2, RIVALJUDGE, RIVALMORE); NOTES=file: a line for every game, file.pos: every position at the start of a turn, file.log: what was chosen
#include "pos.hpp"
}
#include <sstream>
using namespace ava;
int main(int argc,char** argv) try {
    int side=std::atoi(argv[1]),games=std::atoi(argv[2]),budget=std::atoi(argv[3]);
    auto shipped=[](int s){ return Plan_{s==Axis?axisWeights:sovietWeights,freshDials()}; };
    auto plan=[&](int k,int s){ return argc>k && std::string(argv[k])!="-"?loadPlan(argv[k]):shipped(s); };
    auto number=[](const char* n,int d){ const char* e=std::getenv(n); return e?std::atoi(e):d; };
    auto plans=[&](std::istream& s,int of){ std::vector<Plan_> out; for(std::string f;s>>f;) out.push_back(f=="-"?shipped(of):loadPlan(f)); return out; };
    auto listed=[&](const char* n,int of){ const char* e=std::getenv(n); std::istringstream s(e?e:""); return plans(s,of); };
    Plan_ own=plan(4,side),foe=plan(5,3-side);
    std::vector<Plan_> expect=listed("EXPECT",3-side),more=listed("MORE",side);
    if(expect.empty()) expect.push_back(foe);
    Plan_ openOwn; std::vector<Plan_> openMore,openFoes; Judge openJudge;
    if(const char* e=std::getenv("OPEN")){ std::istringstream s(e); std::string f,j; s>>f>>j; openOwn=loadPlan(f); openJudge.load(j); while(s>>f) if(f[0]=='+') openMore.push_back(loadPlan(f.substr(1))); else openFoes.push_back(f=="-"?shipped(3-side):loadPlan(f)); }
    int rivalTries=0; std::vector<Plan_> rivalFoes;
    if(const char* e=std::getenv("RIVAL")){ std::istringstream s(e); s>>rivalTries; rivalFoes=plans(s,side); if(rivalFoes.empty()) rivalFoes.push_back(own); }
    std::vector<Plan_> rivalMore=listed("RIVALMORE",3-side);
    std::vector<Plan_> replyBases=listed("REPLY",3-side);           // REPLY: plans of the enemy; what hurts most of their variations is what the thinker expects; REPLIES each, FEAR per cent of the games
    bool foeLeads=argc>5 && std::string(argv[5])!="-";
    const int first=argc>6?std::atoi(argv[6]):700000,ahead=number("AHEAD",2),threads=number("THREADS",11);
    Judge judge,rivalJudge;
    if(const char* f=std::getenv("JUDGE")) judge.load(f);
    if(const char* f=std::getenv("RIVALJUDGE")) rivalJudge.load(f); else rivalJudge=judge;
    // START="file.pos" FROM=6: the games go on from these recorded positions (the start of that turn), one after the other
    std::vector<std::pair<int,std::string>> starts;
    if(const char* e=std::getenv("START")){ std::ifstream q(e); const int from=number("FROM",6); for(std::string l;std::getline(q,l);){ auto p=l.find(' '); if(std::atoi(l.c_str()+p+1)==from) starts.push_back({std::stoi(l.substr(0,p)),l.substr(p+1)}); } std::sort(starts.begin(),starts.end()); require(!starts.empty(),"no positions"); }
    std::atomic<int> next{0};
    std::mutex lock;
    double vp=0,sq=0,won=0,has[7]{},sure=0,mech=0; int n=0;
    std::vector<int> bySeed(games,-1);                   // for comparing two runs game by game (same seeds, same dice)
    auto began=std::chrono::steady_clock::now();
    auto now=[&]{return std::chrono::duration<double>(std::chrono::steady_clock::now()-began).count();};
    std::vector<std::jthread> hands;
    for(int t=0;t<threads;++t) hands.emplace_back([&]{
        for(int k;(k=next++)<games;) try {
            auto g=std::make_unique<General>(U(first+k));
            g->w[3-side]=foe.w; g->dial[3-side]=foe.d; g->leads[3-side]=foeLeads;
            Thinker mind,other,second;
            auto settle=[&](Thinker& m,int salt){ m.side=side; m.budget=budget; m.ahead=ahead; m.dice=U(first+k)*1000ull+salt; m.along=number("ALONG",0); m.merge=number("MERGE",0); m.hold=number("HOLD",0); m.raids=number("RAIDS",0); m.prizes=number("FRESH",0); m.wanted=number("MOST",48); };
            settle(mind,0); mind.own=own; mind.more=more; mind.foes=expect; mind.judge=judge.ready()?&judge:nullptr; mind.prepare(); mind.unitTries=number("UNITS",0); mind.unitRounds=number("UNITROUNDS",6); mind.others=number("PLACES",4); if(!replyBases.empty()){ mind.expectReplies(replyBases,number("REPLIES",56),177); mind.fear=number("FEAR",50)/100.f; mind.stand=number("STAND",0); mind.worst=number("WORST",4); mind.gloom=number("GLOOM",40)/100.f; }
            if(openJudge.ready()){ settle(other,500); other.own=openOwn; other.more=openMore; other.foes=openFoes; other.judge=&openJudge; other.prepare(); other.unitTries=mind.unitTries; other.unitRounds=mind.unitRounds; other.others=mind.others; other.replies=mind.replies; other.fear=mind.fear; other.stand=mind.stand; other.worst=mind.worst; other.gloom=mind.gloom; mind.open=&other; }
            if(rivalTries){ second.side=3-side; second.own=foe; second.foes=rivalFoes; second.more=rivalMore; second.budget=rivalTries; second.judge=rivalJudge.ready()?&rivalJudge:nullptr; second.ahead=number("RIVALAHEAD",2); second.dice=U(first+k)*1000ull+900; second.prepare(); mind.rival=&second; }
            std::string places,story;
            const char* notes=std::getenv("NOTES");
            if(notes){
                g->onTurn=[&](General& q){ places+=std::to_string(first+k)+" "+packed(q)+"\n"; story+="\n T"+std::to_string(q.turns.turn)+" "+std::to_string(q.score())+":"; };
                mind.tell=other.tell=second.tell=[&](const std::string& x){ story+=" "+x; };
            }
            if(!starts.empty()) unpack(*g,starts[k%starts.size()].second,U(first+k));
            int v=number("FULL",0) && rivalTries?fullGame(*g,side==Axis?mind:second,side==Axis?second:mind,!starts.empty()):mind.play(*g,!starts.empty());
            std::lock_guard l(lock);
            ++n; vp+=v; sq+=double(v)*v; won+=v>=goal; sure+=good(v); bySeed[k]=v;
            for(int c=0;c<7;++c) has[c]+=g->control(ground.town[c])==Axis;
            int up=0; for(U i=0;i<N;++i) up+=pieces[i].side==Axis && pieces[i].mech && g->pos(i)!=offboard && !g->flipped(i);
            mech+=up;
            if(const char* f=std::getenv("NOTES")){ std::ofstream o(f,std::ios::app); o<<first+k<<" "<<v<<" "; for(int c=0;c<7;++c) o<<(g->control(ground.town[c])==Axis); o<<" "<<up<<"\n"; std::ofstream(std::string(f)+".pos",std::ios::app)<<places; std::ofstream(std::string(f)+".log",std::ios::app)<<"== "<<first+k<<" ended "<<v<<story<<"\n"; }
            std::printf("%d ",v); std::fflush(stdout);
        } catch(const std::exception& e){ std::lock_guard l(lock); std::printf("seed %d: %s\n",first+k,e.what()); }
    });
    hands.clear();
    double m=vp/n;
    std::printf("\n%d games, %d tries: VP %.1f +-%.1f, Axis wins %.1f%% +-%.1f, good %.3f, mech %.1f |",n,budget,m,std::sqrt((sq/n-m*m)/n),100*won/n,100*std::sqrt(won/n*(1-won/n)/n),sure/n,mech/n);
    for(int c=0;c<7;++c) std::printf(" %04d:%.0f%%",terrain[ground.town[c]].name,100*has[c]/n);
    std::printf("  %.0f s\nby seed from %d:",now(),first);
    for(int v:bySeed) std::printf(" %d",v);
    std::puts("");
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
