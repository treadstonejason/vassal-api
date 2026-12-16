#pragma once
// A batch of independent board branches. All IDs are local to a scenario.
// The caller resolves paths and supplies intermediate city IDs in path order.
#include <cstdint>
#include <algorithm>
#include <vector>
#include <span>
using Word = std::uint16_t;
using Board = std::span<Word>;
constexpr Word offboard = 65535;
enum Side : Word { Axis=1, Soviet=2 };
enum Box : Word { None=0, AxisPool=1, SovietPool=2, Eliminated=3 };
enum Action : Word { Move, Remove, SupplyRemove, Deploy };
struct Piece { Word side, counts, hq, mech; };
struct Cell { Word water, city, triggers; };
struct Command { Word action, piece, dest; };
static_assert(sizeof(Piece)==8 && sizeof(Cell)==6 && sizeof(Command)==6);

struct Scenario {
    std::span<const Piece> pieces;
    std::span<const Cell> cells;
    unsigned cities;
    // Layout: scenario flag, then location/box/flipped triples, then city owners.
    size_t width() const { return 1+3*pieces.size()+cities; }
    void control(Board board,Word hex,Word side) const {
        auto city=cells[hex].city;
        if(city!=offboard) board[1+3*pieces.size()+city]=side;
    }
    bool apply(Board board, Command cmd, std::span<const Word> passed) const {
        if(cmd.piece>=pieces.size()) return false;
        auto p=pieces[cmd.piece];
        auto state=board.subspan(1+3*cmd.piece,3);
        auto& hex=state[0];
        auto& box=state[1];
        auto& flipped=state[2];
        switch(cmd.action){
        case Move:
            if(cmd.dest>=cells.size()) return false;
            for(auto h:passed){
                if(h>=cells.size()) return false;
                control(board,h,p.side);
            }
            hex=cmd.dest;
            if(p.side==Axis && cells[hex].triggers) board[0]=1;
            control(board,hex,p.side);
            break;
        case Deploy:
            if(cmd.dest>=cells.size() || hex!=offboard || box!=p.side) return false;
            hex=cmd.dest;
            box=None;
            control(board,hex,p.side);
            break;
        case Remove: case SupplyRemove:
            if(hex==offboard) return true;
            hex=offboard;
            if(cmd.action==Remove && p.side==Soviet && (p.hq || !p.mech)){
                box=SovietPool;
                flipped=0;
            } else box=Eliminated;
            break;
        default: return false;
        }
        return true;
    }

    // Validate after applying a branch, including transient illegal positions.
    bool valid(Board board,std::vector<Word>& occupied) const {
        std::fill(occupied.begin(),occupied.end(),0);
        for(size_t i=0;i<pieces.size();++i){
            auto h=board[1+3*i];
            if(!pieces[i].counts || h==offboard) continue;
            if(h>=cells.size() || cells[h].water) return false;
            auto& stack=occupied[h];
            if(!stack) stack=pieces[i].side;
            else if(stack==pieces[i].side) stack+=2;
            else return false;
        }
        return true;
    }
};


