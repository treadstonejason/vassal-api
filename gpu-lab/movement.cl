// One workgroup per unit and movement mode. Costs in half movement points.
// Edge: destination, normal foot cost, normal mech cost, flags.
// Board: enemy occupied = 1, enemy ZOC = 2, full = 4.
// Task: board index, source, movement points, flags (road, mech, Soviet).
__kernel void reach(__global const uint4 *edges, __global const uchar *boards,
                    __global const uint4 *tasks, __global uchar *results) {
    uint job=get_group_id(0), lane=get_local_id(0);
    uint4 task=tasks[job];
    uint src=task.y, road=task.w & 1, budget=task.z*(road ? 2 : 1);
    __global const uchar *board=boards+task.x*N;
    __local uint dist[N];
    int valid=!road || (budget && !(board[src]&2));
    for(uint h=lane; h<N; h+=64)
        dist[h]=(valid && h==src) ? 0 : 255;
    barrier(CLK_LOCAL_MEM_FENCE);
    // All edges cost at least one tick. Only lower distances are final.
    for(uint t=0; t<budget && valid; ++t) {
        for(uint h=lane; h<N; h+=64) {
            if(atomic_add(dist+h,0u)!=t) continue;
            uint from=board[h]&2;
            for(uint k=0; k<6; ++k) {
                uint4 e=edges[h*6+k];
                if(e.x>=N || ((task.w & 4) && (e.w & 4))) continue;
                uint status=board[e.x];
                if(status & 1) continue;
                uint to=status&2, cost;
                if(road) {
                    if(!(e.w&1) || to) continue;
                    cost=1;
                } else if(e.w&2) {
                    if(h!=src || from || to) continue;
                    cost=budget;
                } else {
                    cost=((task.w&2) ? e.z : e.y) + from + to;
                }
                if(t+cost<=budget) atomic_min(dist+e.x,t+cost);
            }
        }
        barrier(CLK_LOCAL_MEM_FENCE);
    }
    for(uint h=lane; h<N; h+=64) {
        uint d=dist[h];
        results[job*N+h]=(d==255 || (h!=src && (board[h]&4))) ? 255 : d*(road?1:2);
    }
}
