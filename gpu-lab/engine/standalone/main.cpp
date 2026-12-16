#include "../sequence.hpp"
#include "../turns.hpp"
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
#include "scenario.inc"

constexpr Scenario map{pieces,cells,cities};
constexpr U N=std::size(pieces), M=std::size(cells), last=std::size(limits)-1;
constexpr U width=1+3*N+cities;
static_assert(std::size(root)==width+1+3*N && std::size(adj)==M);
void require(bool ok,const char* why){ if(!ok) throw std::runtime_error(why); }

// Immutable command-range table shared by every worker. Follow accessible
// edges, since a geometric radius alone would include unreachable cells.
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
    std::vector<U> choose(){
        auto turn=turns.turn;
        require(g.step({Begin,Word(turn),offboard},{}),"invalid turn start");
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
        select({4,6,8},limits[turn].axis,turn>=4?10:0,true);
        std::vector<U> pool{5,7};
        if(turn>=2) pool.push_back(9);
        if(turn>=3) pool.push_back(11);
        if(turn>=4 && turn<=7){
            U next=0;
            for(U code:{13,15,17,19}){
                if(std::find(armies.begin(),armies.end(),code)!=armies.end()) continue;
                if(!next) next=code;
                if(location(code)!=offboard){ next=code; break; }
            }
            armies.push_back(next);
        }
        pool.insert(pool.end(),armies.begin(),armies.end());
        select(pool,limits[turn].soviet,turn>=4?reinforcement:0,false);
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

#include "selfplay.hpp"
Hash replay(const Fixture& fixture,bool verify){
    Match m(fixture.initial);
    U step=0;
    int event=-1;
    for(auto f:fixture.frames){
        ++step;
        require(size_t(f.offset)+f.length+f.picks<=fixture.stream.size(),"bad fixture");
        m.apply(fixture.stream.subspan(f.offset,f.length));
        for(U i=0;i<f.skip;++i) m.rng.word();
        event=m.next(fixture.stream.subspan(f.offset+f.length,f.picks),verify);
        if(event!=int(f.event) || (verify && m.digest()!=f.hash))
            throw std::runtime_error("state mismatch at seed "+std::to_string(fixture.seed)+" step "+std::to_string(step));
    }
    require(event==Over,"missing game end");
    return m.digest();
}
void verify(){
    U frames=0;
    for(auto& fixture:tests){
        replay(fixture,true);
        frames+=fixture.frames.size();
    }
    std::cout<<"PASS   "<<std::size(tests)<<" recorded games, "<<frames<<" matching checkpoints\n";
}
void demo(U seed){
    // Standard MT19937 initialization for fresh demo seeds.
    RandomState rng{};
    rng.index=624;
    rng.mt[0]=seed;
    for(U i=1;i<624;++i) rng.mt[i]=1812433253U*(rng.mt[i-1]^(rng.mt[i-1]>>30))+i;
    Match m(rng);
    std::cout<<"\nTurn demo   seed "<<seed<<"   |   fixed opening positions, no movement or scoring\n";
    for(;;){
        int event=m.next();
        require(event>=0 && event!=NeedRandom,"scheduler failed");
        if(event==Over) break;
        if(event==Ready) std::cout<<"\nTurn "<<m.turns.turn<<"  ";
        if(event==Draw) std::cout<<labels[m.turns.drawn]<<"  ";
        if(event==AxisInterrupt || event==AxisEnd) std::cout<<"[Manstein]  ";
        if(event==SovietInterrupt || event==SovietEnd) std::cout<<"[Soviet Reinforcement]  ";
    }
    std::cout<<"\nEnd of schedule\n";
}
void bench(U runs,U workers){
    require(runs && runs<=1000000 && workers && workers<=64 && workers<=runs,"benchmark range: 1..1000000 replays, 1..64 workers <= replays");
    std::vector<Hash> sums(workers);
    auto start=std::chrono::steady_clock::now();
    {
        std::vector<std::jthread> pool;
        for(U i=0;i<workers;++i) pool.emplace_back([&,i]{
            Hash sum=0;
            for(U j=i;j<runs;j+=workers) sum+=replay(tests[j%std::size(tests)],false);
            sums[i]=sum;
        });
    }
    auto seconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    Hash checksum=std::accumulate(sums.begin(),sums.end(),Hash(0)),expected=0;
    for(U i=0;i<runs;++i) expected+=tests[i%std::size(tests)].frames.back().hash;
    require(checksum==expected,"benchmark checksum mismatch");
    std::cout<<runs<<" recorded replays on "<<workers<<" threads in "<<seconds<<" s, "
             <<U(runs/seconds)<<" replays/s (not self-play)\n";
}
U number(std::string_view text){
    U n=0;
    auto last=text.data()+text.size();
    auto [end,ec]=std::from_chars(text.data(),last,n);
    require(ec==std::errc{} && end==last,"unsigned integer required");
    return n;
}
}
int main(int argc,char** argv){
    using namespace ava;
    try {
        std::cout<<"AVA   |   Native CPU engine   |   "<<M<<" hexes, "<<N<<" pieces\n";
        std::string_view cmd=argc>1?argv[1]:"";
        if(argc==1){verify();independent(131);}
        else if(cmd=="--games" && argc==5) games(number(argv[2]),number(argv[3]),number(argv[4]));
        else if(cmd=="--play" && argc==3) independent(number(argv[2]));
        else if(cmd=="--trace" && argc==3) independent(number(argv[2]),true);
        else if(cmd=="--verify" && argc==2) verify();
        else if(cmd=="--demo" && argc==3) demo(number(argv[2]));
        else if(cmd=="--bench" && argc==4){verify();bench(number(argv[2]),number(argv[3]));}
        else {
            std::cout<<"AVA.exe [--games FIRST_SEED COUNT THREADS | --play SEED | --trace SEED | --verify | --demo SEED | --bench REPLAYS THREADS]\n";
            return cmd=="--help"?0:2;
        }
        return 0;
    } catch(const std::exception& e){
        std::cerr<<"Error: "<<e.what()<<'\n';
        return 1;
    }
}
