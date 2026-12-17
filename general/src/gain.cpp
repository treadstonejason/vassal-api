// What is a way of deciding worth? Takes positions from games, lets the old and the new way decide, and plays both
// decisions to the end of the game many times with the same dice.
//   gain <side 1|2> <look|think|chits|army|fort> <positions> <tries> <games to the end> <own plan> <judge|-> <enemy plans ...>
//   look: the second look (SHARE of the tries, default .5) against the plan alone   think: twice the tries against the usual
#include "think.hpp"
}
using namespace ava;
int main(int argc,char** argv) try {
    if(argc<9){ std::puts("gain <side> <look|think|chits|army|fort> <positions> <tries> <games> <own> <judge|-> <enemies...>"); return 1; }
    const int side=std::atoi(argv[1]); const std::string kind=argv[2];
    const int want=std::atoi(argv[3]),tries=std::atoi(argv[4]),games=std::atoi(argv[5]);
    const Plan_ own=loadPlan(argv[6]); Judge judge; if(std::string(argv[7])!="-") judge.load(argv[7]);
    std::vector<Plan_> foes; for(int i=8;i<argc;++i) foes.push_back(std::string(argv[i])=="-"?Plan_{side==Axis?sovietWeights:axisWeights,freshDials()}:loadPlan(argv[i]));
    auto env=[](const char* n,double d){ auto* e=std::getenv(n); return e?std::atof(e):d; };
    const int threads=int(env("THREADS",11)); const float share=float(env("SHARE",.5));
    const int others=int(env("OTHERS",4)); const float per=float(env("PER",2.5)); const int ahead=int(env("AHEAD",2));
    std::atomic<int> next{0}; std::mutex lock;
    double sum=0,sq=0,won=0,vps=0,base=0,spread[2][3]{},differ[2][3]{}; int n=0,same=0;
    auto t0=std::chrono::steady_clock::now();
    std::vector<std::jthread> hands;
    for(int t=0;t<threads;++t) hands.emplace_back([&]{
        auto pos=std::make_unique<General>(1),g=std::make_unique<General>(1);
        for(int job;(job=next++)<want;) try {
            std::mt19937 r(9000+job);
            // a position: some own decision of an ordinary game
            U code=0; bool have=false; Word usual=offboard;
            for(int attempt=0;!have && attempt<40;++attempt){
                auto p=std::make_unique<General>(U(810000000+job*50+attempt));
                p->use(side,own); p->use(3-side,foes[r()%foes.size()]);
                int skip=kind=="chits"?r()%6:kind=="army"?r()%4:kind=="fort"?r()%5:r()%26;
                if(kind=="fort") p->onFort=[&](General& x,Word u){ if(!have && x.turns.turn<last && x.fortSites().size()>1 && skip--<=0){ pos->copy(x); usual=u; have=true; } return u; };
                p->opening();
                for(int step=0;step<400 && !have;++step){
                    auto& q=p->turns;
                    if((kind=="chits" || kind=="army") && q.phase==Ready && q.turn>=4){
                        p->openTurn(false);
                        const bool army=q.turn<=7;
                        if(kind=="army" && army && skip--<=0){ pos->copy(*p); have=true; break; }
                        if(army){ U c=0; for(U x:{13,15,17,19}) if(std::find(p->armies.begin(),p->armies.end(),x)==p->armies.end()){ if(!c) c=x; if(p->location(x)!=offboard){c=x;break;} } if(c) p->armies.push_back(c); }
                        Thinker probe; probe.side=side;
                        if(kind=="chits" && skip--<=0 && probe.chitSets(*p).size()>1){ pos->copy(*p); have=true; break; }
                        Thinker::fill(*p,p->picksOf(Soviet));
                        continue;
                    }
                    int e=p->next(); if(e==Over) break;
                    p->note(e);
                    U c=e==AxisInterrupt || e==AxisEnd?4:e==Draw?q.drawn:0;
                    if((kind=="look" || kind=="think" || kind=="near" || kind=="noise") && c>=4 && c!=10 && ((c&1)?Soviet:Axis)==side && p->count(c)>0 && skip--<=0){ pos->copy(*p); code=c; have=true; break; }
                    p->eventOf(e);
                    if(q.phase==Over) break;
                }
            }
            if(!have) continue;
            Thinker mind; mind.side=side; mind.own=own; mind.foes=foes; mind.budget=tries; mind.threads=1; mind.ahead=ahead; mind.judge=judge.ready()?&judge:nullptr; mind.dice=job*1000ull+7; mind.others=others; mind.perGame=per; mind.prepare();
            std::function<void(General&)> a,b; bool equal=false;
            auto steps=[&](Thinker::Steps s,Plan_ plan){ return [&own,s,plan,code,side](General& x){ General::Fight f; x.use(side,plan); if(x.follow(code,s,f)) x.attacksOn(f); x.actHQ=offboard; x.use(side,own); }; };
            if(kind=="noise"){} else if(kind=="look"){
                Thinker::Steps one,two; mind.share=0; int k=mind.chooseMoves(*pos,code,one); a=steps(one,mind.ideas[k]);
                mind.share=share; mind.dice=job*1000ull+7; int m=mind.chooseMoves(*pos,code,two); b=steps(two,mind.ideas[m]); equal=one==two && k==m;
            } else if(kind=="near"){                     // the plan chosen by games that stop at the next turn
                Thinker::Steps one,two; mind.share=0; mind.ahead=2; int k=mind.chooseMoves(*pos,code,one); a=steps(one,mind.ideas[k]);
                mind.ahead=1; mind.dice=job*1000ull+7; int m=mind.chooseMoves(*pos,code,two); b=steps(two,mind.ideas[m]); equal=one==two && k==m;
            } else if(kind=="think"){
                Thinker::Steps one,two; mind.share=0; int k=mind.chooseMoves(*pos,code,one); a=steps(one,mind.ideas[k]);
                mind.budget*=2; mind.dice=job*1000ull+500; int m=mind.chooseMoves(*pos,code,two); b=steps(two,mind.ideas[m]); equal=one==two && k==m;
            } else if(kind=="chits"){
                auto u=pos->picksOf(Soviet),v=mind.chooseChits(*pos); equal=u==v;
                a=[u](General& x){Thinker::fill(x,u);}; b=[v](General& x){Thinker::fill(x,v);};
            } else if(kind=="army"){
                U u=0; for(U x:{13,15,17,19}) if(std::find(pos->armies.begin(),pos->armies.end(),x)==pos->armies.end()){ if(!u) u=x; if(pos->location(x)!=offboard){u=x;break;} }
                U v=mind.chooseArmy(*pos); equal=u==v;
                auto with=[](U c){ return [c](General& x){ x.armies.push_back(c); Thinker::fill(x,x.picksOf(Soviet)); }; }; a=with(u); b=with(v);
            } else { Word u=usual,v=mind.chooseFort(*pos,usual); equal=u==v; a=[u](General& x){x.act(Build,0,u);}; b=[v](General& x){x.act(Build,0,v);}; }
            if(kind=="noise"){                           // how much of the spread do two choices share?
                Thinker::Steps one; mind.share=0; mind.chooseMoves(*pos,code,one); if(one.empty()) continue;
                for(int sync=0;sync<2;++sync) for(int far=0;far<3;++far){
                    double s0=0,s1=0,q0=0,q1=0,qq=0; int m=0;
                    auto two=one; two.erase(two.begin()+r()%two.size());      // one unit stays where it is
                    auto A=steps(one,own),B=steps(two,own);
                    for(int k=0;k<games;++k){ double x[2];
                        for(int s=0;s<2;++s){ std::mt19937 q(std::uint32_t(55000000+job*100003+k)); g->copy(*pos); g->rng=fresh(q()); g->luck=sync?q()|1u:0; mind.hide(*g,q); g->use(side,own); g->use(3-side,foes[k%foes.size()]); (s?B:A)(*g);
                            int vp=g->turns.phase==Over?g->score():g->finish(pos->turns.turn+far); x[s]=vp<0?judge.worth(*g):good(vp)+.004*vp; }
                        s0+=x[0]; s1+=x[1]; q0+=x[0]*x[0]; q1+=x[1]*x[1]; qq+=(x[0]-x[1])*(x[0]-x[1]); ++m; }
                    double v=(q0/m-s0/m*s0/m+q1/m-s1/m*s1/m)/2,dv=qq/m-std::pow((s0-s1)/m,2);
                    std::lock_guard l(lock); spread[sync][far]+=v; differ[sync][far]+=dv; if(!sync && !far) ++n;
                }
                continue;
            }
            double d[2]{},w[2]{},pt[2]{};
            if(!equal) for(int k=0;k<games;++k) for(int s=0;s<2;++s){
                std::mt19937 q(std::uint32_t(77000000+job*100003+k));
                g->copy(*pos); g->rng=fresh(q()); mind.hide(*g,q);
                g->use(side,own); g->use(3-side,foes[k%foes.size()]);
                (s?b:a)(*g);
                int vp=g->turns.phase==Over?g->score():g->finish(99);
                d[s]+=good(vp)/games; w[s]+=double(vp>=goal)/games; pt[s]+=double(vp)/games;
            }
            const double sign=side==Axis?1:-1,x=sign*(d[1]-d[0]);
            std::lock_guard l(lock);
            ++n; same+=equal; sum+=x; sq+=x*x; won+=sign*(w[1]-w[0]); vps+=sign*(pt[1]-pt[0]); base+=d[0];
        } catch(const std::exception& e){ std::lock_guard l(lock); static int said=0; if(said++<4) std::printf("position %d: %s\n",job,e.what()); }
    });
    hands.clear();
    if(kind=="noise"){ for(int s=0;s<2;++s) for(int f=0;f<3;++f) std::printf("%s dice, until %d turns ahead: spread of one game %.3f, of the difference of two %.3f (independent dice would give %.3f)\n",s?"matched":"old    ",f,std::sqrt(spread[s][f]/n),std::sqrt(differ[s][f]/n),std::sqrt(2*spread[s][f]/n)); return 0; }
    const double m=sum/n;
    std::printf("%s side %d, %d tries, %d positions (%d the same): chance %+.4f +-%.4f, wins %+.2f%%, points %+.3f per decision | %.0f s\n",kind.c_str(),side,tries,n,same,m,std::sqrt(std::max(0.,sq/n-m*m)/n),100*won/n,vps/n,std::chrono::duration<double>(std::chrono::steady_clock::now()-t0).count());
} catch(const std::exception& e){ std::printf("STOPPED %s\n",e.what()); return 1; }
