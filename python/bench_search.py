"""
Does the look-ahead make a side stronger? Plays the same seeds three ways and compares:

    normal Axis  vs normal Soviet      (the trained policies as they are)
    search Axis  vs normal Soviet      (Axis VP should go up)
    normal Axis  vs search Soviet      (Axis VP should go down)

    python bench_search.py --games 20 --workers 4 [--rollouts 2] [--horizon turn|act]
"""
import argparse
import os
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def one(args):
    seed, mode, rollouts, horizon, margin = args
    import ava_sim as S
    from ava_ai import Policy, side_weights
    from ava_search import SearchPolicy
    wa, ws = side_weights("Axis"), side_weights("Soviet")
    axis = SearchPolicy(wa, rollouts=rollouts, horizon=horizon, margin=margin, seed=seed) \
        if mode == "axis" else Policy(wa)
    sov = SearchPolicy(ws, rollouts=rollouts, horizon=horizon, margin=margin, seed=seed) \
        if mode == "soviet" else Policy(ws)
    t0 = time.time()
    g = S.SimGame(seed=seed)
    vp = g.play(axis, sov)["total"]
    choices = getattr(axis if mode == "axis" else sov, "choices", {})
    return mode, seed, vp, time.time() - t0, choices


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--rollouts", type=int, default=2)
    ap.add_argument("--horizon", default="turn")
    ap.add_argument("--margin", type=float, default=0.5)
    ap.add_argument("--seed0", type=int, default=900000)
    ap.add_argument("--modes", default="none,axis,soviet")
    a = ap.parse_args()
    modes = a.modes.split(",")
    jobs = [(a.seed0 + i, m, a.rollouts, a.horizon, a.margin) for m in modes for i in range(a.games)]
    # the slow (search) games first so the pool stays busy
    jobs.sort(key=lambda j: j[1] == "none")
    res = {m: {} for m in modes}
    picks = {m: {} for m in modes}
    secs = {m: [] for m in modes}
    t0 = time.time()
    with Pool(a.workers) as pool:
        for mode, seed, vp, dt, ch in pool.imap_unordered(one, jobs):
            res[mode][seed] = vp
            secs[mode].append(dt)
            for k, v in ch.items():
                picks[mode][k] = picks[mode].get(k, 0) + v
            done = sum(len(r) for r in res.values())
            if done % 10 == 0:
                print(f"  {done}/{len(jobs)} games ({time.time() - t0:.0f}s)", flush=True)
    seeds = sorted(set.intersection(*(set(r) for r in res.values())))
    print(f"\n{len(seeds)} paired seeds, rollouts={a.rollouts}, horizon={a.horizon}, margin={a.margin}")
    base = res.get("none", {})
    for m in modes:
        vals = [res[m][s] for s in seeds]
        mean = sum(vals) / len(vals)
        wins = sum(1 for v in vals if v >= 54)
        line = f"  {m:7s}: Axis VP {mean:5.1f}  Axis wins {wins}/{len(vals)}  {sum(secs[m]) / len(secs[m]):6.0f}s/game"
        if m != "none" and base:
            d = [res[m][s] - base[s] for s in seeds]
            md = sum(d) / len(d)
            sd = (sum((x - md) ** 2 for x in d) / max(1, len(d) - 1)) ** 0.5
            line += f"   vs normal {md:+.1f} (+/- {sd / len(d) ** 0.5:.1f})"
        print(line)
        if picks[m]:
            tot = sum(picks[m].values())
            print("           plans chosen: " + ", ".join(f"{k} {100 * v / tot:.0f}%" for k, v in
                                                       sorted(picks[m].items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    main()
