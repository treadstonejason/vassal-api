#include "sequence.hpp"
#include "turns.hpp"

// A session borrows immutable scenario tables until close_session.
// The caller must discard it on any error. Only fresh games are supported.
struct Session {
    Scenario map;
    std::vector<Word> data;
    Game game;
    Turns turns{};
    RandomState rng;
    bool done=false;
    bool apply(const Word* packet,U length){
        auto& g=game;
        for(U i=0;i<length;){
            if(length-i<4) return false;
            Command c{packet[i],packet[i+1],packet[i+2]};
            U n=packet[i+3];
            i+=4;
            if(n>length-i || c.action==Begin || !g.step(c,{packet+i,n})) return false;
            i+=n;
        }
        return true;
    }
    Session(Scenario m,std::span<const Word> kinds,std::span<const Word> track,
            const Word* root,U last,const RandomState& initial):
        map(m),data(root,root+m.width()),game{map,kinds,track,data,{},0},rng(initial){
        turns.turn=1;
        turns.last=last;
        auto ptr=root+m.width()+1;
        for(auto& q:game.queues){
            q.reserve(m.pieces.size());
            for(size_t j=0;j<m.pieces.size();++j,++ptr)
                if(*ptr!=offboard) q.push_back(*ptr);
        }
    }
};
#define EXPORT extern "C" __declspec(dllexport)
EXPORT Session* open_session(U n,U m,U k,const Piece* pieces,const Cell* cells,
        const Word* kinds,const Word* schedule,U pairs,const Word* root,U last,
        const RandomState* initial){
    if(!n || n>=offboard || !m || m>=offboard || k>m || !last || last>=offboard ||
       initial->index>624 || pairs>n) return nullptr;
    Scenario map{{pieces,n},{cells,m},k};
    for(auto p:map.pieces) if(p.side!=Axis && p.side!=Soviet) return nullptr;
    for(auto c:map.cells) if(c.city!=offboard && c.city>=k) return nullptr;
    if(root[map.width()]!=0) return nullptr;
    for(U i=0;i<3*n;++i){
        Word p=root[map.width()+1+i];
        if(p!=offboard && p>=n) return nullptr;
    }
    try { return new Session(map,{kinds,n},{schedule,2ull*pairs},root,last,*initial); }
    catch(...) { return nullptr; }
}
EXPORT void close_session(Session* s){ delete s; }

// Flat packet: action, piece, destination, argument count, arguments.
// A Ready phase takes the next selections and applies scheduled arrivals.
// Other phases return the next draw, interrupt, turn boundary or game end.
EXPORT int tick(Session* s,const Word* packet,U length,const U* chosen,U count,
        U skipped,double axisAt,double sovietAt,Turns* result,U* consumed,
        Word* snapshot,RandomState* randomOut){
    if(!s || skipped>1000000 || count>=capacity || s->done)
        return -1;
    try {
        auto& g=s->game;
        auto& t=s->turns;
        if(!s->apply(packet,length)) return -3;
        for(U i=0;i<skipped;++i) s->rng.word();
        *consumed=0;
        int event;
        if(t.phase==Ready){
            if(g.turn!=t.turn && !g.step({Begin,Word(t.turn),offboard},{})) return -4;
            event=t.begin(chosen,count,g.board[0],s->rng,consumed);
        } else {
            if(count || g.turn!=t.turn) return -5;
            event=t.next(axisAt,sovietAt,&s->rng,consumed);
        }
        if(event<0 || event==NeedRandom) return -6;
        if(snapshot && !g.save(snapshot)) return -7;
        if(randomOut) *randomOut=s->rng;
        s->done=event==Over;
        *result=t;
        return event;
    } catch(...) {return -8;}
}

// Prepare the board before the policy sees this turn's choices.
// Output is an arrival count and IDs followed by both ordered waiting lists.
EXPORT int prepare_arrivals(Session* s,const Word* packet,U length,Word* out,U slots){
    if(!s || s->done || s->turns.phase!=Ready || s->game.turn+1!=int(s->turns.turn))
        return -1;
    auto& g=s->game;
    if(slots<3+3*s->map.pieces.size()) return -2;
    try {
        if(!s->apply(packet,length)) return -3;
        if(!g.step({Begin,Word(s->turns.turn),offboard},{},out)) return -4;
        Word* ptr=out+1+out[0];
        for(U side=1;side<=2;side++){
            auto& q=g.queues[side];
            if(q.size()>s->map.pieces.size()) return -5;
            *ptr++=Word(q.size());
            ptr=std::copy(q.begin(),q.end(),ptr);
        }
        return 0;
    } catch(...) { return -6; }
}

// strength and lexical rank are scenario metadata. eligible lists the HQ
// IDs unlocked by this game's selections. Only the first waiting HQ qualifies.
EXPORT int plan_queue(Session* s,U side,U base,const double* strength,const Word* rank,
        const Word* eligible,U count,Word* out,U slots){
    if(!s || s->done || side<1 || side>2 || !s->game.turn || s->turns.phase!=Draw ||
       count>s->map.pieces.size() || base>offboard) return -1;
    auto& g=s->game;
    auto& q=g.queues[side];
    if(q.size()>s->map.pieces.size() || slots<q.size()+2) return -2;
    try {
        std::vector<unsigned char> priority(s->map.pieces.size(),0);
        for(size_t i=0;i<g.schedule.size();i+=2)
            if(g.schedule[i]==g.turn) priority[g.schedule[i+1]]=1;
        U due=base;
        for(auto id:q) due+=priority[id];
        if(side==Soviet && count){
            for(auto id:q){
                if(s->map.pieces[id].hq && std::find(eligible,eligible+count,id)!=eligible+count){
                    priority[id]=1;
                    break;
                }
            }
        }
        std::sort(q.begin(),q.end(),[&](Word a,Word b){
            if(priority[a]!=priority[b]) return priority[a]>priority[b];
            if(strength[a]!=strength[b]) return strength[a]>strength[b];
            return rank[a]<rank[b];
        });
        out[0]=Word(std::min<size_t>(due,q.size()));
        out[1]=Word(q.size());
        std::copy(q.begin(),q.end(),out+2);
        return 0;
    } catch(...) {return -3;}
}
