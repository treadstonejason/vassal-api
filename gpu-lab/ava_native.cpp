// AVA native simulator kernels. Each process owns a read-only packed map.
// All scratch data is local. Compile without fast math to preserve tie breaks.
#include <algorithm>
#include <bit>
#include <cstdint>
#include <cmath>
#include <cstring>
#include <queue>
#include <vector>
#include <functional>
using namespace std;
using U=uint32_t; using H=uint16_t; using B=uint8_t; using W=uint64_t;
#define API extern "C" __declspec(dllexport)
constexpr U NIL=65535, RAIL=65536, LINE=131072;
struct Edge { U to, foot, mech, flags; };
struct Map {
    int n;
    vector<U> links;
    vector<Edge> moves;
    vector<int> sources;
    Map(int size,const U* a,const Edge* b): n(size),links(a,a+7*n),moves(b,b+6*n) {
        for(int h=0;h<n;h++) if(a[h*7+6]&2) sources.push_back(h);
    }
    template<class F> void each(int h,F fn) const {
        for(int i=0;i<6;i++){
            U e=links[h*7+i];
            if((e&NIL)!=NIL) fn(int(e&NIL),e);
        }
    }
};
API Map* make_map(int n,const U* a,const Edge* b){
    if(n<=0 || n>8000) return nullptr;
    for(int h=0;h<n;++h) for(int i=0;i<6;++i){
        U k=a[7*h+i]&NIL;
        if((k!=NIL && k>=U(n)) || b[6*h+i].to>U(n)) return nullptr;
    }
    return new Map(n,a,b);
}
API void free_map(Map* m){delete m;}
API void distances(Map* m,H* table){
    vector<int> q(m->n);
    for(int src=0;src<m->n;src++){
        H* d=table+src*m->n;
        fill_n(d,m->n,NIL);
        d[src]=0; q[0]=src; int end=1;
        for(int i=0;i<end;i++){
            const int h=q[i];
            m->each(h,[&](int b,U){if(d[b]==NIL){d[b]=d[h]+1;q[end++]=b;}});
        }
    }
}
// Traverse up to 64 board variants together. Each bit is a distinct graph.
API void variants(Map* m,const B* board,const U* jobs,int count,H* out){
    const int n=m->n;
    vector<W> open(n),seen(n),last(n),near(n),prev(n);
    vector<int> occupied;
    for(int h=0;h<n;h++) if(board[h]>>3) occupied.push_back(h);
    for(int start=0;start<count;start+=64){
        int size=min(64,count-start);
        W all=~W(0)>>(64-size);
        fill(near.begin(),near.end(),0);
        fill(seen.begin(),seen.end(),0);
        for(int h=0;h<n;h++) open[h]=(board[h]&1)?0:all;
        for(int j=0;j<size;j++){
            int c=jobs[start+j]; W bit=W(1)<<j;
            open[c]&=~bit;
            m->each(c,[&](int h,U){near[h]|=bit;if(!(board[h]&2))open[h]&=~bit;});
        }
        vector<int> q;
        vector<B> queued(n);
        for(int h:m->sources) {seen[h]=open[h];q.push_back(h);queued[h]=1;}
        for(size_t i=0;i<q.size();i++){
            int h=q[i]; queued[h]=0;
            m->each(h,[&](int b,U e){
                if(!(e&RAIL)) return;
                W add=seen[h]&open[b]&~seen[b];
                if(add){seen[b]|=add;if(!queued[b]){q.push_back(b);queued[b]=1;}}
            });
        }
        auto spread=[&](vector<W>& a,int steps,bool original){
            for(int k=0;k<steps;k++){
                last=a;
                for(int h=0;h<n;h++) {
                    if(!last[h]) continue;
                    m->each(h,[&](int b,U){
                        W mask=original?((board[b]&1)?0:all):open[b];
                        a[b]|=last[h]&mask;
                    });
                }
            }
        };
        prev=seen;
        spread(seen,7,false);
        // An extra step is allowed only in the zone. A newly added zone
        // still requires overlap with the original six-step range.
        vector<W> sixth=last;
        spread(prev,6,true);
        fill_n(out+start,size,0);
        for(int h:occupied){
            W ok=(board[h]&4)?seen[h]:(sixth[h]|(near[h]&prev[h]&seen[h]));
            for(W bits=all&~ok;bits;bits&=bits-1)
                out[start+countr_zero(bits)]+=board[h]>>3;
        }
    }
}
// out: 1 reachable, 2 original rail component. Source bits in map.
API void supply(Map* m,const B* blocked,int side,B* out){
    int n=m->n;
    vector<int> q(n);
    fill_n(out,n,0);
    int tail=0;
    for(int h=0;h<n;h++) if(!blocked[h] && (m->links[7*h+6]&side)){
        out[h]=side==2?2:1; q[tail++]=h;
    }
    for(int i=0;i<tail;i++) m->each(q[i],[&](int b,U e){
        if(!out[b] && !blocked[b] && (side==2?(e&RAIL):!(e&LINE))){
            out[b]=side==2?2:1;q[tail++]=b;
        }
    });
    if(side==2){
        int head=0;
        for(int j=0;j<6;j++){
            int end=tail;
            while(head<end) m->each(q[head++],[&](int b,U){
                if(!out[b]&&!blocked[b]){out[b]=1;q[tail++]=b;}
            });
        }
    }
}
// Dijkstra with the exact Python cost/id tie order. Road moves use FIFO.
// Discovery order is returned independently of improved costs.
API int route(Map* m,const B* board,int src,int mp,int mode,B* d,H* order){
    bool road=mode&1;
    int budget=road?2*mp:mp;
    fill_n(d,m->n,255);
    if(road && (!budget || (board[src]&2))) return 0;
    using Pair=pair<int,int>;
    priority_queue<Pair,vector<Pair>,greater<Pair>> pq;
    int count=1,head=0;
    order[0]=src; d[src]=0;
    if(!road) pq.emplace(0,src);
    while(road?head<count:!pq.empty()){
        int h;
        if(road) h=order[head++];
        else {
            auto [cost,id]=pq.top();pq.pop();
            if(cost!=d[id])continue;
            h=id;
        }
        if(d[h]>=budget)continue;
        for(int k=0;k<6;k++){
            const auto& e=m->moves[6*h+k]; int b=e.to;
            if(b>=m->n || ((mode&4)&&(e.flags&4)) || (board[b]&1))continue;
            int cost=1;
            if(road){if(!(e.flags&1)||(board[b]&2))continue;}
            else if(e.flags&2){
                if(h!=src || ((board[h]|board[b])&2))continue;
                cost=budget;
            }else cost=((mode&2)?e.mech:e.foot)+(board[h]&2)+(board[b]&2);
            int val=cost+d[h];
            if(val>budget || val>=d[b])continue;
            if(d[b]==255)order[count++]=H(b);
            d[b]=B(val);
            if(!road)pq.emplace(val,b);
        }
    }
    return count;
}
API void batch(Map* m,const double* buf,const U* jobs,int count,double* out){
    const B* board=reinterpret_cast<const B*>(buf);
    const int N=m->n;
    const double* w=buf+N;
    const double* f=w+16;
    const double* members=f+7*N;
    auto coord=[&](int i){int16_t x;memcpy(&x,board+((N+1)&~1)+2*i,2);return int(x);};
    vector<B> d(N);
    vector<H> order(N);
    for(int j=0;j<count;j+=2){
        int mode=jobs[4*j+3],src=jobs[4*j+1],mp=jobs[4*j+2];
        double* dst=out+2*j*N;
        for(int i=0;i<2*N;i++)dst[2*i]=255;
        for(int road=0;road<2;road++){
            int size=route(m,board,src,mp,mode+road,d.data(),order.data());
            for(int k=0;k<size;k++){
                int h=order[k];
                dst[2*(road*N+h)]=road?d[h]:2*d[h];
                if(road && dst[2*h]!=255)continue;
                double score=0;
                if(mode&16){
                    double cover=0,abandon=0;
                    for(int i=0;i<int(w[13]);i++){
                        int b=int(members[3*i]);
                        int dx=coord(2*h)-coord(2*b),dy=coord(2*h+1)-coord(2*b+1);
                        if(abs(dx)+abs(dy)+abs(dx+dy)<=w[14])cover+=members[3*i+1];
                        else abandon+=members[3*i+2];
                    }
                    score=w[9]*cover-w[10]*abandon;
                    if(w[15])score+=w[11]*-f[6*N+h];
                    if(board[h]&2)score-=w[3]*2;
                    if(board[h]&16)score-=w[12];
                    if(board[h]&8)score-=w[6];
                    score+=0.15*w[0]*-f[h];
                    dst[2*h+1]=dst[2*(h+N)+1]=score;
                }else{
                    for(int stack=0;stack<2;stack++){
                        score=w[0]*-f[h]+w[1]*f[N+h];
                        if(stack)score+=w[2];
                        if(board[h]&2)score-=w[3];
                        score+=w[4]*-f[2*N+h];score+=w[5]*-f[3*N+h];
                        const double* river=buf+10*N+13;
                        if(board[h]&8)score-=w[6]*river[0];
                        score-=river[(mode&2)?2:1]*river[3+h];
                        if(f[4*N+h]>0)score-=w[7]*f[4*N+h];
                        if(mode&8)score+=w[8]*-f[5*N+h];
                        dst[2*(h+stack*N)+1]=score;
                    }
                }
            }
        }
    }
}
// Weighted multi-source land distances. Fortification and zone effects are
// already represented by the endpoint mask, computed from a public board view.
API void weighted(Map* map,const U* sources,const double* values,int count,
                  const B* occupied,double cross,double block,double* out){
    using Node=pair<double,int>;
    priority_queue<Node,vector<Node>,greater<Node>> heap;
    fill_n(out,map->n,1e9);
    for(int i=0;i<count;++i){
        int h=sources[i];
        out[h]=values[i];
        heap.emplace(values[i],h);
    }
    while(!heap.empty()){
        auto [d,h]=heap.top(); heap.pop();
        if(d>out[h]) continue;
        for(int k=0;k<6;++k){
            const auto& e=map->moves[6*h+k];
            int b=e.to;
            if(b>=map->n)continue;
            double candidate=d+1.0;
            if(e.flags&2) candidate+=(occupied[h] || occupied[b])?block:cross;
            if(candidate<out[b]){
                out[b]=candidate;
                heap.emplace(candidate,b);
            }
        }
    }
}
