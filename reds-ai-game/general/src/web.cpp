// web.cpp: the game for the web page (../../web/): the rules and the general, compiled to WebAssembly.
//
// The page keeps the game as a seed and a record: every decision of both sides, one line each, in the
// order they were made ("R move R1A 2914", "W loss WAFSR", ...). reds_step() plays the record again from
// the start (same dice, so the same game), lets the general decide for its side and adds those decisions
// to the record, and stops where the person has to decide. It answers in JSON: the board, the log, the
// record, and the question (with the general's suggestion). A saved game is the request itself.
//
// Request (text): "seed N", "scenario 1918-21|1918-19", "human red|white|none", "think N" (0: the general
// plays without look-ahead), "plan red" / "plan white" ... "end" (weights), then "record" and its lines.
#include <sstream>
#include "think.hpp"
#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#define WEB_API extern "C" EMSCRIPTEN_KEEPALIVE
#elif defined(_WIN32)
#define WEB_API extern "C" __declspec(dllexport)
#else
#define WEB_API extern "C" __attribute__((visibility("default")))
#endif

namespace reds {

struct NeedInput { std::string json; };                 // the person has to decide: thrown up to reds_step
struct BadInput { std::string why; };                    // a line of the record cannot be played

inline std::string esc(const std::string& s){
    std::string o="\"";
    for(char c:s){ if(c=='"' || c=='\\'){ o+='\\'; o+=c; } else if(c=='\n') o+="\\n"; else if(std::uint8_t(c)<32) o+=' '; else o+=c; }
    return o+"\"";
}
inline std::string jl(Hex h){ return esc(h>=0?label(h):Game::placeName(h)); }
inline std::string jo(Hex h){ return h==-1?"\"-\"":jl(h); }        // a suggestion that may be "none"
inline std::string csv(const std::vector<Uid>& v){ std::string s; for(Uid u:v) s+=(s.empty()?"":",")+std::string(UNIT[u].id); return s; }
inline std::string ju(Uid u){ return esc(UNIT[u].id); }
inline std::vector<std::string> words(const std::string& s){ std::istringstream i(s); std::vector<std::string> w; for(std::string x;i>>x;) w.push_back(x); return w; }
inline std::vector<std::string> split(const std::string& s,char c){ std::vector<std::string> o; std::string x; std::istringstream i(s); while(std::getline(i,x,c)) if(!x.empty()) o.push_back(x); return o; }
inline Hex hexText(const std::string& s){ if(s=="-") return -1; if(s=="avail") return P_AVAIL; return hexOf(std::stoi(s)); }
inline Uid unitText(const std::string& s){ return s=="-"?Uid(-1):unitOf(s); }
inline const char* chitName(int c){
    if(isFront(c)) return BOX_NAME[c];
    switch(c){ case C_FIELD_STAFF: return "Field Staff"; case C_AFSR: return "AFSR"; case C_AIF: return "AIF"; case C_SIBERIAN: return "Siberian";
               case C_NORTH_ISLAMIC: return "North & Islamic"; case C_NORTHWEST: return "Northwest"; case C_POLISH: return "Polish"; case C_LOGISTICS: return "Logistics"; }
    return "?";
}

struct Script {                                          // the record, and how far the game has come in it
    std::vector<std::string> lines;
    std::size_t at=0;
    long pauseAt=-1;                                       // "pause N": stop before the general's next activation once the record holds N lines
};

// One side at the table: the general or the person. Every answer goes into the record.
struct Seat : Player {
    Side side; Script& s;
    Player* ai=nullptr;                                  // the general; nullptr: the person decides
    AI advisor;                                          // what the general would do, offered to the person
    std::array<int,8>* lastActive=nullptr;               // the general's memory of front chits
    Seat(Side sd,Script& sc,const Plan_& plan):side(sd),s(sc),advisor(sd,plan.w){}
    char tag() const { return side==RED?'R':'W'; }
    // the next line of the record for this kind of decision, or nothing when the record is used up
    bool replay(const std::string& kind,std::string& payload){
        if(s.at>=s.lines.size()) return false;
        const std::string& line=s.lines[s.at];
        std::string head=std::string(1,tag())+" "+kind;
        if(line.compare(0,head.size(),head)!=0 || (line.size()>head.size() && line[head.size()]!=' '))
            throw BadInput{"the record says \""+line+"\" where the game asks for \""+head+"\""};
        payload=line.size()>head.size()?line.substr(head.size()+1):"";
        ++s.at;
        return true;
    }
    // VASSAL shows the general's activations one at a time: stop before the next one
    void pauseHere(const char* what,const std::string& chit){
        if(s.pauseAt>=0 && long(s.lines.size())>=s.pauseAt)
            throw NeedInput{"{\"kind\":\"pause\",\"side\":"+esc(SIDE_NAME[side])+",\"prompt\":"+esc(std::string("The general's ")+what)+",\"chit\":"+esc(chit)+"}"};
    }
    void write(const std::string& kind,const std::string& payload){
        s.lines.push_back(std::string(1,tag())+" "+kind+(payload.empty()?"":" "+payload));
        s.at=s.lines.size();
    }
    std::string ask(const std::string& kind,const std::string& prompt,const std::string& body){
        throw NeedInput{"{\"kind\":"+esc(kind)+",\"side\":"+esc(SIDE_NAME[side])+",\"prompt\":"+esc(prompt)+(body.empty()?"":","+body)+"}"};
    }
    template<class T,class F> static std::string list(const std::vector<T>& v,F f){ std::string o="["; for(std::size_t i=0;i<v.size();++i){ if(i) o+=','; o+=f(v[i]); } return o+"]"; }

