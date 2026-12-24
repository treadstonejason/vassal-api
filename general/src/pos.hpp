// A position as one line of numbers, to go on from it later: everything General::copy takes along but the plans.
#pragma once
#include "think.hpp"
#include <sstream>
inline std::string packed(const General& g){
    std::ostringstream o; o<<g.turns.turn<<" "<<g.board.size();
    for(auto b:g.board) o<<" "<<b;
    for(int k=0;k<3;++k){ o<<" "<<g.g.queues[k].size(); for(auto i:g.g.queues[k]) o<<" "<<i; }
    const auto& t=g.turns; o<<" "<<g.g.turn; for(U x:{t.turn,t.last,t.phase,t.size,t.total,t.axis,t.soviet,t.drawn}) o<<" "<<x; for(U i=0;i<capacity;++i) o<<" "<<(i<t.size?t.cup[i]:0);
    o<<" "<<g.armies.size(); for(auto a:g.armies) o<<" "<<a;
    for(auto s:g.sourceOwner) if(s) o<<" "<<int(s); o<<" 9";
    for(int i=0;i<20;++i) o<<" "<<int(g.gone[i])+2*int(g.back[i])+4*int(g.met[i]);
    return o.str();
}
inline void unpack(General& g,const std::string& line,U seed){
    std::istringstream s(line); long v; size_t n; U turn; s>>turn>>n; require(n==g.board.size(),"a position of another program");
    for(auto& b:g.board){ s>>v; b=v; }
    for(int k=0;k<3;++k){ s>>n; g.g.queues[k].clear(); while(n-->0){ s>>v; g.g.queues[k].push_back(v); } }
    auto& t=g.turns; s>>v; g.g.turn=v; for(U* x:{&t.turn,&t.last,&t.phase,&t.size,&t.total,&t.axis,&t.soviet,&t.drawn}) s>>*x; for(U i=0;i<capacity;++i) s>>t.cup[i];
    s>>n; g.armies.clear(); while(n-->0){ s>>v; g.armies.push_back(v); }
    for(Word h=0;h<M;++h) if(terrain[h].source==Soviet){ s>>v; g.sourceOwner[h]=v; }
    s>>v; require(v==9 && s,"a broken position");
    for(int i=0;i<20;++i){ s>>v; g.gone[i]=v&1; g.back[i]=v&2; g.met[i]=v&4; }
    require(bool(s),"a broken position");
    g.rng=fresh(seed); g.refresh();
}
