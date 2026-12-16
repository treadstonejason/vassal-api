// The graphics card through OpenCL, which comes with its driver: nothing to install.
#pragma once
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#undef near
#undef far
#undef small
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include "mind.hpp"

namespace cl {
using Handle=void*;
#define CL_LIST(X) \
    X(int,clGetPlatformIDs,(unsigned,Handle*,unsigned*)) X(int,clGetDeviceIDs,(Handle,std::uint64_t,unsigned,Handle*,unsigned*)) \
    X(Handle,clCreateContext,(const std::intptr_t*,unsigned,const Handle*,void*,void*,int*)) \
    X(Handle,clCreateCommandQueue,(Handle,Handle,std::uint64_t,int*)) X(Handle,clCreateProgramWithSource,(Handle,unsigned,const char**,const size_t*,int*)) \
    X(int,clBuildProgram,(Handle,unsigned,const Handle*,const char*,void*,void*)) X(int,clGetProgramBuildInfo,(Handle,Handle,unsigned,size_t,void*,size_t*)) \
    X(Handle,clCreateKernel,(Handle,const char*,int*)) X(int,clSetKernelArg,(Handle,unsigned,size_t,const void*)) \
    X(int,clEnqueueNDRangeKernel,(Handle,Handle,unsigned,const size_t*,const size_t*,const size_t*,unsigned,const Handle*,Handle*)) \
    X(Handle,clCreateBuffer,(Handle,std::uint64_t,size_t,void*,int*)) X(int,clReleaseMemObject,(Handle)) \
    X(int,clEnqueueReadBuffer,(Handle,Handle,unsigned,size_t,size_t,void*,unsigned,const Handle*,Handle*)) \
    X(int,clEnqueueWriteBuffer,(Handle,Handle,unsigned,size_t,size_t,const void*,unsigned,const Handle*,Handle*)) \
    X(void*,clEnqueueMapBuffer,(Handle,Handle,unsigned,std::uint64_t,size_t,size_t,unsigned,const Handle*,Handle*,int*)) \
    X(int,clEnqueueCopyBuffer,(Handle,Handle,Handle,size_t,size_t,size_t,unsigned,const Handle*,Handle*)) \
    X(int,clEnqueueFillBuffer,(Handle,Handle,const void*,size_t,size_t,size_t,unsigned,const Handle*,Handle*)) \
    X(Handle,clCreateCommandQueueWithProperties,(Handle,Handle,const std::uint64_t*,int*)) X(int,clFinish,(Handle)) X(int,clFlush,(Handle)) X(int,clWaitForEvents,(unsigned,const Handle*)) X(int,clReleaseEvent,(Handle)) \
    X(int,clEnqueueMarkerWithWaitList,(Handle,unsigned,const Handle*,Handle*)) X(int,clGetEventProfilingInfo,(Handle,unsigned,size_t,void*,size_t*))
#define X(r,n,a) inline r (__stdcall *n) a=nullptr;
CL_LIST(X)
#undef X
inline void check(int e,const char* what){ if(e) throw std::runtime_error(std::string("graphics card: ")+what+" failed ("+std::to_string(e)+")"); }
inline void load(){
    if(clFinish) return;
    auto lib=LoadLibraryA("OpenCL.dll");
    if(!lib) throw std::runtime_error("no OpenCL on this PC");
#define X(r,n,a) n=reinterpret_cast<r(__stdcall*)a>(reinterpret_cast<void*>(GetProcAddress(lib,#n)));
    CL_LIST(X)
#undef X
}
} // namespace cl

