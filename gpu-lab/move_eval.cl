// Lab movement.cl traversal with batched per-destination evaluation.
// Each unit has two workgroups. Their distance planes are normal and road;
// score planes are empty and occupied. Stack eligibility remains dynamic.
#pragma OPENCL EXTENSION cl_khr_fp64 : enable
#pragma OPENCL FP_CONTRACT OFF
__kernel void reach(__global const uint4 *edges, __global const uchar *boards,
                    __global const uint4 *tasks, __global double2 *results) {
    uint job=get_group_id(0), lane=get_local_id(0);
    uint4 task=tasks[job];
    uint src=task.y, road=task.w & 1, budget=task.z*(road ? 2 : 1);
    __global const uchar *board=boards;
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
        __global const double *w=(__global const double *)boards+N;
        __global const double *f=w+16;
        // Compute both score variants, even when only one route is legal.
        double score=0;
        if(task.w&16) {
            __global const double *members=f+7*N;
            __global const short *coords=(__global const short *)(boards+((N+1)&~1));
            int q=coords[2*h], r=coords[2*h+1];
            double cover=0, abandon=0;
            for(int i=0;i<(int)w[13];i++) {
                int b=(int)members[3*i];
                int dx=q-coords[2*b], dy=r-coords[2*b+1];
                if(abs(dx)+abs(dy)+abs(dx+dy)<=(uint)w[14])
                    cover+=members[3*i+1];
                else abandon+=members[3*i+2];
            }
            score=w[9]*cover-w[10]*abandon;
            if(w[15]) score+=w[11]*-f[6*N+h];
            if(board[h]&2) score-=w[3]*2;
            if(board[h]&16) score-=w[12];
            if(board[h]&8) score-=w[6];
            score+=0.15*w[0]*-f[h];
        } else {
        score+=w[0]*-f[h];
        score+=w[1]*f[N+h];
        if(road) score+=w[2];
        if(board[h]&2) score-=w[3];
        score+=w[4]*-f[2*N+h];
        score+=w[5]*-f[3*N+h];
        __global const double *river=f+9*N-3;
        if(board[h]&8) score-=w[6]*river[0];
        score-=river[(task.w&2)?2:1]*river[3+h];
        if(f[4*N+h]>0) score-=w[7]*f[4*N+h];
        if(task.w&8) score+=w[8]*-f[5*N+h];
        }
        // Dynamic guard scores are added by the host in original order.
        results[job*N+h]=(double2)(d==255 ? 255 : d*(road?1:2),score);
    }
}
