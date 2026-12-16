"""
train_league.py - train one side's weights against a league of different opponents.

train.py compares whole sets of weights a few games at a time, and the dice decide too much.
Here every game tests every weight at once: each is turned a little up or down at random, the
same seed is played again with every change reversed, and a regression over all the pairs says
which way each weight should go. The step that direction suggests is then tried at several
lengths, and kept only if it beats the current weights on fresh games (same seeds for both).

The league is what the AI has to cope with, not only its own twin: for the Axis the ordinary
Soviet, the Soviet that holds the river line and the one that cuts the railroad; for the Soviet
the Axis weights given with --axis-file (one or more).

    python train_league.py --side Axis   --start w.json --soviet-file river.json --minutes 60 --out w2.json
    python train_league.py --side Soviet --start w.json --axis-file a.json --axis-file b.json --out w2.json
"""
import argparse
import json
import math
import os
import random
import sys
import time
from multiprocessing import Pool, freeze_support

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ava_ai import DEFAULT_WEIGHTS, FIXED_KEYS, Policy, code_fingerprint     # noqa: E402
from ava_sim import SimGame                                                  # noqa: E402

TOP = {"manstein_at": 1.0, "zhukov_at": 1.0, "oos_early": 1.0}               # upper bounds
# weights that only matter to one side: turning them for the other side is only noise
ONLY = {"Axis": {"rail_guard", "loc_clear", "manstein_at", "bridge_race", "bridge_race_foot", "oos_early"},
        "Soviet": {"raid", "zhukov_at", "river_hold", "bridge_hold"}}


def load(side, path):
    w = dict(DEFAULT_WEIGHTS)
    with open(path, encoding="utf-8") as f:
        w.update({k: v for k, v in json.load(f).get(side, {}).items() if k in w})
    return w


def player(kind, w):
    if kind == "cutter":
        from bench_raid import SupplyCutterPolicy
        return SupplyCutterPolicy(w)
    if kind == "line":
        from opponents import RiverLinePolicy
        return RiverLinePolicy(w)
    return Policy(w)


def play(job):
    """Final Axis VP of one game."""
    side, w, (kind, opp), seed = job
    axis, soviet = (Policy(w), player(kind, opp)) if side == "Axis" else (player(kind, opp), Policy(w))
    return SimGame(seed=seed).play(axis, soviet)["total"]


def turned(w, keys, delta, scale=1.0):
    out = dict(w)
    for k, d in zip(keys, delta):
        v = w[k] * math.exp(scale * d) if k != "attack_threshold" else w[k] + scale * d * 0.5
        out[k] = round(min(v, TOP.get(k, 60.0)), 4)
    return out


