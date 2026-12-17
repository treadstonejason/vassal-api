"""The general against the learned Soviet brain: tough.py <games> <workers> <plan s> <fight s> [first seed] [threads]"""
import os, sys, time, statistics as st
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "v2"))
import exam as X, numpy as np
sys.path.insert(0, HERE)
import ava_general as G
BRAIN = os.path.join(HERE, "brain.bin")
if not os.path.exists(BRAIN): BRAIN = "C:/Users/YOU/Desktop/ava ai/learner/next/brains/copy-of-steady.bin"
class Table(X.Table):
    def apply_losses(self, view, units, steps, supply=False):
        if units and units[0].side == "Axis" and "Soviet" not in getattr(self, "_replay", ()): units = sorted(units, key=G.GeneralPolicy.loss_order)
        return super().apply_losses(view, units, steps, supply)
    def follow(self, text, opening=False):
        self._replay = ("Soviet",)                       # the learned player has already applied its own idea of the losses
        try: return super().follow(text, opening)
        finally: self._replay = ()
def game(job):
    seed, plan, fight, threads = job
    said = []; t = time.time()
    W = X.weights(); size = (X.ctypes.c_int * 13)(); X.LIB.shape(size)
    brain = X.Seat(np.fromfile(BRAIN, np.float32, 2 * size[10])[size[10]:][:size[10]], "Soviet", seed * 7919 + 13, 0.5)
    g = Table(seed=seed); g.seats = {"Soviet": brain}
    me = G.GeneralPolicy("Axis", W["Axis"], W["Soviet"], folder=os.environ.get("GENERAL", HERE), threads=threads, plan_time=plan, fight_time=fight, say=said.append)
    assert me.ready
    g.play(me, brain); v = g.vp_score()
    return seed, v["total"], [c[0] for c in v["major_cities"]], v["german_mech"], said, time.time() - t
if __name__ == "__main__":
    n, workers, plan, fight = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    first = int(sys.argv[5]) if len(sys.argv) > 5 else 880000; threads = int(sys.argv[6]) if len(sys.argv) > 6 else 1
    v = []
    with Pool(workers) as p:
        for seed, vp, cities, mech, said, sec in p.imap_unordered(game, [(first + i, plan, fight, threads) for i in range(n)]):
            v.append(vp); print(f"  seed {seed}: Axis {vp} VP, cities {' '.join(cities)}, {mech} full mech, {sec:.0f} s", *said[:3], sep="\n     " if said else "", flush=True)
    print(f"general v learned Soviet: wins {sum(x >= 54 for x in v)}/{n}, VP {st.mean(v):.1f} +- {st.stdev(v) / len(v) ** .5:.1f}")