struct Card {
    cl::Handle device=nullptr,context=nullptr,program=nullptr,qr=nullptr,lut=nullptr,city=nullptr,boot=nullptr;
    explicit Card(const Atlas& m){
        using namespace cl;
        load();
        Handle p[8]; unsigned n=0;
        check(clGetPlatformIDs(8,p,&n),"finding the driver");
        for(unsigned i=0;i<n && !device;++i){unsigned k=0;clGetDeviceIDs(p[i],4,1,&device,&k);if(!k) device=nullptr;}
        if(!device) throw std::runtime_error("no graphics card found through OpenCL");
        int e;
        context=clCreateContext(nullptr,1,&device,nullptr,nullptr,&e); check(e,"context");
        static const char* text=
#include "kernels.inc"
            ;
        program=clCreateProgramWithSource(context,1,&text,nullptr,&e); check(e,"program");
        std::string o="-cl-std=CL2.0 -cl-mad-enable -cl-no-signed-zeros -cl-finite-math-only -cl-denorms-are-zero";
        auto def=[&](const char* k,int v){o+=std::string(" -D")+k+"="+std::to_string(v);};
        def("SPOTS",SPOTS); def("DENSE",DENSE); def("TOKS",TOKS); def("DV",DV); def("XS",XS); def("X1",X1); def("FACTS",FACTS);
        def("DE",DE); def("DA",DA); def("VIEWS",VIEWS); def("TYPES",TYPES); def("STATES",STATES); def("CODES",CODES); def("REAL",m.spots);
        def("AT_T",lay.T); def("AT_S",lay.S); def("AT_O",lay.O); def("AT_P",lay.P); def("AT_R",lay.R); def("AT_H",lay.H); def("AT_E",lay.E);
        if(clBuildProgram(program,1,&device,o.c_str(),nullptr,nullptr)){
            std::string log(60000,0);
            clGetProgramBuildInfo(program,device,0x1183,log.size(),log.data(),nullptr);
            throw std::runtime_error("the card's program does not build:\n"+std::string(log.c_str()));
        }
        boot=clCreateCommandQueue(context,device,0,&e); check(e,"queue");
        qr=fixed(m.qr.data(),m.qr.size()); lut=fixed(compass.code.data(),compass.code.size()); city=fixed(m.city.data(),sizeof m.city);
    }
    cl::Handle buffer(size_t bytes,bool host=false) const {
        int e;
        auto b=cl::clCreateBuffer(context,host?1|16:1,std::max<size_t>(bytes,64),nullptr,&e);
        cl::check(e,"memory");
        return b;
    }
    cl::Handle fixed(const void* p,size_t bytes) const {
        auto b=buffer(bytes);
        cl::check(cl::clEnqueueWriteBuffer(boot,b,1,0,bytes,p,0,nullptr,nullptr),"copy");
        return b;
    }
};

// One stream of work for the card. Kernels hold their arguments, so every stream has its own.
struct Stream {
    const Card& card;
    cl::Handle queue;
    std::map<std::string,cl::Handle> kernels;
    bool timing=false;
    std::vector<std::pair<std::string,cl::Handle>> timed;
    // lane 1 or 2: AMD's lanes for short work, so that it need not queue behind long work of others.
    explicit Stream(const Card& c,bool timed_=false,int lane=0):card(c),timing(timed_){
        int e;
        if(lane){
            std::uint64_t p[]={lane==1?0x4050ull:0x404Full,1,0x1093,timing?2ull:0ull,0};
            queue=cl::clCreateCommandQueueWithProperties(c.context,c.device,p,&e);
            if(!e) return;
        }
        queue=cl::clCreateCommandQueue(c.context,c.device,timing?2:0,&e); cl::check(e,"queue");
    }
    struct Size { size_t a=1,b=1,c=1; };
    template<class... A> void run(const char* name,Size all,Size group,const A&... args){
        auto& k=kernels[name];
        int e=0;
        if(!k){k=cl::clCreateKernel(card.program,name,&e);cl::check(e,name);}
        unsigned i=0;
        auto set=[&](const auto& a){cl::check(cl::clSetKernelArg(k,i,sizeof a,&a),(std::string(name)+" argument "+std::to_string(i)).c_str());++i;};
        auto one=[&](const auto& a){
            if constexpr(std::is_same_v<std::decay_t<decltype(a)>,Size>){cl::check(cl::clSetKernelArg(k,i,a.a,nullptr),name);++i;}
            else set(a);
        };
        (one(args),...);
        size_t g[]={all.a,all.b,all.c},l[]={group.a,group.b,group.c};
        cl::Handle ev=nullptr;
        cl::check(cl::clEnqueueNDRangeKernel(queue,k,3,nullptr,g,group.a?l:nullptr,0,nullptr,timing?&ev:nullptr),name);
        if(ev) timed.push_back({name,ev});
    }
    void put(cl::Handle b,const void* p,size_t bytes,size_t at=0,bool wait=false){
        if(bytes) cl::check(cl::clEnqueueWriteBuffer(queue,b,wait,at,bytes,p,0,nullptr,nullptr),"copy to the card");
    }
    void get(cl::Handle b,void* p,size_t bytes,size_t at=0){ cl::check(cl::clEnqueueReadBuffer(queue,b,1,at,bytes,p,0,nullptr,nullptr),"copy from the card"); }
    void copy(cl::Handle from,cl::Handle to,size_t bytes,size_t at=0){ cl::check(cl::clEnqueueCopyBuffer(queue,from,to,0,at,bytes,0,nullptr,nullptr),"copy"); }
    void zero(cl::Handle b,size_t bytes){ int z=0; cl::check(cl::clEnqueueFillBuffer(queue,b,&z,4,0,bytes,0,nullptr,nullptr),"clear"); }
    cl::Handle mark(){ cl::Handle e=nullptr; cl::check(cl::clEnqueueMarkerWithWaitList(queue,0,nullptr,&e),"marker"); return e; }
    void flush(){ cl::clFlush(queue); }
    void finish(){ cl::clFinish(queue); }
    std::map<std::string,double> times(){
        finish();
        std::map<std::string,double> r;
        for(auto& [n,e]:timed){std::uint64_t a=0,b=0;cl::clGetEventProfilingInfo(e,0x1282,8,&a,nullptr);cl::clGetEventProfilingInfo(e,0x1283,8,&b,nullptr);r[n]+=(b-a)*1e-6;cl::clReleaseEvent(e);}
        timed.clear();
        return r;
    }
};

