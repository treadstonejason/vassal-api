"""Whole games on the game's own Python rules, with the C++ general for the Axis.
   whole.py <games> <workers> <look|ai> [plan seconds] [fight seconds] [first seed] [threads each]"""
import os, sys, time, json, statistics as st
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
R = os.environ.get("RULES", "C:/Users/YOU/Desktop/ava ai/github/vassal-api/python")
sys.path.insert(0, R)
if "RULES" not in os.environ:
    sys.path.insert(0, HERE)
import ava_ai as A, ava_engine as E, ava_search as SS, ava_sim as S
import ava_general as G
w = json.load(open(R + "/weights_trained.json", encoding="utf8"))
W = {s: dict(A.DEFAULT_WEIGHTS, **{k: v for k, v in w[s].items() if k in A.DEFAULT_WEIGHTS}) for s in ("Axis", "Soviet")}


class Table(S.SimGame):
    def apply_losses(self, view, units, steps, supply=False):
        if units and units[0].side == "Axis":            # the owner decides (10.5)
            units = sorted(units, key=G.GeneralPolicy.loss_order)
        return super().apply_losses(view, units, steps, supply)

    def move(self, piece, dest, why=""):
        if why == "move":                                # every move by this program's own rules
            v = self.view()
            can = dict(E.A.View.reachable(v, piece)) if hasattr(E, "A") else dict(v.reachable(piece))
            can.update(E.reachable_strategic(v, piece))
            if dest not in can:
                self.bad.append(f"T{self.turn} {piece.label} {piece.hex}->{dest}")
        super().move(piece, dest, why)


def game(job):
    seed, foe, plan, fight, threads = job
    said = []
    g = Table(seed=seed)
    g.bad = []
    me = G.GeneralPolicy("Axis", W["Axis"], W["Soviet"], folder=os.environ.get("GENERAL", HERE), threads=threads, plan_time=plan, fight_time=fight, say=said.append)
    assert me.ready, "the general is not there"
    if foe == "gen":
        other = G.GeneralPolicy("Soviet", W["Soviet"], W["Axis"], folder=os.environ.get("GENERAL", HERE), threads=threads, plan_time=plan, fight_time=fight, say=said.append)
        assert other.ready, "the Soviet general is not there"
    else:
        other = SS.SearchPolicy(W["Soviet"], opponent_weights=W["Axis"], seed=seed) if foe == "look" else A.Policy(W["Soviet"])
    if os.environ.get("FIX"):                           # a fixed number of tries, so that a busy PC does not matter
        for x in (me, other):
            if getattr(x, "desk", None): x.lib.fixDesk(x.desk, int(os.environ["FIX"]), seed)
    t = time.time()
    g.play(me, other)
    v = g.vp_score()
    return seed, v["total"], [c[0] for c in v["major_cities"]], v["german_mech"], said + g.bad + g.validate(), time.time() - t


if __name__ == "__main__":
    n, workers, foe = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    plan, fight, first, threads = (sys.argv[4:] + ["1", "0.3", "910000", "1"][len(sys.argv) - 4:])[:4]
    v = []
    with Pool(workers) as p:
        for seed, vp, cities, mech, said, sec in p.imap_unordered(game, [(int(first) + i, foe, float(plan), float(fight), int(threads)) for i in range(n)]):
            v.append(vp)
            print(f"  seed {seed}: Axis {vp} VP, {len(cities)} cities{' with Tallinn' if '1704' in cities else ''}, {mech} full mech, {sec:.0f} s", *said[:5], sep="\n     " if said else "", flush=True)
    print(f"general v {foe}: Axis wins {sum(x >= 54 for x in v)}/{n}, VP {st.mean(v):.1f} +- {st.stdev(v) / len(v) ** .5 if len(v) > 1 else 0:.1f}")
