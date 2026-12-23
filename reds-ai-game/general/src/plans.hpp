// Plans: one way of playing for one side, the weights of soldiers.hpp. Plan files are text, one
// "name value" per line (python/general/red.txt and white.txt are the ones the game uses); a name
// that is missing keeps its usual value, so files stay good when weights are added.
// Also: playing one game between two plans, and how good its end was (the score tune.cpp trains for).
#pragma once
#include <fstream>
#include <sstream>
#include "soldiers.hpp"

namespace reds {

struct Plan_ { Weights w=DEFAULT_WEIGHTS; };

inline Plan_ loadPlan(const std::string& file){
    Plan_ p;
    if(file.empty() || file=="-") return p;
    std::ifstream f(file);
    if(!f) throw std::runtime_error("no such plan: "+file);
    for(std::string line;std::getline(f,line);){
        std::istringstream s(line); std::string name; double v;
        if(!(s>>name) || name[0]=='#' || !(s>>v)) continue;
        for(int i=0;i<WEIGHTS;++i) if(name==WEIGHT_NAME[i]) p.w[std::size_t(i)]=v;
    }
    return p;
}
inline void savePlan(const std::string& file,const Plan_& p,const std::string& note=""){
    std::ofstream f(file);
    f<<"# Reds! plan (weights of the C++ general and the Python AI): name value"<<(note.empty()?"":"\n# "+note)<<"\n";
    f.precision(6);
    for(int i=0;i<WEIGHTS;++i) f<<WEIGHT_NAME[i]<<" "<<p.w[std::size_t(i)]<<"\n";
}
// weights that only one side's play reads: turning them for the other side is only noise
inline bool onlyFor(int weight,Side side){
    switch(weight){
    case Wred_city_red: case Wred_risk: case Wred_late_risk: case Wred_late_city: case Wfront_idle: case Wrally_train:
    case Wpeace_ratio: case Wmakhno_hold: case Wresource_drive: case Wwarsaw: case Wpoland_hold: case Wmoscow_min: case Wpoland_watch: return side==RED;
    case Wwithdrawal_urgency: case Wresource_deny: case Wraid_cut: case Wlanding: case Wmarker_wait: case Wwarsaw_guard: case Wcall_poland: return side==WHITE;
    }
    return true;
}

// How well a game went for the Reds: a Red win 100 + turns to spare; a White automatic win (Moscow or the
// resources lost) -60 - turns to spare; a game run to the end without a Red win between -60 and +30 by
// how far Red got on its better road to victory (4.2: every city, or every resource city and Poland
// conquered) and the Allied withdrawal. A near miss must stay far below a win: until 2026-12-23 it was
// worth up to 50 against 60 for a win, and both sides learned to come close instead of to win.
inline double redScore(const Game& g){
    int left=scenarioEnd(g.scenario)-g.turn_i;
    if(g.winner==RED) return 100.0+left;
    int otherRes=0; for(Hex h=0;h<NH;++h) if(g.countsAsResource(h) && h!=MOSCOW && g.controller(h)==RED) ++otherRes;
    if(!(g.controller(MOSCOW)==RED && otherRes>=2) || left>0) return -60.0-std::max(left,0);
    int n=0,red=0,nr=0,rr=0;
    for(Hex h=0;h<NH;++h){
        if(HEX[h].city && HEX[h].region!=POLAND && HEX[h].region!=BALTIC){ ++n; red+=g.controller(h)==RED; }
        if(isResource(h)){ ++nr; rr+=g.controller(h)==RED; }
    }
    double cities=double(red)/n;
    double road=double(rr)/nr*(g.poland==PL_CONQUERED?1.0:g.poland==PL_PEACE?0.6:0.85);
    return 80.0*std::max(cities,road)-60.0+5.0*g.withdrawal;
}
inline int scenarioOf(std::uint64_t seed){ return seed%3==2?S_1918_19:S_1918_21; }   // two games in three: 1918-21

// how a game ended: who won, when, and how much of the map Red held then
struct Outcome { Side winner; int turn; int withdrawal; double score; int scenario; bool early; double cities,resources; };
inline Outcome outcomeOf(const Game& g){
    int n=0,red=0,nr=0,rr=0;
    for(Hex h=0;h<NH;++h){
        if(HEX[h].city && HEX[h].region!=POLAND && HEX[h].region!=BALTIC){ ++n; red+=g.controller(h)==RED; }
        if(isResource(h)){ ++nr; rr+=g.controller(h)==RED; }
    }
    return {g.winner,g.turn_i,g.withdrawal,redScore(g),g.scenario,g.turn_i<scenarioEnd(g.scenario),double(red)/n,double(rr)/nr};
}
inline Outcome playOne(std::uint64_t seed,int scenario,const Plan_& red,const Plan_& white){
    Game g(seed,scenario);
    g.keepLog=false;
    AI r(RED,red.w),w(WHITE,white.w);
    Players p; p.red=&r; p.white=&w;
    playGame(g,p);
    return outcomeOf(g);
}

}
