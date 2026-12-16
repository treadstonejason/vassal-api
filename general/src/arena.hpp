// Thousands of games at once. Every game runs on its own small stack (a fiber) and stops whenever it has
// to choose. The choices of a whole group of games go to the graphics card together; while the card
// thinks about one group, all processor cores play the other.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#define NOGDI
#define NOUSER
#include <windows.h>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "card.hpp"
#include "player.hpp"
} // namespace ava (opened in core.hpp)

using Clock=std::chrono::steady_clock;
inline double since(Clock::time_point t){ return std::chrono::duration<double>(Clock::now()-t).count(); }

// Memory both sides can reach quickly, laid out the way the card wants its questions.
struct Desk {
    size_t maxN,maxM;
    std::int8_t *dense,*fact;
    std::uint32_t* tok;
    Info* info;
    std::uint16_t *hex,*type;
    int *owner,*start,*chosen;
    float *z,*v,*old,*adv,*ret,*want;
    cl::Handle sent=nullptr;
    Desk(Stream& s,size_t n,size_t m,bool teach):maxN(up8(n)),maxM(up8(m)){
        auto get=[&](auto*& p,size_t count){
            int e;
            auto b=s.card.buffer(count*sizeof *p,true);
            p=static_cast<std::decay_t<decltype(p)>>(cl::clEnqueueMapBuffer(s.queue,b,1,3,0,count*sizeof *p,0,nullptr,nullptr,&e));
            cl::check(e,"shared memory");
            std::memset(static_cast<void*>(p),0,count*sizeof *p);
        };
        get(dense,maxN*DENSE); get(tok,maxN*TOKS); get(info,maxN); get(fact,maxM*FACTS); get(hex,maxM); get(type,maxM); get(owner,maxM);
        if(teach){get(start,maxN+1);get(chosen,maxN);get(old,maxN);get(adv,maxN);get(ret,maxN);get(want,maxM);}
        else {get(z,maxM);get(v,maxN);}
    }
    void write(size_t c,size_t o,const Ask& a,const Fact* f,int count,int own){
        std::memcpy(dense+c*DENSE,a.dense,DENSE);
        std::memcpy(tok+c*TOKS,a.tok,sizeof a.tok);
        info[c]=a.info;
        for(int j=0;j<count;++j,++o){std::memcpy(fact+o*FACTS,f[j].f,FACTS);hex[o]=f[j].hex;type[o]=f[j].type;owner[o]=own;}
    }
    void pad(size_t c,size_t o){                          // up to the next multiple of 8: rows that mean nothing
        for(;c%8;++c) info[c]={0,0,NOHEX,0};
        for(;o%8;++o){hex[o]=NOHEX;type[o]=NOTYPE;owner[o]=0;}
    }
    void send(Stream& s,Table& t,size_t c,size_t n,size_t o,size_t m){
        size_t N=up8(n),M=up8(m);
        s.put(t.dense,dense+c*DENSE,N*DENSE); s.put(t.tok,tok+c*TOKS,N*TOKS*4); s.put(t.info,info+c,N*16);
        s.put(t.fact,fact+o*FACTS,M*FACTS); s.put(t.hex,hex+o,M*2); s.put(t.type,type+o,M*2); s.put(t.owner,owner+o,M*4);
    }
};

// The processor's cores, kept waiting for the next piece of work.
class Crew {
    std::vector<std::jthread> threads;
    std::atomic<int> round{0},busy{0},next{0};
    std::atomic<bool> stop{false};
    std::function<void(int)> job;
    int count=0;
    static void calm(int i){ if(i<3000) _mm_pause(); else if(i<3200) std::this_thread::yield(); else std::this_thread::sleep_for(std::chrono::microseconds(50)); }
    void work(){ for(int i;(i=next++)<count;) job(i); }
public:
    explicit Crew(int n){
        for(int w=1;w<n;++w) threads.emplace_back([this]{
            // The card's driver has a thread of its own that hands over the work: it must always get its turn.
            SetThreadPriority(GetCurrentThread(),THREAD_PRIORITY_BELOW_NORMAL);
            ConvertThreadToFiberEx(nullptr,FIBER_FLAG_FLOAT_SWITCH);
            for(int seen=0;;){
                for(int i=0;round==seen;++i){if(stop) return;calm(i);}
                ++seen;
                work();
                --busy;
            }
        });
    }
    ~Crew(){ stop=true; }
    void all(int n,std::function<void(int)> f){           // f(0..n-1), spread over every core including this one
        job=std::move(f); count=n; next=0; busy=int(threads.size());
        ++round;
        work();
        for(int i=0;busy;++i) calm(i);
    }
};

