// Compiled before supply.cl. In evaluation mode reach() traces a static
// position for BOTH sides and hands its local result directly to this function.
#pragma OPENCL EXTENSION cl_khr_fp64 : enable
#define EVALUATE
#define CITY_COUNT 7
#define STRIDE 256
#define AXIS_UNIT (1u<<24)
#define FIGHTER (1u<<25)
#define FULL_MECH (1u<<26)

// Static data following the 7*N topology words: city ids, Leningrad mask,
// per-city distances, then nine rows of double-precision model coefficients.
// Task header: turn, used, total, terminal, dead mech, unit count.
// Unit word: hex id (16), strength (8), flags. Board bits 4/5 = control/marker.
inline void evaluate(__global const uint *map, __global const uchar *boards,
                     __global const uint *tasks, __global double *output,
                     __local const uchar *supply, __local uint *scratch) {
    uint lane=get_local_id(0), job=get_group_id(0);
    __global const uint *t=tasks+job*STRIDE;
    __global const uint *cities=map+7*N;
    __global const uint *dist=cities+8;
    __global const uchar *board=boards+job*N;
    __global double *row=output+job*18;
    if(lane<CITY_COUNT) {
        uint h=cities[lane], owned=board[h]&16, nearest=65535, defense=0, risk=0;
        for(uint k=0;k<t[5];++k) {
            uint u=t[6+k], b=u&65535, d=dist[lane*N+b];
            if(u&AXIS_UNIT) {
                if(u&FIGHTER) nearest=min(nearest,d);
            } else {
                if(d<=2 && (u&FIGHTER)) risk=10;
                if(d<=1) defense+=(u>>16)&255;
            }
        }
        uint supplied=supply[h]&24;
        uint score=supplied?10:5;
        if(board[h]&32) score+=supplied?5:2;
        __local uint *s=scratch+lane*6;
        s[0]=owned?score:0;
        s[1]=owned?0:8-min(nearest,8u);
        s[2]=(!owned && nearest<=1)?10:0;
        s[3]=(!owned && nearest<=4)?defense:0;
        s[4]=owned?risk:0;
        s[5]=(cities[7]&(1u<<lane))?nearest:65535;
    }
    if(lane==7) {
        uint totals[6]={0,0,0,0,0,0}, score=t[4];
        for(uint k=0;k<t[5];++k) {
            uint u=t[6+k], h=u&65535, strength=(u>>16)&255;
            uint side=(u&AXIS_UNIT)?0:1;
            totals[side]+=strength;
            if(!(supply[h]&(side?3:24))) totals[side+2]+=strength;
            totals[side+4]++;
            if(u&FULL_MECH) ++score;
        }
        uint bonus=0;
        for(uint h=0;h<N;h++)
            if((board[h]&16) && (map[7*h+6]&1))
                bonus=max(bonus,(supply[h]&24)?10u:5u);
        scratch[42]=score+bonus;
        for(uint k=0;k<6;++k) scratch[43+k]=totals[k];
    }
    barrier(CLK_LOCAL_MEM_FENCE);
    if(lane==0) {
        uint vp=scratch[42], near8=0, adj=0, def=0, risk=0, len=65535;
        for(uint c=0;c<CITY_COUNT;c++) {
            __local uint *s=scratch+6*c;
            vp+=s[0]; near8+=s[1]; adj+=s[2]; def+=s[3]; risk+=s[4];
            len=min(len,s[5]);
        }
        __global const double *river=(__global const double *)(t+250);
        double x[17]={1.0,vp,t[2]?((double)t[1])/t[2]:1.0,
            scratch[43],scratch[44],scratch[45],scratch[46],
            near8*1.25,adj,def,risk,len==65535?30:len,scratch[48],scratch[47],river[0],river[1],river[2]};
        __global const double *coef=(__global const double *)(dist+7*N)+17*(t[0]-1);
        double pred=0;
        for(uint j=0;j<17;j++) {
            row[j]=x[j];
            pred+=coef[j]*x[j];
        }
        row[17]=t[3]?(double)vp:pred;
    }
}
