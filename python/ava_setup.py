"""
ava_setup.py - the AI's 4.0 setup: trying setups out, and fitting the German one to yours.

4.0 #2: the Soviet sets up first, the Axis second, so the Axis player sees where every Soviet
unit stands before placing its own. `adapt()` is how the AI uses that. It starts from the setup
in data/leningrad_ai_deployment.csv (tuned in advance by optimize_deployment.py against the
usual Soviet setup) and looks for a better one against the Soviet units as they stand:

  1. ideas from the surprise attack (15.1) alone, which is quick to play out: swaps within the
     Panzergruppe, the only formation that takes part in it;
  2. ideas from every one-step change of any formation, played through turn 1;
  3. the best ideas and the usual setup, all on the same dice, played through turn 2;
  4. the winner against the usual setup again on fresh dice. Only a setup that is better by
     `margin` VP in both is used. Most gains on the surprise attack are gone two turns later.

A position is scored by the model of the final VP (ava_value). A change is a swap of two units
of one formation or moving one unit inside its formation's zone; every setup tried is legal.
"""
import multiprocessing
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_engine as E                     # noqa: E402
from ava_ai import Policy                  # noqa: E402
from ava_sim import SimGame                # noqa: E402

PANZERGRUPPE = "4PzG"
_VALUE = None


def value_model():
    global _VALUE
    if _VALUE is None:
        import ava_value
        _VALUE = ava_value.ValueModel.load()
    return _VALUE


def start_units(dep):
    """The units that start on the map, as ava_engine.UnitVar."""
    return [E.UnitVar(p.id, p.name, p.side, p.kind, p.hex,
                      E.formation_of(p.name, p.side, p.hex, dep.zones), p)
            for p in SimGame(seed=0).pieces if p.kind in ("unit", "hq") and p.hex]


def play_from(job):
    """Predicted final Axis VP after the surprise attack and `turns` turns, from `setup`
    {(side, unit name): hex}, both sides playing `weights` {side: weights}."""
    setup, seed, turns, weights = job
    g = SimGame(seed=seed)
    for p in g.pieces:
        h = setup.get((p.side, p.name))
        if h and p.hex:
            p.hex = h
    pols = {s: Policy(weights[s]) for s in ("Axis", "Soviet")}
    g.policies = pols
    g.run_surprise_attack(pols)
    if turns:
        g.begin_turn(pols)
        g.finish(pols, stop_before_turn=1 + turns)
        if getattr(g, "over", False):
            return float(g.vp_score()["total"])
    return value_model().value(g)


