// The look-ahead (AVA's think.hpp, the same method): before every activation the general tries ways of
// playing it ("ideas": its usual plan, named changes of it, small random changes) on copies of the game,
// plays each copy on with other dice, both sides by their plans, to the end, or with a judge (judge.hpp)
// `ahead` turns and asks the judge how it stands, and takes the idea that does best.
// The field is halved again and again, the better half getting more games (successive halving),
// and every idea plays the same dice in each round (common luck), so the comparison is fair.
// It sees only what a player sees: the order of the chits still in the cup is guessed anew in every
// copy, and White does not know which two fronts Red chose until their chits come out.
#pragma once
#include <atomic>
#include <memory>
#include <mutex>
#include <numeric>
#include <random>
#include <thread>
#include "judge.hpp"

namespace reds {

struct Thinker : Player {
    Side me;
    AI ai;                                               // its own way of playing, with its memory (chit rotation)
    std::vector<Plan_> foes{Plan_{}};                    // the enemies it expects, in turn
    int budget=192;                                      // games tried per decision
    const Judge* judge=nullptr;                          // with a judge, copies play `ahead` turns and it says how they stand
    int ahead=2;
    int threads=1;
    std::uint64_t dice=1;
    std::vector<Weights> ideas;
    std::vector<std::string> names;
    // what it did, for reports
    long decisions=0,tries=0;
    std::vector<long> chosen;
    double expected=0;

    Thinker(Side side,const Plan_& own,int nIdeas=16):me(side),ai(side,own.w){ prepare(nIdeas); }

    void prepare(int nIdeas){
        ideas.clear(); names.clear();
        auto add=[&](const char* n,auto change){
            Weights w=ai.w; change(w);
            for(auto& q:ideas) if(q==w) return;
            ideas.push_back(w); names.push_back(n);
        };
        add("as usual",[](Weights&){});
        add("careful",[](Weights& w){ w[Wattack_threshold]+=1.0; w[Wdanger]=std::max(w[Wdanger],0.5)*1.5; });
        add("bold",[](Weights& w){ w[Wattack_threshold]-=0.5; w[Wattacker_risk]*=0.6; });
        add("no attacks",[](Weights& w){ w[Wattack_threshold]=99; });
        add("hold the cities",[](Weights& w){ w[Whold_city]=std::max(w[Whold_city],0.5)*2.5; });
        add("far objectives",[](Weights& w){ w[Wpull]*=0.5; });
        add("near objectives",[](Weights& w){ w[Wpull]=std::max(w[Wpull],0.1)*2.0; });
        add("cities first",[](Weights& w){ w[Wcity]*=1.8; w[Wresource]*=1.5; });
        add("safety first",[](Weights& w){ w[Wdanger]=std::max(w[Wdanger],0.5)*2.5; });
        add("ignore danger",[](Weights& w){ w[Wdanger]*=0.3; });
        add("move less",[](Weights& w){ w[Wmove_margin]+=1.0; });
        add("move freely",[](Weights& w){ w[Wmove_margin]=0; });
        if(me==RED){
            add("Moscow first",[](Weights& w){ w[Wmoscow]*=2; w[Whold_city]=std::max(w[Whold_city],0.5)*1.5; });
            add("rally at the train",[](Weights& w){ w[Wrally_train]=std::max(w[Wrally_train],1.0)*3; });
        } else
            add("race for the Allied aid",[](Weights& w){ w[Wwithdrawal_urgency]=std::max(w[Wwithdrawal_urgency],1.0)*2; });
        std::mt19937 r(5);                               // and small random changes of the usual way
        std::normal_distribution<double> gauss;
        while(int(ideas.size())<nIdeas){
            Weights w=ai.w;
            for(int i=0;i<WEIGHTS;++i) if(onlyFor(i,me)){
                double v=w[std::size_t(i)]+gauss(r)*std::max(.15,.35*std::abs(w[std::size_t(i)]));
                w[std::size_t(i)]=i==Wattack_threshold?v:std::max(0.0,v);
            }
            ideas.push_back(w); names.push_back("variation "+std::to_string(ideas.size()));
        }
        chosen.assign(ideas.size(),0);
    }

    // ---------------------------------------------------------------- what the other side hides
    void hide(Game& g,std::mt19937& r) const {
        auto& ap=g.ap;
        if(!ap.on) return;
        std::vector<int> rest(ap.order.begin()+long(ap.next),ap.order.end());
        if(me==WHITE){                                   // Red's chosen fronts still in the cup: any of the free ones
            std::vector<int> could;
            for(int f:ap.freeFronts){
                bool shown=contains(ap.activated,f) || contains(ap.setAside,f);
                for(std::size_t i=0;i<ap.next;++i) if(ap.order[i]==f) shown=true;
                if(!shown) could.push_back(f);
            }
            for(int& c:rest) if(contains(ap.redPicked,c) && !could.empty()){
                std::size_t k=std::size_t(r()%could.size());
                c=could[k]; could.erase(could.begin()+long(k));
            }
        }
        std::sort(rest.begin(),rest.end());              // nothing of the real order is left
        std::shuffle(rest.begin(),rest.end(),r);
        std::copy(rest.begin(),rest.end(),ap.order.begin()+long(ap.next));
    }

    // ---------------------------------------------------------------- one try: idea c, played to the end
    double tryIdea(const Game& base,const Activation& act,int c,std::uint64_t seed,int m) const {
        std::mt19937 r(static_cast<std::uint32_t>(seed));
        auto g=std::make_unique<Game>(base);
        g->rng=PyRandom(r());
        hide(*g,r);
        AI mine=ai,theirs(other(me),foes[std::size_t(m)%foes.size()].w);
        Players p;
        if(me==RED){ p.red=&mine; p.white=&theirs; } else { p.red=&theirs; p.white=&mine; }
        Activation a(*g,p,act);
        AI idea=ai; idea.w=ideas[std::size_t(c)];
        idea.doActivate(*g,a);
        a.end();
        afterActivation(*g,act.chit);
        continueGame(*g,p,judge?base.turn_i+ahead-1:NTURNS);
        double s=g->winner?redScore(*g):judge->worth(*g);
        return me==RED?s:-s;
    }

