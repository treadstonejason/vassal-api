"""
bench_raid.py - how well the AI holds its supply line against a Soviet player who slips units
behind the German front to cut the railroad (3.3: one Soviet unit on the line, or next to an
empty stretch of it, stops the Axis LOC there - everything beyond is out of supply).

The "supply-cutter" is a TEST OPPONENT for this benchmark only - not a unit, rule or option of
the game. It is the ordinary Soviet AI, moving under the normal rules, except that in each of
its activations up to two of its units look for a hex they can reach from which they would
cut the Axis line, and go there (what the user did as the Soviet in a real game).
Each game is played twice on the same seed: against the ordinary Soviet and the supply-cutter.

    python bench_raid.py --games 24            # trained weights when they match the code
    python bench_raid.py --games 24 --handset  # both sides on the hand-set weights
    python bench_raid.py --search              # the Axis with the look-ahead (slow)
    python bench_raid.py --axis-file new.json --soviet-file old.json   # each side from its own file
"""
import argparse
import os
import sys
import time
from multiprocessing import Pool, freeze_support

HERE = os.path.dirname(os.path.abspath(__file__))
# BENCH_CODE_DIR: measure the game code in another folder (e.g. an older version)
CODE = os.environ.get("BENCH_CODE_DIR") or HERE
if CODE not in sys.path:
    sys.path.insert(0, CODE)

import ava_engine as E                                   # noqa: E402
import ava_leningrad as A                                # noqa: E402
from ava_ai import DEFAULT_WEIGHTS, Policy, side_weights  # noqa: E402
from ava_sim import SimGame                              # noqa: E402


def axis_cut_off(view):
    """Axis units on the map that cannot trace an LOC right now (3.3)."""
    s = E.Supply(view, "Axis")
    return sum(1 for u in view.units("Axis", "map") if not s.in_supply(u))


def cut_spots(view):
    """{hex: Axis units that would lose their LOC if one Soviet unit stood there}, for the
    empty hexes on or next to the Axis railroad (3.3: the unit blocks its hex and puts every
    empty hex around it in its ZOC)."""
    import copy
    s0 = E.Supply(view, "Axis")
    hm = s0.hm
    rail = s0._axis_rail_set()
    axis = [u for u in view.units("Axis", "map") if u.hex and s0.in_supply(u)]
    if not axis:
        return {}
    cands = set(rail) | {n for r in rail for n in hm.neighbours(r)}
    out = {}
    for h in cands:
        if (h not in hm.pos or hm.is_water(h) or not hm.in_play(h) or h in s0.enemy_hexes
                or h in s0.friendly_hexes):
            continue
        ring = {n for n in hm.neighbours(h) if not hm.is_water(n)}
        s = copy.copy(s0)
        s.enemy_hexes = s0.enemy_hexes | {h}
        s.ezoc = s0.ezoc | ring
        s._blocked = s0._blocked | {h} | {n for n in ring if n not in s0.friendly_hexes}
        s.reach = s._axis_reach()
        s.terminal = {z for z in s.ezoc if z not in s.reach and z not in s.enemy_hexes
                      and not hm.is_water(z) and any(n in s.reach for n in hm.neighbours(z))}
        lost = sum(1 for u in axis if not s.traced(u.hex))
        if lost:
            out[h] = lost
    return out


class SupplyCutterPolicy(Policy):
    """The ordinary Soviet policy, except that up to `raiders` of its fastest units per
    activation work their way round to the hex that cuts off the most Axis units (over several
    activations if need be), and units already cutting the line stay put."""

    def __init__(self, weights=None, raiders=2):
        super().__init__(weights)
        self.raiders = raiders
        self.raids = 0
        self.why = {}

    def activate(self, game, view, hq, units):
        if hq.side == "Soviet" and self.raiders:
            from ava_ai import dist_field
            view = game.view()
            hm = view.game.hexmap
            spots = cut_spots(view)
            keep = set()
            # a unit already cutting the line stays where it is
            base = axis_cut_off(view)
            for u in units:
                if u.kind != "unit" or not u.hex:
                    continue
                old = u.hex
                u.hex = None
                try:
                    if axis_cut_off(game.view()) < base:
                        keep.add(u.id)
                finally:
                    u.hex = old
            # the units nearest a spot worth cutting go first
            near_spot = dist_field(hm, [h for h, n in spots.items() if n >= 3] or list(spots)) if spots else {}
            movers = [u for u in sorted((u for u in units if u.kind == "unit" and u.hex
                                         and u.id not in keep),
                                        key=lambda u: (near_spot.get(u.hex, 99), -(u.movement or 0)))]
            sent = 0
            for u in movers:
                if sent >= self.raiders or not spots:
                    break
                cur = view.by_id.get(u.id, u)
                opts = dict(A.View.reachable(view, cur))
                for h, mp in E.reachable_strategic(view, cur).items():
                    opts.setdefault(h, mp)
                opts = {h: c for h, c in opts.items() if h == cur.hex or view.stack_room(h, "Soviet") > 0}
                here = [(spots[h], h) for h in opts if h in spots]
                if here:
                    dest = max(here)[1]
                else:
                    # head for the best spot, worth less the further away it is
                    d0 = dist_field(hm, [cur.hex])
                    goal = max(spots, key=lambda h: spots[h] / (1.0 + d0.get(h, 99)))
                    if d0.get(goal, 99) > 14:
                        self.why["too far"] = self.why.get("too far", 0) + 1
                        continue
                    dg = dist_field(hm, [goal])
                    dest = min(opts, key=lambda h: (dg.get(h, 99), opts[h]))
                    self.why["approach"] = self.why.get("approach", 0) + 1
                if dest == cur.hex:
                    keep.add(u.id)
                    continue
                try:
                    game.move(cur, dest, "move")
                except Exception:
                    continue
                keep.add(u.id)
                sent += 1
                if dest in spots:
                    self.raids += 1
                    game.log.append(f"  SUPPLY CUT {cur.label} -> {dest} cuts off {spots[dest]} Axis unit(s)")
                view = game.view()
                spots = cut_spots(view)
            units = [u for u in units if u.id not in keep]
        super().activate(game, view, hq, units)