inline size_t up8(size_t n){ return (n+7)/8*8; }
// A set of choices on the card, all for the same brain, and room for the sums.
struct Table {
    size_t maxN,maxM;
    cl::Handle dense,tok,info,start,fact,hex,type,owner;          // the questions
    cl::Handle xs,s0,s1,u,v,x1,a,b,z;                              // thinking
    Table(const Card& c,size_t n,size_t m):maxN(up8(n)),maxM(up8(m)){
        dense=c.buffer(maxN*DENSE); tok=c.buffer(maxN*TOKS*4); info=c.buffer(maxN*16); start=c.buffer((maxN+1)*4);
        fact=c.buffer(maxM*FACTS); hex=c.buffer(maxM*2); type=c.buffer(maxM*2); owner=c.buffer(maxM*4);
        xs=c.buffer(maxN*XS*4); s0=c.buffer(maxN*DS*4); s1=c.buffer(maxN*DS*4); u=c.buffer(maxN*DA*4); v=c.buffer(maxN*4);
        x1=c.buffer(maxM*X1*4); a=c.buffer(maxM*DA*4); b=c.buffer(maxM*DB*4); z=c.buffer(maxM*4);
    }
};
// Rows n (choices) and m (options) must be there up to the next multiple of 8, with a valid owner, hex and type.
inline void forward(Stream& s,Table& t,cl::Handle W,size_t n,size_t m){
    auto& c=s.card;
    size_t N=up8(n),M=up8(m);
    int none=0;
    s.run("dense",{DENSE/8,N},{0},t.dense,none,t.xs);
    s.run("pool",{DV/8,N},{DV/8,8},t.tok,t.info,W,t.xs);
    s.run("view",{DV/8,N*VIEWS},{DV/8,8},t.tok,t.info,W,c.qr,c.lut,c.city,t.hex,t.owner,1,t.xs,XS,DENSE+DV);
    s.run("squash",{VIEWS+1,N},{0},t.xs,XS,DENSE,DV,0);
    auto layer=[&](cl::Handle x,int a,int at,int b,cl::Handle y,int mode,size_t rows,int extra=0){
        s.run("layer",{size_t(b/8),rows/8},{size_t(b/8),1},x,0,a,W,at,b,y,0,mode,x,0,extra,t.u,t.owner,t.type,lay.U,W);
    };
    layer(t.xs,XS,lay.Ws,DS,t.s0,1,N);
    s.run("squash",{1,N},{0},t.s0,DS,0,DS,1);
    layer(t.s0,DS,lay.W2,DS,t.s1,1,N);
    s.run("squash",{1,N},{0},t.s1,DS,0,DS,1);
    layer(t.s1,DS,lay.Wu,DA,t.u,0,N);
    s.run("score",{N},{0},t.s1,DS,W,lay.vw,t.v,0);
    s.run("facts",{(FACTS+DE)/8,M},{0},t.fact,t.hex,W,t.x1);
    s.run("view",{DV/8,M},{DV/8,8},t.tok,t.info,W,c.qr,c.lut,c.city,t.hex,t.owner,0,t.x1,X1,FACTS);
    s.run("squash",{1,M},{0},t.x1,X1,FACTS,DV,0);
    layer(t.x1,X1,lay.W1,DA,t.a,1,M,1);
    layer(t.a,DA,lay.W4,DB,t.b,1,M);
    s.run("score",{M},{0},t.b,DB,W,lay.out,t.z,0);
}

