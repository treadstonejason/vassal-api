#pragma once
#include "board.hpp"
#include <array>

// A game owns its mutable board and queues. The scenario and arrival schedule
// are shared between runs. Each event consists of a command and optional IDs.
enum Event : Word { Begin=4, Order, Flip, Build, Absorb, ClearMarker, Claim, Declare, Withdraw };
struct Game {
    const Scenario& map;
    std::span<const Word> kinds; // 1 fort, 2 standfast
    std::span<const Word> schedule; // turn, piece pairs in scenario order
    Board board;
    std::array<std::vector<Word>,3> queues; // eliminated, Axis, Soviet
    Word turn=0;

    Board piece(Word id){ return board.subspan(1+3*id,3); }
    bool step(Command c,std::span<const Word> args,Word* arrivals=nullptr){
        auto [op,id,h]=c;
        auto n=map.pieces.size();
        if(op==Begin){
            if(id!=turn+1) return false;
            ++turn;
            if(arrivals) arrivals[0]=0;
            for(size_t i=0;i<schedule.size();i+=2){
                if(schedule[i]!=turn) continue;
                Word p=schedule[i+1];
                if(p>=n || piece(p)[0]!=offboard || piece(p)[1]!=None) return false;
                Word side=map.pieces[p].side;
                piece(p)[1]=side;
                queues[side].push_back(p);
                if(arrivals) arrivals[++arrivals[0]]=p;
            }
            return true;
        }
        if(op==Order){
            if(id!=Axis && id!=Soviet) return false;
            auto& q=queues[id];
            if(!std::is_permutation(q.begin(),q.end(),args.begin(),args.end())) return false;
            q.assign(args.begin(),args.end());
            return true;
        }
        if(op==Declare){ board[0]=1; return true; }
        if(op==Claim){
            if(h>=map.cells.size() || (id!=Axis && id!=Soviet)) return false;
            map.control(board,h,id);
            return true;
        }
        if(op==Build || op==Absorb || op==ClearMarker){
            if(h>=map.cells.size()) return false;
            Word spare=offboard;
            for(Word i=0;i<n;++i){
                if(kinds[i]!=(op==ClearMarker?2:1)) continue;
                auto p=piece(i);
                if(p[0]==h){
                    if(op==Build) p[2]=1;
                    else if(op==ClearMarker) p[0]=offboard;
                    else if(p[2]) p[2]=0;
                    else { p[0]=offboard; p[1]=Eliminated; }
                    return true;
                }
                if(spare==offboard && p[0]==offboard && p[1]==SovietPool) spare=i;
            }
            if(op==Build && spare!=offboard){
                auto p=piece(spare);
                p[0]=h; p[1]=None; p[2]=0;
            }
            return true;
        }
        if(id>=n) return false;
        auto p=piece(id);
        if(op==Flip){
            if(p[0]==offboard || p[2]) return false;
            p[2]=1;
            return true;
        }
        if(op==Withdraw){                // 11.2: into the Available Box; it comes back at full strength
            if(p[0]==offboard || map.pieces[id].side!=Axis) return false;
            p[0]=offboard; p[1]=AxisPool; p[2]=0;
            queues[Axis].push_back(id);
            return true;
        }
        auto& q=queues[map.pieces[id].side];
        bool present=p[0]!=offboard;
        if(op==Deploy && (q.empty() || q.front()!=id)) return false;
        if(!map.apply(board,c,args)) return false;
        if(op==Deploy) q.erase(q.begin());
        if((op==Remove || op==SupplyRemove) && present)
            queues[p[1]==Eliminated?0:p[1]].push_back(id);
        return true;
    }
    bool save(Word* dest){
        dest=std::copy(board.begin(),board.end(),dest);
        *dest++=turn;
        for(auto& q:queues){
            if(q.size()>map.pieces.size()) return false;
            dest=std::copy(q.begin(),q.end(),dest);
            dest=std::fill_n(dest,map.pieces.size()-q.size(),offboard);
        }
        return true;
    }
};



