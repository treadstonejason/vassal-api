// The doors Python uses: play a batch of games, hand over the lessons, write one game out.
#include "learner.hpp"
struct Batch { std::vector<Data> parts; std::string text; };
} // namespace ava (opened in core.hpp)

using namespace ava;
#define API extern "C" __declspec(dllexport)
static std::string lastError;
API void shape(int* out){
    int v[]={F,D,K,H1,H2,H3,H4,int(TOK),int(tokens),int(M),int(Net::size()),int(N),goal};
    std::copy(std::begin(v),std::end(v),out);
}
API const char* problem(){ return lastError.c_str(); }
// weights: the networks in play. axis/soviet: which of them plays each game (-1 = the simple player).
// record: 1 = learn from the Axis side of this game, 2 = from the Soviet side, 3 = both.
API Batch* play(const float* const* weights,int nNets,const int* axis,const int* soviet,const std::uint8_t* record,
                int games,int threads,unsigned seed,const float* c,int* vps,long long* decisions){
    std::vector<Net> nets;
    for(int i=0;i<nNets;++i) nets.emplace_back(weights[i]);
    auto b=std::make_unique<Batch>();
    b->parts.resize(threads);
    std::atomic<int> next{0};
    std::atomic<long long> total{0};
    std::vector<std::exception_ptr> errors(threads);
    Config cfg{c[0],c[1],c[2],c[3],c[4]};
    {
        std::vector<std::jthread> pool;
        for(int w=0;w<threads;++w) pool.emplace_back([&,w]{
            try {
                for(int i;(i=next++)<games;){
                    auto game=std::make_unique<LearnGame>(seed+i,axis[i]<0?nullptr:&nets[axis[i]],soviet[i]<0?nullptr:&nets[soviet[i]],
                                                          record[i]&1,record[i]&2,cfg,&b->parts[w]);
                    vps[i]=game->playOut();
                    total+=game->decisions;
                }
            } catch(...){ errors[w]=std::current_exception(); }
        });
    }
    *decisions=total;
    for(auto& e:errors) if(e){
        try { std::rethrow_exception(e); } catch(const std::exception& x){ lastError=x.what(); }
        return nullptr;
    }
    return b.release();
}
API void sizes(Batch* b,long long* out){
    out[0]=out[1]=0;
    for(auto& p:b->parts){out[0]+=p.side.size();out[1]+=p.optHex.size();}
}
API void collect(Batch* b,Byte* dense,Word* token,std::uint8_t* side,std::uint8_t* kind,Word* count,Word* chosen,
                 float* logp,float* adv,float* ret,Byte* optF,Word* optHex){
    auto put=[](auto*& to,auto& v){std::copy(v.begin(),v.end(),to);to+=v.size();};
    for(auto& p:b->parts){
        put(dense,p.dense); put(token,p.token); put(side,p.side); put(kind,p.kind); put(count,p.count); put(chosen,p.chosen);
        put(logp,p.logp); put(adv,p.adv); put(ret,p.ret); put(optF,p.optF); put(optHex,p.optHex);
    }
}
API void drop(Batch* b){ delete b; }
// One game written out move by move, for the check against the Python rules.
API Batch* story(const float* a,const float* s,unsigned seed,const float* c){
    auto* b=new Batch;
    std::ostringstream text;
    try {
        std::unique_ptr<Net> na,ns;
        if(a) na=std::make_unique<Net>(a);
        if(s) ns=std::make_unique<Net>(s);
        auto game=std::make_unique<LearnGame>(seed,na.get(),ns.get(),false,false,Config{c[0],c[1],c[2],c[3],c[4]},nullptr,true);
        game->out=&text;
        game->playOut();
    } catch(const std::exception& x){ text<<"ERROR "<<x.what()<<"\n"; }
    b->text=text.str();
    return b;
}
API const char* words(Batch* b){ return b->text.c_str(); }

// ---- a seat at someone else's table: the board comes from outside and the answer goes back as text
struct Seat { Net net; std::unique_ptr<LearnGame> game; std::ostringstream text; std::string said; };
API Seat* seat(const float* w,int side,unsigned seed,const float* c){
    auto* s=new Seat{Net(w),nullptr,{},{}};
    s->game=std::make_unique<LearnGame>(seed,side==Axis?&s->net:nullptr,side==Soviet?&s->net:nullptr,false,false,Config{c[0],c[1],c[2],c[3],c[4]},nullptr,true);
    s->game->out=&s->text;
    return s;
}
API void leave(Seat* s){ delete s; }
// table: the board, then the three queues of N pieces each (eliminated, Axis, Soviet; 65535 = empty).
// order: turn, phase, total, Axis chit held, Soviet chit held, number of armies, armies..., then the cup.
// what: 0 surprise attack, 1 activate HQ arg, 2 reinforcements of side arg, 3 choose chits,
//       4 interrupt on chit arg?, 5 fortress and Stand Fast marker
API const char* ask(Seat* s,const Word* table,const int* order,int orderSize,int what,int arg){
    auto& m=*s->game;
    s->text.str("");
    try {
        std::copy_n(table,width,m.board.begin());
        table+=width;
        for(auto& line:m.g.queues){line.clear();for(U i=0;i<N;++i,++table) if(*table!=offboard) line.push_back(*table);}
        int at=0;
        auto take=[&]{require(at<orderSize,"short order");return order[at++];};
        m.g.turn=m.turns.turn=take(); m.turns.last=last; m.turns.phase=take(); m.turns.total=take();
        m.turns.axis=take(); m.turns.soviet=take(); m.turns.drawn=0;
        m.armies.resize(take());
        for(auto& a:m.armies) a=take();
        m.turns.size=0;
        while(at<orderSize) m.turns.cup[m.turns.size++]=take();
        m.refresh();
        if(what==0) m.openingFight();
        else if(what==1) m.runHQ(arg);
        else if(what==2) m.arrivals(arg);
        else if(what==3){s->text<<"C";for(auto c:m.chooseChits()) s->text<<" "<<c;s->text<<" /";for(auto c:m.armies) s->text<<" "<<c;s->text<<"\n";}
        else if(what==4){s->text.str("");s->text<<(m.interrupt(m.nets[Axis]?Axis:Soviet,m.turns.cup[0])?"Y":"N")<<"\n";}
        else m.buildAndClear();
        m.checkpoint();
    } catch(const std::exception& x){ s->text<<"ERROR "<<x.what()<<"\n"; }
    s->said=s->text.str();
    return s->said.c_str();
}
