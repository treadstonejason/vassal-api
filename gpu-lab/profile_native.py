"""CPU profile on the current AI running on native kernels."""
import sys,cProfile,pstats,os
sys.dont_write_bytecode=True
from pathlib import Path
import search_benchmark as s
from native_core import Native
R=Path(__file__).resolve().parent
if __name__=="__main__":
    s.setup(R.parent/"ava ai/github/vassal-api")
    n=Native(s.template,s.E,s.A)
    profile=cProfile.Profile()
    try:
        with n:
            for seed in (131,132):
                g=s.S.SimGame(seed=seed)
                profile.enable()
                result=g.play(s.A.Policy(s.weights["Axis"]),s.A.Policy(s.weights["Soviet"]))
                profile.disable()
                print(seed,result["total"],flush=True)
    finally:
        n.close()
    with (R/("cpp_profile_after.txt" if os.getenv("AFTER") else "cpp_profile_before.txt")).open("w") as f:
        st=pstats.Stats(profile,stream=f).strip_dirs()
        st.sort_stats("cumulative").print_stats(45)
        st.sort_stats("time").print_stats(35)
