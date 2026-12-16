R"CL(
// The brain's sums on the graphics card: thinking (forward) and learning (backward). See mind.hpp.
#pragma OPENCL EXTENSION cl_khr_int64_base_atomics : enable
typedef __global const float* In;
typedef __global float* Out;
typedef __global const uint* Tok;
typedef __global const int4* Info;
#define FIX 1099511627776.0f
#define NONE (SPOTS-1)
// Every lane has its own column, so ordinary adding is safe; the card's own float add is 3.5 times slower.
#define ADD(p,v) (*(p)+=(v))
inline void addFix(__global long* g,float v){ if(v!=0) atom_add(g,convert_long_rte(v*FIX)); }

// y = x W. mode 0: as it is; 1: below zero becomes zero, and the last column is always 1;
// 2: kept only where act is above zero (the same rule going backwards). extra: rows added first.
__kernel void layer(In x,int xAt,int a,In W,int wAt,int b,Out y,int yAt,int mode,In act,int actAt,
                    int extra,In u,__global const int* owner,__global const ushort* type,int tAt,In tables){
    int c=get_global_id(0)*8,r=get_global_id(1)*8;
    float8 s[8];
    if(extra) for(int i=0;i<8;++i) s[i]=vload8(0,u+owner[r+i]*b+c)+vload8(0,tables+tAt+type[r+i]*b+c);
    else for(int i=0;i<8;++i) s[i]=0;
    In X=x+xAt+r*a;
    In w=W+wAt+c;
    for(int k=0;k<a;k+=8,X+=8,w+=8*b){                    // blocks of 8 by 8: far fewer trips to memory
        float8 q0=vload8(0,X),q1=vload8(0,X+a),q2=vload8(0,X+2*a),q3=vload8(0,X+3*a),
               q4=vload8(0,X+4*a),q5=vload8(0,X+5*a),q6=vload8(0,X+6*a),q7=vload8(0,X+7*a),v;
#define ROW(j) v=vload8(0,w+j*b); \
        s[0]=mad(q0.s##j,v,s[0]); s[1]=mad(q1.s##j,v,s[1]); s[2]=mad(q2.s##j,v,s[2]); s[3]=mad(q3.s##j,v,s[3]); \
        s[4]=mad(q4.s##j,v,s[4]); s[5]=mad(q5.s##j,v,s[5]); s[6]=mad(q6.s##j,v,s[6]); s[7]=mad(q7.s##j,v,s[7]);
        ROW(0) ROW(1) ROW(2) ROW(3) ROW(4) ROW(5) ROW(6) ROW(7)
    }
    for(int i=0;i<8;++i){
        float8 v=s[i];
        if(mode==1){v=fmax(v,0.0f); if(c+8==b) v.s7=1;}
        if(mode==2){v=select((float8)0,v,isgreater(vload8(0,act+actAt+(r+i)*b+c),(float8)0)); if(c+8==b) v.s7=0;}
        vstore8(v,0,y+yAt+(r+i)*b+c);
    }
}
// Part of x' dy: the rows of one chunk.
__kernel void grad(In x,int a,In dy,int b,int n,int chunk,Out part){
    int j=get_global_id(0)*8,i=get_global_id(1)*8,r=get_global_id(2)*chunk,e=min(r+chunk,n);
    float8 s[8];
    for(int q=0;q<8;++q) s[q]=0;
    for(;r<e;++r){
        float8 d=vload8(0,dy+r*b+j),v=vload8(0,x+r*a+i);
        s[0]=mad(v.s0,d,s[0]); s[1]=mad(v.s1,d,s[1]); s[2]=mad(v.s2,d,s[2]); s[3]=mad(v.s3,d,s[3]);
        s[4]=mad(v.s4,d,s[4]); s[5]=mad(v.s5,d,s[5]); s[6]=mad(v.s6,d,s[6]); s[7]=mad(v.s7,d,s[7]);
    }
    part+=get_global_id(2)*a*b;
    for(int q=0;q<8;++q) vstore8(s[q],0,part+(i+q)*b+j);
}
// The same when y is a single column.
__kernel void grad1(In x,int a,In dy,int n,int chunk,Out part){
    int i=get_global_id(0)*8,r=get_global_id(1)*chunk,e=min(r+chunk,n);
    float8 s=0;
    for(;r<e;++r) s=mad(dy[r],vload8(0,x+r*a+i),s);
    vstore8(s,0,part+get_global_id(1)*a+i);
}
__kernel void gather(In part,int chunks,int size,Out g,int at){
    int i=get_global_id(0)*8;
    float8 s=0;
    for(int c=0;c<chunks;++c) s+=vload8(0,part+c*size+i);
    vstore8(vload8(0,g+at+i)+s,0,g+at+i);
}
__kernel void flip(In W,int at,int a,int b,Out y,int yAt){
    int i=get_global_id(1),j=get_global_id(0);
    y[yAt+j*a+i]=W[at+i*b+j];
}
// ---- what goes in
__kernel void dense(__global const char* d,int dAt,Out xs){
    int i=get_global_id(0)*8,c=get_global_id(1);
    vstore8(convert_float8(vload8(0,d+dAt+c*DENSE+i))/32.0f,0,xs+c*XS+i);
}
__kernel void pool(Tok tok,Info info,In W,Out xs){
    int k=get_global_id(0)*8,c=get_global_id(1),n=info[c].y;
    tok+=c*TOKS;
    float8 s=0;
    for(int u=0;u<n;++u){
        uint t=tok[u];
        s+=fmax(vload8(0,W+AT_P+(t>>16&255)*DV+k)+vload8(0,W+AT_R+(t>>24)*DV+k)+vload8(0,W+AT_H+(t&65535)*DV+k),0.0f);
    }
    vstore8(s*0.125f,0,xs+c*XS+DENSE+k);
}
inline int codeOf(__global const char2* qr,__global const uchar* lut,int2 from,uint t){
    int2 to=convert_int2(qr[t&65535])-from;
    return lut[(to.x+64)*128+to.y+64];
}
// The pieces around a hex. mode 0: per option; 1: per city and the hex in question.
__kernel void view(Tok tok,Info info,In W,__global const char2* qr,__global const uchar* lut,__global const int* city,
                   __global const ushort* hex,__global const int* owner,int mode,Out y,int stride,int at){
    int k=get_global_id(0)*8,r=get_global_id(1),c=mode?r/VIEWS:owner[r],j=r%VIEWS;
    int h=mode?(j<VIEWS-1?city[j]:info[c].z):hex[r],n=h<REAL?info[c].x:0;
    tok+=c*TOKS;
    float8 s=0;
    int2 from=convert_int2(qr[min(h,NONE)]);
    for(int u=0;u<n;++u){
        uint t=tok[u];
        float8 o=vload8(0,W+AT_O+codeOf(qr,lut,from,t)*DV+k);
        s=mad(vload8(0,W+AT_T+(t>>16&255)*DV+k)+vload8(0,W+AT_S+(t>>24)*DV+k),o,s);
    }
    vstore8(s,0,y+(mode?c*stride+at+j*DV:r*stride+at)+k);
}
// Small rows stay as they are, large ones level off (mind.hpp). skip = 1: the last column is the fixed 1.
__kernel void squash(Out x,int stride,int at,int width,int skip){
    x+=get_global_id(1)*stride+at+get_global_id(0)*width;
    float m=0;
    for(int i=0;i<width;i+=8){
        float8 v=vload8(0,x+i);
        if(skip && i+8==width) v.s7=0;
        m+=dot(v.lo,v.lo)+dot(v.hi,v.hi);
    }
    m=1/sqrt(1+m/width);
    for(int i=0;i<width;i+=8){
        float8 v=vload8(0,x+i)*m;
        if(skip && i+8==width) v.s7=1;
        vstore8(v,0,x+i);
    }
}
// Backwards: y is what came out, d what each number of y does to the loss.
__kernel void squashBack(Out d,In y,int stride,int at,int width,int skip){
    int o=get_global_id(1)*stride+at+get_global_id(0)*width;
    d+=o; y+=o;
    float m=0,both=0;
    for(int i=0;i<width;i+=8){
        float8 v=vload8(0,y+i),e=vload8(0,d+i);
        if(skip && i+8==width) v.s7=0;
        m+=dot(v.lo,v.lo)+dot(v.hi,v.hi); both+=dot(v.lo,e.lo)+dot(v.hi,e.hi);
    }
    float s=sqrt(fmax(1-m/width,1e-9f));
    both/=width;
    for(int i=0;i<width;i+=8){
        float8 v=s*(vload8(0,d+i)-vload8(0,y+i)*both);
        if(skip && i+8==width) v.s7=0;
        vstore8(v,0,d+i);
    }
}
__kernel void facts(__global const char* f,__global const ushort* hex,In W,Out x){
    int i=get_global_id(0)*8,r=get_global_id(1);
    if(i<FACTS) vstore8(convert_float8(vload8(0,f+r*FACTS+i))/32.0f,0,x+r*X1+i);
    else { i-=FACTS; vstore8(vload8(0,W+AT_E+hex[r]*DE+i),0,x+r*X1+FACTS+DV+i); }
}
// ---- what comes out
__kernel void score(In x,int a,In w,int at,Out z,int zAt){
    int r=get_global_id(0);
    float8 s=0;
    for(int i=0;i<a;i+=8) s=mad(vload8(0,x+r*a+i),vload8(0,w+at+i),s);
    float4 q=s.lo+s.hi; q.lo+=q.hi;
    z[zAt+r]=q.x+q.y;
}
// Chances, the loss and where it points, one choice at a time (all of PPO is here).
__kernel void loss(In z,In v,__global const int* start,__global const int* chosen,In old,In adv,In ret,
                   float clip,float entropy,float eps,float vcoef,float scale,Out dz,Out dv,__global long* tally){
    int c=get_global_id(0),a=start[c],n=start[c+1]-a,pick=chosen[c];
    float top=-1e30f,sum=0,ln=log((float)n);
    z+=a; dz+=a;
    for(int j=0;j<n;++j) top=fmax(top,z[j]);
    for(int j=0;j<n;++j) sum+=exp(z[j]-top);
    float ent=0,mean=0,mp=0;
    for(int j=0;j<n;++j){
        float p=exp(z[j]-top)/sum,m=p*(1-eps)+eps/n,l=log(m);
        ent-=m*l;
        if(j==pick) mp=m;
        dz[j]=entropy*(l+1)/ln*(1-eps);                   // how the loss moves with p
    }
    ent/=ln;
    float now=log(mp),ratio=exp(now-old[c]),lim=clamp(ratio,1-clip,1+clip),gain=fmin(ratio*adv[c],lim*adv[c]);
    float g=ratio*adv[c]<=lim*adv[c]?ratio*adv[c]:0;
    dz[pick]-=g/mp*(1-eps);
    for(int j=0;j<n;++j) mean+=exp(z[j]-top)/sum*dz[j];
    for(int j=0;j<n;++j) dz[j]=exp(z[j]-top)/sum*(dz[j]-mean)*scale;
    float miss=v[c]-ret[c];
    dv[c]=(fabs(miss)<2?2*miss:4*sign(miss))*vcoef*scale;
    addFix(tally,gain*scale); addFix(tally+1,ent*scale); addFix(tally+2,miss*miss*scale);
    addFix(tally+3,(old[c]-now)*scale); addFix(tally+4,(fabs(ratio-1)>clip)*scale);
    addFix(tally+5,(ratio-1-(now-old[c]))*scale);
    addFix(tally+6,(-gain-entropy*ent+(fabs(miss)<2?miss*miss:4*fabs(miss)-4)*vcoef)*scale);
}
// Learning from a teacher: give every option the chance the teacher gives it, and expect the same end.
__kernel void copied(In z,In v,__global const int* start,In want,In ret,float vcoef,float scale,Out dz,Out dv,__global long* tally){
    int c=get_global_id(0),a=start[c],n=start[c+1]-a,mine=0,his=0;
    float top=-1e30f,sum=0,ent=0,far=0,ln=log((float)n);
    z+=a; dz+=a; want+=a;
    for(int j=0;j<n;++j){top=fmax(top,z[j]); if(z[j]>z[mine]) mine=j; if(want[j]>want[his]) his=j;}
    for(int j=0;j<n;++j) sum+=exp(z[j]-top);
    for(int j=0;j<n;++j){
        float l=z[j]-top-log(sum),p=exp(l),q=want[j];
        ent-=p*l;
        if(q>1e-12f) far+=q*(log(q)-l);
        dz[j]=(p-q)*scale;
    }
    float miss=v[c]-ret[c];
    dv[c]=(fabs(miss)<2?2*miss:4*sign(miss))*vcoef*scale;
    addFix(tally+1,ent/ln*scale); addFix(tally+2,miss*miss*scale); addFix(tally+4,(mine!=his)*scale); addFix(tally+5,far*scale);
}
// ---- going backwards
// Most options say next to nothing about the loss. Each stays with a chance that follows how much it says
// (about `room` of them per choice) and then counts for 1/chance: on average exactly the full sum.
__kernel void thin(In dz,__global const int* start,Info info,float room,uint seed,int most,
                   __global int* from,__global int* begin,__global int* count,__global int* pairAt,__global int* total,Out dzk){
    int c=get_global_id(0),a=start[c],e=start[c+1],k=0,at=0;
    float sum=0;
    for(int r=a;r<e;++r) sum+=fabs(dz[r]);
    sum=fmax(sum,1e-30f);                                // a choice may have nothing to say
    for(int pass=0;pass<2;++pass){
        for(int r=a,i=0;r<e;++r){
            uint h=(uint)r*2654435769u+seed*2246822519u;
            h^=h>>16; h*=0x7feb352du; h^=h>>15; h*=0x846ca68bu; h^=h>>16;
            float q=fabs(dz[r])*room/sum;
            if((h>>8)*(1.0f/16777216.0f)>=q) continue;
            if(pass && at+i<most){from[at+i]=r;dzk[at+i]=q<1?dz[r]/q:dz[r];}
            ++i; k+=!pass;
        }
        if(!pass) at=atomic_add(total,k);
    }
    begin[c]=at; count[c]=k;
    pairAt[c]=atomic_add(total+1,(k+VIEWS)*info[c].x);
}
__kernel void rows(In x,int a,__global const int* from,Out y){
    int i=get_global_id(0)*8,r=get_global_id(1);
    vstore8(vload8(0,x+from[r]*a+i),0,y+r*a+i);
}
__kernel void names(__global const ushort* hex,__global const ushort* type,__global const int* from,__global ushort* h,__global ushort* t){
    int r=get_global_id(0);
    h[r]=hex[from[r]]; t[r]=type[from[r]];
}
__kernel void spread(In dz,In w,int at,In act,int a,Out dx){        // from one number to a row
    int i=get_global_id(0)*8,r=get_global_id(1);
    float8 v=select((float8)0,dz[r]*vload8(0,w+at+i),isgreater(vload8(0,act+r*a+i),(float8)0));
    if(i+8==a) v.s7=0;
    vstore8(v,0,dx+r*a+i);
}
__kernel void join_(In dv,In w,int at,In act,int a,Out dx){           // the value joins what the options said
    int i=get_global_id(0)*8,r=get_global_id(1);
    float8 v=select((float8)0,vload8(0,dx+r*a+i)+dv[r]*vload8(0,w+at+i),isgreater(vload8(0,act+r*a+i),(float8)0));
    if(i+8==a) v.s7=0;
    vstore8(v,0,dx+r*a+i);
}
__kernel void perChoice(In da,__global const int* begin,__global const int* count,Out du){      // an option's row back to its choice
    int i=get_global_id(0)*8,c=get_global_id(1),e=begin[c]+count[c];
    float8 s=0;
    for(int r=begin[c];r<e;++r) s+=vload8(0,da+r*DA+i);
    vstore8(s,0,du+c*DA+i);
}
__kernel void toTable(In d,int stride,int at,__global const ushort* row,int width,int none,__global long* g,int gAt){
    int k=get_global_id(0),r=get_global_id(1),t=row[r];
    if(t!=none) addFix(g+gAt+t*width+k,d[r*stride+at+k]);
}
__kernel __attribute__((reqd_work_group_size(32,1,1)))
void poolBack(Tok tok,Info info,In W,In dxs,int n,int chunk,__global long* g,__local float* L){
    int l=get_local_id(0),c=get_group_id(1)*chunk,e=min(c+chunk,n),k=l*4;
    for(int i=0;i<TYPES+STATES;++i) vstore4((float4)0,0,L+i*DV+k);
    barrier(CLK_LOCAL_MEM_FENCE);
    for(;c<e;++c){
        Tok tk=tok+c*TOKS;
        int m=info[c].y;
        float4 d=vload4(0,dxs+c*XS+DENSE+k)*0.125f;
        for(int u=0;u<m;++u){
            uint t=tk[u];
            int ty=t>>16&255,st=t>>24,h=t&65535;
            float4 s=vload4(0,W+AT_P+ty*DV+k)+vload4(0,W+AT_R+st*DV+k)+vload4(0,W+AT_H+h*DV+k);
            float4 v=select((float4)0,d,isgreater(s,(float4)0));
            __local float *p=L+ty*DV+k,*q=L+(TYPES+st)*DV+k;
            ADD(p,v.x); ADD(p+1,v.y); ADD(p+2,v.z); ADD(p+3,v.w);
            ADD(q,v.x); ADD(q+1,v.y); ADD(q+2,v.z); ADD(q+3,v.w);
            __global long* o=g+AT_H+h*DV+k;
            addFix(o,v.x); addFix(o+1,v.y); addFix(o+2,v.z); addFix(o+3,v.w);
        }
    }
    barrier(CLK_LOCAL_MEM_FENCE);
    for(int i=0;i<TYPES+STATES;++i) for(int j=0;j<4;++j)
        addFix(g+(i<TYPES?AT_P+i*DV:AT_R+(i-TYPES)*DV)+k+j,L[i*DV+k+j]);
}
// What `view` did, backwards. First the pieces: each adds up what all hexes looking at it say.
__kernel void viewPieces(Tok tok,Info info,In W,__global const char2* qr,__global const uchar* lut,__global const int* city,
                         __global const ushort* hex,__global const int* begin,__global const int* count,In dx,In dxs,__global long* g){
    int k=get_global_id(0)*8,c=get_global_id(1)/TOKS,u=get_global_id(1)%TOKS;
    if(u>=info[c].x) return;
    uint t=tok[c*TOKS+u];
    int2 me=convert_int2(qr[t&65535]);
    float8 s=0;
    int e=begin[c]+count[c];
    for(int r=begin[c];r<e;++r){
        int h=hex[r];
        if(h>=REAL) continue;
        int2 d=me-convert_int2(qr[h]);
        s=mad(vload8(0,dx+r*X1+FACTS+k),vload8(0,W+AT_O+lut[(d.x+64)*128+d.y+64]*DV+k),s);
    }
    for(int j=0;j<VIEWS;++j){
        int h=j<VIEWS-1?city[j]:info[c].z;
        if(h>=REAL) continue;
        int2 d=me-convert_int2(qr[h]);
        s=mad(vload8(0,dxs+c*XS+DENSE+DV+j*DV+k),vload8(0,W+AT_O+lut[(d.x+64)*128+d.y+64]*DV+k),s);
    }
    __global long *a=g+AT_T+(t>>16&255)*DV+k,*b=g+AT_S+(t>>24)*DV+k;
    float v[8];
    vstore8(s,0,v);
    for(int i=0;i<8;++i){addFix(a+i,v[i]);addFix(b+i,v[i]);}
}
// Then the positions. All (hex that looks, piece) pairs of a choice are put in order of their position
// code, so that every code can add up its own pairs: far faster than adding into shared memory.
__kernel __attribute__((reqd_work_group_size(16,1,1)))
void sortPairs(Tok tok,Info info,__global const char2* qr,__global const uchar* lut,__global const int* city,
               __global const ushort* hex,__global const int* begin,__global const int* kept,__global const int* pairAt,int choices,
               __global uint* pair,__global int* codeAt,__local int* L){
    int c=get_global_id(0),l=get_local_id(0);
    if(c>=choices) return;
    int n=info[c].x,s=begin[c],m=kept[c];
    __local int* count=L+l*CODES;
    for(int i=0;i<CODES;++i) count[i]=0;
    tok+=c*TOKS;
    for(int pass=0;pass<2;++pass){
        for(int r=0;r<m+VIEWS;++r){
            int h=r<m?hex[s+r]:r<m+VIEWS-1?city[r-m]:info[c].z;
            if(h>=REAL) continue;
            int2 from=convert_int2(qr[h]);
            for(int u=0;u<n;++u){
                int co=codeOf(qr,lut,from,tok[u]);
                if(pass) pair[count[co]++]=r|u<<20; else ++count[co];
            }
        }
        if(pass) break;
        int at=pairAt[c];
        for(int i=0;i<CODES;++i){int k=count[i];count[i]=at;codeAt[c*(CODES+1)+i]=at;at+=k;}
        codeAt[c*(CODES+1)+CODES]=at;
    }
}
__kernel void viewCodes(Tok tok,In W,__global const int* begin,__global const int* count,__global const uint* pair,__global const int* codeAt,
                        In dx,In dxs,__global long* g){
    int k=get_global_id(0)*8,c=get_global_id(1)/CODES,co=get_global_id(1)%CODES;
    int i=codeAt[c*(CODES+1)+co],e=codeAt[c*(CODES+1)+co+1];
    if(i==e) return;
    int s=begin[c],m=count[c];
    In a=dx+s*X1+FACTS+k,b=dxs+c*XS+DENSE+DV-m*DV+k,T=W+AT_T+k,S=W+AT_S+k;
    tok+=c*TOKS;
    float8 sum=0;
    for(;i<e;++i){
        int r=pair[i]&0xFFFFF;
        uint t=tok[pair[i]>>20];
        sum=mad(vload8(0,r<m?a+r*X1:b+r*DV),vload8(0,T+(t>>16&255)*DV)+vload8(0,S+(t>>24)*DV),sum);
    }
    float v[8];
    vstore8(sum,0,v);
    for(int j=0;j<8;++j) addFix(g+AT_O+co*DV+k+j,v[j]);
}
// ---- the step
__kernel void settle(__global long* l,Out g){ int i=get_global_id(0); g[i]=l[i]/FIX; l[i]=0; }
__kernel void norm1(In g,int size,Out part){
    int i=get_global_id(0)*1024,e=min(i+1024,size);
    float s=0;
    for(;i<e;++i) s+=g[i]*g[i];
    part[get_global_id(0)]=s;
}
__kernel void norm2(In part,int n,Out total){ float s=0; for(int i=0;i<n;++i) s+=part[i]; total[0]=sqrt(s); }
__kernel void adam(Out w,Out g,Out m,Out v,In norm,float cap,float lr,float c1,float c2){
    int i=get_global_id(0);
    float x=g[i]*fmin(1.0f,cap/(norm[0]+1e-6f));
    m[i]=m[i]*0.9f+x*0.1f;
    v[i]=v[i]*0.999f+x*x*0.001f;
    w[i]-=lr*(m[i]/c1)/(sqrt(v[i]/c2)+1e-5f);
    g[i]=0;
}
)CL"
