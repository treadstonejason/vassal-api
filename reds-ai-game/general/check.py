"""
check.py - play the same games in the Python engine and in the C++ general and compare them, move
by move: every die (each _randbelow of the game's dice and its answer), every unit put somewhere,
every log line. The first difference is printed with what came before it.

    python general/check.py                      # random players, 20 games of each scenario
    python general/check.py --red ai --white ai --games 8
    python general/check.py --seed 7 --show 40   # one game, 40 lines of context

Players: base (first legal option), random (playoff.RandomPlayer with seeds from the game seed), ai
(reds_ai.AI with its original weights). Needs the C++ program: bash general/build.sh check.
Only the Python standard library is used.
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "python"))

import reds_game                                  # noqa: E402
import reds_turn as T                             # noqa: E402
from reds_game import Game                        # noqa: E402

EXE = os.path.join(HERE, "check.exe" if os.name == "nt" else "check")


def player(kind, side, seed):
    if kind == "base":
        return T.Player(), "base"
    if kind == "random":
        from playoff import RandomPlayer
        s = seed * 2 + (0 if side == "Red" else 1) + 7
        return RandomPlayer(s), f"random:{s}"
    if kind == "ai":
        from reds_ai import AI, W
        return AI(side, weights=dict(W)), "ai"
    raise SystemExit(f"unknown player {kind}")


def python_game(scenario, seed, red, white, basic=False):
    out = []
    g = Game(scenario=scenario, seed=seed, optional_rules=not basic)
    orig_below = g.rng._randbelow

    def below(n):
        r = orig_below(n)
        out.append(f"D {n}={r}")
        return r
    g.rng._randbelow = below
    orig_move = Game.move_unit
    orig_note = Game.note

    def move_unit(self, uid, dest):
        if self is g:
            out.append(f"M {uid}>{dest}")
        return orig_move(self, uid, dest)

    def note(self, text):
        orig_note(self, text)
        if self is g:
            out.append(f"L [{self.turn}] {text}")
    Game.move_unit, Game.note = move_unit, note
    try:
        T.play_game(g, {"Red": red, "White": white})
        out.append(f"END {g.winner} {g.turn}")
    except Exception as e:                         # noqa: BLE001
        out.append(f"ERROR {type(e).__name__}: {e}")
    finally:
        Game.move_unit, Game.note = orig_move, orig_note
    return out


def compare(scenario, seed, red_kind, white_kind, show, basic=False):
    red, rarg = player(red_kind, "Red", seed)
    white, warg = player(white_kind, "White", seed)
    py = python_game(scenario, seed, red, white, basic)
    cpp = subprocess.run([EXE, scenario, str(seed), rarg, warg] + (["basic"] if basic else []), capture_output=True, text=True).stdout.splitlines()
    for i, (a, b) in enumerate(zip(py, cpp)):
        if a != b:
            ctx = "\n".join(f"      {x}" for x in py[max(0, i - show):i])
            return False, f"{scenario} seed {seed}: differs at line {i + 1}\n{ctx}\n  py  {a}\n  cpp {b}"
    if len(py) != len(cpp):
        return False, f"{scenario} seed {seed}: lengths differ ({len(py)} Python, {len(cpp)} C++); last C++ line: {cpp[-1] if cpp else ''}"
    return True, f"{scenario} seed {seed}: identical, {len(py)} lines, {py[-1]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--red", default="random")
    ap.add_argument("--white", default="random")
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", type=int, help="one game only")
    ap.add_argument("--scenario", choices=("1918-21", "1918-19", "both"), default="both")
    ap.add_argument("--show", type=int, default=12)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--basic", action="store_true", help="without the optional rules 21.1-21.4")
    a = ap.parse_args()
    if not os.path.exists(EXE):
        raise SystemExit("build the C++ program first: bash general/build.sh check")
    scen = ["1918-21", "1918-19"] if a.scenario == "both" else [a.scenario]
    seeds = [a.seed] if a.seed is not None else list(range(a.first, a.first + a.games))
    jobs = [(s, n) for n in seeds for s in scen]
    bad = 0
    # the Python games run one at a time (they patch the engine); only the C++ ones would gain from threads
    with ThreadPoolExecutor(max_workers=1) as ex:
        for ok, text in ex.map(lambda j: compare(j[0], j[1], a.red, a.white, a.show, a.basic), jobs):
            print(("OK   " if ok else "DIFF ") + text, flush=True)
            bad += not ok
    print(f"{len(jobs) - bad} of {len(jobs)} games identical")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