    // ---------------------------------------------------------------- simple choices
    static std::string pickPrompt(std::string_view what){
        if(what=="red_partisan_hex") return "Random event: place a Red partisan in a White-held city.";
        if(what=="red_train_hex") return "Random event: place a Red armoured train with a supplied unit on a railway.";
        if(what=="red_terror_city") return "Random event (Red Terror): choose a city that becomes a Red city.";
        if(what=="flotilla_hex") return "Random event: place a river flotilla with a supplied unit on a river.";
        if(what=="tank_hex") return "Random event: place a White tank with a supplied unit.";
        if(what=="white_train_hex") return "Random event: place a White armoured train with a supplied unit on a railway.";
        if(what=="makhno_hex") return "Bring Makhno back: choose a hex in or next to the Makhno District.";
        if(what=="miracle_army") return "The Miracle of the Vistula: choose the eliminated Polish army that comes back in Warsaw.";
        if(what=="miracle_tank") return "The Miracle of the Vistula: place a White tank with a supplied Polish unit in Poland.";
        if(what=="miracle_train") return "The Miracle of the Vistula: place a White armoured train with a supplied Polish unit on a railway in Poland.";
        if(what=="typhus") return "Random event (typhus): choose a Red unit to disorder.";
        if(what=="peace_army") return "Peace with Poland: choose the Red army that stays to guard the border (it leaves the game).";
        return std::string(what);
    }
    Hex pickHex(Game& g,const char* what,const std::vector<Hex>& o) override {
        std::string k=std::string("hex ")+what,p;
        if(replay(k,p)) return hexText(p);
        if(ai || o.empty()){ Hex h=ai?ai->pickHex(g,what,o):Hex(-1); write(k,h<0?"-":label(h)); return h; }
        Hex sug=advisor.pickHex(g,what,o);
        ask("hex",pickPrompt(what),"\"name\":"+esc(k)+",\"hexes\":"+list(o,jl)+",\"suggest\":"+jo(sug)+",\"none\":true");
        return -1;
    }
    Uid pickUnit(Game& g,const char* what,const std::vector<Uid>& o) override {
        std::string k=std::string("unit ")+what,p;
        if(replay(k,p)) return unitText(p);
        if(ai || o.empty()){ Uid u=ai?ai->pickUnit(g,what,o):Uid(-1); write(k,u<0?"-":UNIT[u].id); return u; }
        Uid sug=advisor.pickUnit(g,what,o);
        ask("unit",pickPrompt(what),"\"name\":"+esc(k)+",\"units\":"+list(o,ju)+",\"suggest\":"+ju(sug));
        return -1;
    }
    int pickPartisan(Game& g,const std::vector<PartisanOption>& o) override {
        std::string p;
        if(replay("partisan",p)) return p=="-"?-1:std::stoi(p);
        if(ai || o.empty()){ int k=ai?ai->pickPartisan(g,o):-1; write("partisan",k<0?"-":std::to_string(k)); return k; }
        int sug=advisor.pickPartisan(g,o);
        ask("partisan","Random event: place a White partisan (choose the unit and the hex).",
            "\"options\":"+list(o,[](const PartisanOption& x){ return "["+ju(x.first)+","+jl(x.second)+"]"; })+",\"suggest\":"+std::to_string(sug)+",\"none\":true");
        return -1;
    }
    std::vector<int> redChits(Game& g,const std::vector<int>& f) override {
        std::string p;
        if(replay("chits",p)){ std::vector<int> v; for(auto& w:words(p)) v.push_back(std::stoi(w)); return v; }
        if(ai || f.size()<=2){ auto v=ai?ai->redChits(g,f):f; std::string t; for(int x:v) t+=(t.empty()?"":" ")+std::to_string(x); write("chits",t); return v; }
        auto sug=advisor.redChits(g,f);
        ask("chits","Choose the two fronts whose chits go into the cup this turn (fronts with a leader go in anyway).",
            "\"fronts\":"+list(f,[](int x){ return "["+std::to_string(x)+","+esc(BOX_NAME[x])+"]"; })+",\"suggest\":"+list(sug,[](int x){ return std::to_string(x); })+",\"count\":2");
        return {};
    }
    int firstChit(Game& g,Side sd,const std::vector<int>& c) override {
        std::string p;
        if(replay("first",p)) return std::stoi(p);
        if(ai || c.size()<=1){ int x=ai?ai->firstChit(g,sd,c):c[0]; write("first",std::to_string(x)); return x; }
        int sug=advisor.firstChit(g,sd,c);
        bool second=g.optionalRules && g.turn_i==0 && int(c.size())<int(activeWhiteChits(g).size());
        ask("first",second?"The Whites get the first two action phases of turn 1 (21.2): choose your second chit.":"You have the initiative: choose the chit that is played first.",
            "\"chits\":"+list(c,[](int x){ return "["+std::to_string(x)+","+esc(chitName(x))+"]"; })+",\"suggest\":"+std::to_string(sug));
        return 0;
    }
    int fieldStaff(Game& g,const std::vector<int>& f) override {
        std::string p;
        if(replay("staff",p)) return p=="-"?-1:std::stoi(p);
        if(ai || f.empty()){ int x=ai?ai->fieldStaff(g,f):-1; write("staff",x<0?"-":std::to_string(x)); return x; }
        int sug=advisor.fieldStaff(g,f);
        ask("staff","The Field Staff chit: choose a front that has not been activated yet to activate now.",
            "\"fronts\":"+list(f,[](int x){ return "["+std::to_string(x)+","+esc(BOX_NAME[x])+"]"; })+",\"suggest\":"+std::to_string(sug));
        return -1;
    }
    bool leaderToFieldStaff(Game& g,Uid l) override {
        std::string p;
        if(replay("leaderbox",p)) return p=="fs";
        if(ai){ bool b=ai->leaderToFieldStaff(g,l); write("leaderbox",b?"fs":"roll"); return b; }
        ask("yesno",std::string("Random event: Red leader ")+UNIT[l].name+". Put him in the Field Staff box, or roll for his front?",
            "\"name\":\"leaderbox\",\"yes\":\"fs\",\"no\":\"roll\",\"yesText\":\"Field Staff\",\"noText\":\"Roll for a front\",\"suggest\":\"roll\"");
        return false;
    }
    Hex redTrain(Game& g,const std::vector<Hex>& o) override {
        std::string p;
        if(replay("train",p)) return hexText(p);
        if(ai || o.empty()){ Hex h=ai?ai->redTrain(g,o):Hex(-1); write("train",h<0?"-":label(h)); return h; }
        Hex sug=advisor.redTrain(g,o);
        ask("hex","The Red Train: choose its hex (on a railway joined to Moscow, free of the enemy).",
            "\"name\":\"train\",\"hexes\":"+list(o,jl)+",\"suggest\":"+jo(sug)+",\"none\":true");
        return -1;
    }
    Uid loss(Game& g,const std::vector<Uid>& c) override {
        std::string p;
        if(replay("loss",p)) return unitText(p);
        if(ai || c.size()==1){ Uid u=ai?ai->loss(g,c):c[0]; write("loss",UNIT[u].id); return u; }
        Uid sug=advisor.loss(g,c);
        ask("unit","Combat: choose which of your largest units takes the step loss.",
            "\"name\":\"loss\",\"units\":"+list(c,ju)+",\"suggest\":"+ju(sug));
        return c[0];
    }
    Hex retreat(Game& g,Uid u,const RetreatEnds& e) override {
        std::string p;
        if(replay("retreat "+std::string(UNIT[u].id),p)) return hexText(p);
        std::string k="retreat "+std::string(UNIT[u].id);
        if(ai || e.empty()){ Hex h=ai?ai->retreat(g,u,e):Hex(-1); write(k,h<0?"-":label(h)); return h; }
        Hex sug=advisor.retreat(g,u,e);
        ask("retreat",std::string("Retreat ")+UNIT[u].name+" two hexes (each enemy-ZOC hex passed costs a step; ending in one eliminates it; it must end in supply if it can, 11.6).",
            "\"unit\":"+ju(u)+",\"ends\":"+list(e,[](const RetreatEnd& r){ return "["+jl(r.end)+","+std::to_string(r.extra)+","+(r.dies?"true":"false")+"]"; })+",\"suggest\":"+jo(sug));
        return -1;
    }
    std::vector<Uid> advance(Game& g,const std::vector<Uid>& surv,Hex t) override {
        std::string p;
        if(replay("advance",p)){ std::vector<Uid> v; for(auto& w:split(p,',')) v.push_back(unitOf(w)); return v; }
        if(ai || surv.empty()){ auto v=ai?ai->advance(g,surv,t):std::vector<Uid>{}; write("advance",csv(v)); return v; }
        auto sug=advisor.advance(g,surv,t);
        ask("units",std::string("The hex ")+label(t)+" is empty: choose the units that advance into it (or none).",
            "\"name\":\"advance\",\"units\":"+list(surv,ju)+",\"suggest\":"+list(sug,ju)+",\"min\":0,\"max\":"+std::to_string(surv.size())+",\"hex\":"+jl(t));
        return {};
    }
    std::pair<Uid,Uid> defendSupport(Game& g,const Plan& plan) override {
        std::string p;
        if(replay("support",p)){ auto w=words(p); return {unitText(w.at(0)),unitText(w.at(1))}; }
        std::vector<Uid> air,nav;
        for(Uid a=0;a<NU;++a){
            if(UNIT[a].type==AIRCRAFT && UNIT[a].side==side && g.airOk(a,plan.defenders)) air.push_back(a);
            if(side==WHITE && UNIT[a].type==NAVAL_FLOTILLA && g.navalOk(a,plan.target,plan.defenders)) nav.push_back(a);
        }
        if(ai || (air.empty() && nav.empty())){
            auto r=ai?ai->defendSupport(g,plan):std::pair<Uid,Uid>{-1,-1};
            write("support",std::string(r.first<0?"-":UNIT[r.first].id)+" "+(r.second<0?"-":UNIT[r.second].id)); return r;
        }
        auto sug=advisor.defendSupport(g,plan);
        ask("support",std::string("You are attacked at ")+label(plan.target)+" by "+ids(plan.attackers)+": add an aircraft or a naval flotilla to the defence?",
            "\"air\":"+list(air,ju)+",\"naval\":"+list(nav,ju)+",\"suggest\":["+(sug.first<0?"\"-\"":ju(sug.first))+","+(sug.second<0?"\"-\"":ju(sug.second))+"],\"hex\":"+jl(plan.target));
        return {-1,-1};
    }
    Uid tsarRally(Game& g,const std::vector<Uid>& o) override {
        std::string p;
        if(replay("tsar",p)) return unitText(p);
        if(ai || o.empty()){ Uid u=ai?ai->tsarRally(g,o):Uid(-1); write("tsar",u<0?"-":UNIT[u].id); return u; }
        Uid sug=advisor.tsarRally(g,o);
        ask("unit","The Tsar lives: choose one disordered AFSR or Siberian infantry unit to rally.",
            "\"name\":\"tsar\",\"units\":"+list(o,ju)+",\"suggest\":"+ju(sug)+",\"none\":true");
        return -1;
    }
    std::vector<Uid> removeGarrisons(Game& g,Side sd,const std::vector<Uid>& x) override {
        std::string p;
        if(replay("garrisons",p)){ std::vector<Uid> v; for(auto& w:split(p,',')) v.push_back(unitOf(w)); return v; }
        if(ai || x.empty()){ auto v=ai?ai->removeGarrisons(g,sd,x):std::vector<Uid>{}; write("garrisons",csv(v)); return v; }
        auto sug=advisor.removeGarrisons(g,sd,x);
        ask("units","Logistics: you may take garrisons off the map (they can be placed again later).",
            "\"name\":\"garrisons\",\"units\":"+list(x,ju)+",\"suggest\":"+list(sug,ju)+",\"min\":0,\"max\":"+std::to_string(x.size()));
        return {};
    }
    Hex reinforce(Game& g,Uid u,const std::vector<Hex>& h) override {
        std::string k="reinforce "+std::string(UNIT[u].id),p;
        if(replay(k,p)) return hexText(p);
        if(ai || h.empty() || (h.size()==1 && h[0]==P_AVAIL)){ Hex x=ai?ai->reinforce(g,u,h):(h.empty()?Hex(-1):h[0]); write(k,x==-1?"-":(x==P_AVAIL?"avail":label(x))); return x; }
        Hex sug=advisor.reinforce(g,u,h);
        ask("hex",std::string("Place ")+UNIT[u].name+" (reinforcement or replacement).",
            "\"name\":"+esc(k)+",\"hexes\":"+list(h,jl)+",\"suggest\":"+jo(sug)+",\"none\":true,\"unit\":"+ju(u));
        return -1;
    }
    std::vector<Uid> replacements(Game& g,Side sd,const std::vector<Uid>& o,int n) override {
        std::string p;
        if(replay("replace",p)){ std::vector<Uid> v; for(auto& w:split(p,',')) v.push_back(unitOf(w)); return v; }
        if(ai || o.empty() || n<=0){ auto v=ai?ai->replacements(g,sd,o,n):std::vector<Uid>{}; write("replace",csv(v)); return v; }
        auto sug=advisor.replacements(g,sd,o,n);
        ask("units","Replacements: choose up to "+std::to_string(n)+" eliminated units to bring back (they return disordered).",
            "\"name\":\"replace\",\"units\":"+list(o,ju)+",\"suggest\":"+list(sug,ju)+",\"min\":0,\"max\":"+std::to_string(n));
        return {};
    }
    bool yesno(Game& g,const char* kind,const std::string& prompt,bool(Player::*f)(Game&),const char* yes,const char* no){
        std::string p;
        if(replay(kind,p)) return p=="yes";
        if(ai){ bool b=(ai->*f)(g); write(kind,b?"yes":"no"); return b; }
        bool sug=(advisor.*f)(g);
        ask("yesno",prompt,std::string("\"name\":")+esc(kind)+",\"yes\":\"yes\",\"no\":\"no\",\"yesText\":"+esc(yes)+",\"noText\":"+esc(no)+",\"suggest\":"+(sug?"\"yes\"":"\"no\""));
        return false;
    }
    bool miracle(Game& g) override { return yesno(g,"miracle","Declare the Miracle of the Vistula now (once a game)?",&Player::miracle,"Declare it","Not now"); }
    bool tryPeace(Game& g) override { return yesno(g,"peace","Try for peace with Poland (on 1-3 Poland leaves the war for good, which also ends the road to the resource victory)?",&Player::tryPeace,"Try for peace","Fight on"); }
    bool eventAsLeader(Game& g) override { return yesno(g,"leader","Your random event cannot happen now: take a Red leader instead (21.4)?",&Player::eventAsLeader,"Take a leader","No event"); }
    bool cavalryRaid(Game& g) override { return yesno(g,"raid","Random event: take the Cavalry Raid marker, or the Amphibious Invasion marker?",&Player::cavalryRaid,"Cavalry raid","Amphibious invasion"); }

