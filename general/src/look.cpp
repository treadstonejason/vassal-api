// look <folder with axis.txt, judge.bin ...> <another german plan> <positions per turn> <tries to measure> <file.pos ...> (written by deep.exe with NOTES): what the second look is worth: the moves it ends with against the plan's own, on dice neither has seen
#include "pos.hpp"
}
using namespace ava;
int main(int argc,char** argv){
    const std::string G=std::string(argv[1])+"/"; const int per=std::atoi(argv[3]),measure=std::atoi(argv[4]);
    std::map<int,std::vector<std::string>> by; for(int k=5;k<argc;++k){ std::ifstream f(argv[k]); for(std::string l;std::getline(f,l);){ l=l.substr(l.find(' ')+1); by[l[0]-'0'].push_back(l); } }
    Judge judge; judge.load(G+"judge.bin"); Thinker t; t.side=Axis; t.own=loadPlan(G+"axis.txt"); t.more={loadPlan(argv[2])}; t.foes={loadPlan(G+"foe1.txt"),loadPlan(G+"foe2.txt"),loadPlan(G+"foe3.txt"),Plan_{sovietWeights,freshDials()}};
    t.ahead=3; t.along=true; t.merge=true; t.hold=1; t.raids=true; t.prizes=true; t.wanted=1; t.threads=10; t.judge=&judge; t.budget=320; t.prepare();
    struct Way { const char* name; int rounds,budget,others,ahead; bool old; }; std::vector<Way> ways{{"old second look, 1 turn ahead",0,600,4,1,true},{"old second look, 3 turns",0,600,4,3,true},{"one unit at a time, 1 round",1,320,4,3,false},{"one unit at a time, 3 rounds",3,960,4,3,false},{"3 rounds, 8 places each",3,960,8,3,false},{"6 rounds",6,1920,4,3,false}};
    struct Sum { double x=0,xx=0; long tries=0; double sec=0; int n=0,moved=0; }; std::map<int,std::vector<Sum>> sum; std::mt19937 r(12); double usual=0; int all=0;
    for(int T=4;T<=9;++T){ auto& v=by[T]; std::shuffle(v.begin(),v.end(),r); int got=0; auto& S=sum[T]; S.resize(ways.size()+1);
        for(size_t k=0;k<v.size() && got<per;++k){ General g(1); unpack(g,v[k],r()); g.use(Axis,t.own); g.use(Soviet,loadPlan(G+"soviet/soviet.txt")); int skip=r()%3; bool ok=false; U code=0;
            for(int s=0;s<40;++s){ int e=g.lastChance(); if(e<0) e=g.next(); if(e==Over) break; g.note(e); code=e==Draw?g.turns.drawn:0; if(g.turns.turn!=T) break; if(code>=4 && code!=10 && !(code&1) && skip--==0){ ok=true; break; } g.eventOf(e); if(g.turns.phase==Over) break; }
            if(!ok) continue;
            t.dice=5000+all; Thinker::Steps base; int w=t.chooseMoves(g,code,base); const Plan_ plan=t.ideas[w];
            std::vector<Thinker::Steps> out{{},base};                // 0: the usual plan
            { General b(1); General::Fight f; b.copy(g); b.use(Soviet,t.foes[0]); b.use(Axis,t.own); b.trail=&out[0]; b.movement(code,f); b.trail=nullptr; }
            for(size_t i=0;i<ways.size();++i){ auto& y=ways[i]; auto a=std::chrono::steady_clock::now(); long before=t.tried; t.budget=y.budget; t.others=y.others; t.unitRounds=y.rounds; t.lookAhead=y.ahead; t.unitTries=y.budget; out.push_back(y.old?t.refine(g,code,plan,base):t.polish(g,code,plan,base)); t.budget=320; S[i+1].tries+=t.tried-before; S[i+1].sec+=std::chrono::duration<double>(std::chrono::steady_clock::now()-a).count(); S[i+1].moved+=out.back()!=base; }
            t.dice=900000+all; std::vector<double> x(out.size()); t.flat=measure; t.record=[&](int c,int,double y){ x[c]+=y/measure; }; t.best(g,out.size(),[&](General& b,int c){ t.play(b,code,c?plan:t.own,out[c]); }); t.flat=0; t.record=nullptr; t.budget=320;
            S[0].x+=x[1]-x[0]; S[0].xx+=(x[1]-x[0])*(x[1]-x[0]); ++S[0].n; for(size_t i=0;i<ways.size();++i){ double d=x[i+2]-x[1]; S[i+1].x+=d; S[i+1].xx+=d*d; ++S[i+1].n; } ++got; ++all; usual+=x[0]; }
        std::printf("T%d (%d):",T,got); for(size_t i=0;i<S.size();++i) std::printf(" %+.4f",S[i].x/std::max(1,S[i].n)); std::printf("\n"); std::fflush(stdout); }
    for(size_t i=0;i<=ways.size();++i){ Sum z; for(auto& [T,S]:sum){ z.x+=S[i].x; z.xx+=S[i].xx; z.n+=S[i].n; z.tries+=S[i].tries; z.sec+=S[i].sec; z.moved+=S[i].moved; } double m=z.x/z.n; std::printf("%-34s gain %+.4f +-%.4f   %ld tries, %.2f s, changed something in %.0f%%\n",i?ways[i-1].name:"choosing the plan v as usual",m,std::sqrt((z.xx/z.n-m*m)/z.n),z.tries/z.n,z.sec/z.n,100.*z.moved/z.n); }
}
