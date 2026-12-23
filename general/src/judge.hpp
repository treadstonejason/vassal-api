// The judge: how good is this position for the Axis at the start of a turn, if both sides play on as usual?
// A small network over plain facts about the board, learned from games played in a few minutes (learn.cpp).
#pragma once
#include "general.hpp"

struct Judge {
    static constexpr int rings=5,old=9+7*(4+2*rings)+27,facts=old+47,H1=96,H2=48;
    static constexpr int size=2*facts+facts*H1+H1+H1*H2+H2+H2*2+2;
    std::vector<float> w;                                // means, 1/deviations, then the layers (weights by input, biases)
    bool ready() const { return int(w.size())==size; }
    static void look(const General& g,float* x){
        std::fill_n(x,facts,0.f);
        int k=0;
        int turn=std::min<int>(g.turns.turn,9);
        x[k+turn-1]=1; k+=9;
        Lines ax,so;
        g.supplyOf(Axis,g.owner,g.zones,ax); g.supplyOf(Soviet,g.owner,g.zones,so);
        auto band=[](int d){return d<=1?0:d<=3?1:d<=6?2:d<=10?3:4;};
        std::array<Word,N> who; int n=0;
        for(Word i=0;i<N;++i) if(pieces[i].counts && g.pos(i)!=offboard) who[n++]=i;
        for(Word c:ground.town){
            x[k++]=g.control(c)==Axis;
            x[k++]=ax.traced[at(c)];
            x[k++]=g.fort[c]*.5f;
            int near=40;
            for(int j=0;j<n;++j){
                Word i=who[j]; int d=distance(g.pos(i),c),b=band(d);
                if(pieces[i].side==Axis){x[k+1+b]+=g.attack(i)*.1f;near=std::min(near,d);}
                else x[k+1+rings+b]+=g.defense(i)*.1f;
            }
            x[k]=near*.1f;
            k+=1+2*rings;
        }
        int rail=40,north=0,northMech=0,units[3]{},full[3]{},mech[3]{},cut[3]{},hq[3]{},power[3]{},deep=0;
        for(int i=0;i<ground.L;++i) if(ax.d[i]==0) rail=std::min(rail,distance(ground.land[i],TALLINN));
        for(int j=0;j<n;++j){
            Word i=who[j]; int s=pieces[i].side,h=at(g.pos(i));
            if(pieces[i].hq){++hq[s];continue;}
            ++units[s]; full[s]+=!g.flipped(i); mech[s]+=pieces[i].mech && !g.flipped(i); power[s]+=s==Axis?g.attack(i):g.defense(i);
            cut[s]+=!(s==Axis?ax:so).traced[h];
            if(s==Axis && ground.soviet(g.pos(i))){++north;northMech+=pieces[i].mech;}
            if(s==Soviet) deep+=ground.toSource[Axis][h]<12;
        }
        int dead=0,source=0;
        for(U i=0;i<N;++i) dead+=pieces[i].side==Soviet && pieces[i].mech && g.board[2+3*i]==Eliminated;
        for(Word h:g.sources) source=std::max(source,g.sourceControl(h)==Axis?ax.traced[at(h)]?2:1:0);
        float danger=0,open=0; int alone=0;               // what reinforcements by rail could do behind the front; empty cities
        g.railDanger(danger,open);
        for(Word c:ground.town) alone+=g.control(c)==Axis && !g.stack[c];
        for(float v:{danger*.1f,open*.1f,float(alone),rail*.1f,north*.1f,northMech*.2f,units[1]*.05f,units[2]*.05f,full[1]*.05f,full[2]*.05f,mech[1]*.1f,mech[2]*.1f,cut[1]*.1f,cut[2]*.1f,hq[1]*.3f,hq[2]*.2f,
                     power[1]*.01f,power[2]*.01f,deep*.1f,dead*.1f,source*.5f,g.g.queues[1].size()*.1f,g.g.queues[2].size()*.05f,float(g.board[0]),g.score()*.02f,g.turns.axis?1.f:0.f,g.turns.soviet?1.f:0.f}) x[k++]=v;
        // who still comes this turn, who is cut off, what a Supply Check now would leave, and how far the cities are
        for(U i=0;i<g.turns.size;++i) if(g.turns.cup[i]<20) x[k+g.turns.cup[i]]=1;
        k+=20;
        float off[4]{};
        std::array<std::array<int,2>,7> ride; for(auto& r:ride) r={40,40};
        for(int j=0;j<n;++j){
            Word i=who[j]; if(pieces[i].hq) continue;
            const int s=pieces[i].side,h=at(g.pos(i));
            if(!(s==Axis?ax:so).traced[h]) ++off[s==Axis?(pieces[i].mech && !g.flipped(i)?0:g.flipped(i)?1:2):3];
            for(int c=0;c<7;++c) ride[c][s-1]=std::min<int>(ride[c][s-1],ground.far[at(ground.town[c])][h]*4/std::max(1,g.speed(i)));
        }
        for(float v:off) x[k++]=v*.2f;
        static thread_local std::unique_ptr<General> room=std::make_unique<General>(1);
        room->copy(g); room->supplyCheck();
        x[k++]=room->score()*.02f; x[k++]=(room->score()-g.score())*.1f;
        for(int c=0;c<7;++c){ float d=0; for(int j=0;j<n;++j) if(g.pos(who[j])==ground.town[c]) d+=g.defense(who[j]); x[k++]=d*.1f; }
        for(auto& r:ride) for(int v:r) x[k++]=std::min(v,40)*.1f;
    }
    // out[0]: log-odds of "good"; out[1]: final points / 10
    void think(const float* x,float* out,float* a0=nullptr,float* a1=nullptr,float* a2=nullptr) const {
        float b0[facts],b1[H1],b2[H2];
        if(!a0){a0=b0;a1=b1;a2=b2;}
        const float* p=w.data();
        for(int i=0;i<facts;++i) a0[i]=std::clamp((x[i]-p[i])*p[facts+i],-6.f,6.f);
        p+=2*facts;
        std::copy_n(p+facts*H1,H1,a1);
        for(int i=0;i<facts;++i){ float v=a0[i]; const float* q=p+i*H1; for(int j=0;j<H1;++j) a1[j]+=v*q[j]; }
        p+=facts*H1+H1;
        for(int j=0;j<H1;++j) a1[j]=std::max(0.f,a1[j]);
        std::copy_n(p+H1*H2,H2,a2);
        for(int i=0;i<H1;++i) if(float v=a1[i];v!=0){ const float* q=p+i*H2; for(int j=0;j<H2;++j) a2[j]+=v*q[j]; }
        p+=H1*H2+H2;
        for(int j=0;j<H2;++j) a2[j]=std::max(0.f,a2[j]);
        out[0]=p[2*H2]; out[1]=p[2*H2+1];
        for(int i=0;i<H2;++i){out[0]+=a2[i]*p[2*i];out[1]+=a2[i]*p[2*i+1];}
    }
    // In the same coin as a finished game: good(vp)+.004*vp.
    double worth(const General& g) const {
        float x[facts],y[2];
        look(g,x); think(x,y);
        return 1/(1+std::exp(-y[0]))+.04*y[1];
    }
    void save(const std::string& f) const { std::ofstream o(f,std::ios::binary); o.write(reinterpret_cast<const char*>(w.data()),size*4); }
    void load(const std::string& f){ std::ifstream i(f,std::ios::binary); w.resize(size); i.read(reinterpret_cast<char*>(w.data()),size*4);
        if(!i && i.gcount()==(size-(facts-old)*(2+H1))*4){      // one that knows only the first facts
            std::vector<float> v(size,0.f); const float* p=w.data();
            std::copy_n(p,old,v.data()); std::copy_n(p+old,old,v.data()+facts);
            std::copy_n(p+2*old,old*H1,v.data()+2*facts);
            std::copy_n(p+2*old+old*H1,size-2*facts-facts*H1,v.data()+2*facts+facts*H1);
            w=v;
        } else if(!i) throw std::runtime_error("no judge in "+f); }
};