// One side's weights on the card, and the memory of the steps taken so far (Adam).
struct Brain {
    cl::Handle W,WT,m,v;
    int steps=0;
    double lr=3e-4;
    explicit Brain(Stream& s){
        size_t size=size_t(lay.size)*4;
        for(auto b:{&W,&WT,&m,&v}) *b=s.card.buffer(size);
        s.zero(m,size); s.zero(v,size);
    }
};

// Everything needed to change a brain: what each number did to the loss, and the step.
struct Teacher {
    Stream s;
    Table t;
    Brain* b=nullptr;
    cl::Handle W=nullptr,WT=nullptr,g,gl,part,norm,tally,chosen,old,adv,want,ret,dz,dv,db,da,dx,du,d1,d0,dxs,pair,pairAt,codeAt,from,begin,count,total,dzk,xk,ak,bk,hexk,typek;
    size_t maxPairs,maxKept;
    unsigned dice=1;
    float room=16;                                       // options per choice that go backwards, on average
    static constexpr int chunk=1024;
    Teacher(const Card& c,size_t n,size_t opts,bool timing=false,size_t most=24):s(c,timing),t(c,n,opts),maxPairs(std::min(t.maxM,t.maxN*most)*80+t.maxN*VIEWS*80),maxKept(std::min(t.maxM,t.maxN*most)){
        pair=c.buffer(maxPairs*4); pairAt=c.buffer(t.maxN*4); codeAt=c.buffer(t.maxN*(CODES+1)*4);
        size_t size=lay.size*4,wide=std::max(t.maxN/chunk+1,size_t(1))*XS*DS*4,tall=(maxKept/chunk+1)*X1*DA*4;
        g=c.buffer(size);
        gl=c.buffer(size_t(lay.tables)*8); part=c.buffer(std::max(wide,tall)); norm=c.buffer(64); tally=c.buffer(64);
        for(auto b:{&chosen,&old,&adv,&ret,&dv}) *b=c.buffer(t.maxN*4);
        want=c.buffer(t.maxM*4); dz=c.buffer(t.maxM*4); db=c.buffer(maxKept*DB*4); da=c.buffer(maxKept*DA*4); dx=c.buffer(maxKept*X1*4);
        from=c.buffer(maxKept*4); dzk=c.buffer(maxKept*4); hexk=c.buffer(maxKept*2); typek=c.buffer(maxKept*2); total=c.buffer(64);
        xk=c.buffer(maxKept*X1*4); ak=c.buffer(maxKept*DA*4); bk=c.buffer(maxKept*DB*4); begin=c.buffer(t.maxN*4); count=c.buffer(t.maxN*4);
        du=c.buffer(t.maxN*DA*4); d1=c.buffer(t.maxN*DS*4); d0=c.buffer(t.maxN*DS*4); dxs=c.buffer(t.maxN*XS*4);
        s.zero(g,size);
        s.zero(gl,size_t(lay.tables)*8); s.zero(tally,64);
    }
    void flip(){
        for(auto& p:lay.parts) if(p.at>=lay.tables && p.rows>1) s.run("flip",{size_t(p.cols),size_t(p.rows)},{0},W,p.at,p.rows,p.cols,WT,p.at);
    }
    void use(Brain& x){ b=&x; W=x.W; WT=x.WT; flip(); }
    void set(const float* w){ s.put(W,w,size_t(lay.size)*4,0,true); flip(); }
    // Adds up what these choices say. scale: 1 / the number of choices in the whole step.
    void learn(size_t n,size_t o,float clip,float entropy,float eps,float vcoef,float scale,bool copying=false){
        auto& c=s.card;
        forward(s,t,W,n,o);
        if(copying) s.run("copied",{n},{0},t.z,t.v,t.start,want,ret,vcoef,scale,dz,dv,tally);
        else s.run("loss",{n},{0},t.z,t.v,t.start,chosen,old,adv,ret,clip,entropy,eps,vcoef,scale,dz,dv,tally);
        s.zero(total,64);
        s.zero(count,up8(n)*4); s.zero(begin,up8(n)*4);
        s.run("thin",{n},{0},dz,t.start,t.info,room,dice++,int(maxKept),from,begin,count,pairAt,total,dzk);
        int kept[2];
        s.get(total,kept,8);
        if(size_t(kept[0])>maxKept || size_t(kept[1])>maxPairs) throw std::runtime_error("too many options to learn from at once");
        size_t N=up8(n),k=kept[0],M=up8(k);
        for(auto [x,a,y]:{std::tuple{t.x1,X1,xk},{t.a,DA,ak},{t.b,DB,bk}}) s.run("rows",{size_t(a/8),k},{0},x,a,from,y);
        s.run("names",{k},{0},t.hex,t.type,from,hexk,typek);
        auto grad=[&](cl::Handle x,int a,cl::Handle dy,int b,int at,size_t rows){
            size_t chunks=(rows+chunk-1)/chunk;
            s.run("grad",{size_t(b/8),size_t(a/8),chunks},{size_t(b/8),2,1},x,a,dy,b,int(rows),chunk,part);
            s.run("gather",{size_t(a*b/8)},{0},part,int(chunks),a*b,g,at);
        };
        auto grad1=[&](cl::Handle x,int a,cl::Handle dy,int at,size_t rows){
            size_t chunks=(rows+chunk-1)/chunk;
            s.run("grad1",{size_t(a/8),chunks},{0},x,a,dy,int(rows),chunk,part);
            s.run("gather",{size_t(a/8)},{0},part,int(chunks),a,g,at);
        };
        auto back=[&](cl::Handle dy,int b,int at,int a,cl::Handle dst,cl::Handle act,size_t rows){   // act: 0 = keep all
            s.run("layer",{size_t(a/8),rows/8},{size_t(a/8),1},dy,0,b,WT,at,a,dst,0,act?2:0,act?act:dy,0,0,t.u,t.owner,t.type,lay.U,W);
        };
        // the options
        grad1(bk,DB,dzk,lay.out,k);
        s.run("spread",{DB/8,k},{0},dzk,W,lay.out,bk,DB,db);
        grad(ak,DA,db,DB,lay.W4,k);
        back(db,DB,lay.W4,DA,da,ak,M);
        grad(xk,X1,da,DA,lay.W1,k);
        back(da,DA,lay.W1,X1,dx,nullptr,M);
        s.run("squashBack",{1,k},{0},dx,xk,X1,FACTS,DV,0);
        s.run("toTable",{DA,k},{0},da,DA,0,typek,DA,NOTYPE,gl,lay.U);
        s.run("toTable",{DE,k},{0},dx,X1,FACTS+DV,hexk,DE,-1,gl,lay.E);
        // the position
        s.run("perChoice",{DA/8,N},{0},da,begin,count,du);
        grad(t.s1,DS,du,DA,lay.Wu,n);
        back(du,DA,lay.Wu,DS,d1,nullptr,N);
        grad1(t.s1,DS,dv,lay.vw,n);
        s.run("join_",{DS/8,N},{0},dv,W,lay.vw,t.s1,DS,d1);
        s.run("squashBack",{1,N},{0},d1,t.s1,DS,0,DS,1);
        grad(t.s0,DS,d1,DS,lay.W2,n);
        back(d1,DS,lay.W2,DS,d0,t.s0,N);
        s.run("squashBack",{1,N},{0},d0,t.s0,DS,0,DS,1);
        grad(t.xs,XS,d0,DS,lay.Ws,n);
        back(d0,DS,lay.Ws,XS,dxs,nullptr,N);
        s.run("squashBack",{VIEWS+1,N},{0},dxs,t.xs,XS,DENSE,DV,0);
        s.run("sortPairs",{(n+15)/16*16},{16},t.tok,t.info,c.qr,c.lut,c.city,hexk,begin,count,pairAt,int(n),pair,codeAt,Stream::Size{CODES*16*4});
        s.run("viewCodes",{DV/8,n*CODES},{DV/8,8},t.tok,W,begin,count,pair,codeAt,dx,dxs,gl);
        s.run("viewPieces",{DV/8,n*TOKS},{DV/8,8},t.tok,t.info,W,c.qr,c.lut,c.city,hexk,begin,count,dx,dxs,gl);
        s.run("poolBack",{32,(n+127)/128},{32,1},t.tok,t.info,W,dxs,int(n),128,gl,Stream::Size{(TYPES+STATES)*DV*4});
        s.flush();
    }
    void step(float lr,float cap=1){
        int steps=++b->steps;
        size_t parts=(lay.size+1023)/1024;
        s.run("settle",{size_t(lay.tables)},{0},gl,g);
        s.run("norm1",{parts},{0},g,lay.size,part);
        s.run("norm2",{1},{0},part,int(parts),norm);
        s.run("adam",{size_t(lay.size)},{0},W,g,b->m,b->v,norm,cap,lr,float(1-std::pow(.9,steps)),float(1-std::pow(.999,steps)));
        flip();
        s.flush();
    }
};
