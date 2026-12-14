"""
playoff.py - the AI plays itself in the simulator, and prints the results.

Each side uses the weights the live game would use: trained ones from weights_trained.json
when they were made from exactly this code, otherwise the hand-set ones.

    python playoff.py                 # 20 games, one line each and a summary
    python playoff.py --show          # one game, move by move
    python playoff.py --handset       # both sides with the hand-set weights
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_engine as E                                   # noqa: E402
from ava_ai import DEFAULT_WEIGHTS, Policy, side_weights  # noqa: E402
from ava_sim import SimGame                              # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", type=int, default=4242)
    ap.add_argument("--show", action="store_true", help="one game, every step")
    ap.add_argument("--handset", action="store_true", help="ignore trained weights")
    a = ap.parse_args()
    axis_w = DEFAULT_WEIGHTS if a.handset else side_weights("Axis")
    soviet_w = DEFAULT_WEIGHTS if a.handset else side_weights("Soviet")
    print(f"Axis weights: {'trained' if axis_w != DEFAULT_WEIGHTS else 'hand-set'}, "
          f"Soviet weights: {'trained' if soviet_w != DEFAULT_WEIGHTS else 'hand-set'}")
    target = E.vp_target("Leningrad")
    games = 1 if a.show else a.games
    vps = []
    for i in range(games):
        g = SimGame(seed=a.seed + i)
        vp = g.play(Policy(axis_w), Policy(soviet_w))
        vps.append(vp["total"])
        if a.show:
            print("\n".join("  " + line for line in g.log))
        cities = [h for h, _, _ in vp["major_cities"]]
        print(f"game {i + 1:2d}: Axis {vp['total']:3d} VP  {'AXIS' if vp['total'] >= target else 'SOVIET'} wins"
              f"  cities {cities}  German mech {vp['german_mech']}  Soviet mech lost {vp['soviet_mech_dead']}")
    print(f"\nAxis mean {sum(vps) / len(vps):.1f} VP (needs {target}); "
          f"Axis wins {sum(v >= target for v in vps)} of {len(vps)}")


if __name__ == "__main__":
    main()
