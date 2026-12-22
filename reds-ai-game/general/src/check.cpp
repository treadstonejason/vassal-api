// check: one game, printed as its full record (every die, every unit put somewhere, every log line),
// for check.py to compare with the same game in the Python engine.
//   check <scenario 1918-21|1918-19> <game seed> <red player> <white player> [basic: without the optional rules 21]
// players: base | random:<seed> | ai[:<weights file>]
#include <cstdio>
#include <iostream>
#include "random_player.hpp"
#if __has_include("soldiers.hpp")
#include "soldiers.hpp"
#define HAVE_AI 1
#endif
using namespace reds;

static std::unique_ptr<Player> make(const std::string& kind,Side side){
    if(kind=="base") return std::make_unique<Player>();
    if(kind.rfind("random:",0)==0) return std::make_unique<RandomPlayer>(std::stoull(kind.substr(7)));
#ifdef HAVE_AI
    if(kind=="ai") return std::make_unique<AI>(side);
#endif
    (void)side;
    throw std::runtime_error("unknown player "+kind);
}

int main(int argc,char** argv){
    if(argc<5){ std::fprintf(stderr,"check <scenario> <seed> <red> <white>\n"); return 2; }
    int scen=std::string(argv[1])=="1918-19"?S_1918_19:S_1918_21;
    std::vector<std::string> trace;
    Game g(std::stoull(argv[2]),scen,0,false,!(argc>5 && std::string(argv[5])=="basic"));
    g.trace=&trace; g.rng.trace=&trace;
    auto red=make(argv[3],RED),white=make(argv[4],WHITE);
    Players p; p.red=red.get(); p.white=white.get();
    try { playGame(g,p); }
    catch(const std::exception& e){ for(auto& t:trace) std::cout<<t<<"\n"; std::cout<<"ERROR "<<e.what()<<"\n"; return 1; }
    for(auto& t:trace) std::cout<<t<<"\n";
    std::cout<<"END "<<SIDE_NAME[g.winner]<<" "<<g.turn()<<"\n";
}
