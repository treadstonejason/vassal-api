// AVA hex graph routines. One local queue per query, one visit per vertex.
// Edge flags and IDs use supply_benchmark.topology's packed layout.
#define MASK 65535u
#define RAIL 65536u
#define INF 65535u
inline void flood(__global const uint *map,__local uint *dist,__local uint *queue,
                  __local uint *tail,uint rail,uint limit) {
    uint begin=0, lane=get_local_id(0);
    for(uint step=0;step<limit;++step) {
        uint end=*tail;
        barrier(CLK_LOCAL_MEM_FENCE);
        if(begin==end) break;
        for(uint p=lane;p<(end-begin)*6;p+=64) {
            uint e=map[7*queue[begin+p/6]+p%6], n=e&MASK;
            if(n==MASK || (rail && !(e&RAIL))) continue;
            if(atomic_cmpxchg(dist+n,INF,rail?0u:step+1)==INF)
                queue[atomic_inc(tail)]=n;
        }
        barrier(CLK_LOCAL_MEM_FENCE);
        begin=end;
    }
}

__kernel void reach(__global const uint *map,__global const uchar *board,
                    __global const uint *jobs,__global ushort *out) {
    uint j=get_group_id(0), c=jobs[j], lane=get_local_id(0);
    __local uint dist[N], queue[N], tail;
    __local uchar allowed[N];
    if(!lane) tail=0;
    barrier(CLK_LOCAL_MEM_FENCE);
    if(c>=N) {
        // Static all-pairs table. Distances ignore occupancy.
        uint src=c-N;
        for(uint h=lane;h<N;h+=64) dist[h]=h==src?0:INF;
        if(!lane) {queue[0]=src;tail=1;}
        barrier(CLK_LOCAL_MEM_FENCE);
        flood(map,dist,queue,&tail,0,N);
        for(uint h=lane;h<N;h+=64) out[j*N+h]=dist[h];
        return;
    }
    // Dynamic board: 1 blocked, 2 occupied, 4 zone, upper bits count
    // eligible pieces on this hex. Keep the two graph passes independent.
    for(uint h=lane;h<N;h+=64) {
        uint near=0;
        for(uint k=0;k<6;k++) near|=((map[c*7+k]&MASK)==h);
        uint off=(board[h]&1) || h==c || (near && !(board[h]&2));
        uint src=!off && (map[h*7+6]&2);
        allowed[h]=near;
        dist[h]=off?INF+1:(src?0:INF);
        if(src) queue[atomic_inc(&tail)]=h;
    }
    barrier(CLK_LOCAL_MEM_FENCE);
    flood(map,dist,queue,&tail,1,N);
    uint rail_count=tail;
    barrier(CLK_LOCAL_MEM_FENCE);
    flood(map,dist,queue,&tail,0,7);
    uint loss=0;
    for(uint h=lane;h<N;h+=64) {
        uint count=board[h]>>3;
        uint extra=allowed[h] && !(board[h]&4) && dist[h]==7;
        allowed[h]=extra;
        if(dist[h]>6+(uint)((board[h]&4)!=0) && !extra) loss+=count;
        // The reference first tests whether the original range overlaps
        // the remaining component. Restore original passability for that test.
        if(dist[h]!=0) dist[h]=(board[h]&1)?INF+1:INF;
    }
    if(!lane) tail=rail_count;
    barrier(CLK_LOCAL_MEM_FENCE);
    flood(map,dist,queue,&tail,0,6);
    for(uint h=lane;h<N;h+=64)
        if(allowed[h] && dist[h]>6) loss+=board[h]>>3;
    barrier(CLK_LOCAL_MEM_FENCE);
    queue[lane]=loss;
    barrier(CLK_LOCAL_MEM_FENCE);
    if(!lane) {
        uint sum=0;
        for(uint i=0;i<64;i++) sum+=queue[i];
        out[j]=sum;
    }
}
