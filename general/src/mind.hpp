// The brain: what it is told before a choice, its weights, and the sums written out plainly for the
// processor. The graphics card does the same sums (kernels.inc); cardtest.cpp checks that they agree.
//
// It sees every piece (exact hex, exact kind and strength, what it can still do), the turn, the chits
// and the cities, and for every option 79 facts about that hex. For an option at hex h it looks at all
// pieces on the map from h: each kind of piece has a row of numbers (T), each position relative to h
// has one (O), and the products are added up over the pieces.
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <random>
#include <vector>

constexpr int TYPES=64, STATES=8, CODES=176, SPOTS=2000, TOKS=112, VIEWS=8;
constexpr int DV=128, DA=256, DB=128, DS=256, DE=32;      // widths
constexpr int DENSE=176, FACTS=80;                        // the last of each is always 1
constexpr int X1=FACTS+DV+DE, XS=DENSE+DV+VIEWS*DV;
constexpr int NOHEX=SPOTS-1, NOTYPE=TYPES-1;

struct Part { const char* name; int at,rows,cols; };
struct Layout {
    int size=0;
    std::vector<Part> parts;
    int add(const char* n,int r,int c){int at=size;parts.push_back({n,at,r,c});size+=r*c;return at;}
    // tables (looked up), then matrices (multiplied)
    int T=add("T",TYPES,DV), S=add("S",STATES,DV), O=add("O",CODES,DV), P=add("P",TYPES,DV), R=add("R",STATES,DV),
        H=add("H",SPOTS,DV), E=add("E",SPOTS,DE), U=add("U",TYPES,DA), tables=size,
        Ws=add("Ws",XS,DS), W2=add("W2",DS,DS), Wu=add("Wu",DS,DA), vw=add("vw",1,DS), W1=add("W1",X1,DA), W4=add("W4",DA,DB), out=add("out",1,DB);
};
inline const Layout lay;

// One choice: the position as seen by the side that chooses, and its options.
struct Info { int onMap,tokens,focus,kind; };
struct Fact {
    std::int8_t f[FACTS];
    std::uint16_t hex,type;
    static std::int8_t q(float x){ return std::int8_t(std::clamp(std::lround(x*32.f),-127L,127L)); }
    void set(int i,float x){ f[i]=q(x); }
};
struct Ask {
    std::int8_t dense[DENSE];
    std::uint32_t tok[TOKS];                              // hex | type<<16 | state<<24; those on the map first
    Info info;
};

// Where one hex lies as seen from another: exactly up to 6 hexes away, beyond that by direction and distance.
struct Compass {
    std::array<std::uint8_t,128*128> code{};
    std::vector<std::array<float,3>> where;               // for the starting weights: x, y, distance per code
    Compass(){
        where.assign(CODES,{0,0,99});
        int next=0,far[12][4];
        for(auto& a:far) for(auto& b:a) b=-1;
        for(int ring=0;ring<2;++ring) for(int dq=-64;dq<64;++dq) for(int dr=-64;dr<64;++dr){
            int d=(std::abs(dq)+std::abs(dr)+std::abs(dq+dr))/2;
            float x=dq*.8660254f,y=dr+dq*.5f;
            if((d<=6)!=(ring==0)) continue;
            int c;
            if(!ring){c=next++;where[c]={x,y,float(d)};}
            else {
                int way=int(std::floor((std::atan2(y,x)+3.14159265f)/(3.14159265f/6)+.5f))%12,band=d<10?0:d<15?1:d<23?2:3;
                auto& f=far[way][band];
                if(f<0){
                    f=next++;
                    float mid[]={8,12,18,30},a=way*(3.14159265f/6)-3.14159265f;
                    where[f]={mid[band]*std::cos(a),mid[band]*std::sin(a),mid[band]};
                }
                c=f;
            }
            code[(dq+64)*128+dr+64]=c;
        }
    }
};
inline const Compass compass;

// The map and the kinds of piece, filled in once from the rules.
struct Atlas {
    std::vector<std::int8_t> qr=std::vector<std::int8_t>(2*SPOTS,0);
    int spots=0;                                          // real hexes; after them the places off the map
    std::array<int,VIEWS-1> city{};
    std::array<std::array<float,8>,TYPES> kind{};         // for the starting weights only
    int code(int from,int to) const { return compass.code[(qr[2*to]-qr[2*from]+64)*128+qr[2*to+1]-qr[2*from+1]+64]; }
};

