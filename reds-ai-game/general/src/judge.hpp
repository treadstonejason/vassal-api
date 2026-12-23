// The judge (AVA's judge.hpp, the same kind): how good is this position for the Reds at the start of a
// turn, if both sides play on as usual? A small network over plain facts about the board, taught by
// learn.cpp from many quick games. It answers in the coin the look-ahead counts in: the final score of
// plans.hpp (redScore), so the look-ahead can play its copies two turns on and ask the judge, instead of
// playing every copy to the end.
#pragma once
#include <fstream>
#include "plans.hpp"

namespace reds {

constexpr int judgeCities(){ int n=0; for(int h=0;h<NH;++h) if(HEX[h].city || HEX[h].label==5421) ++n; return n; }
constexpr int judgeResources(){ int n=0; for(int h=0;h<NH;++h) if(HEX[h].city==CITY_RESOURCE || HEX[h].city==CITY_RED_RESOURCE) ++n; return n; }

struct Judge {
    static constexpr int NCITY=judgeCities(),NRES=judgeResources(),BANDS=4,GLOBAL=44;
    static constexpr int facts=NTURNS+2+2*NCITY+NRES*(2*BANDS+1)+6*4+GLOBAL;
    static constexpr int H1=96,H2=48;
    static constexpr int size=2*facts+facts*H1+H1+H1*H2+H2+H2*2+2;
    std::vector<float> w;                                // means, 1/deviations, then the layers (weights by input, biases)
    bool ready() const { return int(w.size())==size; }

    static const std::vector<Hex>& cities(){ static const std::vector<Hex> v=[]{ std::vector<Hex> c; for(Hex h=0;h<NH;++h) if(HEX[h].city || HEX[h].label==5421) c.push_back(h); return c; }(); return v; }
    static const std::vector<Hex>& resourceCities(){ static const std::vector<Hex> v=[]{ std::vector<Hex> c; for(Hex h=0;h<NH;++h) if(isResource(h)) c.push_back(h); return c; }(); return v; }