    bool endRaid(Game& g,Uid u) override {
        std::string k="endraid "+std::string(UNIT[u].id),p;
        if(replay(k,p)) return p=="yes";
        if(ai){ bool b=ai->endRaid(g,u); write(k,b?"yes":"no"); return b; }
        ask("yesno",std::string("Your raider ")+UNIT[u].name+" is in normal supply: take the Cavalry Raid marker off (20.4)? With it the unit has no zone of control, may attack only a lone garrison or partisan, and cannot rally.",
            "\"name\":"+esc(k)+",\"yes\":\"yes\",\"no\":\"no\",\"yesText\":\"Take it off\",\"noText\":\"It goes on raiding\",\"suggest\":\"yes\"");
        return true;
    }
    Uid excess(Game& g,Side whose,const std::vector<Uid>& o) override {
        std::string p;
        if(replay("excess",p)) return unitText(p);
        if(ai || o.size()==1){ Uid u=ai?ai->excess(g,whose,o):o[0]; write("excess",UNIT[u].id); return u; }
        Uid sug=advisor.excess(g,whose,o);
        ask("unit",whose==side?"Too many units in "+label(g.loc[o[0]])+" for the stacking limits (9.1): choose the one that is eliminated.":
            "The Reds have lost the leader who allowed the stack in "+label(g.loc[o[0]])+" (9.7): choose the unit that is eliminated.",
            "\"name\":\"excess\",\"units\":"+list(o,ju)+",\"suggest\":"+ju(sug)+",\"hex\":"+jl(g.loc[o[0]]));
        return -1;
    }

