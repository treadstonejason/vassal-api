"""
train.py - evolutionary self-play training for the AVA policy.

Two policies, one per side, trained alternately against each other (best-response style). A
single shared weight vector would be useless here: a mutant that plays Axis better also plays
Soviet better, and in a zero-sum game those cancel out.

Every game runs in the in-process simulator, which uses the same ava_engine rules as the live
bot. 12 threads, no GPU needed - the bottleneck is the rules engine, not matrix maths.

    python train.py --minutes 10
"""
import argparse
import json
import os
import random
import sys
import time
from multiprocessing import Pool, freeze_support

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ava_ai import DEFAULT_WEIGHTS, KEYS, Policy   # noqa: E402
from ava_sim import SimGame                        # noqa: E402
import ava_engine as E                             # noqa: E402

AXIS_WIN = 54.0
RULES_VERSION = E.rules_version()


def _policy(vec):
    return Policy(dict(zip(KEYS, vec)))


def episode(job):
    """One game between the two vectors. Returns the Axis VP total."""
    axis_vec, soviet_vec, seed = job
    game = SimGame(seed=seed)
    vp = game.play(_policy(axis_vec), _policy(soviet_vec))
    return vp["total"]


def match(pool, axis_vec, soviet_vec, seeds):
    vps = pool.map(episode, [(axis_vec, soviet_vec, s) for s in seeds])
    axis_margin = [v - AXIS_WIN for v in vps]          # + means the Axis side did well
    return axis_margin, vps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--generations", type=int, default=100000)
    ap.add_argument("--population", type=int, default=6)
    ap.add_argument("--games", type=int, default=6, help="games per candidate per generation")
    ap.add_argument("--sigma", type=float, default=0.3)
    ap.add_argument("--minutes", type=float, default=10.0)
    ap.add_argument("--workers", type=int, default=max(1, os.cpu_count() - 1))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=os.path.join(HERE, "training"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    rng = random.Random(a.seed)
    axis_vec = [DEFAULT_WEIGHTS[k] for k in KEYS]
    soviet_vec = [DEFAULT_WEIGHTS[k] for k in KEYS]
    history = []
    print(f"ruleset fingerprint: {RULES_VERSION}", flush=True)
    t0 = time.time()
    deadline = t0 + a.minutes * 60

    def save(gen, note=""):
        json.dump({"rules": RULES_VERSION,
                   "axis": dict(zip(KEYS, [round(x, 4) for x in axis_vec])),
                   "soviet": dict(zip(KEYS, [round(x, 4) for x in soviet_vec])),
                   "generation": gen, "note": note},
                  open(os.path.join(a.out, "weights_best.json"), "w", encoding="utf-8"), indent=1)
        json.dump(history, open(os.path.join(a.out, "history.json"), "w", encoding="utf-8"), indent=1)

    with Pool(a.workers) as pool:
        gen = 0
        while gen < a.generations and time.time() < deadline:
            gen += 1
            base_seeds = [a.seed + 100 * gen + i for i in range(a.games)]

            # --- train the Axis side against the current Soviet policy
            best_axis, best_axis_fit = axis_vec, float("-inf")
            for k in range(a.population):
                cand = [min(8.0, max(-8.0, x + rng.gauss(0, a.sigma))) for x in axis_vec]
                margins, _ = match(pool, cand, soviet_vec, base_seeds)
                fit = sum(margins) / len(margins)
                if fit > best_axis_fit:
                    best_axis, best_axis_fit = cand, fit
            axis_vec = best_axis

            # --- train the Soviet side against the (just improved) Axis policy
            best_sov, best_sov_fit = soviet_vec, float("-inf")
            for k in range(a.population):
                cand = [min(8.0, max(-8.0, x + rng.gauss(0, a.sigma))) for x in soviet_vec]
                margins, _ = match(pool, axis_vec, cand, base_seeds)
                fit = -sum(margins) / len(margins)        # Soviet wants the Axis to fail
                if fit > best_sov_fit:
                    best_sov, best_sov_fit = cand, fit
            soviet_vec = best_sov

            history.append({"gen": gen,
                            "axis_fit": round(best_axis_fit, 3),
                            "soviet_fit": round(best_sov_fit, 3),
                            "elapsed_s": round(time.time() - t0, 1),
                            "axis": dict(zip(KEYS, [round(x, 3) for x in axis_vec])),
                            "soviet": dict(zip(KEYS, [round(x, 3) for x in soviet_vec]))})
            save(gen)
            print(f"gen {gen:3d}  axis_fit {best_axis_fit:+6.2f}  sov_fit {best_sov_fit:+6.2f}  "
                  f"{time.time()-t0:5.0f}s", flush=True)

        # honest final report: trained pair vs the hand-set defaults, mixed seats
        seeds = [a.seed + 50000 + i for i in range(10)]
        default = [DEFAULT_WEIGHTS[k] for k in KEYS]
        trained_margins, _ = match(pool, axis_vec, soviet_vec, seeds)
        default_margins, _ = match(pool, default, default, seeds)
        summary = {
            "rules_version": RULES_VERSION,
            "generations": len(history),
            "trained_axis_mean_margin": round(sum(trained_margins) / len(trained_margins), 2),
            "default_axis_mean_margin": round(sum(default_margins) / len(default_margins), 2),
            "trained_axis_wins": sum(1 for v in trained_margins if v > 0),
            "default_axis_wins": sum(1 for v in default_margins if v > 0),
            "games": len(seeds),
            "seconds": round(time.time() - t0, 1),
            "axis_weights": dict(zip(KEYS, [round(x, 3) for x in axis_vec])),
            "soviet_weights": dict(zip(KEYS, [round(x, 3) for x in soviet_vec])),
        }
        json.dump(summary, open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8"), indent=1)
        print(json.dumps(summary, indent=1), flush=True)


if __name__ == "__main__":
    freeze_support()
    main()
