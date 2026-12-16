#pragma once
// Leningrad turn scheduler. Codes 1..3 are special. Other even codes
// belong to Axis and odd codes to Soviet. Zero denotes an empty slot.
#include <algorithm>
#include <bit>
#include <cstdint>
using U=std::uint32_t;
constexpr U supply=1, manstein=2, reinforcement=3, capacity=32;
enum Result { Ready, Draw, AxisInterrupt, SovietInterrupt, AxisEnd, SovietEnd, Advance, Over, NeedRandom };

struct RandomState {
    U mt[624], index;
    U word(){
        if(index==624){
            for(U i=0;i<624;i++){
                U y=(mt[i]&0x80000000u)|(mt[(i+1)%624]&0x7fffffffu);
                mt[i]=mt[(i+397)%624]^(y>>1)^((y&1)?0x9908b0dfu:0);
            }
            index=0;
        }
        U y=mt[index++];
        y^=y>>11;
        y^=(y<<7)&0x9d2c5680u;
        y^=(y<<15)&0xefc60000u;
        return y^(y>>18);
    }
    U below(U n,U* consumed){
        U r;
        do { if(consumed) ++*consumed; r=word()>>(32-std::bit_width(n)); } while(r>=n);
        return r;
    }
};

struct Turns {
    U turn,last,phase,size,total,axis,soviet,drawn;
    U cup[capacity];
    int begin(const U* selected,U count,bool declared,RandomState& rng,U* consumed=nullptr){
        if(phase!=Ready || !turn || turn>last || count>=capacity || rng.index>624) return -1;
        for(U i=0;i<count;++i) if(selected[i]<=supply) return -2;
        size=axis=soviet=drawn=0;
        for(U i=0;i<count;++i){
            U c=selected[i];
            if(c==manstein && !axis) axis=c;
            else if(c==reinforcement && declared && !soviet) soviet=c;
            else cup[size++]=c;
        }
        cup[size++]=supply;
        total=size;
        for(U i=size;i>1;--i) std::swap(cup[i-1],cup[rng.below(i,consumed)]);
        phase=Draw;
        return Ready;
    }
    int next(double axisAt,double sovietAt,RandomState* rng,U* consumed=nullptr){
        if(phase==Over) return Over;
        if(phase!=Draw || !total || total>capacity || size>total) return -1;
        if(!size){
            drawn=0;
            if(axis){ axis=0; return AxisEnd; }
            if(soviet){ soviet=0; return SovietEnd; }
            if(turn==last){ phase=Over; return Over; }
            ++turn;
            phase=Ready;
            return Advance;
        }
        U c=cup[0];
        double share=double(size)/total;
        bool useS=soviet && c!=supply && !(c&1) && share<=sovietAt+1e-9;
        bool useA=axis && c!=supply && (c&1) && share<=axisAt+1e-9;
        if((useS || useA) && !rng) return NeedRandom;
        if(rng && rng->index>624) return -2;
        drawn=c;
        std::move(cup+1,cup+size,cup);
        --size;
        if(useS || useA){
            U pos=rng->below(size+1,consumed);
            std::move_backward(cup+pos,cup+size,cup+size+1);
            cup[pos]=c;
            ++size;
            if(useS){ soviet=0; return SovietInterrupt; }
            axis=0;
            return AxisInterrupt;
        }
        if(turn==last && c==supply) phase=Over;
        return Draw;
    }
};
static_assert(sizeof(Turns)==40*sizeof(U) && sizeof(RandomState)==625*sizeof(U));