    // ---------------------------------------------------------------- strategic movement (10.2)
    void strategic(Game& g,Side sd,StrategicMove& sm) override {
        std::string p;
        sm.record=nullptr;
        for(;;){
            if(replay("strategic",p)){
                if(p=="end") return;
                auto w=words(p);
                bool ok=w.at(0)=="gold"?sm.gold(hexText(w.at(1))):sm.byMode(unitOf(w.at(1)),hexText(w.at(2)),w[0]=="rail"?Game::RAIL:w[0]=="river"?Game::RIVERS:Game::SEAS);
                if(!ok) throw BadInput{"strategic move not allowed: "+p};
                continue;
            }
            if(ai){
                pauseHere("strategic movement","");
                sm.record=[this](const std::string& a){ write("strategic",a); };
                ai->strategic(g,sd,sm);
                sm.record=nullptr;
                write("strategic","end");
                return;
            }
            std::string units="[";
            bool first=true;
            for(Uid u=0;u<NU;++u){
                if(!g.onMap(u) || g.side(u)!=sd || !isType(u,INF_CAV) || sm.moved[u]) continue;
                std::string modes;
                for(int m:{Game::RAIL,Game::RIVERS,Game::SEAS}){
                    HexSet r=sm.reach(u,m);
                    if(m!=Game::SEAS && !sm.railOk(u)) r.reset();
                    if(m==Game::SEAS){ int s=HEX[g.loc[u]].port; if(s && sm.seaMp[s]+g.manpower(u)>4) r.reset(); }
                    if(r.none()) continue;
                    std::string hs; for(Hex h=0;h<NH;++h) if(r[std::size_t(h)]) hs+=(hs.empty()?"":",")+jl(h);
                    modes+=std::string(modes.empty()?"":",")+"\""+(m==Game::RAIL?"rail":m==Game::RIVERS?"river":"sea")+"\":["+hs+"]";
                }
                if(modes.empty()) continue;
                units+=std::string(first?"":",")+"{\"id\":"+ju(u)+","+modes+"}"; first=false;
            }
            units+="]";
            std::string gold="[]";
            if(!sm.goldMoved && g.goldSide==sd){
                HexSet r=g.stratReach(-1,Game::BOTH,true);
                std::vector<Hex> v; for(Hex h=0;h<NH;++h) if(r[std::size_t(h)] && h!=g.goldHex) v.push_back(h);
                gold=list(v,jl);
            }
            std::string limits=sd==RED?"\"Red rail and river: "+std::to_string(9-sm.railMp)+" of 9 manpower left\"":
                "\"AFSR: "+std::to_string(2-sm.afsrMp)+" of 2, Siberian: "+std::to_string(2-sm.sibMp)+" of 2 manpower left by rail and river; 4 by sea on each sea\"";
            ask("strategic","Strategic movement: move units by rail, river or sea between your cities, then press Done.",
                "\"units\":"+units+",\"gold\":"+gold+",\"limits\":"+limits+",\"over\":"+list(sm.overFull(),jl));
        }
    }

