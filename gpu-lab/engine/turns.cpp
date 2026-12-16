#include "turns.hpp"
extern "C" __declspec(dllexport) int start_turn(Turns* t,const U* codes,U n,U declared,RandomState* rng){
    return t->begin(codes,n,declared,*rng);
}
extern "C" __declspec(dllexport) int next_event(Turns* t,double a,double s,RandomState* rng){
    return t->next(a,s,rng);
}
