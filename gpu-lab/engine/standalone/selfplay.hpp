// Independent Leningrad games. No recorded frames are read here.
struct Stats { int a,d,mp,ra,rd,rmp,reduced,opening,rank; };
struct Terrain { int name,land,source,shift,mech,foot,q,r; };
struct Flags { int edge[6]; };
struct Outcome { int own,loss,back,fort; };
#include "rules.inc"
static_assert(std::size(stats)==N && std::size(terrain)==M && std::size(crt)==66);
using List=std::vector<Word>;
using Field=std::array<int,M>;
constexpr int farAway=999;
enum Flag { Road=1,Rail=2,Line=4,Minor=8,Major=16 };
int distance(Word a,Word b){
    int x=terrain[a].q-terrain[b].q,y=terrain[a].r-terrain[b].r;
    return (std::abs(x)+std::abs(y)+std::abs(x+y))/2;
}
template<class F> void around(Word h,F fn){
    for(int i=0;i<6 && adj[h].ids[i]!=offboard;++i)
        fn(adj[h].ids[i],flags[h].edge[i]);
}
RandomState fresh(U seed){
    RandomState r{};
    r.index=624;r.mt[0]=seed;
    for(U i=1;i<624;++i) r.mt[i]=1812433253U*(r.mt[i-1]^(r.mt[i-1]>>30))+i;
    return r;
}
struct PlayerGame:Match {
    bool verbose,audit;
    int moves=0,fights=0,placed=0,checks=0;
    List towns,sources;
    std::array<unsigned char,M> sourceOwner{};
    Field owner{},stack{},fort{},zones{};
    std::vector<Word> scratch=std::vector<Word>(M);
    explicit PlayerGame(U seed,bool show,bool log):Match(fresh(seed)),verbose(show),audit(log){
        for(Word h=0;h<M;++h) if(cells[h].city!=offboard) towns.push_back(h);
        for(Word h=0;h<M;++h) if(terrain[h].source==Soviet){
            sources.push_back(h);
            sourceOwner[h]=Soviet;
        }
        refresh();
    }
    Word pos(U i) const {return board[1+3*i];}
    bool flipped(U i) const {return board[3+3*i];}
    int attack(U i) const {return flipped(i)?stats[i].ra:stats[i].a;}
    int defense(U i) const {return flipped(i)?stats[i].rd:stats[i].d;}
    int control(Word h) const {return cells[h].city==offboard?0:board[1+3*N+cells[h].city];}
    void refresh(){
        owner.fill(0);stack.fill(0);fort.fill(0);zones.fill(0);
        for(U i=0;i<N;++i){
            auto h=pos(i);
            if(h==offboard) continue;
            require(h<M && terrain[h].land,"off-map piece");
            if(kinds[i]==1) fort[h]=1+flipped(i);
            if(!pieces[i].counts) continue;
            owner[h]=pieces[i].side;
            ++stack[h];
            around(h,[&](Word n,int){zones[n]|=pieces[i].side;});
        }
        for(auto h:towns) if(fort[h]) zones[h]&=~Axis;
    }
    bool ez(Word h,int side) const {return zones[h]&(3-side);}
    bool room(Word h,int side) const {return owner[h]!=3-side && stack[h]<2;}
    int sourceControl(Word h) const {return control(h)?control(h):sourceOwner[h];}
    void act(Word op,Word id,Word h=offboard,List path={},char mode='X'){
        require(g.step({op,id,h},path),"invalid game action");
        if(op==Move || op==Deploy){
            auto side=pieces[id].side;
            if(terrain[h].source==Soviet) sourceOwner[h]=side;
            for(auto n:path) if(terrain[n].source==Soviet) sourceOwner[n]=side;
            if(side==Axis && cells[h].triggers) board[0]=1;
        }
        if(audit){
            std::cout<<"@ "<<mode<<" "<<op<<" "<<id<<" "<<h;
            for(auto x:path) std::cout<<" "<<x;
            std::cout<<"\n";
        }
        if(op!=Flip && op!=ClearMarker && op!=Order) refresh();
    }
    // mode 0 ordinary supply, 1 rail arrivals, 2 distance for retreats.
    Field trace(int side,int mode=0) const {
        Field d; d.fill(farAway);
        std::array<Word,M> queue;
        U end=0;
        auto open=[&](Word h){
            return (mode==1 || terrain[h].land) && !cells[h].water && owner[h]!=3-side &&
                   (!ez(h,side) || (mode!=1 && owner[h]==side));
        };
        for(Word h=0;h<M;++h) if(terrain[h].source==side && open(h)){
            queue[end++]=h; d[h]=0;
        }
        auto flood=[&](bool rail,int limit){
            for(U j=0;j<end;++j){
                Word h=queue[j];
                if(d[h]>=limit) continue;
                around(h,[&](Word n,int f){
                    if(d[n]!=farAway || (rail && !(f&Rail)) || (side==Soviet && (f&Line)) || !open(n)) return;
                    d[n]=rail?0:d[h]+1;
                    queue[end++]=n;
                });
            }
        };
        if(mode==1 || (!mode && side==Axis)) flood(true,farAway);
        if(mode!=1) flood(false,!mode && side==Axis?railRange:farAway);
        if(!mode) for(Word h=0;h<M;++h){
            if(d[h]!=farAway || !terrain[h].land || !ez(h,side) || owner[h]==3-side) continue;
            around(h,[&](Word n,int){if(d[n]<farAway-1) d[h]=farAway-1;});
        }
        return d;
    }
    int score() const {
        auto d=trace(Axis);
        int vp=0,bonus=0;
        for(auto h:towns) if(control(h)==Axis){
            vp+=d[h]<farAway?10:5;
        }
        for(auto h:sources) if(sourceControl(h)==Axis)
            bonus=std::max(bonus,d[h]<farAway?10:5);
        for(U i=0;i<N;++i){
            Word h=pos(i);
            if(kinds[i]==2 && h!=offboard && control(h)==Axis) vp+=d[h]<farAway?5:2;
            if(!pieces[i].counts || !pieces[i].mech) continue;
            if(pieces[i].side==Axis) vp+=h!=offboard && !flipped(i);
            else vp+=board[2+3*i]==Eliminated;
        }
        return vp+bonus;
    }
    void lose(const List& ids,int steps,bool check=false){
        for(auto i:ids) if(steps && pos(i)!=offboard && !flipped(i)){
            act(stats[i].reduced?Word(Flip):Word(check?SupplyRemove:Remove),i);
            --steps;
        }
        for(auto i:ids) if(steps && pos(i)!=offboard){act(check?SupplyRemove:Remove,i);--steps;}
    }
    void checkpoint(){
        if(!audit) return;
        std::cout<<"= ";
        for(auto x:board) std::cout<<x<<" ";
        std::cout<<"\n";
    }
    void supplyCheck(){
        if(audit) std::cout<<"$\n";
        ++checks;
        for(int side:{Soviet,Axis}){
            if(side==Axis && g.turn<supplyFrom) continue;
            auto d=trace(side);
            for(Word i=0;i<N;++i)
                if(pieces[i].counts && pieces[i].side==side && pos(i)!=offboard && d[pos(i)]==farAway)
                    lose({i},1,true);
        }
        if(g.turn<4) return;
        auto d=trace(Soviet);
        Word choice=offboard;
        int best=farAway;
        for(auto h:towns){
            if(control(h)!=Soviet || d[h]==farAway || fort[h]>=2) continue;
            int nearest=100;
            for(U i=0;i<N;++i) if(pieces[i].side==Axis && pieces[i].counts && pos(i)!=offboard)
                nearest=std::min(nearest,distance(pos(i),h));
            if(nearest<2) continue;
            int val=fort[h]?-1:nearest;
            if(val<best){best=val;choice=h;}
        }
        if(choice!=offboard) act(Build,0,choice);
        if(g.turn>=6) for(U i=0;i<N;++i) if(kinds[i]==2 && pos(i)!=offboard &&
            control(pos(i))==Soviet && d[pos(i)]<farAway){act(ClearMarker,0,pos(i));break;}
    }
    Word objective(Word start,int side) const {
        int best=farAway;
        Word target=start;
        for(auto h:towns){
            int cost=distance(start,h)+(control(h)==side?60:0);
            if(side==Soviet && control(h)==side){
                int threat=50;
                for(U i=0;i<N;++i) if(pieces[i].side==Axis && pos(i)!=offboard)
                    threat=std::min(threat,distance(h,pos(i)));
                cost=distance(start,h)+2*threat;
            }
            if(cost<best){best=cost;target=h;}
        }
        return target;
    }
    Field routes(Word i,Word start,int mp,bool roadOnly,bool midway=false) const {
        int side=pieces[i].side;
        Field dist; dist.fill(farAway);
        if(mp<=0 || (roadOnly && ez(start,side))) return dist;
        dist[start]=0;
        using Node=std::pair<int,Word>;
        std::priority_queue<Node,std::vector<Node>,std::greater<Node>> todo;
        todo.emplace(0,start);
        while(!todo.empty()){
            auto [spent,h]=todo.top();todo.pop();
            if(spent!=dist[h]) continue;
            around(h,[&](Word n,int f){
                if(!terrain[n].land || owner[n]==3-side || (side==Soviet && (f&Line))) return;
                int cost=1;
                if(roadOnly){
                    if(!(f&Road) || ez(n,side)) return;
                } else {
                    cost=pieces[i].mech?terrain[n].mech:terrain[n].foot;
                    if(cost==255) return;
                    if(f&Road) cost=1;
                    if(!(f&(Road|Rail))){
                        if(f&Minor) cost+=minorMP;
                        if(f&Major){
                            if(h!=start || ez(h,side) || ez(n,side)) return;
                            cost=mp;
                        }
                    }
                    cost+=zocMP*(ez(h,side)+ez(n,side));
                }
                int next=spent+cost;
                if(next>mp || next>=dist[n]) return;
                dist[n]=next;todo.emplace(next,n);
            });
        }
        if(midway && !roadOnly) around(start,[&](Word n,int f){
            if((f&Major) && !(f&(Road|Rail))) dist[n]=farAway;
        });
        return dist;
    }
    List passedCities(Word i,Word start,Word dest,int mp,const Field& normal,const Field& roads){
        int side=pieces[i].side;
        List spots,path,best;
        auto via=[&](Word h){return distance(start,h)+distance(h,dest);};
        for(auto h:towns)
            if(h!=start && h!=dest && control(h)!=side && owner[h]!=3-side && via(h)<=2*mp)
                spots.push_back(h);
        if(spots.empty()) return {};
        std::sort(spots.begin(),spots.end(),[&](Word a,Word b){
            return via(a)!=via(b)?via(a)<via(b):a<b;
        });
        if(spots.size()>4) spots.resize(4);
        auto visit=[&](auto&& self,const Field& d,int left,bool road)->void{
            if(d[dest]<=left && path.size()>best.size()) best=path;
            for(auto h:spots){
                if(d[h]>=left || std::find(path.begin(),path.end(),h)!=path.end()) continue;
                path.push_back(h);
                self(self,routes(i,h,left-d[h],road,true),left-d[h],road);
                path.pop_back();
            }
        };
        visit(visit,normal,mp,false);
        visit(visit,roads,2*mp,true);
        return best;
    }
    void moveUnit(Word i,Word hq){
        Word start=pos(i),best=start;
        int side=pieces[i].side,mp=flipped(i)?stats[i].rmp:stats[i].mp;
        auto target=objective(start,side);
        auto normal=routes(i,start,mp,false),roads=routes(i,start,2*mp,true);
        int value=-100000;
        for(Word h=0;h<M;++h){
            int spent=std::min(normal[h],(roads[h]+1)/2);
            if(h!=start && (spent>mp || !room(h,side))) continue;
            int s=-20*distance(h,target)-spent;
            if(control(h)) s+=control(h)==side?12:80;
            if(i!=hq && !reach.contains(pos(hq),h)) s-=18;
            if(ez(h,side)) s+=i==hq?-26:4;
            if(s>value){best=h;value=s;}
        }
        if(best==start) return;
        act(Move,i,best,passedCities(i,start,best,mp,normal,roads),'M');++moves;
    }
    void retreat(Word i,int steps){
        int side=pieces[i].side;
        auto d=trace(side,2);
        Word start=pos(i);
        List path,best;
        std::tuple<int,int,int> key{farAway,1,farAway};
        auto legal=[&](Word n,int f,size_t depth){
            return n!=start && terrain[n].land && owner[n]!=3-side &&
                !(side==Soviet && (f&Line)) && !(depth && (f&Major) && !(f&(Road|Rail)));
        };
        auto consider=[&](const List& route,int losses){
            auto candidate=std::tuple(losses,int(route.size())>steps?1:0,d[route.back()]);
            if(candidate<key){key=candidate;best=route;}
        };
        // Extend a full endpoint by least loss, length and lexical hex path.
        // Hex IDs have the same ordering as the original four-digit names.
        auto extend=[&](int lost){
            using Entry=std::tuple<int,size_t,List>;
            std::priority_queue<Entry,std::vector<Entry>,std::greater<Entry>> heap;
            std::array<bool,M> seen{};
            for(auto h:path) seen[h]=true;
            heap.emplace(lost,path.size(),path);
            while(!heap.empty()){
                auto [loss,len,route]=heap.top(); heap.pop();
                Word end=route.back();
                if(room(end,side)){consider(route,loss);continue;}
                if(seen[end] && len>path.size()) continue;
                seen[end]=true;
                around(end,[&](Word n,int f){
                    if(seen[n] || !legal(n,f,len) || std::find(route.begin(),route.end(),n)!=route.end()) return;
                    auto next=route;next.push_back(n);
                    heap.emplace(loss+ez(n,side),len+1,std::move(next));
                });
            }
        };
        auto visit=[&](auto&& self,Word cur,int lost)->void{
            if(int(path.size())==steps){
                if(room(cur,side)) consider(path,lost);
                else extend(lost);
                return;
            }
            around(cur,[&](Word n,int f){
                if(!legal(n,f,path.size()) || std::find(path.begin(),path.end(),n)!=path.end()) return;
                path.push_back(n);
                self(self,n,lost+ez(n,side));
                path.pop_back();
            });
        };
        visit(visit,start,0);
        if(best.empty()){act(Remove,i);return;}
        lose({i},std::get<0>(key));
        if(pos(i)!=offboard){
            Word end=best.back();best.pop_back();
            act(Move,i,end,best,'R');
        }
    }
    void battle(const List& active,int side,bool opening){
        std::array<bool,N> used{},escaped{};
        std::array<bool,M> tried{};
        for(auto lead:active){
            if(used[lead] || pos(lead)==offboard) continue;
            Word target=offboard;
            List attackers,defenders;
            int column=-1;
            around(pos(lead),[&](Word h,int flagsHere){
                if(owner[h]!=3-side || tried[h] || !terrain[h].land || (side==Soviet && (flagsHere&Line))) return;
                List a,b;
                int strength=0,guard=fort[h];
                for(auto i:active) if(!used[i] && pos(i)!=offboard && attack(i)>0)
                    around(pos(i),[&](Word n,int f){
                        if(n!=h || (side==Soviet && (f&Line))) return;
                        a.push_back(i);
                        strength+=attack(i)*((!opening && (f&(Major|Minor)))?1:2);
                    });
                for(Word i=0;i<N;++i) if(pos(i)==h && pieces[i].counts){
                    b.push_back(i);
                    if(!escaped[i]) guard+=defense(i);
                }
                if(a.empty() || strength<2*guard) return;
                int col=guard==0?10:strength<3*guard?0:strength<4*guard?1:std::min(10,strength/(2*guard));
                col-=terrain[h].shift;
                if(col>column){column=col;target=h;attackers=a;defenders=b;}
            });
            if(column<0) continue;
            tried[target]=true;
            for(auto i:attackers) used[i]=true;
            ++fights;
            auto die=rng.below(6,nullptr);
            const auto& result=crt[11*die+column];
            if(audit){
                std::cout<<"! "<<target<<" "<<die+1<<" "<<column<<" "<<opening;
                for(auto i:attackers) std::cout<<" "<<i;
                std::cout<<"\n";
            }
            int losses=fort[target]?result.fort:result.loss;
            int back=fort[target]?0:result.back;
            if(losses && fort[target]){act(Absorb,0,target);--losses;}
            lose(defenders,losses);
            if(back) for(auto i:defenders) if(pos(i)!=offboard){retreat(i,back);escaped[i]=true;}
            lose(attackers,result.own);
            checkpoint();
            if(!stack[target]) for(auto i:attackers) if(pos(i)!=offboard && room(target,side)){
                act(Move,i,target,{},'V');
                break;
            }
        }
    }
    void activate(U code){
        if(audit) std::cout<<"# "<<code<<"\n";
        Word hq=offboard;
        for(Word i=0;i<N;++i) if(hqCodes[i]==code && pos(i)!=offboard){hq=i;break;}
        if(hq==offboard) return;
        int side=pieces[hq].side,mechs=0;
        List active{hq};
        for(Word i=0;i<N;++i) if(pieces[i].counts && !pieces[i].hq && pieces[i].side==side &&
            pos(i)!=offboard && reach.contains(pos(hq),pos(i))){
            if(side==Axis && pieces[i].mech && ++mechs>maxMech) continue;
            active.push_back(i);
        }
        for(auto i:active) moveUnit(i,hq);
        battle(active,side,false);
    }
    void reinforce(int side){
        if(audit) std::cout<<"D "<<side<<"\n";
        auto& q=g.queues[side];
        U due=side==Axis?allowance[g.turn].axis:allowance[g.turn].soviet;
        std::array<bool,N> priority{};
        for(size_t j=0;j<std::size(track);j+=2) if(track[j]==g.turn &&
            std::find(q.begin(),q.end(),track[j+1])!=q.end()){
            ++due;priority[track[j+1]]=true;
        }
        if(side==Soviet) for(auto i:q) if(pieces[i].hq &&
            std::find(armies.begin(),armies.end(),hqCodes[i])!=armies.end()){priority[i]=true;break;}
        std::sort(q.begin(),q.end(),[&](Word a,Word b){
            if(priority[a]!=priority[b]) return priority[a]>priority[b];
            int x=attack(a)+defense(a),y=attack(b)+defense(b);
            return x!=y?x>y:stats[a].rank<stats[b].rank;
        });
        if(!due || q.empty()) return;
        auto rail=trace(side,1);
        List choices;
        for(Word h=0;h<M;++h) if(rail[h]!=farAway && terrain[h].land) choices.push_back(h);
        for(U k=0;k<due && !q.empty();++k){
            int best=farAway;
            Word dest=offboard;
            for(Word h:choices) if(room(h,side)){
                int val=farAway;
                for(auto c:towns) if(control(c)!=side) val=std::min(val,3*distance(c,h));
                if(side==Soviet){
                    val=100;
                    for(U i=0;i<N;++i) if(pieces[i].side==Axis && pos(i)!=offboard)
                        val=std::min(val,3*distance(h,pos(i)));
                }
                val+=stack[h];
                if(val<best || dest==offboard){dest=h;best=val;}
            }
            if(dest==offboard) break;
            act(Deploy,q.front(),dest);++placed;
        }
    }
    int play(){
        List opening;
        for(Word i=0;i<N;++i) if(stats[i].opening && pos(i)!=offboard) opening.push_back(i);
        if(audit) std::cout<<"# 0\n";
        battle(opening,Axis,true);
        for(int step=0;step<400;++step){
            int event=next();
            require(event>=0 && event!=NeedRandom,"scheduler error");
            if(audit){
                std::cout<<"E "<<event<<" "<<turns.turn<<" "<<turns.drawn<<" "<<turns.axis<<" "<<turns.soviet;
                for(U j=0;j<turns.size;++j) std::cout<<" "<<turns.cup[j];
                std::cout<<"\n";
            }
            if(event==Ready){
                if(audit) std::cout<<"T "<<g.turn<<"\n";
            } else if(event==AxisInterrupt || event==AxisEnd) activate(4);
            else if(event==SovietInterrupt || event==SovietEnd) reinforce(Soviet);
            else if(event==Draw){
                auto code=turns.drawn;
                if(code==supply){supplyCheck();checkpoint();}
                else if(code==reinforcement || code==10) reinforce(code==10?Axis:Soviet);
                else activate(code);
            }
            if(audit) checkpoint();
            require(map.valid(board,scratch),"illegal stack or terrain");
            if(event==Advance || event==Over){
                int vp=score();
                if(audit) std::cout<<"S "<<g.turn<<" "<<vp<<"\n";
                if(verbose) std::cout<<"Turn "<<g.turn<<"   Axis VP "<<vp<<"   Moves "<<moves
                    <<"   Combats "<<fights<<"   Arrivals placed "<<placed<<"\n";
                if(event==Over){
                    require(g.turn==last && checks==int(last),"incomplete game");
                    if(verbose) std::cout<<"Winner: "<<(vp>=goal?"Axis":"Soviet")<<"   Axis target "<<goal<<" VP\n";
                    return vp;
                }
            }
        }
        throw std::runtime_error("game failed to terminate");
    }
};
void independent(U seed,bool audit=false){
    std::cout<<"Independent game   seed "<<seed<<"   basic policies\n";
    PlayerGame game(seed,!audit,audit);
    game.play();
    std::cout<<"Final checksum "<<game.digest()<<"\n";
}

