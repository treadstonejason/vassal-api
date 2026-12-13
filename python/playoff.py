"""
playoff.py - make the trained AIs play each other, and print the game.

    python playoff.py                 # trained Axis vs trained Soviet, 10 games
    python playoff.py --show          # one game, move by move
    python playoff.py --default       # compare against the hand-set weights
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ava_ai import DEFAULT_WEIGHTS, Policy   # noqa: E402
from ava_sim import SimGame                   # noqa: E402
import ava_engine as E                        # noqa: E402
AXIS_WIN = 54.0


def load_pair(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if "axis" in data and "soviet" in data:
            return data["axis"], data["soviet"]
    return DEFAULT_WEIGHTS, DEFAULT_WEIGHTS


def play_one(seed, axis_w, soviet_w, show=False):
    game = SimGame(seed=seed)
    if show:
        print(f"--- game seed {seed}, Axis VP at start {game.vp_start} ---")
    vp = game.play(Policy(axis_w), Policy(soviet_w))
    if show:
        for line in game.log:
            print("  ", line)
        print(f"RESULT: Axis {vp['total']} VP (win line {AXIS_WIN:.0f})")
        print(f"  major cities: {vp['major_cities']}")
        print(f"  stand fast  : {vp['stand_fast']}")
        print(f"  german mech on board: {vp['german_mech']}, "
              f"soviet mech eliminated: {vp['soviet_mech_dead']}")
    return vp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default=os.path.join(HERE, "training", "weights_best.json"))
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--default", action="store_true", help="hand-set weights instead of trained")
    ap.add_argument("--seed", type=int, default=4242)
    ap.add_argument("--force", action="store_true", help="use weights from another ruleset anyway")
    a = ap.parse_args()

    axis_w, soviet_w = load_pair(None if a.default else a.weights)
    raw = None
    try:
        raw = json.load(open(a.weights, encoding="utf-8"))
    except Exception:
        pass
    if raw and raw.get("rules") and raw["rules"] != E.rules_version() and not a.force:
        print(f"REFUSING: weights were trained on ruleset {raw['rules']}, current is {E.rules_version()}.")
        print("A rule change invalidates the weights. Retrain, or pass --force to ignore.")
        return 2
    if a.show:
        play_one(a.seed, axis_w, soviet_w, show=True)
        return 0

    axis_wins = 0
    vps = []
    for i in range(a.games):
        vp = play_one(a.seed + i, axis_w, soviet_w)
        vps.append(vp["total"])
        if vp["total"] >= AXIS_WIN:
            axis_wins += 1
    print(f"games          : {a.games}")
    print(f"Axis wins      : {axis_wins}/{a.games}")
    print(f"mean Axis VP   : {sum(vps)/len(vps):.1f}   (win line {AXIS_WIN:.0f})")
    print(f"VP range       : {min(vps)}..{max(vps)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
