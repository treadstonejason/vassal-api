"""
test_ai.py - the AI: its combat arithmetic agrees with the engine, it plays whole games,
it wins against random play, and a game replays exactly from its seed.

    python test_ai.py
"""
import unittest

from reds_game import Game, TURNS
import reds_turn as T
from reds_ai import AI
from playoff import RandomPlayer
from test_engine import empty, put


class Arithmetic(unittest.TestCase):
    def test_column_matches_engine(self):
        ai = AI("White")
        cases = [
            (["WAFSR"], {"WAFSR": "3013"}, "2913", [("R1A", "2913", True)]),
            (["WCAUC", "WDON1", "WALEK"], {"WCAUC": "2314", "WDON1": "2414", "WALEK": "2214"}, "2313", [("R16A", "2313", False)]),
            (["WCZ1"], {"WCZ1": "3011"}, "2910", [("R1A", "2910", False)]),
        ]
        for att, appr, target, dfn in cases:
            g = empty()
            for u, h, d in dfn:
                put(g, u, h, d)
            for u, h in appr.items():
                put(g, u, h, u == "WALEK")
            plan = g.combat_plan(att, target)
            self.assertEqual(ai.column(g, "White", att, appr, target), g.odds_column(plan), target)

    def test_expected_value_signs(self):
        ai = AI("White")
        g = empty()
        put(g, "R1A", "2913", True)
        put(g, "WAFSR", "3013")
        put(g, "WCAUC", "3014")
        put(g, "WDON1", "2914")
        good = ai.attack_ev(g, "White", ["WAFSR", "WCAUC", "WDON1"], {"WAFSR": "3013", "WCAUC": "3014", "WDON1": "2914"}, "2913")
        self.assertGreater(good, 0)                      # three units on a disordered army
        g2 = empty()
        put(g2, "R1A", "2913")
        put(g2, "R2A", "2913")
        put(g2, "WIG9", "3013")
        g2.dis["R2A"] = False
        bad = ai.attack_ev(g2, "White", ["WIG9"], {"WIG9": "3013"}, "2913")
        self.assertLess(bad, good)

    def test_exposure_terrain(self):
        ai = AI("Red")
        g = empty()
        for u, h in [("WAFSR", "2513"), ("WCAUC", "2513"), ("WDON1", "2514")]:
            put(g, u, h)
        open_ground = ai.exposure(g, "R1A", "2414", "Red")
        city = ai.exposure(g, "R1A", "2313", "Red")
        self.assertLess(city, open_ground)               # Moscow's 1L helps the defender
        far = ai.exposure(g, "R1A", "1811", "Red")
        self.assertEqual(far, 0.0)                        # nobody can reach it


class Games(unittest.TestCase):
    def test_white_ai_beats_random(self):
        for seed in (11, 12):
            g = Game(seed=seed)
            T.play_game(g, {"Red": RandomPlayer(seed), "White": AI("White", seed=seed)})
            self.assertEqual(g.winner, "White", seed)

    def test_red_ai_forces_withdrawal_against_random(self):
        for seed in (21, 22):
            g = Game(seed=seed)
            T.play_game(g, {"Red": AI("Red", seed=seed), "White": RandomPlayer(seed)})
            self.assertEqual(g.withdrawal, 2, seed)

    def test_replays_exactly(self):
        logs = []
        for _ in range(2):
            g = Game(seed=5)
            players = {"Red": AI("Red", seed=1), "White": AI("White", seed=2)}
            for _ in range(8):
                T.play_turn(g, players)
            logs.append(list(g.log))
        self.assertEqual(logs[0], logs[1])


if __name__ == "__main__":
    unittest.main(verbosity=1)