def exposure(game):
    """The most Axis units one Soviet unit could cut off by its next move: the best cut spot
    a Soviet unit can actually reach (9.2 movement costs, +2 MP into and out of an Axis ZOC,
    9.3 strategic movement)."""
    v = game.view()
    spots = cut_spots(v)
    if not spots:
        return 0
    reach = set()
    for u in v.units("Soviet", "map", kinds=("unit",)):
        reach.update(A.View.reachable(v, u))
        reach.update(E.reachable_strategic(v, u))
    return max([n for h, n in spots.items() if h in reach] or [0])


def file_weights(side, path=None):
    """The weights in weights_trained.json (or another weights file) whatever code they were
    made for, on top of the hand-set ones (a weight the file lacks keeps its hand-set value)."""
    import json
    from ava_ai import WEIGHTS_FILE
    w = dict(DEFAULT_WEIGHTS)
    with open(path or WEIGHTS_FILE, encoding="utf-8") as f:
        w.update({k: v for k, v in json.load(f).get(side, {}).items() if k in w})
    return w


def play_one(job):
    seed, raid, handset, search, overrides, axis_file, soviet_file = job
    if handset == "file":
        aw, sw = file_weights("Axis"), file_weights("Soviet")
    else:
        aw = DEFAULT_WEIGHTS if handset else side_weights("Axis")
        sw = DEFAULT_WEIGHTS if handset else side_weights("Soviet")
    if axis_file:
        aw = file_weights("Axis", axis_file)
    if soviet_file:
        sw = file_weights("Soviet", soviet_file)
    aw, sw = dict(aw, **overrides), dict(sw, **overrides)
    if search:
        from ava_search import SearchPolicy
        axis = SearchPolicy(aw, opponent_weights=sw, seed=seed)
    else:
        axis = Policy(aw)
    soviet = SupplyCutterPolicy(sw) if raid else Policy(sw)
    g = SimGame(seed=seed)
    expo = []
    vp = g.play(axis, soviet, on_turn=lambda gm: expo.append(exposure(gm)) if gm.turn >= 4 else None)
    losses = sum(1 for line in g.log if line.startswith("  supply loss") and "(Axis)" in line)
    return {"seed": seed, "raid": raid, "vp": vp["total"], "axis_supply_losses": losses,
            "raids": getattr(soviet, "raids", 0), "exposure": sum(expo) / max(1, len(expo))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=24)
    ap.add_argument("--seed", type=int, default=9000)
    ap.add_argument("--handset", action="store_true", help="both sides on the hand-set weights")
    ap.add_argument("--file", action="store_true",
                    help="the weights in weights_trained.json even if made for other code")
    ap.add_argument("--axis-file", metavar="PATH",
                    help="the Axis plays with the Axis weights in this weights file (any code)")
    ap.add_argument("--soviet-file", metavar="PATH",
                    help="the Soviet plays with the Soviet weights in this weights file (any code)")
    ap.add_argument("--search", action="store_true", help="the Axis uses the look-ahead (slow)")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--only", choices=("ordinary", "cutter"),
                    help="play only against the ordinary Soviet, or only the supply-cutter")
    ap.add_argument("--set", action="append", default=[], metavar="WEIGHT=VALUE",
                    help="override one weight for both sides, e.g. --set rail_guard=0.5")
    a = ap.parse_args()
    import ava_ai
    mode = "file" if a.file else a.handset
    overrides = {k: float(v) for k, v in (s.split("=", 1) for s in a.set)}
    axis_file = os.path.abspath(a.axis_file) if a.axis_file else None
    soviet_file = os.path.abspath(a.soviet_file) if a.soviet_file else None
    print(f"weights: {'weights_trained.json as it is' if a.file else 'hand-set' if a.handset else ava_ai.trained_status()}"
          f"{', Axis from ' + axis_file if axis_file else ''}{', Soviet from ' + soviet_file if soviet_file else ''}"
          f"{', Axis look-ahead' if a.search else ''}{', ' + str(overrides) if overrides else ''}; "
          f"{a.games} seeds x (ordinary Soviet, supply-cutter)", flush=True)
    sides = {"ordinary": (False,), "cutter": (True,)}.get(a.only, (False, True))
    jobs = [(a.seed + i, raid, mode, a.search, overrides, axis_file, soviet_file)
            for i in range(a.games) for raid in sides]
    t0 = time.time()
    with Pool(a.workers) as pool:
        res = pool.map(play_one, jobs)
    target = E.vp_target("Leningrad")
    for raid in sides:
        r = [x for x in res if x["raid"] == raid]
        n = len(r)
        print(f"vs {'supply-cutter' if raid else 'ordinary Soviet'}: Axis {sum(x['vp'] for x in r) / n:5.1f} VP, "
              f"wins {sum(x['vp'] >= target for x in r):2d}/{n}, "
              f"Axis supply losses {sum(x['axis_supply_losses'] for x in r) / n:5.2f}/game, "
              f"exposure {sum(x['exposure'] for x in r) / n:4.1f} units"
              + (f", cuts tried {sum(x['raids'] for x in r) / n:4.1f}/game" if raid else ""))
    print("(exposure: the most Axis units one Soviet unit could cut off with its next move, "
          "turns 4-9 average)")
    print(f"({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    freeze_support()
    main()
