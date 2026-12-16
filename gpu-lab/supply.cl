// Each group owns one board. The two traces share local occupancy, so the
// second pass sees any Soviet eliminations from the first. Map stride is 7:
// six packed neighbours (low 16 bits = id, rail bit 16, start line bit 17)
// followed by source bits. Output is one byte per hex, three bits per side.
#define NONE 65535u
#define RAIL 65536u
#define LINE 131072u
#define SV 1u
#define AX 2u
#define FORT 4u
#define SURVIVES 8u

__kernel void reach(__global const uint *map, __global const uchar *boards,
#ifdef EVALUATE
                    __global const uint *turns, __global double *output) {
#else
                    __global const uint *turns, __global uchar *output) {
#endif
    uint job=get_group_id(0), lane=get_local_id(0), base=job*N;
    __local uchar occ[N], result[N], zone[N];
    __local uint seen[N], queue[N], tail;
    for(uint h=lane; h<N; h+=64) {
        occ[h]=boards[base+h];
        result[h]=0;
    }
    barrier(CLK_LOCAL_MEM_FENCE);
    for(uint pass=0; pass<2; ++pass) {
        uint own=pass ? AX : SV, enemy=pass ? SV : AX;
        if(!lane) tail=0;
        barrier(CLK_LOCAL_MEM_FENCE);
        for(uint h=lane; h<N; h+=64) {
            uint z=0;
            for(uint k=0; k<6; ++k) {
                uint b=map[7*h+k]&NONE;
                if(b!=NONE && (occ[b]&enemy)) z=1;
            }
            if(!pass && (occ[h]&FORT)) z=0;
            zone[h]=z;
            uint blocked=(occ[h]&enemy) || (z && !(occ[h]&own));
            uint source=!blocked && (map[7*h+6]&own);
            seen[h]=blocked ? 2 : (source ? 1 : 0);
            if(source) queue[atomic_inc(&tail)]=h;
        }
        barrier(CLK_LOCAL_MEM_FENCE);
        // Soviet unrestricted flood, or Axis rail flood followed by six
        // simultaneous waves from the entire rail-connected component.
        for(uint phase=0; phase<=pass; ++phase) {
            uint begin=0;
            for(uint depth=0; depth<(phase ? 6 : N); ++depth) {
                uint end=tail;
                barrier(CLK_LOCAL_MEM_FENCE);
                if(begin==end) break;
                for(uint p=lane; p<(end-begin)*6; p+=64) {
                    uint h=queue[begin+p/6], e=map[h*7+p%6], b=e&NONE;
                    if(b==NONE || (!pass && (e&LINE)) ||
                       (pass && !phase && !(e&RAIL))) continue;
                    if(atomic_cmpxchg(&seen[b],0u,1u)==0u)
                        queue[atomic_inc(&tail)]=b;
                }
                barrier(CLK_LOCAL_MEM_FENCE);
                begin=end;
            }
        }
        for(uint h=lane; h<N; h+=64) {
            uint status=seen[h]==1;
            // Match Supply.terminal separately from through-reachability.
            if(!status && zone[h] && !(occ[h]&enemy)) {
                for(uint k=0; k<6; ++k) {
                    uint b=map[h*7+k]&NONE;
                    if(b!=NONE && seen[b]==1) status=2;
                }
            }
#ifndef EVALUATE
            if(!status && (occ[h]&own) && (!pass || turns[job]>=4)) {
                status=4;
                if(!pass && !(occ[h]&SURVIVES)) occ[h]&=~SV;
            }
#endif
            result[h]|=status<<(pass*3);
        }
        barrier(CLK_LOCAL_MEM_FENCE);
    }
#ifdef EVALUATE
    evaluate(map,boards,turns,output,result,queue);
#else
    for(uint h=lane; h<N; h+=64) output[base+h]=result[h];
#endif
}
