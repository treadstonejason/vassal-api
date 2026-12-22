"""
test_turn.py - the sequence of play: phases, events, logistics, strategic turns, and whole
games played with random legal moves to check that no rule is broken along the way.

    python test_turn.py
"""
import random
import unittest

from reds_game import Game, TURNS
import reds_turn as T


class RandomPlayer(T.Player):
    """Random legal choices: moves about half the active units, attacks when it can."""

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

    def leader_box(self, g, leader):
        return self.r.choice(["Field Staff", "roll"])

    def red_train(self, g, options):
        return self.r.choice(options) if options else None

    def strategic(self, g, side, sm):
        units = [u for u in g.loc if g.on_map(u) and g.side(u) == side and g.is_type(u, "infantry", "cavalry")]
        for u in self.r.sample(units, min(4, len(units))):
            for mode in ("rail", "sea", "river"):
                reach = sorted(g.strat_reach(u, mode))
                if reach and getattr(sm, mode)(u, self.r.choice(reach)):
                    break

    def activate(self, g, act):
        for u in list(act.units):
            if self.r.random() < 0.5:
                d = sorted(act.destinations(u))
                if d:
                    act.move(u, self.r.choice(d))
                    if g.M.is_city(g.loc[u]) and self.r.random() < 0.3:
                        act.garrison(u, g.loc[u])
        targets = {}
        for u in act.units:
            if g.on_map(u) and u not in act.attacked:
                for n in g.M.neighbours(g.loc[u]):
                    if g.may_attack(u, n):
                        targets.setdefault(n, []).append(u)
        for t, atts in targets.items():
            atts = [a for a in atts if g.on_map(a) and a not in act.attacked and g.may_attack(a, t)]
            if atts and self.r.random() < 0.7:
                if any(g.is_type(a, "partisan") for a in atts):
                    atts = [a for a in atts if g.is_type(a, "partisan")][:1]
                act.attack(atts, t)

    def advance(self, g, survivors, target):
        return [u for u in survivors if self.r.random() < 0.5][:2]

    def remove_garrisons(self, g, side, garrisons):
        return [x for x in garrisons if self.r.random() < 0.1]

    def reinforce(self, g, uid, hexes):
        return self.r.choice(hexes) if hexes else None


def check_board(tc, g):
    for h, ids in g.at.items():
        if not ids:
            continue
        sides = {g.side(u) for u in ids}
        tc.assertFalse("Red" in sides and "White" in sides, (g.turn, h, ids))
        for side in ("Red", "White"):
            if any(g.side(u) == side for u in ids):
                tc.assertTrue(g.stacking_ok(h, side), (g.turn, h, ids))
        tc.assertTrue(g.M.is_land(h) or (g.winter() and g.M.terrain(h) == "lake"), (g.turn, h, ids))
    for uid, l in g.loc.items():
        if l and l[0].isdigit():
            tc.assertIn(uid, g.at[l])


