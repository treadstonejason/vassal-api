// The look-ahead: before every activation, every attack and every chance to play Manstein, the choices are
// tried out on copies of the game, played to the end by both sides' generals with other dice, and the one
// that wins most is taken. It never looks at what a player cannot see: the order of the cup, the chits and
// armies the other side has picked.
#pragma once
#include "judge.hpp"

struct Thinker {
    Thinker* rival=nullptr;                              // for tests: the other side thinks too
    Thinker* open=nullptr;                               // who thinks instead once Leningrad is open
    Thinker& fit(const General& g){ return open && leningradOpen(g)?*open:*this; }
    int side=Axis;
    Plan_ own{axisWeights,freshDials()};                 // how it expects to play on
    std::vector<Plan_> more;                             // other plans of its own, tried like the ideas
    std::vector<Plan_> foes{{sovietWeights,freshDials()}};   // the enemies it expects, in turn
    void (*onThread)()=nullptr;
    std::vector<Plan_> ideas;                            // ways to play an activation; the first is the usual one
    std::vector<std::string> names;
    const Judge* judge=nullptr;
    int ahead=2;                                         // whole turns played before the judge is asked
    // Ask the judge at the start of every turn on the way too and take the mean: a good way shows sooner and the luck of
    // the later turns counts less. Measured (estim.cpp): 16 such games choose as well as 64 that ask once, two turns on.
    bool along=false;
    // An idea tried for one activation, with the usual play after it, never shows what a push over several turns is worth:
    // the next chit calls the army back. 1: every idea is also tried as a course that is kept up; 2: only as such.
    int hold=0;
    std::function<std::uint64_t(int)> courseOf;          // for best(): what else tells two choices apart, beside the board
    // The enemies the Germans expect never raid by themselves, so an overstretched push looked free of risk. With this every
    // second one goes for the cities and HQs behind the front, or for the deep cut.
    bool raids=false;
    bool merge=false;                                    // ideas that led to the same moves in every game of a round go on as one
    int budget=600,threads=1;                            // games tried per decision
    std::uint64_t dice=1;
    std::vector<std::unique_ptr<General>> desks;
    double expected=0;                                   // the chance to win with the last choice
    long tried=0,lastTried=0;
    bool matched=true;                                   // the same luck for all choices, see Soldiers::luck
    double seconds=0;                                    // thinking time per decision; 0: `budget` games

