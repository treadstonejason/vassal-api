// The map and the counters (data.inc, made by update_data.py) and the questions the rules ask of them:
// reds_map.py and reds_units.py in C++. Hexes are numbered in the order of their labels, units in the
// order of data/reds_units.csv, so every list comes out in the order the Python engine has it.
#pragma once
#include <array>
#include <bitset>
#include <cstdint>
#include <cstdlib>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace reds {

using Hex=std::int16_t;                                  // 0..NH-1 on the map; below 0 the places of Place
using Uid=std::int16_t;

enum Terrain : std::int8_t { CLEAR,FOREST,SWAMP,MOUNTAIN,DESERT,LAKE,SEA };
enum Region : std::int8_t { NO_REGION,RUSSIA,POLAND,BALTIC,TRANSCAUCASUS };
enum CityKind : std::int8_t { NO_CITY,CITY_PLAIN,CITY_RED,CITY_RED_RESOURCE,CITY_RESOURCE };
enum SeaName : std::int8_t { NO_SEA,SEA_WHITE,SEA_BALTIC,SEA_BLACK,SEA_CASPIAN };
enum SupplyKind : std::int8_t { NO_SUPPLY,SUP_RED,SUP_AFSR,SUP_SIBERIAN,SUP_NORTH,SUP_ISLAMIC,SUP_NORTHWEST,SUP_POLISH };
enum Side : std::int8_t { NO_SIDE,RED,WHITE,NEUTRAL };
enum Faction : std::int8_t { F_NONE,F_AFSR,F_AIF,F_ESTONIA,F_FINNISH,F_FREIKORPS,F_ISLAMIC,F_MAKHNO,F_NATIONALIST,
                             F_NORTH,F_NORTHWEST,F_POLISH,F_RED,F_SIBERIAN,F_UKRAINE,FACTIONS };
enum Type : std::int8_t { INFANTRY,CAVALRY,PARTISAN,GARRISON,ARMORED_TRAIN,RIVER_FLOTILLA,NAVAL_FLOTILLA,AIRCRAFT,TANK,LEADER };
// Front boxes 1-6 in the order of FRONT_BOXES (the die roll of 7.x), 7 the Field Staff box.
enum Box : std::int8_t { NO_BOX,NORTH_FRONT,WEST_FRONT,SOUTHWEST_FRONT,SOUTH_FRONT,EAST_FRONT,CASIA_FRONT,FIELD_STAFF };
// Where a unit is when it is not on the map (Game.loc in Python: 'box', 'pool' ... or a leader box).
enum Place : Hex { P_BOX=-1,P_POOL=-2,P_AVAIL=-3,P_REINF=-4,P_ELIM=-5,P_GONE=-6,P_OFF=-7,P_WINTER=-8,P_LEADERBOX=-10 };
constexpr Hex leaderPlace(int box){ return Hex(P_LEADERBOX-box); }

struct HexInfo { int label,x,y; std::int8_t terrain,front,region,city,port,krug,supply,west,makhno,coast; const char* name; };   // x, y: the hex's centre on the module's map picture
struct UnitInfo {
    const char* id; const char* name;
    std::int8_t side,faction,type,size,mp,att,def,move,mp_d,att_d,def_d,steps,no_replace,ignores_zoc,krug,leader_stacking;
    const char* setup;
    std::int8_t dis_start,optional,sea;
    std::int16_t rank;                                   // place of the id in sorted order (Python sorts by id)
};
}
#include "data.inc"