    // ---------------------------------------------------------------- an activation (movement, then combat)
    void activate(Game& g,Activation& act) override {
        std::string p;
        bool started=false;
        for(;;){
            if(replay("act",p)){
                if(!started && lastActive && isFront(act.chit)) (*lastActive)[act.chit]=g.turn_i;
                started=true;
                if(p=="end") return;
                auto w=words(p);
                bool ok=false;
                if(w.at(0)=="move") ok=act.move(unitOf(w.at(1)),hexText(w.at(2)));
                else if(w[0]=="garrison"){ Uid u=unitOf(w.at(1)); ok=g.onMap(u) && act.garrison(u,w.size()>2?hexText(w[2]):g.loc[u]); }
                else if(w[0]=="raid") ok=act.raid(unitOf(w.at(1)));
                else if(w[0]=="land"){ std::vector<Uid> v; for(auto& x:split(w.at(2),'+')) v.push_back(unitOf(x)); ok=act.land(v,hexText(w.at(1))); }
                else if(w[0]=="stop"){ act.endMovement(); ok=true; }
                else if(w[0]=="attack"){
                    std::vector<Uid> a; for(auto& x:split(w.at(2),'+')) a.push_back(unitOf(x));
                    ok=act.attack(a,hexText(w.at(1)),unitText(w.at(3)),unitText(w.at(4)));
                }
                if(!ok) throw BadInput{"not allowed: "+p};
                continue;
            }
            if(ai){
                pauseHere("activation",chitName(act.chit));
                act.record=[this](const std::string& a){ write("act",a); };
                ai->activate(g,act);
                act.record=nullptr;
                write("act","end");
                return;
            }
            ask("activation",std::string(chitName(act.chit))+" activation: move units (click a unit, then a ringed hex), then attack; press Done when finished.",activationJson(g,act));
        }
    }
    std::string activationJson(Game& g,Activation& act){
        std::string o="\"chit\":"+esc(chitName(act.chit))+",\"combat\":"+(act.combatStarted?"true":"false")+",\"units\":[";
        bool first=true;
        for(Uid u:act.units){
            if(!g.onMap(u)) continue;
            auto cities=act.garrisonCities(u);
            o+=std::string(first?"":",")+"{\"id\":"+ju(u)+",\"moved\":"+(act.moved[u]?"true":"false")+",\"attacked\":"+(act.attacked[u]?"true":"false")+",\"garrison\":"+(cities.empty()?"false":"true")+",\"cities\":"+list(cities,jl);
            first=false;
            if(act.canRaid(u)) o+=",\"raid\":true";
            if(auto l=act.landings(u);!l.empty()) o+=",\"land\":"+list(l,jl);
            if(!act.combatStarted && !act.moved[u]){
                Reach d=act.allDestinations(u);          // the full hexes, too, that others can still leave (9.1)
                std::string hs; for(Hex h:d.order) if(h!=g.loc[u]) hs+=(hs.empty()?"":",")+jl(h);
                o+=",\"to\":["+hs+"]";
            }
            o+="}";
        }
        o+="],\"over\":"+list(act.overFull(),jl)+",\"targets\":[";
        // attacks as the board will stand once movement ends (over-stacked units and lone trains,
        // flotillas and tanks are gone then: 9.1, 20.3, 20.12, 20.13)
        std::unique_ptr<Game> gc; std::unique_ptr<Activation> ac;
        const Game* G=&g; const Activation* A=&act;
        Player quiet; Players nobody; nobody.red=&quiet; nobody.white=&quiet;       // asks no questions
        if(!act.combatStarted){
            gc=std::make_unique<Game>(g); gc->keepLog=false; gc->trace=nullptr; gc->rng.trace=nullptr;
            ac=std::make_unique<Activation>(*gc,nobody,act); ac->endMovement();
            G=gc.get(); A=ac.get();
        }
        std::vector<Hex> ts; std::vector<std::vector<Uid>> who;
        for(Uid u:A->units) if(G->onMap(u) && !A->attacked[u]) for(Hex n:neighbours(G->loc[u]))
            if(!A->hit[std::size_t(n)] && G->mayAttack(u,n)){
                auto it=std::find(ts.begin(),ts.end(),n);
                if(it==ts.end()){ ts.push_back(n); who.push_back({u}); } else who[std::size_t(it-ts.begin())].push_back(u);
            }
        for(std::size_t i=0;i<ts.size();++i){
            auto dfn=G->defenders(ts[i],act.side); for(Uid d:G->stragglers(ts[i],act.side)) dfn.push_back(d);
            o+=std::string(i?",":"")+"{\"hex\":"+jl(ts[i])+",\"attackers\":"+list(who[i],ju)+",\"defenders\":"+list(dfn,ju)+"}";
        }
        std::vector<Uid> air,nav;
        for(Uid a=0;a<NU;++a){
            if(UNIT[a].type==AIRCRAFT && UNIT[a].side==act.side && g.loc[a]==P_AVAIL && !g.used[a]) air.push_back(a);
            if(act.side==WHITE && UNIT[a].type==NAVAL_FLOTILLA && g.loc[a]==P_AVAIL && !g.used[a]) nav.push_back(a);
        }
        return o+"],\"air\":"+list(air,ju)+",\"naval\":"+list(nav,ju);
    }
};

// odds and possible results of an attack, for the page to show before it is made
inline std::string oddsJson(Game& g,const std::vector<Uid>& att,Hex target,Uid air,Uid nav){
    Plan p=g.combatPlan(att,target,air,-1,nav,-1);
    if(!g.planOk(p)) return "{\"ok\":false}";
    int col=g.oddsColumn(p);
    int counts[7]{};
    for(int a=1;a<=6;++a) for(int d=1;d<=6;++d) ++counts[g.resolve(p,a,d).result];
    std::string o="{\"ok\":true,\"column\":"+esc(COLUMNS[col+2])+",\"results\":{";
    bool first=true;
    for(int r=0;r<7;++r) if(counts[r]){ o+=std::string(first?"":",")+esc(RESULT_NAME[r])+":"+std::to_string(counts[r]); first=false; }
    return o+"}}";
}

inline std::string boardJson(const Game& g){
    std::string o="\"turn\":"+esc(g.turn())+",\"turnIndex\":"+std::to_string(g.turn_i)+",\"scenario\":"+esc(g.scenario==S_1918_19?"1918-19":"1918-21");
    o+=",\"initiative\":"+esc(SIDE_NAME[g.initiative])+",\"winner\":"+esc(SIDE_NAME[g.winner])+",\"withdrawal\":"+std::to_string(g.withdrawal);
    static const char* PL[4]={"neutral","at war","conquered","at peace"};
    o+=",\"poland\":"+esc(PL[g.poland])+",\"resources\":{\"Red\":"+std::to_string(g.resources(RED))+",\"White\":"+std::to_string(g.resources(WHITE))+"}";
    o+=",\"gold\":{\"hex\":"+jl(g.goldHex)+",\"side\":"+esc(SIDE_NAME[g.goldSide])+"},\"redTrain\":"+(g.redTrain>=0?jl(g.redTrain):"null");
    o+=",\"makhno\":"+esc(SIDE_NAME[g.makhnoSide])+",\"tsar\":"+(g.tsarAlive?"true":"false")+",\"tsarDie\":"+std::to_string(g.tsarDie)+",\"optional\":"+(g.optionalRules?"true":"false")+",\"redVerdun\":"+(g.redVerdun?"true":"false")+",\"wrangel\":"+(g.wrangel?"true":"false");
    o+=",\"seas\":{"; for(int s=1;s<=4;++s) o+=std::string(s>1?",":"")+esc(SEA_LABEL[s])+":"+esc(SIDE_NAME[g.sea[std::size_t(s)]]); o+="}";
    o+=",\"leaders\":{"; bool f=true; for(int b=1;b<=7;++b) if(g.leaders[std::size_t(b)]>=0){ o+=std::string(f?"":",")+esc(BOX_NAME[b])+":"+ju(g.leaders[std::size_t(b)]); f=false; } o+="}";
    o+=",\"units\":["; for(Uid u=0;u<NU;++u){ if(u) o+=','; o+="["+ju(u)+","+jl(g.loc[u])+","+(g.dis[u]?"1":"0")+","+(g.done[u]?"1":"0")+"]"; } o+="]";
    o+=",\"control\":{"; f=true; for(Hex h=0;h<NH;++h) if(g.control[h]){ o+=std::string(f?"":",")+jl(h)+":"+esc(SIDE_NAME[g.control[h]]); f=false; } o+="}";
    o+=",\"terror\":["; f=true; for(Hex h=0;h<NH;++h) if(g.redTerror[h]){ o+=std::string(f?"":",")+jl(h); f=false; } o+="]";
    o+=std::string(",\"markers\":{\"raid\":")+(g.mkCavalryRaid?"true":"false")+",\"amphib\":"+(g.mkAmphib?"true":"false")+"},\"raiding\":[";
    f=true; for(Uid u=0;u<NU;++u) if(g.raiding[u]){ o+=std::string(f?"":",")+ju(u); f=false; } o+="]";
    o+=",\"logCount\":"+std::to_string(g.log.size());
    o+=",\"log\":["; std::size_t from=g.log.size()>400?g.log.size()-400:0; for(std::size_t i=from;i<g.log.size();++i) o+=(i>from?",":"")+esc(g.log[i]); o+="]";
    return o;
}

inline Judge& theJudge(){ static Judge j; return j; }   // set once by the page (reds_set_judge): the look-ahead's judge

struct Request {
    std::uint64_t seed=1; int scenario=S_1918_21; Side human=RED; int think=0;
    bool optional=false;                                 // "optional 1": rules 21.1-21.4. Without the line: a game begun before they were in
    Plan_ plan[3];
    Script script;
    std::string query;                                   // "odds T A1+A2 air naval": only the odds of an attack
};
inline Request parse(const std::string& text){
    Request r; std::istringstream in(text); std::string line; int planFor=0; bool rec=false;
    while(std::getline(in,line)){
        if(!line.empty() && line.back()=='\r') line.pop_back();
        if(rec){ if(!line.empty()) r.script.lines.push_back(line); continue; }
        auto w=words(line); if(w.empty()) continue;
        if(planFor){
            if(w[0]=="end"){ planFor=0; continue; }
            for(int i=0;i<WEIGHTS;++i) if(w[0]==WEIGHT_NAME[i] && w.size()>1) r.plan[planFor].w[std::size_t(i)]=std::stod(w[1]);
            continue;
        }
        if(w[0]=="seed") r.seed=std::stoull(w.at(1));
        else if(w[0]=="scenario") r.scenario=w.at(1)=="1918-19"?S_1918_19:S_1918_21;
        else if(w[0]=="human") r.human=w.at(1)=="white"?WHITE:w[1]=="none"?NO_SIDE:RED;
        else if(w[0]=="think") r.think=std::stoi(w.at(1));
        else if(w[0]=="optional") r.optional=w.at(1)=="1";
        else if(w[0]=="plan") planFor=w.at(1)=="white"?WHITE:RED;
        else if(w[0]=="odds") r.query=line;
        else if(w[0]=="pause") r.script.pauseAt=std::stol(w.at(1));
        else if(w[0]=="record") rec=true;
    }
    return r;
}

// Plays the record from the start, then on until the person has to decide.
inline std::string run(const Request& rq,std::string& error){
    Script script=rq.script; script.at=0;
    Game g(rq.seed,rq.scenario,0,false,rq.optional);
    Seat red(RED,script,rq.plan[RED]),white(WHITE,script,rq.plan[WHITE]);
    std::unique_ptr<Player> gen[3];
    for(Side s:{RED,WHITE}){
        Seat& seat=s==RED?red:white;
        if(s==rq.human) continue;
        if(rq.think>0){
            auto t=std::make_unique<Thinker>(s,rq.plan[s]); t->budget=rq.think; t->foes={rq.plan[other(s)]}; t->dice=rq.seed*31+std::uint64_t(s);
            if(theJudge().ready()){ t->judge=&theJudge(); t->ahead=2; }
            seat.lastActive=&t->ai.lastActive; gen[s]=std::move(t);
        } else { auto a=std::make_unique<AI>(s,rq.plan[s].w); seat.lastActive=&a->lastActive; gen[s]=std::move(a); }
        seat.ai=gen[s].get();
    }
    Players p; p.red=&red; p.white=&white;
    std::string pending="null";
    try {
        playGame(g,p);
    } catch(const NeedInput& n){ pending=n.json; }
    catch(const BadInput& b){ error=b.why; return ""; }
    catch(const std::exception& e){ error=std::string("the game stopped: ")+e.what(); return ""; }
    if(script.at<script.lines.size()){ error="the record goes on after the game stopped"; return ""; }
    std::string o="{"+boardJson(g)+",\"pending\":"+pending+",\"record\":[";
    for(std::size_t i=0;i<script.lines.size();++i) o+=(i?",":"")+esc(script.lines[i]);
    return o+"]";
}

}