    void prepare(){
        auto add=[&](const char* n,auto change){
            Plan_ p=own; change(p);
            for(auto& q:ideas){                          // what only concerns the other side is no new idea
                bool same=p.w==q.w;
                for(int i=0;i<DIALS && same;++i) same=p.d[i]==q.d[i] || !dialOf(side,i);
                if(same) return;
            }
            ideas.push_back(p); names.push_back(n);
        };
        ideas.clear(); names.clear();
        if(raids && side==Axis){
            const int n=foes.size(); std::vector<Plan_> out;
            for(int i=0;i<2*n;++i){
                Plan_ p=foes[i%n];
                if((i%n)%2!=i/n){
                    if((i%n)/2==0){ p.d[Cback]=10;p.d[Chunt]=8;p.d[Chpull]=4;p.d[Chrange]=14; }
                    else { p.d[Cdeep]=8;p.d[Cdpull]=5;p.d[Cdturn]=2; }
                }
                out.push_back(p);
            }
            foes=out; raids=false;                       // once, however often this is called
        }
        add("as usual",[](Plan_&){});
        add("careful",[](Plan_& p){p.w[Wthreshold]+=1.2f;p.w[Wzoc]+=.8f;});
        add("bold",[](Plan_& p){p.w[Wthreshold]-=.8f;p.w[Wobjective]*=1.3f;});
        add("no attack",[](Plan_& p){p.w[Wthreshold]=99;});
        add("one big attack",[](Plan_& p){p.w[Wtargets]=1;});
        add("many attacks",[](Plan_& p){p.w[Wtargets]=8;p.w[Wthreshold]-=.4f;});
        add("everybody to the nearest city",[](Plan_& p){p.d[Tmech]=p.d[Tfoot]=p.d[Smech]=p.d[Sfoot]=p.d[Rmech]=0;p.w[Wobjective]*=1.4f;});
        add("small group to Tallinn",[](Plan_& p){p.d[Tmech]=3;p.d[Tfoot]=1;p.d[Tnorth]=1;p.d[Tturn]=2;p.d[Tpull]=std::max(p.d[Tpull],4.f);p.d[Thq]=std::max(p.d[Thq],4.f);});
        add("strong group to Tallinn",[](Plan_& p){p.d[Tmech]=8;p.d[Tfoot]=5;p.d[Tnorth]=2;p.d[Tturn]=2;p.d[Tpull]=std::max(p.d[Tpull],4.f);p.d[Thq]=std::max(p.d[Thq],4.f);});
        add("everything to Tallinn",[](Plan_& p){p.d[Tmech]=14;p.d[Tfoot]=14;p.d[Tnorth]=0;p.d[Tturn]=2;p.d[Tpull]=5;p.d[Thq]=5;p.d[Tkeep]=1;});
        for(int k=0;k<3;++k) add(k==0?"main effort at Riga":k==1?"main effort in the middle":"main effort in the east",[k](Plan_& p){
            p.d[Smech]=10;p.d[Sfoot]=6;p.d[Spull]=std::max(p.d[Spull],4.f);p.d[Shq]=std::max(p.d[Shq],3.f);p.d[Suntil]=8;
            p.d[Sriga]=k==0?-15:15;p.d[Smid]=k==1?-15:15;p.d[Seast]=k==2?-15:15;});
        add("raid on a supply source",[](Plan_& p){p.d[Rmech]=3;p.d[Rturn]=3;p.d[Rpull]=6;});
        add("Leningrad",[](Plan_& p){p.d[Lmech]=10;p.d[Lpull]=5;});
        add("panzers to Leningrad",[](Plan_& p){p.d[Omech]=5;p.d[Ofoot]=1;p.d[Oturn]=4;p.d[Opull]=std::max(p.d[Opull],4.f);p.d[Ohq]=std::max(p.d[Ohq],4.f);});
        add("nobody to Leningrad",[](Plan_& p){p.d[Omech]=p.d[Ofoot]=0;});
        add("hold the line",[](Plan_& p){p.w[Wobjective]*=.3f;p.w[Wstay]=3;p.w[Wterrain]*=2;p.d[Tpull]*=.3f;});
        add("guard the railway",[](Plan_& p){p.w[Wrailguard]*=4;p.w[Wloccut]*=2;});
        add("stop the railways behind us",[](Plan_& p){p.d[Gturn]=3;p.d[Gmany]=5;p.d[Gleast]=3;p.d[Gpull]=std::max(p.d[Gpull],8.f);p.d[Gkaunas]=1;p.d[Gkturn]=3;});
        add("hold every city",[](Plan_& p){p.d[Gnkaunas]=p.d[Gnriga]=p.d[Gntallinn]=2;p.d[Gnear]=std::max(p.d[Gnear],7.f);p.d[Gpull]=std::max(p.d[Gpull],8.f);});
        add("everybody to the front",[](Plan_& p){p.d[Gmany]=p.d[Gkaunas]=p.d[Gnkaunas]=p.d[Gnriga]=p.d[Gntallinn]=0;});
        add("out of the pockets",[](Plan_& p){p.d[Pmech]=5;p.d[Pfoot]=4;p.d[Pturn]=2;p.d[Pnear]=5;});
        add("keep a closed line",[](Plan_& p){p.d[Lmany]=10;p.d[Lturn]=2;p.d[Lleast]=4;p.d[Gpull]=std::max(p.d[Gpull],6.f);});
        add("no line",[](Plan_& p){p.d[Lmany]=0;});
        add("a strong reserve",[](Plan_& p){p.d[Vmech]=3;p.d[Vfoot]=4;p.d[Vturn]=2;p.d[Vpull]=std::max(p.d[Vpull],4.f);p.d[Vrest]=0;});
        add("no reserve",[](Plan_& p){p.d[Vmech]=p.d[Vfoot]=0;});
        add("send worn units home",[](Plan_& p){p.d[Bwait]=std::max(p.d[Bwait],4.f);p.d[Bleast]=4;});
        add("stay together",[](Plan_& p){p.w[Wstack]*=3;p.w[Wleash]*=3;p.w[Whqcover]*=2;});
        add("stay in supply",[](Plan_& p){p.d[Ucome]=p.d[Qcome]=5;});
        add("loose reins",[](Plan_& p){p.w[Wleash]=0;p.d[Tleash]=0;p.w[Wattackleash]=10;});
        if(side==Soviet){
            add("hunt the HQs",[](Plan_& p){p.d[Chq]=10;p.d[Chunt]=8;p.d[Chpull]=4;p.d[Chrange]=14;});
            add("take the cities back",[](Plan_& p){p.d[Cback]=10;p.d[Chunt]=8;p.d[Chpull]=4;p.d[Chrange]=14;});
            add("cut them off",[](Plan_& p){p.d[Cdeep]=8;p.d[Cdpull]=5;p.d[Cdturn]=2;});
            add("everybody home",[](Plan_& p){p.w[Wobjective]=2.5f;p.d[Chunt]=p.d[Cdeep]=0;});
            add("a closed line",[](Plan_& p){p.d[Kmany]=14;p.d[Kturn]=1;p.d[Kleast]=3;p.d[Kpull]=std::max(p.d[Kpull],6.f);});
            add("no line and no garrisons",[](Plan_& p){p.d[Kmany]=p.d[Klen]=p.d[Kriga]=p.d[Ktall]=p.d[Kkaun]=0;});
            add("garrisons everywhere",[](Plan_& p){p.d[Klen]=5;p.d[Kriga]=p.d[Ktall]=p.d[Kkaun]=2;p.d[Knear]=std::max(p.d[Knear],12.f);p.d[Kpull]=std::max(p.d[Kpull],7.f);});
            add("Leningrad first",[](Plan_& p){p.d[Klen]=6;p.d[Knear]=30;p.d[Kenough]=12;});
            add("everybody to the front",[](Plan_& p){p.d[Kenough]=0;p.d[Kfront]=std::max(p.d[Kfront],3.f);p.d[Klen]=2;});
            add("nobody to the front",[](Plan_& p){p.d[Kenough]=40;});
            add("Tallinn",[](Plan_& p){p.d[Cgarr]=4;p.d[Cgturn]=1;p.d[Cgpull]=5;});
        }
        for(auto& p:more){ ideas.push_back(p); names.push_back("another plan"); }
        std::mt19937 r(5);                               // and small random changes of the usual way and of the other plans
        std::normal_distribution<float> gauss;
        while(ideas.size()<48){
            const size_t base=ideas.size()%(more.size()+1);
            Plan_ p=base?more[base-1]:own;
            for(int i=0;i<WEIGHTS;++i) if(i!=Wmanstein && i!=Wzhukov && i!=Wtargets && i!=Wleashrange && i!=Wattackleash) p.w[i]+=gauss(r)*std::max(.15f,.35f*std::abs(p.w[i]));
            for(int i=0;i<DIALS;++i) p.d[i]=std::clamp(p.d[i]+gauss(r)*dialInfo[i].scale*1.2f,dialInfo[i].low,dialInfo[i].high);
            p.w[Woos]=std::max(p.w[Woos],4.f);
            ideas.push_back(p); names.push_back("variation "+std::to_string(ideas.size()));
        }
    }
    // ---------------------------------------------------------------- what the other side hides
    void hide(General& g,std::mt19937& r) const {
        auto& t=g.turns;
        int other=3-side;
        std::vector<U> keep,could;
        int hidden=0;
        const bool open=onTable && t.size;                // the chit just drawn lies on the table for all to see
        const U drawn=open?t.cup[0]:0;
        for(U i=open;i<t.size;++i){
            U c=t.cup[i];
            bool theirs=c!=supply && ((c&1)?Soviet:Axis)==other;
            if(!theirs || c==reinforcement || c==10 || g.back[c]) keep.push_back(c); else ++hidden;
        }
        auto weight=[&](U c){int n=g.count(c); return n<0?.2:1.+n;};
        auto draw=[&](std::vector<U>& from){
            double all=0; for(U c:from) all+=weight(c);
            double x=r()/4294967296.0*all; size_t k=0;
            while(k+1<from.size() && (x-=weight(from[k]))>0) ++k;
            U c=from[k]; from.erase(from.begin()+k); return c;
        };
        if(other==Soviet){
            size_t have=g.armies.size();
            std::vector<U> shown,rest;
            for(U c:{13,15,17,19}) (g.met[c] || c==drawn?shown:rest).push_back(c);
            while(shown.size()<have && !rest.empty()) shown.push_back(draw(rest));
            g.armies=shown;
            if(hidden){
                for(U c:{5,7,9,11}) if(c<9 || (c==9 && t.turn>=2) || (c==11 && t.turn>=3)) could.push_back(c);
                could.insert(could.end(),shown.begin(),shown.end());
            }
        } else for(U c:{4,6,8}) could.push_back(c);
        std::erase_if(could,[&](U c){return g.gone[c] || c==drawn || std::find(keep.begin(),keep.end(),c)!=keep.end();});
        while(hidden-->0 && !could.empty()) keep.push_back(draw(could));
        std::sort(keep.begin(),keep.end());              // nothing of the real order is left
        std::shuffle(keep.begin(),keep.end(),r);
        if(open) keep.insert(keep.begin(),drawn);
        t.size=keep.size();
        std::copy(keep.begin(),keep.end(),t.cup);
        if(open){ U c=drawn; if(c!=supply) g.met[c]=true; }
    }
    // ---------------------------------------------------------------- compare choices
    // act(g, k): play choice k in the copy g. Halves the field again and again, the survivors get more games.
    static std::uint64_t boardKey(const General& g){      // everything the rest of an imagined game depends on, but the dice
        std::uint64_t h=1469598103934665603ull;
        auto mix=[&](std::uint64_t v){ h=(h^v)*0x100000001B3ull; h^=h>>29; };
        for(auto b:g.board) mix(b);
        for(int k=0;k<3;++k){ mix(77); for(auto i:g.g.queues[k]) mix(i); }
        for(auto a:g.armies) mix(a+1000);
        for(auto o:g.sourceOwner) mix(o);
        for(bool b:g.gone) mix(b); for(bool b:g.back) mix(b); for(bool b:g.met) mix(b);
        const auto& t=g.turns; mix(t.turn); mix(t.size); mix(t.total); mix(t.phase); mix(t.axis); mix(t.soviet); mix(t.drawn);
        for(U i=0;i<t.size;++i) mix(t.cup[i]);
        std::uint32_t c; std::memcpy(&c,&g.care,4); mix(c); mix(g.early);
        return h|1;
    }
    int best(const General& now,int choices,const std::function<void(General&,int)>& act){
        if(choices<=1) return 0;
        struct Tally { double sum=0; int n=0; std::uint64_t mark=0; };     // mark: which boards the idea led to
        std::vector<Tally> t(choices);
        std::vector<int> alive(choices);
        std::iota(alive.begin(),alive.end(),0);
        while(int(desks.size())<threads) desks.push_back(std::make_unique<General>(1));
        // Different ideas often lead to the same moves. The same board with the same dice plays on the same way: such a
        // game is not played again, its result is taken from the first one.
        std::unordered_map<std::uint64_t,double> known; std::mutex door; std::atomic<long> same{0};
        std::uint64_t base=dice++*1000003;
        int rounds=std::max(1,int(std::ceil(std::log2(choices/2.0)))),done=0;
        lastTried=0;
        for(int round=0;round<rounds;++round){
            int each=std::max(4,budget/rounds/int(alive.size()));
            std::atomic<int> next{0};
            int total=each*alive.size();
            if(seconds>0) total=4*alive.size();          // at least; then on until the time is up
            auto until=std::chrono::steady_clock::now()+std::chrono::duration<double>(seconds/rounds);
            std::atomic<int> last{0};
            std::mutex lock;
            auto work=[&](int who){
                if(onThread && threads>1) onThread();
                auto& g=*desks[who];
                std::vector<Tally> mine(choices);
                for(int k;(k=next++)<total || (seconds>0 && std::chrono::steady_clock::now()<until);){
                    for(int l=last;l<k+1 && !last.compare_exchange_weak(l,k+1););
                    int c=alive[k%alive.size()],m=done+k/alive.size();
                    std::mt19937 r(std::uint32_t(base+m*7919));
                    try {
                        g.copy(now);
                        g.rng=fresh(r()); g.luck=matched?r()|1u:0;
                        hide(g,r);
                        double sum=0; int asked=0; g.onTurn=nullptr;
                        g.use(side,own); g.use(3-side,foes[m%foes.size()]);
                        act(g,c);
                        std::uint64_t key=0;
                        if(matched){ key=boardKey(g)^(std::uint64_t(m)*0x9E3779B97F4A7C15ull); if(courseOf) key^=courseOf(c)*0xA0761D6478BD642Full; if(k<total) mine[c].mark+=key*0xD6E8FEB86659FD93ull; }
                        if(matched && g.turns.phase==Over) key=0;
                        if(key){
                            std::unique_lock l(door);
                            if(auto it=known.find(key);it!=known.end()){ const double x=it->second; l.unlock(); mine[c].sum+=x; ++mine[c].n; ++same; continue; }
                        }
                        if(along && judge) g.onTurn=[&](General& q){ if(int d=int(q.turns.turn)-int(now.turns.turn);d>=1 && d<ahead){ sum+=judge->worth(q); ++asked; } };
                        int vp=g.turns.phase==Over?g.score():g.finish(judge?now.turns.turn+ahead:99);
                        double x=vp<0?judge->worth(g):good(vp)+.004*vp;
                        g.onTurn=nullptr;
                        if(along && judge) x=(sum+(ahead-asked)*x)/ahead;
                        if(side!=Axis) x=-x;
                        mine[c].sum+=x; ++mine[c].n;
                        if(key){ std::lock_guard l(door); known.emplace(key,x); }
                    } catch(const std::exception&){}
                }
                std::lock_guard l(lock);
                for(int c=0;c<choices;++c){t[c].sum+=mine[c].sum;t[c].n+=mine[c].n;t[c].mark+=mine[c].mark;}
            };
            if(threads<=1) work(0);
            else { std::vector<std::jthread> h; for(int i=0;i<threads;++i) h.emplace_back(work,i); }
            tried+=last; lastTried+=last;
            done+=last/int(alive.size())+1;
            if(merge && matched){
                std::vector<int> kept;
                for(int c:alive) if(std::none_of(kept.begin(),kept.end(),[&](int k){return t[k].mark==t[c].mark;})) kept.push_back(c);
                alive=kept;
            }
            auto mean=[&](int c){return t[c].n?std::round(t[c].sum/t[c].n*1e7)/1e7:-1e9;};      // rounded: equal choices stay equal, whichever thread was first
            std::stable_sort(alive.begin(),alive.end(),[&](int a,int b){return mean(a)>mean(b);});
            expected=mean(alive[0]);
            if(round+1<rounds) alive.resize(std::min(alive.size(),std::max<size_t>(2,(alive.size()+1)/2)));
            if(alive.size()==1) break;
        }
        return alive[0];
    }
    // ---------------------------------------------------------------- the decisions
    struct Attack { Word target=offboard; List who; };
    // Every sensible attack from where the units stand: with everybody, with no more than the same column
    // needs, and with a column less; panzers are spared first.
    std::vector<Attack> attacksFrom(const General& g,const General::Fight& f) const {
        std::vector<Attack> out{{}};
        std::bitset<M> seen;
        for(auto lead:f.active) if(!f.used[lead] && g.pos(lead)!=offboard) around(g.pos(lead),[&](Word t,int){
            if(g.owner[t]!=3-side || !terrain[t].land || seen[t] || f.tried[t]) return;
            seen[t]=true;
            struct One { Word i; int s; };
            std::vector<One> a;
            for(auto i:f.active) if(!f.used[i] && g.pos(i)!=offboard && g.attack(i)>0) around(g.pos(i),[&](Word n,int e){
                if(n==t && !(side==Soviet && (e&Line))) a.push_back({i,g.attack(i)*((!f.opening && (e&(Major|Minor)))?1:2)});});
            int guard=g.fort[t];
            for(U i=0;i<N;++i) if(g.pos(i)==t && pieces[i].counts && !f.tired[i]) guard+=g.defense(i);
            auto col=[&](const std::vector<One>& x){int s=0;for(auto& o:x) s+=o.s;return columnOf(s,guard,terrain[t].shift);};
            int top=col(a);
            if(top<0) return;
            auto add=[&](const std::vector<One>& x){ Attack k{t,{}}; for(auto& o:x) k.who.push_back(o.i); std::sort(k.who.begin(),k.who.end()); for(auto& y:out) if(y.target==t && y.who==k.who) return; out.push_back(k); };
            add(a);
            std::stable_sort(a.begin(),a.end(),[&](auto& x,auto& y){return std::pair(pieces[x.i].hq?0:pieces[x.i].mech?1:2,x.s)<std::pair(pieces[y.i].hq?0:pieces[y.i].mech?1:2,y.s);});
            for(int want:{top,top-1,top-2}) if(want>=0){
                auto x=a;
                for(size_t k=0;k<x.size() && x.size()>1;){ auto y=x; y.erase(y.begin()+k); if(col(y)>=want) x=y; else ++k; }
                add(x);
            }
        });
        if(out.size()>40) out.resize(40);
        return out;
    }
    using Steps=General::Steps;
    // Plays copies of the game on many threads until the time is up (or `total` games): act(copy, dice, thread, number)
    // makes the choice, got(thread, number, value for our side) takes the result.
    void many(const General& now,long total,double time,const std::function<void(General&,std::mt19937&,int,long)>& act,const std::function<void(int,long,double)>& got){
        while(int(desks.size())<threads) desks.push_back(std::make_unique<General>(1));
        const std::uint64_t base=dice++*1000003;
        std::atomic<long> next{0};
        const auto until=std::chrono::steady_clock::now()+std::chrono::duration<double>(time);
        auto work=[&](int who){
            if(onThread && threads>1) onThread();
            auto& g=*desks[who];
            for(long k;(k=next++)<total || (time>0 && std::chrono::steady_clock::now()<until);){
                std::mt19937 r(std::uint32_t(base+k*7919));
                try {
                    g.copy(now); g.rng=fresh(r()); g.luck=matched?r()|1u:0; hide(g,r);
                    g.use(side,own); g.use(3-side,foes[k%foes.size()]);
                    act(g,r,who,k);
                    int vp=g.turns.phase==Over?g.score():g.finish(judge?now.turns.turn+ahead:99);
                    double x=vp<0?judge->worth(g):good(vp)+.004*vp;
                    got(who,k,side==Axis?x:-x);
                } catch(const std::exception&){}
            }
        };
        if(threads<=1) work(0);
        else { std::vector<std::jthread> h; for(int i=0;i<threads;++i) h.emplace_back(work,i); }
        tried+=next; lastTried+=next;
    }
    struct Other { Word who; std::vector<Word> to; };    // to[0]: where the plan sends it (or where it stands)
    static Steps stepsOf(const Steps& base,const std::vector<Other>& units,const std::vector<char>& pick){
        Steps out=base;
        for(size_t u=0;u<units.size();++u) if(pick[u]){
            Word h=units[u].to[pick[u]]; bool found=false;
            for(auto& s:out) if(s.first==units[u].who){s.second=h;found=true;}
            if(!found) out.push_back({units[u].who,h});
        }
        return out;
    }
    float share=0;                                     // of the time (or tries) that goes to the second look; 0: none
    int others=4;                                        // other places looked at for every unit
    float perGame=2.5f;                                  // units that go somewhere else in every game tried
    int lookAhead=1;                                     // turns the second look plays on: nearer means far less noise
    long changed=0,looked=0;
    // The second look. Every game sends a few units somewhere else; since all units are drawn independently, one game
    // says something about each of them. The changes that did well are then compared as a whole with the plan.
    Steps refine(const General& now,U code,const Plan_& plan,const Steps& base){
        std::vector<Other> units;
        auto board=std::make_unique<General>(1);
        auto& g=*board;
        General::Fight f;
        g.copy(now); g.use(3-side,foes[0]); g.use(side,plan);
        if(!g.follow(code,{},f)) return base;
        const List active=f.active;
        for(Word i:active){
            Steps rest; Word dest=now.pos(i);
            for(auto& s:base) if(s.first==i) dest=s.second; else rest.push_back(s);
            g.copy(now); g.use(3-side,foes[0]); g.use(side,plan);
            g.follow(code,rest,f);
            if(g.pos(i)==offboard) continue;
            g.maps(side,g.now); g.orders(side); g.railway(g.now);
            const Word start=g.pos(i);
            g.ways(i,start,g.speed(i));
            std::vector<std::pair<float,Word>> a,b;      // the best by the usual judgement; next to an enemy
            for(short x:g.reached){
                Word h=ground.land[x];
                if(h==dest || (h!=start && !g.room(h,side))) continue;
                float v=-g.value(i,h,g.now);
                a.push_back({v,h});
                if(!pieces[i].hq){ bool by=false; around(h,[&](Word n,int){by|=g.owner[n]==3-side;}); if(by) b.push_back({v,h}); }
            }
            std::sort(a.begin(),a.end()); std::sort(b.begin(),b.end());
            Other o{i,{dest}};
            auto add=[&](Word h){ if(std::find(o.to.begin(),o.to.end(),h)==o.to.end()) o.to.push_back(h); };
            for(size_t k=0;k<a.size() && int(o.to.size())<others;++k) add(a[k].second);
            if(dest!=start) add(start);
            for(size_t k=0;k<std::min<size_t>(1,b.size());++k) add(b[k].second);
            if(o.to.size()>1) units.push_back(o);
        }
        if(units.empty()) return base;
        ++looked;
        const size_t n=units.size(),most=size_t(others)+3;
        struct Sum { double x=0,xx=0; int n=0; };
        std::vector<std::vector<Sum>> sums(std::max(1,threads),std::vector<Sum>(n*most));
        std::vector<std::vector<char>> pick(std::max(1,threads),std::vector<char>(n));
        const double p=std::min(.5,double(perGame)/n);
        const double oldTime=seconds; const int oldBudget=budget,oldAhead=ahead;
        ahead=judge?std::min(ahead,lookAhead):ahead;
        auto run=[&](General& g_,const Steps& s){ General::Fight x; g_.use(side,plan); if(g_.follow(code,s,x)) g_.attacksOn(x); g_.actHQ=offboard; g_.use(side,own); };
        many(now,oldTime>0?long(8*n):long(oldBudget*.65),oldTime*.65,[&](General& g_,std::mt19937& r,int who,long){
            auto& c=pick[who];
            for(size_t u=0;u<n;++u){ c[u]=0; if(r()/4294967296.0<p) c[u]=1+r()%(units[u].to.size()-1); }
            run(g_,stepsOf(base,units,c));
        },[&](int who,long,double x){ for(size_t u=0;u<n;++u){ auto& s=sums[who][u*most+pick[who][u]]; s.x+=x; s.xx+=x*x; ++s.n; } });
        for(size_t t=1;t<sums.size();++t) for(size_t k=0;k<sums[0].size();++k){ sums[0][k].x+=sums[t][k].x; sums[0][k].xx+=sums[t][k].xx; sums[0][k].n+=sums[t][k].n; }
        struct Gain { double t; size_t u; char o; };
        std::vector<Gain> gains;
        for(size_t u=0;u<n;++u){
            auto& z=sums[0][u*most]; if(z.n<8) continue;
            Gain top{0,u,0};
            for(size_t o=1;o<units[u].to.size();++o){
                auto& s=sums[0][u*most+o]; if(s.n<4) continue;
                double m=s.x/s.n,m0=z.x/z.n,var=std::max(1e-6,z.xx/z.n-m0*m0),t=std::round(1e5*(m-m0)/std::sqrt(var*(1./s.n+1./z.n)))/1e5;   // rounded, as in best()
                if(t>top.t){top.t=t;top.o=char(o);}
            }
            if(top.o) gains.push_back(top);
        }
        std::sort(gains.begin(),gains.end(),[](auto& x,auto& y){return x.t!=y.t?x.t>y.t:x.u<y.u;});
        std::vector<Steps> options{base};
        std::vector<char> c(n);
        for(size_t k=0;k<gains.size() && k<6;++k){       // the best changes together, as many as deserve it
            if(gains[k].t<.5 && k) break;
            c[gains[k].u]=gains[k].o;
            options.push_back(stepsOf(base,units,c));
        }
        for(size_t k=1;k<gains.size() && k<3;++k){ std::vector<char> one(n); one[gains[k].u]=gains[k].o; options.push_back(stepsOf(base,units,one)); }
        if(options.size()<2){ ahead=oldAhead; return base; }
        seconds=oldTime*.35; budget=std::max(16,int(oldBudget*.35));
        int k=best(now,options.size(),[&](General& g_,int o){ run(g_,options[o]); });
        seconds=oldTime; budget=oldBudget; ahead=oldAhead;
        changed+=k>0;
        return options[k];
    }
    // A whole plan for an activation: the best idea, then the second look. `steps` are the moves in order.
    int chooseMoves(const General& now,U code,Steps& steps){
        const double oldTime=seconds; const int oldBudget=budget;
        seconds*=1-share; budget=std::max(48,int(budget*(1-share)));
        const long start=tried;
        int k=choosePlan(now,code);
        seconds=oldTime*share; budget=int(oldBudget*share);
        auto g=std::make_unique<General>(1); General::Fight f;
        g->copy(now); g->use(3-side,foes[0]); g->use(side,ideas[k]);
        steps.clear(); g->trail=&steps; g->movement(code,f); g->trail=nullptr;
        if(share>0){ auto better=refine(now,code,ideas[k],steps); if(better!=steps){steps=better; why+=" + second look";} lastTried=tried-start; }
        seconds=oldTime; budget=oldBudget;
        return k;
    }
    // ---- the Soviet's chits (6.2): which HQs, and which new army (18.1). `now` stands before the cup is filled.
    std::vector<std::vector<U>> chitSets(const General& g) const {
        const U turn=g.turns.turn; const size_t limit=limits[turn].soviet;
        std::vector<U> must; if(turn>=4) must.push_back(reinforcement);
        std::vector<U> can,dead;
        for(U c:g.sovietPool()) (g.count(c)>=0?can:dead).push_back(c);
        const size_t want=limit-std::min(limit,must.size());
        std::vector<std::vector<U>> out{g.picksOf(Soviet)};
        if(can.size()<=want) return out;                 // nothing to choose
        for(U m=0;m<(1u<<can.size());++m) if(size_t(std::popcount(m))==want){
            auto s=must; for(size_t k=0;k<can.size();++k) if(m>>k&1) s.push_back(can[k]);
            auto a=s,b=out[0]; std::sort(a.begin(),a.end()); std::sort(b.begin(),b.end());
            if(a!=b) out.push_back(s);
        }
        auto led=[&](const std::vector<U>& s){int n=0;for(U c:s) if(c!=reinforcement) n+=g.count(c);return n;};
        std::stable_sort(out.begin()+1,out.end(),[&](auto& a,auto& b){return led(a)>led(b);});
        if(out.size()>20) out.resize(20);
        return out;
    }
    static void fill(General& g,const std::vector<U>& soviet){          // the cup for this turn
        auto picks=g.picksOf(Axis);
        picks.insert(picks.end(),soviet.begin(),soviet.end());
        g.turns.begin(picks.data(),picks.size(),g.board[0],g.rng);
        g.note(Ready);
    }
    std::vector<U> chooseChits(const General& now){
        auto sets=chitSets(now);
        return sets[best(now,sets.size(),[&](General& g,int c){ fill(g,sets[c]); })];
    }
    U chooseArmy(const General& now){
        std::vector<U> left; for(U c:{13,15,17,19}) if(std::find(now.armies.begin(),now.armies.end(),c)==now.armies.end()) left.push_back(c);
        std::stable_sort(left.begin(),left.end(),[&](U a,U b){return (now.location(a)!=offboard)>(now.location(b)!=offboard);});
        return left.empty()?0:left[best(now,left.size(),[&](General& g,int c){ g.armies.push_back(left[c]); fill(g,g.picksOf(Soviet)); })];
    }
    Word chooseFort(const General& now,Word usual){      // in the middle of a supply check
        List sites=now.fortSites();
        if(sites.size()<2 || now.turns.turn>=last) return usual;
        auto it=std::find(sites.begin(),sites.end(),usual);
        if(it!=sites.end()) std::rotate(sites.begin(),it,it+1);
        return sites[best(now,sites.size(),[&](General& g,int c){ g.act(Build,0,sites[c]); })];
    }
    bool pickChits=false,pickForts=false;
    std::string why;
    int choosePlan(const General& now,U code){
        if(hold){
            const int n=ideas.size();
            std::vector<std::pair<int,bool>> ways;       // idea, kept up?
            for(int c=0;c<n;++c) if(hold==1 || c==0) ways.push_back({c,false});
            for(int c=1;c<n;++c) ways.push_back({c,true});
            courseOf=[&](int w){return ways[w].second?std::uint64_t(ways[w].first):0ull;};
            const int w=best(now,ways.size(),[&](General& g,int w){ g.use(side,ideas[ways[w].first]); g.command(code); if(!ways[w].second) g.use(side,own); });
            courseOf=nullptr;
            why=names[ways[w].first]+(ways[w].second?" (kept up)":"");
            return ways[w].first;
        }
        int k=best(now,ideas.size(),[&](General& g,int c){ g.use(side,ideas[c]); g.command(code); g.use(side,own); });
        why=names[k];
        return k;
    }
    Attack chooseAttack(const General& now,const General::Fight& f){
        auto options=attacksFrom(now,f);
        int k=best(now,options.size(),[&](General& g,int c){ auto x=f; if(options[c].target!=offboard){ g.oneAttack(x,options[c].target,options[c].who); g.attacksOn(x); } });
        return options[k];
    }
    // Where a reinforcement arrives: the best few places by the usual judgement are tried out.
    int chooseArrival(General& now,Word piece,const std::vector<int>& hexes){
        auto& f=now.now; auto& W=now.w[side];
        now.maps(side,f);
        if(side==Axis) now.railway(f);
        std::vector<std::pair<float,int>> a;
        now.arriving(side);
        for(int h:hexes){
            float s=-W[Wobjective]*f.objective[at(h)]-W[Wsupply]*(*f.supply)[at(h)]+now.arriveWorth(side,h);
            if(f.hasGuard) s+=W[Wrailguard]*now.guardValue(offboard,h,f);
            if(f.hasRiver) s+=now.riverValue(offboard,h,f);
            if(!f.hqs.empty()){ int d=999; for(auto& p:f.hqs) d=std::min(d,distance(p.second,h)); s+=W[Wreinfhq]*(d<=int(radius)?1:-.25f*(d-int(radius))); }
            a.push_back({-s,h});
        }
        std::sort(a.begin(),a.end());
        // Rear in depth: the best place for a guard of the railways behind the front is always among those tried, even
        // when being far from the goals keeps it out of the first eight; the look-ahead then decides.
        if(a.size()>8 && side==Axis && now.dial[Axis][Gdepth]>=1){
            auto rear=[&](size_t k){ return now.arriveWorth(side,Word(a[k].second)); };
            float inside=0; for(size_t k=0;k<8;++k) inside=std::max(inside,rear(k));
            size_t g=0; float top=inside;
            for(size_t k=8;k<a.size();++k) if(rear(k)>top){top=rear(k);g=k;}
            if(g) std::swap(a[7],a[g]);
        }
        if(a.size()>8) a.resize(8);
        auto& q=now.g.queues[side];
        auto it=std::find(q.begin(),q.end(),piece);
        require(it!=q.end() && !a.empty(),"this piece is not waiting");
        std::rotate(q.begin(),it,it+1);
        return a[best(now,a.size(),[&](General& g,int c){ g.act(Deploy,piece,a[c].second); })].second;
    }
    // 11.2: nobody, the first so many of those worth a thought, or one of them alone.
    std::vector<Word> chooseWithdrawals(General& now){
        now.use(side,own);
        auto a=now.toWithdraw(true);
        if(a.empty()) return {};
        std::vector<std::vector<Word>> options{{}};
        for(size_t k=1;k<=a.size();++k) options.emplace_back(a.begin(),a.begin()+k);
        for(size_t k=1;k<a.size();++k) options.push_back({a[k]});
        return options[best(now,options.size(),[&](General& g,int c){ for(Word i:options[c]) g.act(Withdraw,i); })];
    }
    bool onTable=false;
    bool chooseInterrupt(const General& now){
        struct Seen { bool& x; explicit Seen(bool& y):x(y){x=true;} ~Seen(){x=false;} } seen(onTable);
        return best(now,2,[&](General& g,int c){ if(c==0){ g.takeOver(side); g.eventOf(side==Axis?AxisInterrupt:SovietInterrupt); } else g.eventOf(g.turns.next(-1,-1,&g.rng)); })==0;
    }
    // ---------------------------------------------------------------- a whole activation on the real board
    void activate(General& g,U code){
        General::Fight f; Steps steps;
        int k=chooseMoves(g,code,steps);
        g.use(side,ideas[k]);
        if(!(share>0?g.follow(code,steps,f):g.movement(code,f))){g.use(side,own);return;}
        g.use(side,own);
        fight(g,f);
        g.actHQ=offboard;
    }
    void fight(General& g,General::Fight& f){
        for(;;){
            auto a=chooseAttack(g,f);
            if(a.target==offboard) return;
            g.oneAttack(f,a.target,a.who);
        }
    }
    int play(General& g){                                // one game with the look-ahead on this side
        g.use(side,own);
        General::Fight f;
        if(side==Axis){ g.openingFight(f); fight(g,f); } else g.opening();
        if(side==Soviet && pickForts) g.onFort=[this](General& x,Word usual){ return fit(x).chooseFort(x,usual); };
        for(int step=0;step<400;++step){
            int e; auto& t=g.turns;
            U held=side==Axis?t.axis:t.soviet;
            if(t.phase==Ready && side==Soviet && pickChits){
                auto& m=fit(g);
                const bool army=t.turn>=4 && t.turn<=7;
                g.openTurn(false);
                if(army) if(U c=m.chooseArmy(g)) g.armies.push_back(c);
                fill(g,m.chooseChits(g));
                continue;
            }
            if(t.phase==Draw && t.size && held && (t.cup[0]==supply || ((t.cup[0]&1)?Soviet:Axis)!=side)){
                if(fit(g).chooseInterrupt(g)){ g.takeOver(side); e=side==Axis?AxisInterrupt:SovietInterrupt; }
                else e=t.next(side==Axis?-1:axisAt,side==Axis?sovietAt:-1,&g.rng);
            } else if(e=g.lastChance();e<0) e=g.next();
            require(e>=0 && e!=NeedRandom,"scheduler error");
            if(e==Over) return g.score();
            g.note(e);
            U code=e==AxisInterrupt || e==AxisEnd?4:e==Draw?t.drawn:0;
            if(code>=4 && code!=10 && ((code&1)?Soviet:Axis)==side) fit(g).activate(g,code);
            else if(rival && code>=4 && code!=10) rival->activate(g,code);
            else g.eventOf(e);
            if(t.phase==Over) return g.score();
        }
        throw std::runtime_error("game failed to terminate");
    }
};