    // The facts, all near the size of 1 (the network also scales them by what it saw when it learned).
    static void look(const Game& g,float* x){
        std::fill_n(x,facts,0.f);
        int k=0;
        x[k+g.turn_i]=1; k+=NTURNS;
        x[k++]=g.scenario==S_1918_19;
        x[k++]=float(scenarioEnd(g.scenario)-g.turn_i)/30.f;
        for(Hex h:cities()){ x[k++]=g.control[h]==RED; x[k++]=g.control[h]==WHITE; }
        Nets red=g.supplyNets(RED),white=g.supplyNets(WHITE);
        const HexSet* redNet=red.of(F_RED);
        auto band=[](int d){ return d==0?0:d==1?1:d<=3?2:d<=6?3:-1; };
        for(Hex c:resourceCities()){
            for(Uid u=0;u<NU;++u){
                if(!g.onMap(u) || !isType(u,COMBAT)) continue;
                int b=band(distance(g.loc[u],c)); if(b<0) continue;
                Side s=g.side(u);
                if(s==RED) x[k+b]+=.25f*g.manpower(u); else if(s==WHITE) x[k+BANDS+b]+=.25f*g.manpower(u);
            }
            k+=2*BANDS;
            x[k++]=redNet && (*redNet)[std::size_t(c)];
        }
        float oos[3]{},mp[3]{},dis[3]{};
        int watch=0,poles=0,inBaltic=0;                  // 15.2: what keeps Poland out of the war
        for(Uid u=0;u<NU;++u){
            if(!g.onMap(u)) continue;
            Side s=g.side(u); if(s!=RED && s!=WHITE) continue;
            int f=HEX[g.loc[u]].front, m=g.manpower(u);
            mp[s]+=float(m); if(g.dis[u]) dis[s]+=float(m);
            if(f){ x[k+(f-1)*4+(s==RED?0:1)]+=.1f*float(m); if(g.dis[u]) x[k+(f-1)*4+(s==RED?2:3)]+=.1f*float(m); }
            if(UNIT[u].faction==F_POLISH) poles+=m;
            if(s==RED && UNIT[u].type!=PARTISAN && HEX[g.loc[u]].region==BALTIC) ++inBaltic;
            const bool supplied=!isType(u,INF_CAV) || g.inSupply(u,-1,s==RED?&red:&white);
            if(!supplied) oos[s]+=float(m);
            else if(s==RED && isType(u,INF_CAV) && AI::nearPoland(g.loc[u])) watch+=m;
        }
        k+=24;
        int elim[3]{},redPoland=0,redBaltic=0,redCities=0,notRed=0,n=0,resRed=0,resWhite=0;
        for(Uid u=0;u<NU;++u){
            if(g.loc[u]==P_ELIM && isType(u,INF_CAV)) elim[UNIT[u].side==RED?RED:WHITE]+=orZero(UNIT[u].mp);
            if(g.onMap(u) && g.side(u)==RED){ int r=region(g.loc[u]); if(r==POLAND) redPoland+=g.manpower(u); if(r==BALTIC) redBaltic+=g.manpower(u); }
        }
        for(Hex h=0;h<NH;++h){
            if(isRedCityMap(h) || g.redTerror[h]) redCities+=g.control[h]==RED;
            if(HEX[h].city && HEX[h].region!=POLAND && HEX[h].region!=BALTIC){ ++n; notRed+=g.control[h]!=RED; }
            if(isResource(h)){ resRed+=g.control[h]==RED; resWhite+=g.control[h]==WHITE; }
        }
        int next=0; for(int t=g.turn_i;t<NTURNS;++t) if(withdrawalNumber(t)){ next=withdrawalNumber(t); break; }
        int seas=0; for(int s=1;s<=4;++s) seas+=g.sea[std::size_t(s)]==RED;
        int leaders=0; for(int b=1;b<=7;++b) leaders+=g.leaders[std::size_t(b)]>=0;
        bool balticCity=false; for(Hex h:hexLists().cities) balticCity|=HEX[h].region==BALTIC && g.control[h]==RED;
        double road=std::max(1.0-double(notRed)/n,double(resRed)/NRES*(g.poland==PL_CONQUERED?1.0:g.poland==PL_PEACE?0.6:0.85));
        const float gl[GLOBAL]={
            float(g.withdrawal==0),float(g.withdrawal==1),float(g.withdrawal==2),
            float(g.poland==PL_NEUTRAL),float(g.poland==PL_WAR),float(g.poland==PL_CONQUERED),float(g.poland==PL_PEACE),
            float(g.resources(RED))/13.f,float(g.resources(WHITE))/13.f,float(next-g.resources(WHITE))/7.f,
            float(g.goldSide==RED),float(g.redTrain>=0),float(g.makhnoSide==RED),float(g.tsarAlive),float(g.wrangel),float(g.freikorps),
            float(g.redTerrorLeft)/6.f,oos[RED]*.05f,oos[WHITE]*.05f,mp[RED]*.02f,mp[WHITE]*.02f,dis[RED]*.05f,dis[WHITE]*.05f,
            float(elim[RED])*.05f,float(elim[WHITE])*.05f,float(leaders)*.2f,float(redCities)*.05f,float(notRed)*.05f,
            float(resRed)/13.f,float(seas)/3.f,float(g.controller(H1221)==RED),float(redPoland)*.1f,float(redBaltic)*.1f,float(road),
            float(std::min(watch,12))*.1f,float(watch>=4),float(inBaltic>=2 || balticCity),float(poles)*.05f,float(g.poland==PL_CONQUERED && redPoland<4),
            float(g.mkAmphib),float(g.mkCavalryRaid),float(g.initiative==WHITE),1.f/float(AI::turnsToCheck(g)),float(g.controller(MOSCOW)==RED)};
        std::copy_n(gl,GLOBAL,x+k); k+=GLOBAL;
    }
    // out[0]: log-odds that the Reds win; out[1]: the final score (redScore) / 100
    void think(const float* x,float* out,float* a0=nullptr,float* a1=nullptr,float* a2=nullptr) const {
        float b0[facts],b1[H1],b2[H2];
        if(!a0){ a0=b0; a1=b1; a2=b2; }
        const float* p=w.data();
        for(int i=0;i<facts;++i) a0[i]=std::clamp((x[i]-p[i])*p[facts+i],-6.f,6.f);
        p+=2*facts;
        std::copy_n(p+facts*H1,H1,a1);
        for(int i=0;i<facts;++i){ float v=a0[i]; if(v==0) continue; const float* q=p+i*H1; for(int j=0;j<H1;++j) a1[j]+=v*q[j]; }
        p+=facts*H1+H1;
        for(int j=0;j<H1;++j) a1[j]=std::max(0.f,a1[j]);
        std::copy_n(p+H1*H2,H2,a2);
        for(int i=0;i<H1;++i) if(float v=a1[i];v!=0){ const float* q=p+i*H2; for(int j=0;j<H2;++j) a2[j]+=v*q[j]; }
        p+=H1*H2+H2;
        for(int j=0;j<H2;++j) a2[j]=std::max(0.f,a2[j]);
        out[0]=p[2*H2]; out[1]=p[2*H2+1];
        for(int i=0;i<H2;++i){ out[0]+=a2[i]*p[2*i]; out[1]+=a2[i]*p[2*i+1]; }
    }
    // In the coin of a finished game: the expected redScore.
    double worth(const Game& g) const {
        float x[facts],y[2];
        look(g,x); think(x,y);
        return 100.0*double(y[1]);
    }
    double redChance(const Game& g) const { float x[facts],y[2]; look(g,x); think(x,y); return 1/(1+std::exp(-double(y[0]))); }
    void save(const std::string& f) const { std::ofstream o(f,std::ios::binary); o.write(reinterpret_cast<const char*>(w.data()),std::streamsize(size)*4); }
    void load(const std::string& f){
        std::ifstream i(f,std::ios::binary); w.resize(size);
        i.read(reinterpret_cast<char*>(w.data()),std::streamsize(size)*4);
        if(!i) throw std::runtime_error("no judge in "+f+" (or one made for other facts: teach it again with learn)");
    }
    void load(const float* data,int n){ if(n!=size) throw std::runtime_error("a judge of the wrong size"); w.assign(data,data+n); }
};

}