// Starting weights: random, but near hexes look alike and so do pieces of about the same strength.
inline std::vector<float> freshMind(const Atlas& m,unsigned seed){
    std::vector<float> w(lay.size,0.f);
    std::mt19937 rng(seed);
    std::normal_distribution<float> g;
    auto looks=[&](int at,float size){
        std::vector<float> mix(8*DV);
        for(auto& x:mix) x=g(rng)*size;
        for(int t=0;t<TYPES;++t) for(int k=0;k<DV;++k){
            float x=0;
            for(int j=0;j<8;++j) x+=m.kind[t][j]*mix[j*DV+k];
            w[at+t*DV+k]=x+g(rng)*size*.1f;
        }
    };
    looks(lay.T,.35f); looks(lay.P,.35f);
    for(int i=0;i<STATES*DV;++i){w[lay.S+i]=g(rng)*.1f;w[lay.R+i]=g(rng)*.1f;}
    for(int k=0;k<DV;++k){
        float reach[]={1.2f,2.5f,5,10,40},l=reach[k%5],fx=g(rng)/l*1.5f,fy=g(rng)/l*1.5f,phase=g(rng)*3;
        for(int c=0;c<CODES;++c){
            auto [x,y,d]=compass.where[c];
            w[lay.O+c*DV+k]=d>90?0:std::exp(-d/l)*std::cos(fx*x+fy*y+phase)*.5f+g(rng)*.01f;
        }
    }
    auto map=[&](int at,int width,float size){
        for(int k=0;k<width;++k){
            float l=3.f+30*(k%8)/7.f,fx=g(rng)/l*1.5f,fy=g(rng)/l*1.5f,phase=g(rng)*3;
            for(int h=0;h<SPOTS;++h){
                float x=m.qr[2*h]*.866f,y=m.qr[2*h+1]+m.qr[2*h]*.5f;
                w[at+h*width+k]=h<m.spots?size*std::cos(fx*x+fy*y+phase)+g(rng)*.02f:g(rng)*size;
            }
        }
    };
    map(lay.H,DV,.35f); map(lay.E,DE,.3f);
    auto fill=[&](int at,int a,int b,float size){for(int i=0;i<a*b;++i) w[at+i]=g(rng)*size;};
    fill(lay.U,TYPES,DA,.05f); fill(lay.Ws,XS,DS,.06f); fill(lay.W2,DS,DS,std::sqrt(2.f/DS)); fill(lay.Wu,DS,DA,.03f);
    fill(lay.W1,X1,DA,std::sqrt(1.f/X1)); fill(lay.W4,DA,DB,std::sqrt(2.f/DA));
    return w;
}

// Keeps a sum over many pieces from growing without end: small ones stay as they are, large ones level off.
// Without this the same small step changed the answers more and more, until learning jumped off the road.
inline void squash(float* x,int n,int skip){              // skip = 1: the last number is the fixed 1
    float m=0;
    for(int i=0;i<n-skip;++i) m+=x[i]*x[i];
    m=1/std::sqrt(1+m/n);
    for(int i=0;i<n-skip;++i) x[i]*=m;
}

// The plain version: the value of the position and a score per option.
inline float think(const float* w,const Atlas& m,const Ask& a,const Fact* opt,int n,float* z){
    auto view=[&](int hex,float* y){
        std::fill_n(y,DV,0.f);
        if(hex>=m.spots) return;
        for(int u=0;u<a.info.onMap;++u){
            auto t=a.tok[u];
            const float *T=w+lay.T+(t>>16&255)*DV,*S=w+lay.S+(t>>24)*DV,*O=w+lay.O+m.code(hex,t&65535)*DV;
            for(int k=0;k<DV;++k) y[k]+=(T[k]+S[k])*O[k];
        }
        squash(y,DV,0);
    };
    auto layer=[&](const float* x,int na,const float* W,int nb,float* y,bool relu){
        for(int i=0;i<na;++i) if(x[i]!=0) for(int j=0;j<nb;++j) y[j]+=x[i]*W[i*nb+j];
        if(relu){for(int j=0;j<nb;++j) y[j]=std::max(0.f,y[j]);y[nb-1]=1;}
    };
    static thread_local std::vector<float> xs;
    xs.assign(XS,0.f);
    for(int i=0;i<DENSE;++i) xs[i]=a.dense[i]/32.f;
    float* pool=xs.data()+DENSE;
    for(int u=0;u<a.info.tokens;++u){
        auto t=a.tok[u];
        const float *P=w+lay.P+(t>>16&255)*DV,*R=w+lay.R+(t>>24)*DV,*H=w+lay.H+(t&65535)*DV;
        for(int k=0;k<DV;++k) pool[k]+=std::max(0.f,P[k]+R[k]+H[k])*.125f;
    }
    squash(pool,DV,0);
    for(int j=0;j<VIEWS;++j) view(j<VIEWS-1?m.city[j]:a.info.focus,pool+DV+j*DV);
    float s0[DS]{},s1[DS]{},u[DA]{},v=0;
    layer(xs.data(),XS,w+lay.Ws,DS,s0,true); squash(s0,DS,1);
    layer(s0,DS,w+lay.W2,DS,s1,true); squash(s1,DS,1);
    layer(s1,DS,w+lay.Wu,DA,u,false);
    for(int i=0;i<DS;++i) v+=s1[i]*w[lay.vw+i];
    for(int o=0;o<n;++o){
        float x[X1],y[DA],b[DB]{};
        for(int i=0;i<FACTS;++i) x[i]=opt[o].f[i]/32.f;
        int hex=std::min<int>(opt[o].hex,NOHEX),type=std::min<int>(opt[o].type,NOTYPE);
        view(hex,x+FACTS);
        std::copy_n(w+lay.E+hex*DE,DE,x+FACTS+DV);
        for(int j=0;j<DA;++j) y[j]=u[j]+w[lay.U+type*DA+j];
        layer(x,X1,w+lay.W1,DA,y,true);
        layer(y,DA,w+lay.W4,DB,b,true);
        z[o]=0;
        for(int j=0;j<DB;++j) z[o]+=b[j]*w[lay.out+j];
    }
    return v;
}