def evaluate(pool, setups, seeds, turns, weights, until=None):
    """Mean predicted Axis VP of each setup over the seeds (the same seeds for every setup).
    Raises multiprocessing.TimeoutError if it is not done by the time `until`."""
    jobs = [(s, sd, turns, weights) for s in setups for sd in seeds]
    res = pool.map_async(play_from, jobs, chunksize=max(1, len(jobs) // (pool._processes * 8)))
    vals = res.get(None if until is None else max(0.1, until - time.time()))
    n = len(seeds)
    return [sum(vals[i * n:(i + 1) * n]) / n for i in range(len(setups))]


def legal(setup, side, dep, units):
    vars_ = [E.UnitVar(u.id, u.name, u.side, u.kind, setup[(u.side, u.name)], u.formation, u)
             for u in units if u.side == side]
    return not dep.violations(vars_)


def neighbours(setup, side, dep, units, formation=None):
    """Every legal one-step change of `side`'s setup, [(what, setup)]: swaps and single moves
    within a formation (one formation only, if given). HQs stay on their HQ hex (4.0 #4)."""
    by_f = {}
    for u in units:
        if u.side == side and u.kind == "unit" and u.formation and formation in (None, u.formation):
            by_f.setdefault(u.formation, []).append(u)
    count = {}
    for (sd, _), h in setup.items():
        if sd == side:
            count[h] = count.get(h, 0) + 1
    out = []
    for f, us in by_f.items():
        for i, a in enumerate(us):
            for b in us[i + 1:]:
                ha, hb = setup[(side, a.name)], setup[(side, b.name)]
                if ha == hb:
                    continue
                s = dict(setup)
                s[(side, a.name)], s[(side, b.name)] = hb, ha
                out.append((f"swap {a.name}<->{b.name}", s))
        z = dep.zones[f]
        hexes = set(z["area"]) | set(z["range"]) | set(z["hex"])     # not the HQ's own hex
        for u in us:
            for h in sorted(hexes):
                if h == setup[(side, u.name)] or count.get(h, 0) >= E.STACK_LIMIT:
                    continue
                s = dict(setup)
                s[(side, u.name)] = h
                if legal(s, side, dep, units):
                    out.append((f"move {u.name} {setup[(side, u.name)]}->{h}", s))
    return out


def adapt(soviet, weights, pool, dep=None, budget=90.0, margin=0.3, base=None, seed=0):
    """
    The Axis setup for this Soviet one. `soviet` is {unit name: hex} for the Soviet units on the
    map, `weights` {side: weights}, `pool` a multiprocessing Pool.
    Returns {"setup": {(side, unit name): hex}, "changed": {unit name: (from, to)}, "gain": VP,
    "tried": setups tried, "seconds"}; with nothing changed when the usual setup is as good.
    `budget` seconds is a hard limit: out of time, the usual setup stands.
    """
    t0 = time.time()
    dep = dep or E.Deployment()
    units = start_units(dep)
    usual = {(u.side, u.name): u.hex for u in units}
    usual.update(base or {})
    for name, h in soviet.items():
        if ("Soviet", name) in usual:
            usual[("Soviet", name)] = h
    out = {"setup": usual, "changed": {}, "gain": 0.0, "tried": 1, "seconds": 0.0}

    try:
        _search(out, usual, weights, pool, dep, units, margin, t0 + budget, 400000 + seed * 1000)
    except multiprocessing.TimeoutError:
        out["late"] = True
    out["seconds"] = round(time.time() - t0, 1)
    return out


def _search(out, usual, weights, pool, dep, units, margin, until, dice):
    """The steps of adapt(): puts the result in `out`."""
    # 1. the surprise attack alone: climb over swaps within the Panzergruppe
    ideas, cur = [], usual
    for k in range(4):
        near = neighbours(cur, "Axis", dep, units, PANZERGRUPPE)
        v = evaluate(pool, [cur] + [s for _, s in near], range(dice, dice + 8), 0, weights, until)
        out["tried"] += len(near)
        top = sorted(range(1, len(v)), key=lambda i: -v[i])
        if k == 0:
            ideas += [near[i - 1][1] for i in top[:3] if v[i] > v[0] + 0.05]
        if v[top[0]] < v[0] + 0.05:
            break
        cur = near[top[0] - 1][1]
        ideas.append(cur)
    # 2. every one-step change of any formation, through turn 1
    near = neighbours(usual, "Axis", dep, units)
    v = evaluate(pool, [usual] + [s for _, s in near], range(dice + 100, dice + 106), 1, weights, until)
    out["tried"] += len(near)
    ideas += [near[i - 1][1] for i in sorted(range(1, len(v)), key=lambda i: -v[i])[:5] if v[i] > v[0]]
    ideas = [s for i, s in enumerate(ideas) if s != usual and s not in ideas[:i]]
    if not ideas:
        return
    # 3. through turn 2, all on the same dice
    v = evaluate(pool, [usual] + ideas, range(dice + 200, dice + 220), 2, weights, until)
    best = max(range(1, len(v)), key=lambda i: v[i])
    if v[best] < v[0] + margin:
        return
    # 4. and once more on fresh dice
    chosen = ideas[best - 1]
    a, b = evaluate(pool, [usual, chosen], range(dice + 300, dice + 350), 2, weights, until)
    if b < a + margin or not legal(chosen, "Axis", dep, units):
        return
    out["setup"] = chosen
    out["gain"] = round(b - a, 2)
    out["changed"] = {n: (usual[(s, n)], h) for (s, n), h in chosen.items() if usual[(s, n)] != h}
    return