    // Halves the field again and again, the survivors get more games; every idea plays the same dice.
    int best(const Game& now,const Activation& act){
        int choices=int(ideas.size());
        if(choices<=1) return 0;
        Game base=now;                                   // the log stays behind: copies need none
        base.log.clear(); base.keepLog=false; base.trace=nullptr; base.rng.trace=nullptr;
        struct Tally { double sum=0; int n=0; };
        std::vector<Tally> t(static_cast<std::size_t>(choices));
        std::vector<int> alive(static_cast<std::size_t>(choices));
        std::iota(alive.begin(),alive.end(),0);
        std::uint64_t root=dice++*1000003;
        int rounds=std::max(1,int(std::ceil(std::log2(choices/2.0)))),done=0;
        for(int round=0;round<rounds;++round){
            int each=std::max(4,budget/rounds/int(alive.size()));
            int total=each*int(alive.size());
            std::atomic<int> next{0};
            std::mutex lock;
            auto work=[&]{
                std::vector<Tally> mine(static_cast<std::size_t>(choices));
                for(int k;(k=next++)<total;){
                    int c=alive[std::size_t(k)%alive.size()],m=done+k/int(alive.size());
                    try {
                        double x=tryIdea(base,act,c,root+std::uint64_t(m)*7919,m);
                        mine[std::size_t(c)].sum+=x; ++mine[std::size_t(c)].n;
                    } catch(const std::exception&){}
                }
                std::lock_guard l(lock);
                for(int c=0;c<choices;++c){ t[std::size_t(c)].sum+=mine[std::size_t(c)].sum; t[std::size_t(c)].n+=mine[std::size_t(c)].n; }
            };
            if(threads<=1) work();
            else { std::vector<std::thread> h; for(int i=0;i<threads;++i) h.emplace_back(work); for(auto& x:h) x.join(); }
            tries+=total;
            done+=each;
            auto mean=[&](int c){ return t[std::size_t(c)].n?std::round(t[std::size_t(c)].sum/t[std::size_t(c)].n*1e7)/1e7:-1e9; };   // rounded: the same choice whichever thread was first
            std::stable_sort(alive.begin(),alive.end(),[&](int a,int b){ return mean(a)>mean(b); });
            expected=mean(alive[0]);
            if(round+1<rounds) alive.resize(std::max<std::size_t>(2,(alive.size()+1)/2));
        }
        return alive[0];
    }

    // ---------------------------------------------------------------- the decisions
    void activate(Game& g,Activation& act) override {
        if(isFront(act.chit)) ai.lastActive[act.chit]=g.turn_i;     // as AI::activate, before the copies are made
        int c=0;
        bool anything=false;
        for(Uid u:act.units) if(g.onMap(u)) anything=true;
        if(anything && !g.winner){ c=best(g,act); ++decisions; }
        ++chosen[std::size_t(c)];
        AI idea=ai; idea.w=ideas[std::size_t(c)];
        idea.doActivate(g,act);
    }
    // everything else as the AI decides
    Hex pickHex(Game& g,const char* w,const std::vector<Hex>& o) override { return ai.pickHex(g,w,o); }
    Uid pickUnit(Game& g,const char* w,const std::vector<Uid>& o) override { return ai.pickUnit(g,w,o); }
    int pickPartisan(Game& g,const std::vector<PartisanOption>& o) override { return ai.pickPartisan(g,o); }
    std::vector<int> redChits(Game& g,const std::vector<int>& f) override { return ai.redChits(g,f); }
    int firstChit(Game& g,Side s,const std::vector<int>& c) override { return ai.firstChit(g,s,c); }
    int fieldStaff(Game& g,const std::vector<int>& f) override { return ai.fieldStaff(g,f); }
    bool leaderToFieldStaff(Game& g,Uid l) override { return ai.leaderToFieldStaff(g,l); }
    void strategic(Game& g,Side s,StrategicMove& sm) override { ai.strategic(g,s,sm); }
    Hex redTrain(Game& g,const std::vector<Hex>& o) override { return ai.redTrain(g,o); }
    Uid loss(Game& g,const std::vector<Uid>& c) override { return ai.loss(g,c); }
    Hex retreat(Game& g,Uid u,const RetreatEnds& e) override { return ai.retreat(g,u,e); }
    std::vector<Uid> advance(Game& g,const std::vector<Uid>& s,Hex t) override { return ai.advance(g,s,t); }
    std::pair<Uid,Uid> defendSupport(Game& g,const Plan& p) override { return ai.defendSupport(g,p); }
    Uid tsarRally(Game& g,const std::vector<Uid>& o) override { return ai.tsarRally(g,o); }
    std::vector<Uid> removeGarrisons(Game& g,Side s,const std::vector<Uid>& x) override { return ai.removeGarrisons(g,s,x); }
    Hex reinforce(Game& g,Uid u,const std::vector<Hex>& h) override { return ai.reinforce(g,u,h); }
    std::vector<Uid> replacements(Game& g,Side s,const std::vector<Uid>& o,int n) override { return ai.replacements(g,s,o,n); }
    bool miracle(Game& g) override { return ai.miracle(g); }
    bool tryPeace(Game& g) override { return ai.tryPeace(g); }
    bool cavalryRaid(Game& g) override { return ai.cavalryRaid(g); }
};

}
