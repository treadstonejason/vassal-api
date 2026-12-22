// Python's random.Random, bit for bit: CPython's Mersenne Twister, seeded from an int the way CPython
// seeds it, and the methods the Python engine and its test players use (randint, choice, shuffle,
// sample, random). With the same seed the C++ games roll the same dice as the Python ones, so the two
// engines can be compared move by move (check.py).
#pragma once
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace reds {

struct PyRandom {
    static constexpr int N=624,M=397;
    std::uint32_t mt[N];
    int index=N;
    std::vector<std::string>* trace=nullptr;             // check.py: every _randbelow(n) and its answer

    explicit PyRandom(std::uint64_t seed=0){ seedInt(seed); }

    void initGenrand(std::uint32_t s){
        mt[0]=s;
        for(index=1;index<N;++index) mt[index]=1812433253u*(mt[index-1]^(mt[index-1]>>30))+std::uint32_t(index);
    }
    void initByArray(const std::uint32_t* key,int len){
        initGenrand(19650218u);
        int i=1,j=0;
        for(int k=N>len?N:len;k;--k){
            mt[i]=(mt[i]^((mt[i-1]^(mt[i-1]>>30))*1664525u))+key[j]+std::uint32_t(j);
            ++i; ++j;
            if(i>=N){ mt[0]=mt[N-1]; i=1; }
            if(j>=len) j=0;
        }
        for(int k=N-1;k;--k){
            mt[i]=(mt[i]^((mt[i-1]^(mt[i-1]>>30))*1566083941u))-std::uint32_t(i);
            ++i;
            if(i>=N){ mt[0]=mt[N-1]; i=1; }
        }
        mt[0]=0x80000000u;
    }
    void seedInt(std::uint64_t n){                       // random.Random(n) for an int n >= 0
        std::uint32_t key[2]; int len=0;
        if(n==0) key[len++]=0;
        while(n){ key[len++]=std::uint32_t(n); n>>=32; }
        initByArray(key,len);
    }
    std::uint32_t next(){
        if(index>=N){
            static constexpr std::uint32_t mag[2]={0u,0x9908b0dfu};
            int kk=0; std::uint32_t y;
            for(;kk<N-M;++kk){ y=(mt[kk]&0x80000000u)|(mt[kk+1]&0x7fffffffu); mt[kk]=mt[kk+M]^(y>>1)^mag[y&1u]; }
            for(;kk<N-1;++kk){ y=(mt[kk]&0x80000000u)|(mt[kk+1]&0x7fffffffu); mt[kk]=mt[kk+(M-N)]^(y>>1)^mag[y&1u]; }
            y=(mt[N-1]&0x80000000u)|(mt[0]&0x7fffffffu); mt[N-1]=mt[M-1]^(y>>1)^mag[y&1u];
            index=0;
        }
        std::uint32_t y=mt[index++];
        y^=y>>11; y^=(y<<7)&0x9d2c5680u; y^=(y<<15)&0xefc60000u; y^=y>>18;
        return y;
    }
    std::uint32_t bits(int k){ return next()>>(32-k); }          // getrandbits(k), 0 < k <= 32
    int below(int n){                                    // _randbelow(n), n > 0
        int k=0; for(int x=n;x;x>>=1) ++k;
        std::uint32_t r=bits(k);
        while(r>=std::uint32_t(n)) r=bits(k);
        if(trace) trace->push_back("D "+std::to_string(n)+"="+std::to_string(r));
        return int(r);
    }
    template<class K> void mark(K& k) const { k.raw(mt,sizeof mt); k.word(std::uint64_t(index)); }
    int randint(int a,int b){ return a+below(b-a+1); }
    double random(){ std::uint32_t a=next()>>5,b=next()>>6; return (a*67108864.0+b)*(1.0/9007199254740992.0); }
    template<class T> const T& choice(const std::vector<T>& v){ return v[std::size_t(below(int(v.size())))]; }
    template<class T> void shuffle(std::vector<T>& v){
        for(int i=int(v.size())-1;i>0;--i){ int j=below(i+1); std::swap(v[std::size_t(i)],v[std::size_t(j)]); }
    }
    template<class T> std::vector<T> sample(const std::vector<T>& pop,int k){   // k <= 5 here
        int n=int(pop.size());
        std::vector<T> out(static_cast<std::size_t>(k));
        if(n<=21){                                       // CPython: a list is smaller than a set
            std::vector<T> pool=pop;
            for(int i=0;i<k;++i){ int j=below(n-i); out[std::size_t(i)]=pool[std::size_t(j)]; pool[std::size_t(j)]=pool[std::size_t(n-i-1)]; }
        } else {
            std::vector<char> taken(std::size_t(n),0);
            for(int i=0;i<k;++i){ int j=below(n); while(taken[std::size_t(j)]) j=below(n); taken[std::size_t(j)]=1; out[std::size_t(i)]=pop[std::size_t(j)]; }
        }
        return out;
    }
};

// Python's sum() of floats (3.12 and later): Neumaier's compensated sum, so that the C++ AI adds up
// exactly as the Python one does and breaks the same ties.
struct PySum {
    double s=0,c=0;
    void add(double x){
        double t=s+x;
        if((s<0?-s:s)>=(x<0?-x:x)) c+=(s-t)+x; else c+=(x-t)+s;
        s=t;
    }
    double value() const { return c!=0 && c-c==0 ? s+c : s; }
};

}