namespace reds {

constexpr int MOVE_UNLIMITED=100,MOVE_STAR=-2;
using HexSet=std::bitset<NH>;

inline const char* const BOX_NAME[8]={"","North","West","Southwest","South","East","Central Asia","Field Staff"};
inline const char* const SIDE_NAME[4]={"","Red","White","Neutral"};
inline const char* const SEA_LABEL[5]={"","White","Baltic","Black","Caspian"};

constexpr Side other(Side s){ return s==RED?WHITE:RED; }  // as Python's other(): Neutral -> Red

constexpr Hex hexOf(int label){
    int lo=0,hi=NH-1;
    while(lo<=hi){ int m=(lo+hi)/2; if(HEX[m].label==label) return Hex(m); if(HEX[m].label<label) lo=m+1; else hi=m-1; }
    throw std::logic_error("no such hex");
}
constexpr Uid unitOf(std::string_view id){
    for(int i=0;i<NU;++i) if(std::string_view(UNIT[i].id)==id) return Uid(i);
    throw std::logic_error("no such unit");
}
inline Hex byName(std::string_view name){
    for(int i=0;i<NH;++i) if(name==HEX[i].name) return Hex(i);
    throw std::logic_error("no such city");
}
inline std::string label(Hex h){ char b[8]; std::snprintf(b,sizeof b,"%04d",HEX[h].label); return b; }

// ------------------------------------------------------------------ hexes and hexsides
inline std::span<const Hex> neighbours(Hex h){
    int n=0; while(n<6 && NB[h][n]>=0) ++n;
    return {NB[h],std::size_t(n)};
}
inline int sideFlags(Hex a,Hex b){
    for(int k=0;k<6 && NB[a][k]>=0;++k) if(NB[a][k]==b) return SIDE[a][k];
    return 0;
}
enum RiverKind { NO_RIVER,RIVER,VOLGA,VISTULA };
enum WaterKind { NO_WATER,WATER_SEA,WATER_LAKE };
inline bool railLink(Hex a,Hex b){ return sideFlags(a,b)&1; }
inline int riverLink(Hex a,Hex b){ return (sideFlags(a,b)>>1)&3; }
inline int waterSide(Hex a,Hex b){ return (sideFlags(a,b)>>3)&3; }
inline bool frontBorder(Hex a,Hex b){ return sideFlags(a,b)&32; }
inline bool nationalBorder(Hex a,Hex b){ return sideFlags(a,b)&64; }
inline bool occupationLine(Hex a,Hex b){ return sideFlags(a,b)&128; }

inline int distance(Hex a,Hex b){
    auto axial=[](Hex h,int& q,int& r){ int c=HEX[h].label/100,row=HEX[h].label%100; q=c; r=row-(c-(c&1))/2; };
    int q1,r1,q2,r2; axial(a,q1,r1); axial(b,q2,r2);
    int dq=q2-q1,dr=r2-r1;
    return (std::abs(dq)+std::abs(dr)+std::abs(dq+dr))/2;
}
inline bool isLand(Hex h){ return HEX[h].terrain<=DESERT; }
inline int terrain(Hex h){ return HEX[h].terrain; }
inline bool isCity(Hex h){ return HEX[h].city!=NO_CITY; }
inline bool isResource(Hex h){ return HEX[h].city==CITY_RESOURCE || HEX[h].city==CITY_RED_RESOURCE; }
inline bool isRedCityMap(Hex h){ return HEX[h].city==CITY_RED || HEX[h].city==CITY_RED_RESOURCE; }
inline int region(Hex h){ return HEX[h].region; }
inline int front(Hex h){ return HEX[h].front; }

struct Links {                                           // rail and river links per hex, in neighbour order
    std::array<std::array<Hex,6>,NH> rail{},river{};
    std::array<std::int8_t,NH> nRail{},nRiver{};
    std::array<bool,NH> volga{};
    Links(){
        for(Hex h=0;h<NH;++h) for(Hex n:neighbours(h)){
            int f=sideFlags(h,n);
            if(f&1) rail[h][nRail[h]++]=n;
            if((f>>1)&3) river[h][nRiver[h]++]=n;
            if(((f>>1)&3)==VOLGA) volga[h]=true;
        }
    }
};
inline const Links& links(){ static const Links l; return l; }
inline std::span<const Hex> railLinks(Hex h){ return {links().rail[h].data(),std::size_t(links().nRail[h])}; }
inline std::span<const Hex> riverLinks(Hex h){ return {links().river[h].data(),std::size_t(links().nRiver[h])}; }
inline bool isRailHex(Hex h){ return links().nRail[h]>0; }
inline bool isRiverHex(Hex h){ return links().nRiver[h]>0; }
inline bool isVolgaHex(Hex h){ return links().volga[h]; }

struct HexLists {                                        // the hexes most questions are about, in hex order, made once
    std::vector<Hex> cities,resources,ports;             // cities: and 5421
    HexSet rail,riverOrPort;
    HexLists(){
        for(Hex h=0;h<NH;++h){
            if(HEX[h].city || HEX[h].label==5421) cities.push_back(h);
            if(isResource(h)) resources.push_back(h);
            if(HEX[h].port) ports.push_back(h);
            if(isRailHex(h)) rail.set(std::size_t(h));
            if(isRiverHex(h) || HEX[h].port) riverOrPort.set(std::size_t(h));
        }
    }
};
inline const HexLists& hexLists(){ static const HexLists l; return l; }
template<class F> void forEach(const HexSet& s,F f){ for(std::size_t h=s._Find_first();h<s.size();h=s._Find_next(h)) f(Hex(h)); }
// two arrays the same, a block at a time (memcmp of the old C library Windows programs get goes byte by byte)
template<class T,std::size_t N> bool same(const std::array<T,N>& x,const std::array<T,N>& y){
    constexpr std::size_t B=N*sizeof(T); const char* a=reinterpret_cast<const char*>(x.data()); const char* b=reinterpret_cast<const char*>(y.data());
    std::uint64_t d=0; std::size_t i=0;
    for(;i+64<=B;i+=64){ std::uint64_t p[8],q[8]; __builtin_memcpy(p,a+i,64); __builtin_memcpy(q,b+i,64); for(int k=0;k<8;++k) d|=p[k]^q[k]; }
    for(;i+8<=B;i+=8){ std::uint64_t p,q; __builtin_memcpy(&p,a+i,8); __builtin_memcpy(&q,b+i,8); d|=p^q; }
    for(;i<B;++i) d|=std::uint64_t(a[i]!=b[i]);
    return d==0;
}

// ------------------------------------------------------------------ counters
inline const UnitInfo& U(Uid u){ return UNIT[u]; }
inline int orZero(int v){ return v==NONE?0:v; }
constexpr unsigned typeBit(int t){ return 1u<<t; }
constexpr unsigned NO_STACK=typeBit(GARRISON)|typeBit(ARMORED_TRAIN)|typeBit(RIVER_FLOTILLA)|typeBit(NAVAL_FLOTILLA)|typeBit(AIRCRAFT)|typeBit(TANK);
constexpr unsigned COMBAT=typeBit(INFANTRY)|typeBit(CAVALRY)|typeBit(PARTISAN);
constexpr unsigned INF_CAV=typeBit(INFANTRY)|typeBit(CAVALRY);
constexpr unsigned SPECIAL_MOVERS=typeBit(ARMORED_TRAIN)|typeBit(RIVER_FLOTILLA)|typeBit(TANK);
inline bool isType(Uid u,unsigned mask){ return mask&typeBit(UNIT[u].type); }

// fixed hexes and units the rules name
inline const Hex MOSCOW=hexOf(2313),H5421=hexOf(5421),RED_VERDUN=hexOf(3119),RED_TRAIN_START=hexOf(2813),
                 GOLD_START=hexOf(2910),H1221=hexOf(1221),H1611=hexOf(1611),H2315=hexOf(2315),H1920=hexOf(1920),
                 H2525=hexOf(2525);
inline const Uid NUKR=unitOf("NUKR"),MAKHNO=unitOf("MAKHNO"),WVDG=unitOf("WVDG");

}