using namespace reds;
static std::string answer;

// The map and the counters for the page to draw: from the engine's own tables, so the two never differ.
WEB_API const char* reds_data(){
    static const char* T[]={"clear","forest","swamp","mountain","desert","lake","sea"};
    static const char* RG[]={"","Russia","Poland","Baltic","Transcaucasus"};
    static const char* CT[]={"","city","red","red_resource","resource"};
    static const char* KR[]={"","D","K","O","S","T","U"};
    static const char* SP[]={"","Red","AFSR","Siberian","North","Islamic","Northwest","Polish"};
    static const char* FA[]={"","AFSR","AIF","Estonia","Finnish","Freikorps","Islamic","Makhno","Nationalist","North","Northwest","Polish","Red","Siberian","Ukraine"};
    static const char* TY[]={"infantry","cavalry","partisan","garrison","armored_train","river_flotilla","naval_flotilla","aircraft","tank","leader"};
    static const char* SZ[]={"","G","X","XX","XXX","XXXX"};
    std::string o="{\"hexes\":[";
    for(Hex h=0;h<NH;++h){
        const auto& v=HEX[h];
        o+=std::string(h?",":"")+"["+jl(h)+","+std::to_string(v.x)+","+std::to_string(v.y)+","+esc(T[v.terrain])+","+esc(BOX_NAME[v.front])+","+esc(RG[v.region])+","+esc(CT[v.city])
          +","+esc(SEA_LABEL[v.port])+","+esc(KR[v.krug])+","+esc(SP[v.supply])+","+(v.west?"1":"0")+","+(v.makhno?"1":"0")+","+esc(v.name)+"]";
    }
    o+="],\"sides\":[";                                   // [a, b, rail, river kind, water kind, front, national, occupation]
    bool first=true;
    for(Hex h=0;h<NH;++h) for(int k=0;k<6 && NB[h][k]>=0;++k){
        Hex n=NB[h][k]; int f=SIDE[h][k];
        if(n<h || !f) continue;
        o+=std::string(first?"":",")+"["+jl(h)+","+jl(n)+","+std::to_string(f&1)+","+std::to_string((f>>1)&3)+","+std::to_string((f>>3)&3)+","+std::to_string((f>>5)&1)+","+std::to_string((f>>6)&1)+","+std::to_string((f>>7)&1)+"]";
        first=false;
    }
    o+="],\"units\":[";                                   // [id, name, side, faction, type, size, mp, att, def, mp_d, att_d, def_d, steps, krug]
    for(Uid u=0;u<NU;++u){
        const auto& x=UNIT[u];
        auto n=[](int v){ return v==NONE?std::string("null"):std::to_string(v); };
        o+=std::string(u?",":"")+"["+ju(u)+","+esc(x.name)+","+esc(SIDE_NAME[x.side])+","+esc(FA[x.faction])+","+esc(TY[x.type])+","+esc(SZ[x.size])
          +","+n(x.mp)+","+n(x.att)+","+n(x.def)+","+n(x.mp_d)+","+n(x.att_d)+","+n(x.def_d)+","+n(x.steps)+","+esc(KR[x.krug])+"]";
    }
    answer=o+"]}";
    return answer.c_str();
}