// Jobs share read-only scenario data. Each seed owns its board and RNG.
void games(U start,U runs,U workers){
    require(runs && runs<=1000000 && workers && workers<=64 && workers<=runs &&
            start<=UINT32_MAX-(runs-1),"invalid seed range, count or threads");
    struct Result {int vp; Hash hash;};
    std::vector<Result> results(runs);
    std::vector<std::exception_ptr> errors(workers);
    auto begin=std::chrono::steady_clock::now();
    {
        std::vector<std::jthread> pool;
        for(U w=0;w<workers;++w) pool.emplace_back([&,w]{
            try {
                for(U i=w;i<runs;i+=workers){
                    PlayerGame game(start+i,false,false);
                    int vp=game.play();
                    results[i]={vp,game.digest()};
                }
            } catch(...){ errors[w]=std::current_exception(); }
        });
    }
    for(auto e:errors) if(e) std::rethrow_exception(e);
    double seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-begin).count();
    Hash hash=0;
    U wins=0,total=0;
    for(auto result:results){
        hash=hash*1099511628211ULL+result.hash;
        wins+=result.vp>=goal;
        total+=result.vp;
    }
    std::cout<<runs<<" independent games, "<<workers<<" threads, "<<seconds<<" s, "
             <<60*runs/seconds<<" games/min\nAxis wins "<<wins<<"   Soviet wins "<<runs-wins
             <<"   Mean Axis VP "<<double(total)/runs<<"   Checksum "<<hash<<"\n";
}
