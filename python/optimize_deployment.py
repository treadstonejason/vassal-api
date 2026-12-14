"""
optimize_deployment.py - find a strong 4.0 setup for each side by trying setups out.

Rule 4.0 leaves each side free to choose which of a formation's units stand in which of its
deployment hexes (within the zone minimums and 2 units a hex). This tries, from the current
setup (data/leningrad_ai_deployment.csv if it exists, else the legal fill-in):
  * every swap of two units of the same formation that stand in different hexes, and
  * moving one unit to another hex of its formation's zone with room,
plays each candidate from the setup through the surprise attack (15.1) and the first turns
on the same dice seeds, both sides on the AI's trained weights, and scores the position with the
end-of-game VP model (ava_value): the Axis wants the predicted VP high, the Soviet low.
The best few candidates of each pass are tried again on fresh seeds; the best one is kept if
it still beats the current setup by --margin VP. Passes repeat until nothing helps.
Finally the result is compared with the starting setup on --check fresh seeds and written
to data/leningrad_ai_deployment.csv (both sides, so the other side's rows are kept).

That file is part of the trained weights' fingerprint (data/*.csv), so after changing it
retrain (train.py), refit the VP model (ava_value.py) and run the benchmarks again.

    python optimize_deployment.py --side Soviet
    python optimize_deployment.py --side Axis --seeds 24 --turns 2
"""
import argparse
import csv
import os
import sys
import time
from multiprocessing import Pool, freeze_support

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_engine as E                     # noqa: E402
import ava_leningrad as A                  # noqa: E402
from ava_ai import Policy, DEFAULT_WEIGHTS, WEIGHTS_FILE    # noqa: E402
from ava_sim import SimGame                # noqa: E402

OUT = os.path.join(A.DATA, "leningrad_ai_deployment.csv")
_VALUE = None


def _value_model():
    global _VALUE
    if _VALUE is None:
        import ava_value
        _VALUE = ava_value.ValueModel.load()
    return _VALUE


def current_setup():
    """{(side, unit name): hex} for every unit that starts on the map, as SimGame sets up
    now (the optimised file where it applies, else the legal fill-in)."""
    g = SimGame(seed=0)
    return {(p.side, p.name): p.hex for p in g.pieces
            if p.kind in ("unit", "hq") and p.hex}


def file_weights(side):
    """The weights in weights_trained.json whatever code they were made for, on top of the
    hand-set ones. This runs before a retrain, when the file's fingerprint is stale (the
    setup file it writes is itself part of the fingerprint): the AI would otherwise fall back
    to hand-set weights, and the setup would be tuned for a player the AI is not."""
    import json
    w = dict(DEFAULT_WEIGHTS)
    with open(WEIGHTS_FILE, encoding="utf-8") as f:
        w.update({k: v for k, v in json.load(f).get(side, {}).items() if k in w})
    return w


def play_from(job):
    """Predicted final Axis VP after the surprise attack and `turns` turns, from `setup`."""
    setup, seed, turns = job
    g = SimGame(seed=seed)
    for p in g.pieces:
        h = setup.get((p.side, p.name))
        if h and p.hex:
            p.hex = h
    pols = {"Axis": Policy(file_weights("Axis")), "Soviet": Policy(file_weights("Soviet"))}
    g.policies = pols
    g.run_surprise_attack(pols)
    g.begin_turn(pols)
    g.finish(pols, stop_before_turn=1 + turns)
    if getattr(g, "over", False):
        return float(g.vp_score()["total"])
    return _value_model().value(g)


def legal(setup, side, dep, units):
    vars_ = [E.UnitVar(u.id, u.name, u.side, u.kind, setup[(u.side, u.name)], u.formation, u)
             for u in units if u.side == side]
    return not dep.violations(vars_)


def neighbours(setup, side, dep, units):
    """Every legal one-step change of `side`'s setup: swaps and single moves within a
    formation. HQs stay on their HQ hex (4.0 #4)."""
    mine = [u for u in units if u.side == side and u.kind == "unit" and u.formation]
    by_f = {}
    for u in mine:
        by_f.setdefault(u.formation, []).append(u)
    out = []
    for f, us in by_f.items():
        for i in range(len(us)):
            for j in range(i + 1, len(us)):
                a, b = us[i], us[j]
                ha, hb = setup[(side, a.name)], setup[(side, b.name)]
                if ha == hb:
                    continue
                s = dict(setup)
                s[(side, a.name)], s[(side, b.name)] = hb, ha
                out.append((f"swap {a.name}<->{b.name}", s))
        z = dep.zones[f]
        hexes = set(z["area"]) | set(z["range"]) | set(z["hex"])     # not the HQ's own hex
        count = {}
        for (sd, name), h in setup.items():
            if sd == side:
                count[h] = count.get(h, 0) + 1
        for u in us:
            for h in sorted(hexes):
                if h == setup[(side, u.name)] or count.get(h, 0) >= E.STACK_LIMIT:
                    continue
                s = dict(setup)
                s[(side, u.name)] = h
                if legal(s, side, dep, units):
                    out.append((f"move {u.name} {setup[(side, u.name)]}->{h}", s))
    return out