// The look-ahead's judge for the page (judge.bin: Judge::size floats); returns 1 when taken.
WEB_API int reds_set_judge(const float* data,int n){
    try { theJudge().load(data,n); return 1; } catch(const std::exception&){ return 0; }
}

// The whole game step for the page: request text in, JSON out (see the top of this file).
WEB_API const char* reds_step(const char* text){
    Request rq=parse(text);
    std::string error;
    if(!rq.query.empty()){                               // the odds of an attack the person is putting together
        std::string out;
        Script s=rq.script; s.at=0;
        try {
            auto w=words(rq.query);
            Game g(rq.seed,rq.scenario,0,false,rq.optional);
            Seat red(RED,s,rq.plan[RED]),white(WHITE,s,rq.plan[WHITE]);
            Players p; p.red=&red; p.white=&white;
            try { playGame(g,p); } catch(const NeedInput&){}     // the record up to where the person stands
            std::vector<Uid> a; for(auto& x:split(w.at(2),'+')) a.push_back(unitOf(x));
            out=oddsJson(g,a,hexText(w.at(1)),unitText(w.at(3)),unitText(w.at(4)));
        } catch(const std::exception& e){ out=std::string("{\"ok\":false,\"why\":")+esc(e.what())+"}"; }
        answer=out;
        return answer.c_str();
    }
    std::string out=run(rq,error);
    if(!error.empty() && !rq.script.lines.empty()){       // the person's last line cannot be played: drop it and say why
        Request again=rq; again.script.lines.pop_back();
        std::string e2;
        out=run(again,e2);
        if(!e2.empty()){ answer="{\"fatal\":"+esc(error+"; "+e2)+"}"; return answer.c_str(); }
        out+=",\"error\":"+esc(error);
    } else if(!error.empty()){ answer="{\"fatal\":"+esc(error)+"}"; return answer.c_str(); }
    answer=out+"}";
    return answer.c_str();
}

