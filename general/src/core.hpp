// Made from engine/standalone/main.cpp: the game state, the turn order and the chits.
#pragma once
#include "../engine/sequence.hpp"
#include "../engine/turns.hpp"
#include <iostream>
#include <queue>
#include <tuple>
#include <chrono>
#include <charconv>
#include <thread>
#include <stdexcept>
#include <string_view>
#include <numeric>

namespace ava {
using Hash=std::uint64_t;
struct Links { Word ids[6]; };
struct Limits { U axis,soviet; };
struct Frame { U offset,length,skip,picks,event; Hash hash; };
struct Fixture { U seed; const RandomState& initial; std::span<const Frame> frames; std::span<const Word> stream; };
#include "../engine/standalone/scenario.inc"

constexpr Scenario map{pieces,cells,cities};
constexpr U N=std::size(pieces), M=std::size(cells), last=std::size(limits)-1;
constexpr U width=1+3*N+cities;
static_assert(std::size(root)==width+1+3*N && std::size(adj)==M);
void require(bool ok,const char* why){ if(!ok) throw std::runtime_error(why); }

// Immutable command-range table shared by every worker. Follow accessible
// edges, since a geometric radius alone would include unreachable cells.
bool inPlay(Word h);   // rules.hpp: land inside the play area
struct Reach {
    static constexpr U blocks=(M+63)/64;
    std::array<std::array<Hash,blocks>,M> bits{};
    Reach(){
        std::array<Word,M> todo{};
        for(U start=0;start<M;++start){
            auto& row=bits[start];
            row[start/64]|=1ULL<<(start%64);
            todo[0]=start;
            U head=0,tail=1;
            for(U layer=0;layer<radius;++layer){
                U end=tail;
                while(head<end){
                    for(auto id:adj[todo[head++]].ids){
                        if(id==offboard) break;
                        if(!inPlay(id)) continue;      // 8.2: never across water or outside the play area
                        auto mask=1ULL<<(id%64);
                        if(row[id/64]&mask) continue;
                        row[id/64]|=mask;
                        todo[tail++]=id;
                    }
                }
            }
        }
    }
    bool contains(Word from,Word to) const {
        return (bits[from][to/64]>>(to%64))&1;
    }
};
const Reach reach;

struct Match {
    std::array<Word,width> board{};
    Game g{map,kinds,track,board,{},0};
    Turns turns{};
    RandomState rng;
    std::vector<U> armies;
    explicit Match(const RandomState& initial):rng(initial){
        std::copy_n(root,width,board.begin());
        turns.turn=1;
        turns.last=last;
        auto src=root+width+1;
        for(auto& q:g.queues){
            q.reserve(N);
            for(U i=0;i<N;++i,++src) if(*src!=offboard) q.push_back(*src);
        }
    }
    Match(const Match&)=delete;
    Word location(U code) const {
        for(U i=0;i<N;++i) if(hqCodes[i]==code) return board[1+3*i];
        return offboard;
    }
    int count(U code) const {
        Word h=location(code);
        if(h==offboard) return -1;
        int sum=0;
        for(U i=0;i<N;++i){
            auto p=pieces[i];
            Word dest=board[1+3*i];
            if(p.counts && !p.hq && p.side==((code&1)?Soviet:Axis) && dest!=offboard)
                sum+=reach.contains(h,dest);
        }
        return sum;
    }
    // The chits one side would take by the usual rule: the HQs that lead most units.
    std::vector<U> picksOf(int side) const {
        auto turn=turns.turn;
        std::vector<U> picks;
        auto select=[&](std::vector<U> pool,U limit,U required,bool axis){
            auto stop=picks.size()+limit;
            if(required && limit) picks.push_back(required);
            std::array<int,std::size(labels)> scores{};
            for(auto c:pool) scores[c]=count(c);
            std::stable_sort(pool.begin(),pool.end(),[&](U a,U b){return scores[a]>scores[b];});
            for(auto c:pool) if(picks.size()<stop) picks.push_back(c);
            if(axis && picks.size()<stop) picks.push_back(manstein);
        };
        if(side==Axis) select({4,6,8},limits[turn].axis,turn>=4?10:0,true);
        else select(sovietPool(),limits[turn].soviet,turn>=4?reinforcement:0,false);
        return picks;
    }
    std::vector<U> sovietPool() const {
        std::vector<U> pool{5,7};
        if(turns.turn>=2) pool.push_back(9);
        if(turns.turn>=3) pool.push_back(11);
        pool.insert(pool.end(),armies.begin(),armies.end());
        return pool;
    }
    void openTurn(bool army=true){                       // arrivals on the turn track, and the new Soviet army chit (18.1)
        auto turn=turns.turn;
        require(g.step({Begin,Word(turn),offboard},{}),"invalid turn start");
        if(!army) return;
        if(turn>=4 && turn<=7){
            U next=0;
            for(U code:{13,15,17,19}){
                if(std::find(armies.begin(),armies.end(),code)!=armies.end()) continue;
                if(!next) next=code;
                if(location(code)!=offboard){ next=code; break; }
            }
            armies.push_back(next);
        }
    }
    std::vector<U> choose(){
        openTurn();
        auto picks=picksOf(Axis);
        for(U c:picksOf(Soviet)) picks.push_back(c);
        return picks;
    }
    void apply(std::span<const Word> data){
        while(!data.empty()){
            require(data.size()>=4 && data[3]<=data.size()-4,"bad action length");
            require(g.step({data[0],data[1],data[2]},data.subspan(4,data[3])),"rejected action");
            data=data.subspan(4+data[3]);
        }
    }
    int next(std::span<const Word> expected={},bool verify=false){
        if(turns.phase!=Ready) return turns.next(axisAt,sovietAt,&rng);
        auto picks=choose();
        if(verify) require(std::equal(picks.begin(),picks.end(),expected.begin(),expected.end()),
                           "native chit selection differs");
        return turns.begin(picks.data(),picks.size(),board[0],rng);
    }
    Hash digest(){
        std::array<Word,std::size(root)> saved;
        require(g.save(saved.data()),"invalid queues");
        Hash h=14695981039346656037ULL;
        auto add=[&](U n){h=(h^n)*1099511628211ULL;};
        for(auto n:saved) add(n);
        for(auto n:{turns.turn,turns.last,turns.phase,turns.size,turns.total,turns.axis,turns.soviet,turns.drawn}) add(n);
        for(U i=0;i<turns.size;++i) add(turns.cup[i]);
        for(auto n:rng.mt) add(n);
        add(rng.index);
        return h;
    }
};