def evaluate(pool, setups, seeds, turns):
    """Mean predicted Axis VP of each setup over the seeds (same seeds for every setup)."""
    jobs = [(s, sd, turns) for s in setups for sd in seeds]
    vals = pool.map(play_from, jobs, chunksize=max(1, len(jobs) // (pool._processes * 8)))
    n = len(seeds)
    return [sum(vals[i * n:(i + 1) * n]) / n for i in range(len(setups))]


def write(setup):
    rows = sorted(setup.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["side", "unit", "hex"])
        for (side, name), h in rows:
            w.writerow([side, name, h])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--side", required=True, choices=["Axis", "Soviet"])
    ap.add_argument("--seeds", type=int, default=24, help="dice seeds per candidate")
    ap.add_argument("--turns", type=int, default=2, help="turns played after the surprise attack")
    ap.add_argument("--passes", type=int, default=4)
    ap.add_argument("--margin", type=float, default=0.25, help="VP a change must gain to be kept")
    ap.add_argument("--check", type=int, default=96, help="fresh seeds for the final comparison")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--dry-run", action="store_true", help="do not write the result")
    a = ap.parse_args()
    sign = 1.0 if a.side == "Axis" else -1.0
    dep = E.Deployment()
    g0 = SimGame(seed=0)
    units = [E.UnitVar(p.id, p.name, p.side, p.kind, p.hex,
                       E.formation_of(p.name, p.side, p.hex, dep.zones), p)
             for p in g0.pieces if p.kind in ("unit", "hq") and p.hex]
    start = current_setup()
    best = dict(start)
    t0 = time.time()
    rnd = 1
    with Pool(a.workers) as pool:
        seeds = list(range(100000, 100000 + a.seeds))
        base = evaluate(pool, [best], seeds, a.turns)[0]
        print(f"{a.side}: start setup {base:.2f} predicted Axis VP "
              f"({len(neighbours(best, a.side, dep, units))} one-step changes)", flush=True)
        for p in range(a.passes):
            cands = neighbours(best, a.side, dep, units)
            vals = evaluate(pool, [s for _, s in cands], seeds, a.turns)
            ranked = sorted(zip(vals, range(len(cands))), key=lambda t: -sign * t[0])[:4]
            # the best few again, on fresh seeds, against the current setup on the same seeds
            fresh = list(range(200000 + rnd * 1000, 200000 + rnd * 1000 + a.seeds))
            rnd += 1
            again = evaluate(pool, [best] + [cands[i][1] for _, i in ranked], fresh, a.turns)
            cur = (base + again[0]) / 2
            scored = [((v + again[k + 1]) / 2, i) for k, (v, i) in enumerate(ranked)]
            top_val, top_i = max(scored, key=lambda t: sign * t[0])
            gain = sign * (top_val - cur)
            print(f"  pass {p + 1}: {len(cands)} changes tried; best {cands[top_i][0]} "
                  f"{gain:+.2f} VP for the {a.side} ({time.time() - t0:.0f} s)", flush=True)
            if gain < a.margin:
                break
            best = cands[top_i][1]
            base = top_val
        if best == start:
            print("no change beat the starting setup")
            return
        check = list(range(300000, 300000 + a.check))
        v0, v1 = evaluate(pool, [start, best], check, a.turns)
        print(f"check on {a.check} fresh seeds: start {v0:.2f}, new {v1:.2f} predicted Axis VP "
              f"({sign * (v1 - v0):+.2f} for the {a.side})", flush=True)
        if sign * (v1 - v0) <= 0:
            print("the new setup did not hold up on fresh seeds - not written")
            return
    moved = sorted(f"{n}: {start[(s, n)]} -> {h}" for (s, n), h in best.items()
                   if s == a.side and start[(s, n)] != h)
    print("changes:\n  " + "\n  ".join(moved))
    if a.dry_run:
        return
    write(best)
    print(f"written {OUT}")


if __name__ == "__main__":
    freeze_support()
    main()