namespace ava {
struct Finished { Data data; int vp=0,slot[3]{}; bool rec[3]{}; long decisions=0; int tag=0; };
// Slot -1 is the game's own AI, the simple player of rules.hpp.
struct Pairing { int slot[3]{0,0,1}; bool rec[3]{false,true,true}; unsigned seed=0; int tag=0; const Word* from=nullptr; };

class Arena {
    struct Dropped {};
    struct Seat {
        bool drop=false;                                 // its game does not count any more: begin the next one
        Arena* arena=nullptr;
        void *fiber=nullptr,*back=nullptr;
        std::unique_ptr<LearnGame> game;
        Finished out;
        int choice=-1,option=-1;                         // where the answer will be
    };
    struct Batch { int slot; size_t c,n,o,m; };
    Stream s;
    Table table;
    Crew crew;
    int per,groups,group=0;
    std::vector<Seat> seats;
    std::vector<Desk> desk;
    std::vector<cl::Handle> W,ready;
    std::vector<std::pair<int,std::vector<float>>> mail;
    std::vector<Data> spare;
    std::mutex lock;
    std::string problem;
    static void __stdcall life(void* p){
        auto& s=*static_cast<Seat*>(p);
        try {
            for(;;) try {
                Pairing o;
                Data paper;
                {
                    std::lock_guard g(s.arena->lock);
                    o=s.arena->order();
                    if(auto& q=s.arena->spare;!q.empty()){paper=std::move(q.back());q.pop_back();}
                }
                static const float somebody=0;
                s.out=Finished{};
                s.out.data=std::move(paper);
                for(int i:{1,2}){s.out.slot[i]=o.slot[i];s.out.rec[i]=o.rec[i];}
                s.out.tag=o.tag;
                s.game=std::make_unique<LearnGame>(o.seed,o.slot[1]<0?nullptr:&somebody,o.slot[2]<0?nullptr:&somebody,o.rec[1],o.rec[2],s.arena->cfg,&s.out.data);
                if(s.arena->setup) s.arena->setup(*s.game,o);
                s.game->seat=&s;
                s.game->pause=[](void* q){auto& x=*static_cast<Seat*>(q);SwitchToFiber(x.back);if(x.drop){x.drop=false;throw Dropped{};}};
                s.out.vp=s.game->playOut(o.from);
                s.out.decisions=s.game->decisions;
                std::lock_guard g(s.arena->lock);
                s.arena->done(std::move(s.out));
            } catch(const Dropped&){}
        } catch(const std::exception& e){
            std::lock_guard g(s.arena->lock);
            s.arena->problem=e.what();
        }
        for(;;) SwitchToFiber(s.back);
    }
public:
    Config cfg;
    Stream& stream(){ return s; }
    std::function<void(LearnGame&,const Pairing&)> setup;
    std::function<Pairing()> order;                        // the next game to play (one caller at a time)
    std::function<void(Finished&&)> done;                // a game is over (one caller at a time)
    double playing=0,packing=0,waiting=0;
    long long choices=0,options=0;
    Arena(const Card& card,int seatsPerGroup,int threads,int slots,Config c,int groups_=2,int lane=0,bool timed=false):
        s(card,timed,lane),table(card,seatsPerGroup,65536),crew(threads),per(seatsPerGroup),groups(groups_),seats(groups*per),ready(groups,nullptr),cfg(c){
        SetThreadPriority(GetCurrentThread(),THREAD_PRIORITY_BELOW_NORMAL);
        ConvertThreadToFiberEx(nullptr,FIBER_FLAG_FLOAT_SWITCH);
        for(int i=0;i<groups;++i) desk.emplace_back(s,per+8*(slots+16),size_t(per)*160+65536,false);
        for(int i=0;i<slots;++i) W.push_back(card.buffer(size_t(lay.size)*4));
        for(auto& x:seats){
            x.arena=this;
            x.fiber=CreateFiberEx(1<<16,1<<19,FIBER_FLAG_FLOAT_SWITCH,life,&x);
            if(!x.fiber) throw std::runtime_error("no room for another game");
        }
    }
    Data paper(){
        std::lock_guard g(lock);
        Data d;
        if(!spare.empty()){d=std::move(spare.back());spare.pop_back();}
        return d;
    }
    // Memory of games that have been learned from, to be written on again.
    void recycle(std::vector<Finished>& old){
        for(auto& f:old) f.data.clear();
        std::lock_guard g(lock);
        for(auto& f:old) spare.push_back(std::move(f.data));
        old.clear();
    }
    void clear(){ for(auto& x:seats) if(x.game) x.drop=true; }
    void update(int slot,std::vector<float> w){ std::lock_guard g(lock); mail.emplace_back(slot,std::move(w)); }
    // One group plays until every game in it has to choose again.
    void step(){
        auto& d=desk[group];
        auto t=Clock::now();
        if(ready[group]){cl::clWaitForEvents(1,&ready[group]);cl::clReleaseEvent(ready[group]);ready[group]=nullptr;}
        waiting+=since(t); t=Clock::now();
        Seat* mine=&seats[group*per];
        crew.all(per,[&](int i){
            auto& x=mine[i];
            if(x.choice>=0){
                x.game->value=d.v[x.choice];
                std::copy_n(d.z+x.option,x.game->scores.size(),x.game->scores.begin());
            }
            x.back=GetCurrentFiber();
            SwitchToFiber(x.fiber);
        });
        if(!problem.empty()) throw std::runtime_error("a game stopped: "+problem);
        playing+=since(t); t=Clock::now();
        std::vector<std::vector<int>> bySlot(W.size());
        for(int i=0;i<per;++i) bySlot[mine[i].game->slotOf(mine[i].out.slot)].push_back(i);
        std::vector<Batch> batches;
        std::vector<std::pair<int,int>> own(per);
        size_t c=0,o=0;
        for(size_t k=0;k<W.size();++k) for(size_t j=0;j<bySlot[k].size();++j){
            auto& x=mine[bySlot[k][j]];
            size_t m=x.game->opts.size();
            if(!j || batches.back().m+m>table.maxM){c=up8(c);o=up8(o);batches.push_back({int(k),c,0,o,0});}
            auto& b=batches.back();
            x.choice=c++; x.option=o;
            own[bySlot[k][j]]={int(b.n),0};
            o+=m; ++b.n; b.m+=m;
            if(m>table.maxM || o+8>d.maxM || c+8>d.maxN) throw std::runtime_error("too many options for the table");
        }
        choices+=per; options+=o;
        crew.all((per+15)/16,[&](int w){
            for(int i=w*16;i<std::min(per,w*16+16);++i){
                auto& x=mine[i];
                d.write(x.choice,x.option,x.game->ask,x.game->opts.data(),x.game->opts.size(),own[i].first);
            }
        });
        for(auto& b:batches) d.pad(b.c+b.n,b.o+b.m);
        std::vector<std::pair<int,std::vector<float>>> letters;
        {std::lock_guard g(lock);letters.swap(mail);}
        for(auto& [slot,w]:letters) s.put(W[slot],w.data(),w.size()*4,0,true);
        for(auto& b:batches){
            d.send(s,table,b.c,b.n,b.o,b.m);
            forward(s,table,W[b.slot],b.n,b.m);
            cl::check(cl::clEnqueueReadBuffer(s.queue,table.z,0,0,b.m*4,d.z+b.o,0,nullptr,nullptr),"answers");
            bool last=&b==&batches.back();
            cl::check(cl::clEnqueueReadBuffer(s.queue,table.v,0,0,b.n*4,d.v+b.c,0,nullptr,last?&ready[group]:nullptr),"answers");
        }
        s.flush();
        packing+=since(t);
        group=(group+1)%groups;
    }
};
} // namespace ava