def start_from(path):
    """The weights file to start from, stamped for the code the training runs on. The stamp in the
    file belongs to the code it was made with; copied as it is, a run from older weights would give
    a file that the AI ignores as out of date (ava_ai.side_weights)."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    now, was = code_fingerprint(), doc.get("fingerprint")
    if was != now:
        doc.setdefault("restamped", []).append({"from": was, "to": now, "why": "train_league.py started from it"})
        doc["fingerprint"] = now
    return doc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--side", choices=("Axis", "Soviet"), required=True)
    ap.add_argument("--start", required=True, help="weights file to start from")
    ap.add_argument("--out", required=True)
    ap.add_argument("--axis-file", action="append", default=[])
    ap.add_argument("--soviet-file", action="append", default=[])
    ap.add_argument("--no-cutter", action="store_true", help="leave the supply-cutter out of the league")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--pairs", type=int, default=600, help="mirrored pairs of games per step")
    ap.add_argument("--check", type=int, default=240, help="fresh games for each side of the final check")
    ap.add_argument("--tries", type=int, default=60, help="games for each step length")
    ap.add_argument("--sigma", type=float, default=0.4)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    import numpy as np

    side, sign = a.side, 1.0 if a.side == "Axis" else -1.0
    doc = start_from(a.start)
    cur = load(side, a.start)
    if side == "Axis":
        league = [("plain", load("Soviet", p)) for p in a.soviet_file]
        if not a.no_cutter:
            league.append(("cutter", load("Soviet", a.soviet_file[0])))
    else:
        league = [("plain", load("Axis", p)) for p in a.axis_file]
    other = "Soviet" if side == "Axis" else "Axis"
    keys = [k for k in sorted(cur) if k not in FIXED_KEYS and k not in ONLY[other]
            and (cur[k] > 0 or k == "attack_threshold")]
    rng = random.Random(a.seed)
    t0, seed0, step = time.time(), a.seed * 1000000, 0
    seen_x, seen_y = [], []              # every pair played around the current weights

    def say(text):
        print(f"[{(time.time() - t0) / 60:5.1f} min] {text}", flush=True)

    say(f"{side}: {len(keys)} weights, league of {len(league)}, code {code_fingerprint()}")
    with Pool(a.workers) as pool:
        def evaluate(ws, seeds):
            """[[score per game] per weight set], same seeds and opponents for all; higher = better."""
            jobs = [(side, w, league[i % len(league)], s) for w in ws for i, s in enumerate(seeds)]
            r = pool.map(play, jobs, chunksize=2)
            n = len(seeds)
            return [[sign * x for x in r[i * n:(i + 1) * n]] for i in range(len(ws))]

        while (time.time() - t0) / 60 < a.minutes:
            step += 1
            base = seed0 + step * 10000
            deltas = [[rng.gauss(0, a.sigma) for _ in keys] for _ in range(a.pairs)]
            jobs = []
            for i, d in enumerate(deltas):
                for s in (1.0, -1.0):
                    jobs.append((side, turned(cur, keys, d, s), league[i % len(league)], base + i))
            r = pool.map(play, jobs, chunksize=2)
            y = np.array([sign * (r[2 * i] - r[2 * i + 1]) / 2 for i in range(a.pairs)])
            seen_x.append(np.array(deltas))
            seen_y.append(y)
            X, y = np.vstack(seen_x), np.concatenate(seen_y)
            inv = np.linalg.inv(X.T @ X + np.eye(len(keys)) / a.sigma ** 2)
            g = inv @ X.T @ y
            z = g / (float(np.std(y - X @ g)) * np.sqrt(np.diag(inv)))
            g = g * np.clip((np.abs(z) - 1.2) / np.maximum(np.abs(z), 1e-9), 0, 1)    # noise: leave alone
            order = np.argsort(-np.abs(z))[:7]
            say(f"step {step} ({len(y)} pairs): clearest " + ", ".join(f"{keys[i]} {'up' if z[i] > 0 else 'down'} ({z[i]:+.1f})" for i in order))
            if not np.any(g):
                say("  nothing stands out from the dice")
                continue
            unit = g / np.linalg.norm(g)
            tries = [turned(cur, keys, unit * L) for L in (0.35, 0.8, 1.5)]
            sc = evaluate([cur] + tries, [base + 5000 + i for i in range(a.tries)])
            means = [sum(x) / len(x) for x in sc]
            best = max(range(1, len(means)), key=lambda i: means[i])
            fresh = [base + 7000 + i for i in range(a.check)]
            old, new = evaluate([cur, tries[best - 1]], fresh)
            diff = [n - o for n, o in zip(new, old)]
            m = sum(diff) / len(diff)
            e = (sum((x - m) ** 2 for x in diff) / len(diff)) ** 0.5 / len(diff) ** 0.5
            ok = m > 0.5 * e and m > 0
            by = [round(sum(d for i, d in enumerate(diff) if i % len(league) == j)
                        / max(1, sum(1 for i in range(len(diff)) if i % len(league) == j)), 1) for j in range(len(league))]
            say(f"  lengths {[round(x - means[0], 1) for x in means[1:]]}; fresh games {m:+.2f} +- {e:.2f} VP "
                f"(by opponent {by}) -> {'KEPT' if ok else 'rejected'}")
            if ok:
                cur = tries[best - 1]
                seen_x, seen_y = [], []
                doc[side] = cur
                doc.setdefault("league", []).append({"side": side, "step": step, "gain": round(m, 2), "se": round(e, 2)})
                with open(a.out, "w", encoding="utf-8") as f:
                    json.dump(doc, f, indent=1)
        if not os.path.exists(a.out):
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(doc, f, indent=1)
    say(f"done: {a.out}")


if __name__ == "__main__":
    freeze_support()
    main()
