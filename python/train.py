"""
train.py - self-play training of the AVA policy, one set of weights per side.

Both sides are trained, alternately, in the in-process simulator (ava_sim), which plays the
same rules and makes the same decisions as the live game. A generation:

  1. Axis: mutate the current Axis weights a few times; every candidate and the current
     weights play the SAME games (same seeds) against the current Soviet and against the
     hand-set Soviet. A candidate replaces the current weights only if it scores better, and
     only if it is still better on a second, fresh batch of games (noise is the enemy here).
  2. Soviet: the same, the other way round (the Soviet wants the Axis score low).

Mutations are relative to each weight's size (a 0.05 weight and a 12.0 weight both move a
few percent), within sane bounds; switches and whole-number settings are never mutated.

At the end the trained weights are checked on held-out games they never saw. A side's weights
are written to weights_trained.json only if they beat the hand-set weights there. The file
carries a fingerprint of the rules and AI code; the live game ignores it if anything changed.

    python train.py --minutes 60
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

from ava_ai import DEFAULT_WEIGHTS, FIXED_KEYS, Policy, WEIGHTS_FILE, code_fingerprint  # noqa: E402
from ava_sim import SimGame                                                 # noqa: E402

AXIS_WIN = 54.0
FIXED = FIXED_KEYS                               # whole numbers and on/off switches: not mutated
BOUNDS = {"manstein_at": (0.0, 1.0), "zhukov_at": (0.0, 1.0),
          "attack_threshold": (-1.0, 3.0)}
TRAINABLE = [k for k in sorted(DEFAULT_WEIGHTS) if k not in FIXED]


def episode(job):
    axis_w, soviet_w, seed = job
    return SimGame(seed=seed).play(Policy(axis_w), Policy(soviet_w))["total"]


def mean_vp(pool, axis_w, soviet_w, seeds):
    vps = pool.map(episode, [(axis_w, soviet_w, s) for s in seeds])
    return sum(vps) / len(vps)


def mutate(w, rng, sigma):
    out = dict(w)
    for k in TRAINABLE:
        x = out[k]
        lo, hi = BOUNDS.get(k, (0.0, 50.0))
        if abs(x) < 0.05:
            x = x + rng.gauss(0, 0.1 * sigma * 10)
        else:
            x = x * math.exp(rng.gauss(0, sigma))
        out[k] = round(min(hi, max(lo, x)), 4)
    return out


def score(pool, side, cand, cur_opp, base_opp, seeds):
    """Higher is better for `side`: Axis VP for the Axis, minus Axis VP for the Soviet,
    against the current opponent and the hand-set one (keeps the pair from chasing in circles)."""
    if side == "Axis":
        v = 0.5 * mean_vp(pool, cand, cur_opp, seeds) + 0.5 * mean_vp(pool, cand, base_opp, seeds)
        return v
    return -(0.5 * mean_vp(pool, cur_opp, cand, seeds) + 0.5 * mean_vp(pool, base_opp, cand, seeds))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=60.0)
    ap.add_argument("--population", type=int, default=4, help="mutants per side per generation")
    ap.add_argument("--games", type=int, default=8, help="games per evaluation")
    ap.add_argument("--sigma", type=float, default=0.25)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--holdout", type=int, default=40, help="validation games at the end")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--resume", action="store_true",
                    help="continue from training_checkpoint.json (same code fingerprint only)")
    a = ap.parse_args()

    rng = random.Random(a.seed)
    base = dict(DEFAULT_WEIGHTS)
    cur = {"Axis": dict(base), "Soviet": dict(base)}
    ckpt_path = os.path.join(HERE, "training_checkpoint.json")
    start_gen = 0
    if a.resume and not os.path.exists(ckpt_path) and os.path.exists(WEIGHTS_FILE):
        ckpt_path_in = WEIGHTS_FILE           # no checkpoint: start from the validated weights
    else:
        ckpt_path_in = ckpt_path
    if a.resume and os.path.exists(ckpt_path_in):
        with open(ckpt_path_in, encoding="utf-8") as f:
            ck = json.load(f)
        ck.setdefault("Axis", {})
        ck.setdefault("Soviet", {})
        if ck.get("fingerprint") == code_fingerprint():
            cur = {s: {**base, **ck[s]} for s in ("Axis", "Soviet")}
            start_gen = ck.get("generation", 0)
            rng = random.Random(a.seed + start_gen)
        else:
            print("checkpoint is from different code - starting from the hand-set weights", flush=True)
    history = []
    t0 = time.time()
    deadline = t0 + a.minutes * 60
    log_path = os.path.join(HERE, "training_log.txt")
    log = open(log_path, "a" if a.resume else "w", encoding="utf-8")

    def say(text):
        print(text, flush=True)
        log.write(text + "\n")
        log.flush()

    say(f"code fingerprint {code_fingerprint()}  trainable: {', '.join(TRAINABLE)}")
    with Pool(a.workers) as pool:
        gen = start_gen
        while time.time() < deadline:
            gen += 1
            for side in ("Axis", "Soviet"):
                opp = "Soviet" if side == "Axis" else "Axis"
                seeds = [a.seed * 100000 + gen * 100 + i for i in range(a.games)]
                fresh = [a.seed * 100000 + gen * 100 + 50 + i for i in range(a.games)]
                inc = score(pool, side, cur[side], cur[opp], base, seeds)
                best, best_s = None, inc
                for _ in range(a.population):
                    cand = mutate(cur[side], rng, a.sigma)
                    s = score(pool, side, cand, cur[opp], base, seeds)
                    if s > best_s:
                        best, best_s = cand, s
                accepted = False
                if best is not None:
                    # confirm on games neither has seen this generation
                    if score(pool, side, best, cur[opp], base, fresh) > \
                            score(pool, side, cur[side], cur[opp], base, fresh):
                        cur[side] = best
                        accepted = True
                history.append({"gen": gen, "side": side, "incumbent": round(inc, 2),
                                "best": round(best_s, 2), "accepted": accepted})
                say(f"gen {gen:3d} {side:6s} incumbent {inc:+7.2f}  best {best_s:+7.2f}  "
                    f"{'ACCEPTED' if accepted else 'kept'}  {time.time() - t0:6.0f}s")
                with open(ckpt_path, "w", encoding="utf-8") as f:      # resume point
                    json.dump({"fingerprint": code_fingerprint(), "generation": gen,
                               "Axis": cur["Axis"], "Soviet": cur["Soviet"]}, f, indent=1)
                if time.time() >= deadline:
                    break

        # ---- held-out validation: never-seen games, each side against the hand-set opponent
        hold = [a.seed * 100000 + 99000 + i for i in range(a.holdout)]
        base_vp = mean_vp(pool, base, base, hold)
        axis_vp = mean_vp(pool, cur["Axis"], base, hold)
        sov_vp = mean_vp(pool, base, cur["Soviet"], hold)
        pair_vp = mean_vp(pool, cur["Axis"], cur["Soviet"], hold)
    keep_axis = axis_vp > base_vp + 0.5
    keep_sov = sov_vp < base_vp - 0.5
    say(f"held-out ({a.holdout} games): hand-set vs hand-set {base_vp:.1f} VP | trained Axis vs "
        f"hand-set Soviet {axis_vp:.1f} | hand-set Axis vs trained Soviet {sov_vp:.1f} | "
        f"trained vs trained {pair_vp:.1f}")
    say(f"keep trained Axis: {keep_axis}   keep trained Soviet: {keep_sov}")
    out = {"fingerprint": code_fingerprint(), "generations": gen, "minutes": round((time.time() - t0) / 60, 1),
           "validation": {"games": a.holdout, "handset_vs_handset": round(base_vp, 2),
                          "trained_axis_vs_handset": round(axis_vp, 2),
                          "handset_vs_trained_soviet": round(sov_vp, 2),
                          "trained_vs_trained": round(pair_vp, 2)}}
    if keep_axis:
        out["Axis"] = cur["Axis"]
    if keep_sov:
        out["Soviet"] = cur["Soviet"]
    with open(WEIGHTS_FILE, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    with open(os.path.join(HERE, "training_history.json"), "w", encoding="utf-8") as f:
        json.dump(history, f, indent=1)
    say(f"wrote {WEIGHTS_FILE}")


if __name__ == "__main__":
    freeze_support()
    main()