#if !defined(__EMSCRIPTEN__) && !defined(REDS_LIBRARY)
// A test on the desktop: plays a whole game through reds_step, the person always taking the general's
// suggestion (or Done), and checks that the record plays back to the same end.
//   web_test <seed> <red|white> [think]
#include <cstdio>
#include <iostream>
#include <iterator>
static std::string field(const std::string& json,const std::string& key){
    auto i=json.find("\""+key+"\":"); if(i==std::string::npos) return "";
    i+=key.size()+3;
    if(json[i]=='"'){ auto j=json.find('"',i+1); return json.substr(i+1,j-i-1); }
    auto j=json.find_first_of(",}]",i); return json.substr(i,j-i);
}
int main(int argc,char** argv){
    if(argc>1 && std::string(argv[1])=="raw"){           // a request on stdin, the answer on stdout
        std::string req((std::istreambuf_iterator<char>(std::cin)),std::istreambuf_iterator<char>());
        std::fputs(reds_step(req.c_str()),stdout);
        return 0;
    }
    std::uint64_t seed=argc>1?std::stoull(argv[1]):1; std::string side=argc>2?argv[2]:"red"; int think=argc>3?std::atoi(argv[3]):0;
    std::vector<std::string> rec;
    auto request=[&]{ std::string r="seed "+std::to_string(seed)+"\nscenario 1918-21\nhuman "+side+"\nthink "+std::to_string(think)+"\noptional 1\nrecord\n"; for(auto& l:rec) r+=l+"\n"; return r; };
    int asks=0;
    for(;;){
        std::string out=reds_step(request().c_str());
        if(out.find("\"fatal\"")!=std::string::npos){ std::printf("FATAL after %d questions: %s\n",asks,out.c_str()); return 1; }
        if(out.find("\"error\"")!=std::string::npos){ std::printf("ERROR %s\n",field(out,"error").c_str()); return 1; }
        // the record as the engine gave it back
        rec.clear();
        auto r=out.find("\"record\":["); std::size_t i=r+10;
        while(out[i]!=']'){ auto j=out.find('"',i+1); rec.push_back(out.substr(i+1,j-i-1)); i=j+1; if(out[i]==',') ++i; }
        auto pi=out.find("\"pending\":");
        if(out.compare(pi+10,4,"null")==0){ std::printf("game over after %d questions: winner %s, turn %s, %zu lines\n",asks,field(out,"winner").c_str(),field(out,"turn").c_str(),rec.size()); break; }
        std::string pend=out.substr(pi+10);
        std::string kind=field(pend,"kind"); char tag=side=="red"?'R':'W';
        ++asks;
        std::string line;
        if(kind=="activation"){
            // move the first unit that can move (once per activation), then make the first attack offered, then Done
            line=std::string(1,tag)+" act end";
            static std::string lastChitAt; std::string here=std::to_string(rec.size());
            auto to=pend.find("\"to\":[\"");
            bool movedOne=false;
            for(std::size_t k=rec.size();k-->0 && rec[k].rfind(std::string(1,tag)+" act ",0)==0;) if(rec[k].find(" act move ")!=std::string::npos) movedOne=true;
            auto tg=pend.find("\"targets\":[{");
            if(to!=std::string::npos && !movedOne && pend.find("\"combat\":false")!=std::string::npos){
                auto idp=pend.rfind("\"id\":\"",to); std::string id=pend.substr(idp+6,pend.find('"',idp+6)-idp-6);
                line=std::string(1,tag)+" act move "+id+" "+pend.substr(to+7,4);
            } else if(tg!=std::string::npos){
                std::string hx=pend.substr(pend.find("\"hex\":\"",tg)+7,4);
                auto a=pend.find("\"attackers\":[",tg),b=pend.find(']',a); std::string t; for(char c:pend.substr(a+13,b-a-13)) if(c!='"') t+=c==','?'+':c;
                if(auto v=split(t,'+');v.size()>1){          // 11.2: partisans attack alone
                    std::string u; for(auto& x:v) if(UNIT[unitOf(x)].type!=PARTISAN) u+=(u.empty()?"":"+")+x;
                    t=u.empty()?v[0]:u;
                }
                line=std::string(1,tag)+" act attack "+hx+" "+t+" - -";
            }
            (void)lastChitAt; (void)here;
        }
        else if(kind=="strategic") line=std::string(1,tag)+" strategic end";
        else {
            std::string name=field(pend,"name"),sug=field(pend,"suggest");
            if(kind=="hex"||kind=="unit") line=std::string(1,tag)+" "+name+" "+(sug.empty()?"-":sug);
            else if(kind=="yesno") line=std::string(1,tag)+" "+name+" "+sug;
            else if(kind=="partisan") line=std::string(1,tag)+" partisan "+sug;
            else if(kind=="first") line=std::string(1,tag)+" first "+sug;
            else if(kind=="staff") line=std::string(1,tag)+" staff "+sug;
            else if(kind=="chits"){ auto a=pend.find("\"suggest\":["),b=pend.find(']',a); std::string v=pend.substr(a+11,b-a-11); for(char& c:v) if(c==',') c=' '; line=std::string(1,tag)+" chits "+v; }
            else if(kind=="retreat") line=std::string(1,tag)+" retreat "+field(pend,"unit")+" "+sug;
            else if(kind=="units"){ auto a=pend.find("\"suggest\":["),b=pend.find(']',a); std::string t; for(char c:pend.substr(a+11,b-a-11)) if(c!='"') t+=c; line=std::string(1,tag)+" "+name+(t.empty()?"":" "+t); }
            else if(kind=="support") line=std::string(1,tag)+" support - -";
            else { std::printf("unknown question %s\n",pend.substr(0,200).c_str()); return 1; }
        }
        rec.push_back(line);
    }
    // the same record again, in one go: the same end
    std::string again=reds_step(request().c_str());
    std::printf("replayed: winner %s turn %s\n",field(again,"winner").c_str(),field(again,"turn").c_str());
}
#endif