class Phases(unittest.TestCase):
    def test_initiative_6_1(self):
        g = Game(seed=2)
        T.initiative(g)
        self.assertEqual(g.initiative, "White")             # turn 1
        g.turn_i = TURNS.index("2")
        wins = {"Red": 0, "White": 0}
        for s in range(400):
            g.rng.seed(s)
            T.initiative(g)
            wins[g.initiative] += 1
        self.assertTrue(150 < wins["Red"] < 250)            # even without a leader
        g.leaders["Field Staff"] = "LFRUN"
        wins = {"Red": 0, "White": 0}
        for s in range(400):
            g.rng.seed(s)
            T.initiative(g)
            wins[g.initiative] += 1
        self.assertGreater(wins["Red"], 230)                # +1 with a Field Staff leader

    def test_white_chits_7_5(self):
        g = Game(seed=2)
        self.assertEqual(T.active_white_chits(g), ["AFSR", "AIF", "Siberian", "North & Islamic"])
        g.turn_i = TURNS.index("5")
        self.assertIn("Polish", T.active_white_chits(g))
        g.withdrawal = 2
        self.assertNotIn("AIF", T.active_white_chits(g))

    def test_done_marker_10_9(self):
        g = Game(seed=2)
        g.turn_i = TURNS.index("2")
        act = T.Activation(g, "East", {"Red": T.Player(), "White": T.Player()}, {"East"})
        moved = False
        for u in act.units:
            for h in act.destinations(u):
                if g.M.front(h) not in ("East",):
                    act.move(u, h)
                    self.assertIn(u, g.done)
                    moved = True
                    break
            if moved:
                break
        self.assertTrue(moved)

    def test_logistics_out_of_supply_12_9(self):
        g = Game(seed=2)
        T.logistics(g, {"Red": T.Player(), "White": T.Player()})
        self.assertTrue(g.dis["R11A"] and g.dis["R12A"])     # the cut-off North Caucasus armies

    def test_red_train_rally(self):
        g = Game(seed=2)
        g.dis["R1A"] = True
        g.red_train = g.loc["R1A"]
        self.assertEqual(T.rally_number(g, "R1A"), 6)
        g.red_train = "2313"
        self.assertEqual(T.rally_number(g, "R1A"), 2)

    def test_rally_modifiers(self):
        g = Game(seed=2)
        self.assertEqual(T.rally_number(g, "WAFSR"), 2)
        g.wrangel = True
        self.assertEqual(T.rally_number(g, "WAFSR"), 3)      # Wrangel: -1 on the die
        g.events.add("corruption")
        self.assertEqual(T.rally_number(g, "WAFSR"), 2)
        self.assertEqual(T.rally_number(g, "AARCH"), 3)      # AIF 1-3
        g.withdrawal = 2
        self.assertEqual(T.rally_number(g, "WSIB1"), 0)      # 1, corrupted

    def test_events_12_and_2(self):
        g = Game(seed=2)
        T.white_event(g, 12, {"Red": T.Player(), "White": T.Player()})
        self.assertFalse(g.wrangel)                          # only after turn C
        g.turn_i = TURNS.index("8")
        T.white_event(g, 12, {"Red": T.Player(), "White": T.Player()})
        self.assertTrue(g.wrangel)
        g.initiative = "White"
        T.red_event(g, 2, {"Red": T.Player(), "White": T.Player()})
        self.assertEqual(g.initiative, "Red")


class StrategicTurns(unittest.TestCase):
    def test_turn_A_reinforcements_14_1(self):
        g = Game(seed=2)
        g.turn_i = TURNS.index("A")
        T.reinforcements(g, {"Red": T.Player(), "White": T.Player()})
        for u in ("R13A", "R14A", "R15A", "R16A", "WAFSR"):
            self.assertTrue(g.on_map(u) or g.arrive[u][0] == "B", u)
        self.assertTrue(g.on_map("R13A"))

    def test_turn_B_13_2(self):
        g = Game(seed=2)
        g.turn_i = TURNS.index("B")
        T.strategic_turn(g, {"Red": T.Player(), "White": T.Player()})
        for name in ("Reval", "Batum", "Sevastopol"):
            self.assertEqual(g.controller(g.M.by_name(name)), "White", name)
        self.assertEqual(g.controller(g.M.by_name("Kharkov")), "Red")
        self.assertEqual(g.loc["NUKR"], "1920")
        self.assertEqual(g.loc["MAKHNO"], "2522")

    def test_withdrawal_18(self):
        g = Game(seed=2)
        g.turn_i = TURNS.index("C")
        g.control[g.M.by_name("Simbirsk")] = "Red"
        g.control[g.M.by_name("Izhevsk")] = "Red"
        T.allied_withdrawal(g)
        self.assertEqual(g.withdrawal, 1)
        self.assertEqual(g.loc["WCZ1"], "gone")
        g.turn_i = TURNS.index("D")
        T.allied_withdrawal(g)
        self.assertEqual(g.withdrawal, 2)
        self.assertEqual(g.loc["AARCH"], "gone")

    def test_white_automatic_victory_4_3(self):
        g = Game(seed=2)
        g.control["2313"] = "White"
        T.victory_check(g)
        self.assertEqual(g.winner, "White")

    def test_short_scenario_4_4(self):
        g = Game(scenario="1918-19", seed=2)
        g.turn_i = TURNS.index("E")
        g.withdrawal = 2
        T.victory_check(g, final=True)
        self.assertEqual(g.winner, "Red")


