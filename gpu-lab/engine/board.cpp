#include "board.hpp"
// Buffers are contiguous, non-overlapping, and sized by the Python adapter.
extern "C" __declspec(dllexport) int branch(
    unsigned n,unsigned m,unsigned k,unsigned rows,const Piece* pieces,const Cell* cells,
    const Word* roots,const Command* commands,const unsigned* offsets,
    const Word* passed,unsigned count,Word* outputs,Word* valid) {
    if(!n || !m || n>=offboard || m>=offboard || k>m || offsets[0] || offsets[rows]!=count)
        return -1;
    Scenario map{{pieces,n},{cells,m},k};
    for(auto cell:map.cells) if(cell.city!=offboard && cell.city>=k) return -2;
    try {
        std::vector<Word> occupied(m);
        for(unsigned i=0;i<rows;++i){
            if(offsets[i]>offsets[i+1] || offsets[i+1]>count) return -3;
            size_t pos=i*map.width();
            Board child(outputs+pos,map.width());
            std::copy_n(roots+pos,map.width(),child.begin());
            if(!map.apply(child,commands[i],std::span(passed,count).subspan(
                    offsets[i],offsets[i+1]-offsets[i]))) return -4;
            valid[i]=map.valid(child,occupied);
        }
    } catch(...) {return -5;}
    return 0;
}
