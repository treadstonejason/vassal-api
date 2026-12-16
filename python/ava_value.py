"""
A position evaluator for the look-ahead: how many VP the Axis is likely to end the game with,
judged from the board as it stands.

    python ava_value.py --games 300 --workers 4     # play self-play games, fit, write value_model.json

The look-ahead (ava_search.SearchPolicy) tries several plans for an activation on copies of the
game, plays each to the end of the turn, and scores the result with this. A plain "VP now"
would miss most of what a plan is worth - a panzer two hexes from Riga, a Soviet army cut off
before the Supply Check, units about to be lost - so the score is a linear model per turn,
fitted on positions from self-play games and the score each of those games actually reached:

    expected final Axis VP = b[t] . features(position)        (t = game turn)

The features are deliberately few and readable: VP now, strength on the map, units out of
supply, how close the Axis is to each city it does not hold and how well that city is
defended, which held cities the Soviet threatens, and progress towards Leningrad.
"""
import argparse
import json
import math
import os
import random
import sys
import time

import ava_engine as E

MODEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "value_model.json")

FEATURES = ["bias", "vp", "phase",
            "ax_str", "sv_str", "ax_oos", "sv_oos",
            "city_near", "city_adj", "city_def", "city_risk",
            "len_dist", "sv_units", "ax_units",
            "across", "bridges", "river_shut"]

LENINGRAD = ("3602", "3603", "3702")


def _strength(u):
    return float((u.attack or 0) + (u.defense or 0))


def features(game):
    """The feature vector (a list in FEATURES order) of a SimGame position."""
    view = game.view()
    hm = game.hm
    ax = [u for u in view.units("Axis", "map") if u.hex]
    sv = [u for u in view.units("Soviet", "map") if u.hex]
    total = len(game.used) + len(game.cup)
    phase = (len(game.used) / total) if total else 1.0
    vp = game.vp_score()["total"]
    sup_a = E.Supply(view, "Axis")
    sup_s = E.Supply(view, "Soviet")
    ax_str = sum(_strength(u) for u in ax)
    sv_str = sum(_strength(u) for u in sv)
    ax_oos = sum(_strength(u) for u in ax if not sup_a.in_supply(u))
    sv_oos = sum(_strength(u) for u in sv if not sup_s.in_supply(u))
    fighters = [u.hex for u in ax if (u.attack or 0) > 0]
    sov_at = {}
    for u in sv:
        sov_at.setdefault(u.hex, []).append(u)
    near = adj = cdef = risk = 0.0
    ctrl = game.control
    for c in game.major:
        if ctrl.get(c) == "Axis":
            # a held city the Soviet can strike back at
            if any(hm.distance(c, h) <= 2 and any((x.attack or 0) > 0 for x in us)
                   for h, us in sov_at.items()):
                risk += 10
            continue
        d = min((hm.distance(c, h) for h in fighters), default=30)
        near += 10.0 * max(0.0, (8 - d) / 8.0)
        if d <= 1:
            adj += 10.0
        if d <= 4:
            cdef += sum(_strength(x) for h in [c] + list(hm.neighbours(c)) for x in sov_at.get(h, ()))
    len_dist = min((hm.distance(c, h) for c in LENINGRAD for h in fighters), default=30)
    return [1.0, float(vp), phase, ax_str, sv_str, ax_oos, sv_oos,
            near, adj, cdef, risk, float(len_dist), float(len(sv)), float(len(ax))] + _river(view, hm, ax, sv)


def _river(view, hm, ax, sv):
    """The major river (9.2): Axis strength on the Soviet side of it, how many of the hexes the
    bridges lead to the Axis holds or has emptied, and how much of the rest the Soviet closes."""
    from ava_ai import river_map
    rm = river_map(hm)
    home = rm.home["Soviet"]
    ax_at, sv_at = {u.hex for u in ax}, {u.hex for u in sv}
    zoc = view.enemy_zoc("Axis")
    shut = free = 0
    ends = set()
    for a, b, bridged in rm.crossings:
        if bridged:
            ends.add(a if rm.part[a] in home else b)
        elif a in zoc or b in zoc or a in sv_at or b in sv_at:
            shut += 1
        else:
            free += 1
    return [sum(_strength(u) for u in ax if rm.part.get(u.hex) in home),
            float(sum(1 for h in ends if h in ax_at or h not in sv_at)),
            shut / max(1, shut + free)]


class ValueModel:
    """Per-turn linear model: expected final Axis VP from features()."""

    def __init__(self, coef=None):
        self.coef = coef or {}          # {"1": [..], ..., "9": [..]}

    @classmethod
    def load(cls, path=MODEL_FILE):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        if d.get("features") != FEATURES:
            return None
        return cls(d.get("coef") or {})

    def value(self, game, feats=None):
        """Expected final Axis VP. A finished game is worth exactly its score."""
        if getattr(game, "over", False):
            return float(game.vp_score()["total"])
        x = feats or features(game)
        c = self.coef.get(str(min(max(game.turn, 1), 9)))
        if not c:
            return x[1]
        return float(sum(a * b for a, b in zip(c, x)))