class WholeGames(unittest.TestCase):
    def test_passive_game_ends(self):
        g = Game(seed=3)
        T.play_game(g, {"Red": T.Player(), "White": T.Player()})
        self.assertEqual(g.winner, "White")                 # Red never attacks: no Red victory

    def test_random_games_keep_the_rules(self):
        for seed in range(6):
            g = Game(seed=seed)
            players = {"Red": RandomPlayer(seed), "White": RandomPlayer(seed + 100)}
            n = 0
            while not g.winner and n < 40:
                T.play_turn(g, players)
                check_board(self, g)
                n += 1
            self.assertIsNotNone(g.winner, seed)


class OptionalRules(unittest.TestCase):
    """21.1-21.4 and the roll for the Tsar."""

    def event(self, roll, turn="2", **change):
        g = Game(seed=5)
        g.turn_i = TURNS.index(turn)
        for k, v in change.items():
            setattr(g, k, v)
        T.red_event(g, roll, {"Red": T.Player(), "White": T.Player()})
        return g

    def test_tsar_is_rolled_for(self):
        rolls = [Game(seed=s) for s in range(600)]
        self.assertEqual({g.tsar_die for g in rolls}, {1, 2, 3, 4, 5, 6})
        self.assertTrue(all(g.tsar_alive == (g.tsar_die == 1) for g in rolls))
        self.assertIn("Tsar", rolls[0].log[0])

    def test_21_1_divisions_rallied(self):
        for on in (True, False):
            g = Game(seed=1, optional_rules=on)
            self.assertEqual([g.dis[u] for u in ("WDROZ", "WKORN", "WMARK")], [not on] * 3)

    def test_21_1_nobody_else(self):
        a, b = Game(seed=1), Game(seed=1, optional_rules=False)
        self.assertEqual({u for u in a.dis if a.dis[u] != b.dis[u]}, {"WDROZ", "WKORN", "WMARK"})

    def test_21_2_white_has_the_first_two(self):
        for seed in range(40):
            seen = []

            class P(T.Player):
                def activate(self, g, act):
                    seen.append(act.side)
            g = Game(seed=seed)
            T.play_turn(g, {"Red": P(), "White": P()})
            self.assertEqual(seen[:2], ["White", "White"])

    def test_21_3_no_replacements_on_a(self):
        for on, turn, want in ((True, "A", 0), (True, "B", 1), (False, "A", 1)):
            asked = []

            class P(T.Player):
                def replacements(self, g, side, options, n):
                    asked.append(side)
                    return []
            g = Game(seed=1, optional_rules=on)
            g.turn_i = TURNS.index(turn)
            T.strategic_turn(g, {"Red": P(), "White": P()})
            self.assertEqual(bool(asked), bool(want), (on, turn))

    def test_21_4_events_that_cannot_happen(self):
        self.assertEqual(len(self.event(2, turn="1").leaders), 1)                # intrigue on turn 1
        self.assertEqual(self.event(2, turn="1").initiative, "White")
        self.assertEqual(self.event(2).leaders, {})                              # it can happen: no leader
        self.assertEqual(self.event(2).initiative, "Red")
        self.assertEqual(len(self.event(2, initiative="Red").leaders), 1)
        self.assertEqual(len(self.event(9, turn="5").leaders), 1)                # a flotilla in winter
        self.assertEqual(self.event(5).leaders, {})
        g = self.event(7)
        self.assertEqual(g.leaders, {})                                          # a train is free
        for u in ("RAT1", "RAT2", "RAT3", "RAT4", "RAT5"):
            g.move_unit(u, "gone")
        T.red_event(g, 7, {"Red": T.Player(), "White": T.Player()})
        self.assertEqual(len(g.leaders), 1)

    def test_21_4_only_when_in_play(self):
        self.assertEqual(self.event(2, turn="1", optional_rules=False).leaders, {})


if __name__ == "__main__":
    unittest.main(verbosity=1)
