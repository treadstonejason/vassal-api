#include "sequence.hpp"
// Trusted adapter supplies one root, then a stream of commands. trace=0
// writes only the last state. A positive return identifies a rejected event.
extern "C" __declspec(dllexport) int sequence(
    unsigned n,unsigned m,unsigned k,unsigned rows,const Piece* pieces,const Cell* cells,
    const Word* kinds,const Word* schedule,unsigned pairs,const Word* root,
    const Command* cmds,const unsigned* offsets,const Word* args,unsigned count,
    Word* out,unsigned trace){
    if(!n || n>=offboard || !m || m>=offboard || k>m || !rows ||
       offsets[0] || offsets[rows]!=count || trace>1) return -1;
    Scenario map{{pieces,n},{cells,m},k};
    for(auto c:map.cells) if(c.city!=offboard && c.city>=k) return -2;
    for(auto p:map.pieces) if(p.side!=Axis && p.side!=Soviet) return -3;
    try {
        std::vector<Word> data(root,root+map.width());
        Game g{map,{kinds,n},{schedule,2ull*pairs},data,{},root[map.width()]};
        auto ptr=root+map.width()+1;
        for(auto& q:g.queues){
            q.reserve(n);
            for(unsigned j=0;j<n;++j,++ptr){
                if(*ptr==offboard) continue;
                if(*ptr>=n) return -4;
                q.push_back(*ptr);
            }
        }
        for(unsigned i=0;i<rows;++i){
            if(offsets[i]>offsets[i+1] || offsets[i+1]>count) return -5;
            if(!g.step(cmds[i],std::span(args,count).subspan(offsets[i],offsets[i+1]-offsets[i])))
                return i+1;
            if(trace && !g.save(out+i*(map.width()+1+3*n))) return -6;
        }
        if(!trace && !g.save(out)) return -6;
    } catch(...) {return -7;}
    return 0;
}