# ------------------------------------------------------------------ data and fitting
def _noisy(weights, rng, sigma):
    from ava_ai import FIXED_KEYS
    return {k: (v if k in FIXED_KEYS or not isinstance(v, (int, float)) or v == 0
                else v * math.exp(rng.gauss(0, sigma))) for k, v in weights.items()}


def play_and_record(seed, sigma=0.25):
    """One self-play game with lightly varied weights; positions before every chit, and at
    the end of every turn, labelled later with the final score."""
    import ava_sim as S
    from ava_ai import Policy, side_weights
    rng = random.Random(seed * 7919 + 1)
    g = S.SimGame(seed=seed)
    # a third of the games each: the river as the weights have it, ignored, and at its strongest
    river = rng.choice(({}, dict(river_hold=0.0, bridge_hold=0.0), dict(river_hold=25.0, bridge_hold=50.0)))
    race = rng.choice(({}, dict(bridge_race=0.0, bridge_race_foot=0.0), dict(bridge_race=8.0, bridge_race_foot=3.0)))
    pol = {"Axis": Policy(_noisy(dict(side_weights("Axis"), **race), rng, sigma)),
           "Soviet": Policy(_noisy(dict(side_weights("Soviet"), **river), rng, sigma))}
    rows = []
    orig = g.resolve_chit

    def spy(chit, policies):
        if rng.random() < 0.5:                  # half the chit boundaries are enough
            rows.append((g.turn, features(g)))
        return orig(chit, policies)
    g.resolve_chit = spy
    g.play(pol["Axis"], pol["Soviet"], on_turn=lambda gm: rows.append((gm.turn, features(gm))))
    final = g.vp_score()["total"]
    return [(t, x, final) for t, x in rows], final


def _worker(args):
    seed, sigma = args
    return play_and_record(seed, sigma)


def fit(rows, ridge=1.0):
    import numpy as np
    coef, report = {}, {}
    for t in range(1, 10):
        sub = [(x, y) for tt, x, y in rows if tt == t]
        if len(sub) < 30:
            continue
        X = np.array([x for x, _ in sub], dtype=float)
        y = np.array([yy for _, yy in sub], dtype=float)
        # scale so the ridge treats features alike; the bias is not penalised
        s = X.std(axis=0)
        s[s == 0] = 1.0
        s[0] = 1.0
        Xs = X / s
        lam = ridge * np.eye(X.shape[1])
        lam[0, 0] = 0.0
        b = np.linalg.solve(Xs.T @ Xs + lam, Xs.T @ y) / s
        coef[str(t)] = [float(v) for v in b]
        report[t] = len(sub)
    return coef, report


def evaluate(coef, rows):
    import numpy as np
    out = {}
    for t in range(1, 10):
        sub = [(x, y) for tt, x, y in rows if tt == t]
        if not sub or str(t) not in coef:
            continue
        X = np.array([x for x, _ in sub]); y = np.array([yy for _, yy in sub])
        pred = X @ np.array(coef[str(t)])
        base = X[:, 1]                         # "VP now"
        ss = ((y - y.mean()) ** 2).sum() or 1.0
        out[t] = (1 - ((y - pred) ** 2).sum() / ss, 1 - ((y - base - (y - base).mean()) ** 2).sum() / ss,
                  float(np.sqrt(((y - pred) ** 2).mean())), len(sub))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", type=int, default=300)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 0))
    ap.add_argument("--sigma", type=float, default=0.25, help="weight noise per game (diversity)")
    ap.add_argument("--seed0", type=int, default=50000)
    ap.add_argument("--out", default=MODEL_FILE)
    a = ap.parse_args()
    from multiprocessing import Pool
    t0 = time.time()
    jobs = [(a.seed0 + i, a.sigma) for i in range(a.games)]
    rows, finals = [], []
    with Pool(a.workers) as pool:
        for i, (r, final) in enumerate(pool.imap_unordered(_worker, jobs, chunksize=2)):
            rows.append(r)
            finals.append(final)
            if (i + 1) % 25 == 0:
                print(f"  {i + 1}/{a.games} games  ({time.time() - t0:.0f}s)", flush=True)
    random.Random(1).shuffle(rows)
    cut = int(len(rows) * 0.8)
    train = [x for g in rows[:cut] for x in g]
    test = [x for g in rows[cut:] for x in g]
    coef, n = fit(train)
    print("turn  R2(model)  R2(VP now)  RMSE  samples(test)")
    for t, (r2, r2b, rmse, k) in evaluate(coef, test).items():
        print(f"  {t}    {r2:6.3f}     {r2b:6.3f}    {rmse:5.2f}   {k}")
    coef, _ = fit(train + test)
    from ava_ai import code_fingerprint
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"features": FEATURES, "coef": coef, "games": a.games,
                   "mean_final_vp": sum(finals) / len(finals),
                   "fingerprint": code_fingerprint()}, f, indent=1)
    print(f"wrote {a.out}  ({len(train) + len(test)} positions from {a.games} games, "
          f"mean final VP {sum(finals) / len(finals):.1f}, {time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
