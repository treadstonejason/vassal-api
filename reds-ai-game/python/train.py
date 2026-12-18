"""
train.py - train one side's AI weights by self-play.

Every game tests every weight at once: each weight is turned a little up or down at random,
the same game (same dice, same opponent) is played again with every change reversed, and a
regression over all the pairs says which way each weight should go. The step that direction
suggests is tried at three lengths, and the best is kept only if it also beats the current
weights on fresh games (same seeds for both). The same method trained the AVA AI.

The opponent is a league: the other side's current trained weights and its original weights,
so a side cannot get good by learning one opponent's habits. Two games in three are the
1918-21 scenario, one in three 1918-19.

    python train.py --side Red --minutes 60
    python train.py --side White --minutes 60 --file weights.json

Weights are read from and saved to --file (default weights.json next to this file), as
{"Red": {...}, "White": {...}, "history": [...]}; reds_ai.AI uses them automatically.
Only the Python standard library is used.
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

from reds_game import SCENARIO_END, TURNS, Game      # noqa: E402
import reds_turn as T                                 # noqa: E402
from reds_ai import AI, W, WEIGHTS_FILE               # noqa: E402

# weights that only matter to one side: turning them for the other side is only noise
ONLY = {"Red": {"red_city_red", "red_risk", "red_late_risk", "red_late_city", "front_idle", "rally_train"},
        "White": {"withdrawal_urgency"}}
TOP = 100.0                                           # no weight grows past this


# ---------------------------------------------------------------------- scoring
def score(g):
    """How well the game went for the Reds (higher = better for Red).
    Red win: 60 + turns to spare. White automatic win (Moscow or the resources lost): -60 - turns
    to spare. Game run to the end without a Red win: graded by the share of cities Red holds and
    the Allied withdrawal, between -40 and +50."""
    left = TURNS.index(SCENARIO_END[g.scenario]) - g.turn_i
    if g.winner == "Red":
        return 60.0 + left
    M = g.M
    resources = [h for h, v in M.hexes.items() if v["city"] in ("resource", "red_resource")]
    other_res = sum(1 for h in resources if h != "2313" and g.controller(h) == "Red")
    if not (g.controller("2313") == "Red" and other_res >= 2) or left > 0:
        return -60.0 - max(left, 0)
    cities = [h for h, v in M.hexes.items() if v["city"] and v["region"] not in ("Poland", "Baltic")]
    frac = sum(1 for h in cities if g.controller(h) == "Red") / len(cities)
    return 80.0 * frac - 40.0 + 5.0 * g.withdrawal


def play(job):
    """Score (Red's view) of one game."""
    side, w, opp, scenario, seed = job
    me, them = AI(side, weights=w, seed=seed + 1), AI("White" if side == "Red" else "Red", weights=opp, seed=seed + 2)
    g = Game(scenario=scenario, seed=seed)
    T.play_game(g, {side: me, ("White" if side == "Red" else "Red"): them})
    return score(g)


def scenario_of(i):
    return "1918-19" if i % 3 == 2 else "1918-21"


# ---------------------------------------------------------------------- weights
def load(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def side_weights(doc, side):
    w = dict(W)
    w.update({k: v for k, v in doc.get(side, {}).items() if k in w})
    return w


def turned(w, keys, delta, scale=1.0):
    out = dict(w)
    for k, d in zip(keys, delta):
        if k == "attack_threshold":
            v = w[k] + scale * d * 0.5
        else:
            v = w[k] * math.exp(scale * d)
        out[k] = round(min(v, TOP), 4)
    return out


# ---------------------------------------------------------------------- small linear algebra
def inverse(a):
    """Inverse of a small symmetric positive-definite matrix (Gauss-Jordan)."""
    n = len(a)
    m = [list(row) + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        piv = m[c][c]
        m[c] = [x / piv for x in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [row[n:] for row in m]


def regress(X, y, sigma):
    """Ridge regression y ~ X g. Returns (g, z) with z = g / standard error."""
    n = len(X[0])
    A = [[sum(r[i] * r[j] for r in X) + (1.0 / sigma ** 2 if i == j else 0.0) for j in range(n)] for i in range(n)]
    inv = inverse(A)
    Xty = [sum(r[i] * yy for r, yy in zip(X, y)) for i in range(n)]
    g = [sum(inv[i][j] * Xty[j] for j in range(n)) for i in range(n)]
    res = [yy - sum(gi * xi for gi, xi in zip(g, r)) for r, yy in zip(X, y)]
    sd = (sum(e * e for e in res) / len(res)) ** 0.5 or 1.0
    z = [g[i] / (sd * inv[i][i] ** 0.5) for i in range(n)]
    return g, z


def mean_se(xs):
    m = sum(xs) / len(xs)
    return m, (sum((x - m) ** 2 for x in xs) / len(xs)) ** 0.5 / len(xs) ** 0.5


# ---------------------------------------------------------------------- training
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--side", choices=("Red", "White"), required=True)
    ap.add_argument("--file", default=WEIGHTS_FILE, help="weights file to read and update")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--pairs", type=int, default=160, help="mirrored pairs of games per step")
    ap.add_argument("--tries", type=int, default=48, help="games for each step length")
    ap.add_argument("--check", type=int, default=160, help="fresh games for each side of the final check")
    ap.add_argument("--sigma", type=float, default=0.3)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    side, sign = a.side, (1.0 if a.side == "Red" else -1.0)
    other = "White" if side == "Red" else "Red"
    doc = load(a.file)
    cur = side_weights(doc, side)
    league = [side_weights(doc, other)]
    if doc.get(other):
        league.append(dict(W))                         # the original weights as well
    keys = [k for k in sorted(cur) if k not in ONLY[other]]
    rng = random.Random(a.seed * 7919 + (0 if side == "Red" else 1))
    t0, step = time.time(), 0
    seed0 = a.seed * 1000000 + (0 if side == "Red" else 500000) + len(doc.get("history", [])) * 20000
    seen_x, seen_y = [], []                             # every pair played around the current weights

    def say(text):
        print(f"[{(time.time() - t0) / 60:5.1f} min] {text}", flush=True)

    say(f"{side}: {len(keys)} weights, league of {len(league)}, {a.workers} workers")
    with Pool(a.workers) as pool:
        def evaluate(ws, seeds):
            """[[score per game] per weight set], same seeds and opponents for all; higher = better."""
            jobs = [(side, w, league[i % len(league)], scenario_of(i), s) for w in ws for i, s in enumerate(seeds)]
            r = pool.map(play, jobs, chunksize=1)
            n = len(seeds)
            return [[sign * x for x in r[i * n:(i + 1) * n]] for i in range(len(ws))]

        while (time.time() - t0) / 60 < a.minutes:
            step += 1
            base = seed0 + step * 1000
            deltas = [[rng.gauss(0, a.sigma) for _ in keys] for _ in range(a.pairs)]
            jobs = []
            for i, d in enumerate(deltas):
                for s in (1.0, -1.0):
                    jobs.append((side, turned(cur, keys, d, s), league[i % len(league)], scenario_of(i), base + i))
            r = pool.map(play, jobs, chunksize=1)
            seen_x += deltas
            seen_y += [sign * (r[2 * i] - r[2 * i + 1]) / 2 for i in range(a.pairs)]
            g, z = regress(seen_x, seen_y, a.sigma)
            g = [gi * min(1.0, max(0.0, (abs(zi) - 1.2) / max(abs(zi), 1e-9))) for gi, zi in zip(g, z)]   # noise: leave alone
            order = sorted(range(len(keys)), key=lambda i: -abs(z[i]))[:6]
            say(f"step {step} ({len(seen_y)} pairs): clearest " +
                ", ".join(f"{keys[i]} {'up' if z[i] > 0 else 'down'} ({z[i]:+.1f})" for i in order))
            norm = sum(x * x for x in g) ** 0.5
            if not norm:
                say("  nothing stands out from the dice yet")
                continue
            unit = [x / norm for x in g]
            tries = [turned(cur, keys, [u * L for u in unit]) for L in (0.15, 0.35, 0.7)]
            sc = evaluate([cur] + tries, [base + 400 + i for i in range(a.tries)])
            means = [sum(x) / len(x) for x in sc]
            best = max(range(1, len(means)), key=lambda i: means[i])
            old, new = evaluate([cur, tries[best - 1]], [base + 600 + i for i in range(a.check)])
            m, e = mean_se([n - o for n, o in zip(new, old)])
            ok = m > e and m > 0
            say(f"  lengths {[round(x - means[0], 1) for x in means[1:]]}; fresh games {m:+.2f} +- {e:.2f} "
                f"-> {'KEPT' if ok else 'rejected'}")
            if ok:
                moved = {k: (round(cur[k], 3), tries[best - 1][k]) for k in keys if abs(tries[best - 1][k] - cur[k]) > 1e-9}
                cur = tries[best - 1]
                seen_x, seen_y = [], []
                doc = load(a.file)                      # pick up the other side's latest, if trained meanwhile
                doc[side] = {k: cur[k] for k in sorted(cur)}
                doc.setdefault("history", []).append({"side": side, "gain": round(m, 2), "se": round(e, 2),
                                                      "changed": {k: v[1] for k, v in moved.items()}})
                with open(a.file, "w", encoding="utf-8") as f:
                    json.dump(doc, f, indent=1)
                say("  saved: " + ", ".join(f"{k} {v[0]} -> {v[1]}" for k, v in moved.items()))
    say("done")


if __name__ == "__main__":
    freeze_support()
    main()
