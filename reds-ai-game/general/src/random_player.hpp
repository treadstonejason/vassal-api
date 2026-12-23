// The random test player of the Python side (playoff.RandomPlayer), with its own Python-exact dice:
// random legal choices everywhere it has a say. Used to check the C++ rules against the Python ones.
#pragma once
#include "turn.hpp"

namespace reds {

struct RandomPlayer : Player {
    PyRandom r;
    explicit RandomPlayer(std::uint64_t seed):r(seed){}
    Hex pickHex(Game&,const char*,const std::vector<Hex>& o) override { return o.empty()?Hex(-1):r.choice(o); }
    Uid pickUnit(Game&,const char*,const std::vector<Uid>& o) override { return o.empty()?Uid(-1):r.choice(o); }
    int pickPartisan(Game&,const std::vector<PartisanOption>& o) override { return o.empty()?-1:r.below(int(o.size())); }
    std::vector<int> redChits(Game&,const std::vector<int>& fronts) override { return r.sample(fronts,int(std::min<std::size_t>(2,fronts.size()))); }
    int firstChit(Game&,Side,const std::vector<int>& chits) override { return r.choice(chits); }
    int fieldStaff(Game&,const std::vector<int>& fronts) override { return fronts.empty()?-1:r.choice(fronts); }
    Hex redTrain(Game&,const std::vector<Hex>& o) override { return o.empty()?Hex(-1):r.choice(o); }
    void strategic(Game& g,Side side,StrategicMove& sm) override {
        std::vector<Uid> units;
        for(Uid u=0;u<NU;++u) if(g.onMap(u) && g.side(u)==side && isType(u,INF_CAV)) units.push_back(u);
        for(Uid u:r.sample(units,int(std::min<std::size_t>(4,units.size()))))
            for(int mode:{Game::RAIL,Game::SEAS,Game::RIVERS}){
                HexSet reach=sm.reach(u,mode);
                std::vector<Hex> v; for(Hex h=0;h<NH;++h) if(reach[std::size_t(h)]) v.push_back(h);
                if(!v.empty() && sm.byMode(u,r.choice(v),mode)) break;
            }
    }
    void activate(Game& g,Activation& act) override {
        std::vector<Uid> units=act.units;
        for(Uid u:units){
            if(act.canRaid(u) && r.random()<0.3) act.raid(u);
            auto l=act.landings(u);
            if(!l.empty() && r.random()<0.5 && act.land({u},r.choice(l))) continue;
            if(r.random()<0.5){
                Reach d=r.random()<0.3?act.allDestinations(u):act.destinations(u);
                std::vector<Hex> v=d.order; std::sort(v.begin(),v.end());
                if(!v.empty()) act.move(u,r.choice(v));
                v=act.garrisonCities(u);
                if(!v.empty() && r.random()<0.3) act.garrison(u,r.choice(v));
            }
        }
        std::vector<Hex> order; std::vector<std::vector<Uid>> who;
        for(Uid u:act.units) if(g.onMap(u)) for(Hex n:neighbours(g.loc[u])) if(g.mayAttack(u,n)){
            auto it=std::find(order.begin(),order.end(),n);
            if(it==order.end()){ order.push_back(n); who.push_back({u}); } else who[std::size_t(it-order.begin())].push_back(u);
        }
        for(std::size_t i=0;i<order.size();++i){
            Hex t=order[i];
            std::vector<Uid> atts; for(Uid a:who[i]) if(g.onMap(a) && !act.attacked[a] && g.mayAttack(a,t)) atts.push_back(a);
            if(!atts.empty() && r.random()<0.7){
                std::vector<Uid> part; for(Uid a:atts) if(UNIT[a].type==PARTISAN) part.push_back(a);
                if(!part.empty()) atts={part[0]};
                act.attack(atts,t);
            }
        }
    }
    Hex retreat(Game&,Uid,const RetreatEnds& ends) override {
        std::vector<Hex> v; for(const auto& e:ends) v.push_back(e.end);
        std::sort(v.begin(),v.end());
        return v.empty()?Hex(-1):r.choice(v);
    }
    std::vector<Uid> advance(Game&,const std::vector<Uid>& s,Hex) override { return some(s,0.5); }
    std::vector<Uid> removeGarrisons(Game&,Side,const std::vector<Uid>& x) override { return some(x,0.1); }
    std::vector<Uid> some(const std::vector<Uid>& v,double p){ std::vector<Uid> out; for(Uid u:v) if(r.random()<p) out.push_back(u); return out; }
    bool cavalryRaid(Game&) override { return r.random()<0.5; }
    bool endRaid(Game&,Uid) override { return r.random()<0.5; }
    Uid excess(Game&,Side,const std::vector<Uid>& o) override { return r.choice(o); }
    Hex reinforce(Game&,Uid,const std::vector<Hex>& hexes) override { return hexes.empty()?Hex(-1):r.choice(hexes); }
};

}
