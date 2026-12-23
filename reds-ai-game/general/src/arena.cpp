// arena: whole games with both sides thinking ahead, each with its own plan and judge, one line a game in <out>
//   arena <out> <games> <first seed> <red plan> <white plan> <red judge> <white judge> [tries 192]
// Play two versions on the same seeds and compare game by game. THREADS=n (10). 120 games: about 5 minutes on 11 threads.
#include <atomic>
#include <cstdio>
#include <mutex>
#include <chrono>
#include <thread>
#include "think.hpp"
using namespace reds;
int main(int c,char** v){ if(c<8) return 2; int n=std::atoi(v[2]); std::uint64_t first=std::stoull(v[3]); Plan_ red=loadPlan(v[4]),white=loadPlan(v[5]); Judge jr,jw; jr.load(v[6]); jw.load(v[7]); int tries=c>8?std::atoi(v[8]):192;
  FILE* out=std::fopen(v[1],"w"); std::atomic<int> next{0}; std::mutex lock; int threads=std::getenv("THREADS")?std::atoi(std::getenv("THREADS")):10; int win[2]{},cnt[2]{},moscow=0; double score=0; auto t0=std::chrono::steady_clock::now(); { std::vector<std::jthread> h;
  for(int t=0;t<threads;++t) h.emplace_back([&]{ for(int k;(k=next++)<n;){ std::uint64_t seed=first+std::uint64_t(k); int sc=scenarioOf(seed); Game g(seed,sc); g.keepLog=false;
    auto make=[&](Side s){ auto x=std::make_unique<Thinker>(s,s==RED?red:white,16); x->budget=tries; x->ahead=2; x->judge=s==RED?&jr:&jw; x->foes={s==RED?white:red}; x->dice=seed*31+std::uint64_t(s); return x; };
    auto r=make(RED),w=make(WHITE); Players p; p.red=r.get(); p.white=w.get(); playGame(g,p);
    std::lock_guard l(lock); int i=sc==S_1918_19; ++cnt[i]; win[i]+=g.winner==RED; bool lost=g.controller(MOSCOW)!=RED; moscow+=lost; score+=redScore(g); std::fprintf(out,"%llu %d %d %.2f %s %d\n",(unsigned long long)seed,i,g.winner==RED,redScore(g),g.turn(),lost); std::fflush(out); } }); }
  double s=std::chrono::duration<double>(std::chrono::steady_clock::now()-t0).count();
  printf("%d games: Red wins 1918-21 %d/%d (%.0f%%), 1918-19 %d/%d (%.0f%%), all %.1f%%; Moscow lost %d; Red score %.1f; %.0f s\n",n,win[0],cnt[0],100.0*win[0]/std::max(1,cnt[0]),win[1],cnt[1],100.0*win[1]/std::max(1,cnt[1]),100.0*(win[0]+win[1])/n,moscow,score/n,s); }
