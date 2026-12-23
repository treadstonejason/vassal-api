"""
playoff.py - play Reds! games between players in the simulator and print the results.

    python playoff.py                       # AI vs AI, 8 games, long scenario
    python playoff.py --red ai --white random --games 20
    python playoff.py --red ai --white passive --scenario 1918-19 --games 12

Players: ai (trained weights from general/red.txt, white.txt), ai0 (the original weights), random, passive. Uses every core. Only the Python standard library is used.
"""
import argparse
import random
import time
from collections import Counter
from multiprocessing import Pool

from reds_game import Game
import reds_turn as T
from reds_ai import AI, W


class RandomPlayer(T.Player):
    """Random legal choices (also used by the tests)."""

    def __init__(self, seed):
        self.r = random.Random(seed)

    def pick(self, g, what, options):
        return self.r.choice(options) if options else None

    def red_chits(self, g, fronts):
        return self.r.sample(fronts, min(2, len(fronts)))

    def first_chit(self, g, side, chits):
        return self.r.choice(chits)

    def field_staff(self, g, fronts):
        return self.r.choice(fronts) if fronts else None

    def red_train(self, g, options):
        return self.r.choice(options) if options else None

    def strategic(self, g, side, sm):
        units = [u for u in g.loc if g.on_map(u) and g.side(u) == side and g.is_type(u, "infantry", "cavalry")]
        for u in self.r.sample(units, min(4, len(units))):
            for mode in ("rail", "sea", "river"):
                reach = sorted(sm.reach(u, mode))
                if reach and getattr(sm, mode)(u, self.r.choice(reach)):
                    break

    def activate(self, g, act):
        for u in list(act.units):
            if act.can_raid(u) and self.r.random() < 0.3:
                act.raid(u)
            d = act.landings(u)
            if d and self.r.random() < 0.5 and act.land([u], self.r.choice(d)):
                continue
            if self.r.random() < 0.5:
                d = sorted(act.all_destinations(u) if self.r.random() < 0.3 else act.destinations(u))
                if d:
                    act.move(u, self.r.choice(d))
                d = act.garrison_cities(u)
                if d and self.r.random() < 0.3:
                    act.garrison(u, self.r.choice(d))
        targets = {}
        for u in act.units:
            if g.on_map(u):
                for n in g.M.neighbours(g.loc[u]):
                    if g.may_attack(u, n):
                        targets.setdefault(n, []).append(u)
        for t, atts in targets.items():
            atts = [a for a in atts if g.on_map(a) and a not in act.attacked and g.may_attack(a, t)]
            if atts and self.r.random() < 0.7:
                if any(g.is_type(a, "partisan") for a in atts):
                    atts = [a for a in atts if g.is_type(a, "partisan")][:1]
                act.attack(atts, t)

    def retreat(self, g, uid, ends):
        return self.r.choice(sorted(ends)) if ends else None

    def advance(self, g, survivors, target):
        return [u for u in survivors if self.r.random() < 0.5]

    def remove_garrisons(self, g, side, garrisons):
        return [u for u in garrisons if self.r.random() < 0.1]

    def raid_or_amphib(self, g):
        return "cavalry_raid" if self.r.random() < 0.5 else "amphib"

    def end_raid(self, g, uid):
        return self.r.random() < 0.5

    def excess(self, g, side, options):
        return self.r.choice(options)

    def reinforce(self, g, uid, hexes):
        return self.r.choice(hexes) if hexes else None


def make(kind, side, seed):
    if kind == "ai":
        return AI(side, seed=seed)
    if kind == "ai0":
        return AI(side, weights=dict(W), seed=seed)
    if kind == "random":
        return RandomPlayer(seed)
    return T.Player()


def one(args):
    red, white, scenario, seed = args
    g = Game(scenario=scenario, seed=seed)
    players = {"Red": make(red, "Red", seed), "White": make(white, "White", seed + 1)}
    t = time.time()
    T.play_game(g, players)
    return {"seed": seed, "winner": g.winner, "turn": g.turn, "withdrawal": g.withdrawal,
            "red_res": g.resources("Red"), "white_res": g.resources("White"), "secs": time.time() - t}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--red", default="ai")
    ap.add_argument("--white", default="ai")
    ap.add_argument("--games", type=int, default=8)
    ap.add_argument("--scenario", default="1918-21")
    ap.add_argument("--seed", type=int, default=1000)
    a = ap.parse_args()
    jobs = [(a.red, a.white, a.scenario, a.seed + i) for i in range(a.games)]
    with Pool() as pool:
        res = pool.map(one, jobs)
    wins = Counter(r["winner"] for r in res)
    print(f"{a.red} (Red) vs {a.white} (White), {a.scenario}, {a.games} games: {dict(wins)}")
    print("  ends:", dict(Counter(r["turn"] for r in res)),
          "| major withdrawal in", sum(1 for r in res if r["withdrawal"] >= 2),
          "| avg resources Red %.1f White %.1f" % (sum(r["red_res"] for r in res) / len(res), sum(r["white_res"] for r in res) / len(res)),
          "| %.1f s a game" % (sum(r["secs"] for r in res) / len(res)))


if __name__ == "__main__":
    main()
