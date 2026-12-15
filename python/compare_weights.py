"""
compare_weights.py - is a retrain better than the weights we have? Each side is compared
against FIXED opponents, on the same seeds, in the simulator (no look-ahead):

    Axis  old/new  vs  Soviet old/new/hand-set     (9 pairings, every one on the same seeds)

    PYTHONHASHSEED=0 python compare_weights.py OLD.json NEW.json --games 200

OLD.json / NEW.json are weights files (as train.py writes them, e.g. a copy of the committed
weights_trained.json and a fresh one); a side a file lacks plays with the hand-set weights.
Their fingerprints are not checked, so both play on the code in this folder.
Keep a side's new weights only if they do at least as well against every opponent; also run
`bench_raid.py --axis-file ... --soviet-file ...` for the supply line.

PYTHONHASHSEED=0 makes the numbers repeatable: string hashing (Python's set order) differs per
process otherwise, and that changes a game now and then (see HANDOVER section 3, 2026-12-15).
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool, freeze_support

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _game(job):
    axis_w, soviet_w, seed, name = job
    from ava_ai import Policy
    from ava_sim import SimGame
    return name, seed, SimGame(seed=seed).play(Policy(axis_w), Policy(soviet_w))["total"]


def _side(data, side):
    from ava_ai import DEFAULT_WEIGHTS
    w = dict(DEFAULT_WEIGHTS)
    if isinstance(data.get(side), dict):
        w.update({k: v for k, v in data[side].items() if k in w})
    return w


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old", help="weights file in use now")
    ap.add_argument("new", help="weights file from the retrain")
    ap.add_argument("--games", type=int, default=200)
    ap.add_argument("--seed0", type=int, default=300000)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args()
    from ava_ai import DEFAULT_WEIGHTS, code_fingerprint
    with open(a.old, encoding="utf-8") as f:
        old = json.load(f)
    with open(a.new, encoding="utf-8") as f:
        new = json.load(f)
    print(f"code {code_fingerprint()}; old file {old.get('fingerprint')}, new file {new.get('fingerprint')}; "
          f"PYTHONHASHSEED={os.environ.get('PYTHONHASHSEED', 'random')}", flush=True)
    W = {"old": {s: _side(old, s) for s in ("Axis", "Soviet")},
         "new": {s: _side(new, s) for s in ("Axis", "Soviet")},
         "hand": {s: dict(DEFAULT_WEIGHTS) for s in ("Axis", "Soviet")}}
    pairings = [(ax, sv) for ax in ("old", "new", "hand") for sv in ("old", "new", "hand")]
    seeds = [a.seed0 + i for i in range(a.games)]
    jobs = [(W[ax]["Axis"], W[sv]["Soviet"], s, f"{ax}-{sv}") for ax, sv in pairings for s in seeds]
    res = {}
    t0 = time.time()
    with Pool(a.workers) as pool:
        for i, (name, seed, vp) in enumerate(pool.imap_unordered(_game, jobs, chunksize=4)):
            res.setdefault(name, {})[seed] = vp
            if (i + 1) % 200 == 0:
                print(f"  {i + 1}/{len(jobs)} games ({time.time() - t0:.0f}s)", flush=True)

    print(f"\n{a.games} games per line, the same seeds on every line (the Axis needs 54 VP)")
    for ax, sv in pairings:
        v = list(res[f"{ax}-{sv}"].values())
        print(f"  Axis {ax:4s} vs Soviet {sv:4s}: Axis VP {sum(v) / len(v):5.2f}, "
              f"Axis wins {sum(x >= 54 for x in v)}/{len(v)}")

    def diff(x, y):
        d = [res[x][s] - res[y][s] for s in seeds]
        m = sum(d) / len(d)
        sd = (sum((v - m) ** 2 for v in d) / max(1, len(d) - 1)) ** 0.5
        return f"{m:+.2f} (+/- {sd / len(d) ** 0.5:.2f})"

    print("\nnew Axis minus old Axis, Axis VP (positive: the new Axis is stronger)")
    for sv in ("old", "new", "hand"):
        print(f"  vs the {sv:4s} Soviet: {diff(f'new-{sv}', f'old-{sv}')}")
    print("new Soviet minus old Soviet, Axis VP (negative: the new Soviet is stronger)")
    for ax in ("old", "new", "hand"):
        print(f"  vs the {ax:4s} Axis: {diff(f'{ax}-new', f'{ax}-old')}")
    print(f"({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    freeze_support()
    main()
