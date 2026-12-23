"""
test_review.py - the rule errors of REVIEW-2026-12-22.md, each put right and kept right: one test
per error, named after the rule. Every one of them failed on the engine as it was before.

    python test_review.py
"""
import unittest

import reds_turn as T
from test_engine import empty, put

MOSCOW, PETROGRAD, WARSAW, KIEV = "2313", "1611", "1221", "1920"


def named(g, name):
    return next(h for h, v in g.M.hexes.items() if v["name"] == name)


class Quiet(T.Player):
    """Does nothing on its own; `ret` = where it wants to retreat, `go` = advance after combat."""

    def __init__(self, ret=None, go=False):
        self.ret, self.go, self.asked = ret, go, []

    def retreat(self, g, uid, ends):
        self.asked.append(dict(ends))
        return self.ret if self.ret else super().retreat(g, uid, ends)

    def advance(self, g, survivors, target):
        return list(survivors) if self.go else []


def players(red=None, white=None):
    return {"Red": red or Quiet(), "White": white or Quiet()}


class Movement(unittest.TestCase):
    def test_9_1_two_full_stacks_change_places(self):
        """9.1: the limits count when the movement step ends, not after every move."""
        g = empty("8")
        put(g, "R1A", MOSCOW), put(g, "R3A", "2314")
        act = T.Activation(g, g.M.front(MOSCOW), players(), set())
        self.assertEqual(sorted(act.units), ["R1A", "R3A"])
        self.assertFalse(g.stacking_ok(MOSCOW, "Red", ["R3A"]))
        self.assertTrue(act.move("R1A", "2314"))
        self.assertTrue(act.move("R3A", MOSCOW))
        act.end()
        self.assertEqual((g.loc["R1A"], g.loc["R3A"]), ("2314", MOSCOW))

    def test_9_1_the_owner_chooses_the_excess(self):
        g = empty("8")
        put(g, "R1A", "2314"), put(g, "R3A", "2314")
        red = Quiet()
        red.excess = lambda g, side, options: "R1A"
        T.enforce_stacking(g, "Red", players(red))
        self.assertFalse(g.on_map("R1A"))
        self.assertTrue(g.on_map("R3A"))

    def test_9_7_a_lost_leaders_stacks_wait_for_their_front(self):
        """9.7: the front's own next movement step puts them right, and White picks what goes."""
        g = empty("8")
        h = "2716"
        front = g.M.front(h)
        other_front = next(f for f in T.FRONT_BOXES if f != front and f != "Field Staff")
        put(g, "R1A", h), put(g, "R2A", h)                     # 8 manpower: only a leader allows that
        self.assertFalse(g.stacking_ok(h, "Red"))
        lid = next(u for u in g.loc if g.U[u]["type"] == "leader")
        g.leaders[front] = lid
        g.move_unit(lid, front)
        T.white_event(g, 11, players())                        # "Red leader removed"
        if g.leaders.get(front):                               # (another roll: take him by hand)
            g.leaders[front] = None
            g.move_unit(lid, "pool")
            T.leader_gone(g, front)
        T.Activation(g, other_front, players(), set()).end()
        self.assertTrue(g.on_map("R1A") and g.on_map("R2A"), "another front's activation")
        white = Quiet()
        white.excess = lambda g, side, options: "R2A"
        T.Activation(g, front, players(white=white), set()).end()
        self.assertFalse(g.on_map("R2A"), "White's choice")
        self.assertTrue(g.stacking_ok(h, "Red"))

    def test_10_9_done_after_an_advance(self):
        """10.9: a unit that advances into a front not yet activated is Done, as after a move."""
        g = empty("8")
        put(g, "R1A", "2714"), put(g, "RLAT", "2714"), put(g, "WSIB1", "2814", disordered=True)
        a, b = g.M.front("2714"), g.M.front("2814")
        self.assertNotEqual(a, b)
        act = T.Activation(g, a, players(Quiet(go=True)), {a})
        act.attack(["R1A", "RLAT"], "2814", dice=(6, 1))
        self.assertEqual(g.loc["R1A"], "2814")
        self.assertIn("R1A", g.done)
        self.assertNotIn("R1A", T.group_of(g, b))

    def test_12_3_no_move_that_cuts_its_own_line(self):
        """12.3: the enemy ZOC a unit holds off where it stands counts again once it has left."""
        g = empty("8")
        put(g, "R1A", "2010"), put(g, "WAFSR", "1910"), put(g, "WCAUC", "1910")
        self.assertTrue(g.in_supply("R1A"))
        act = T.Activation(g, g.M.front("2010"), players(), set())
        ends = act.destinations("R1A")
        self.assertGreater(len(ends), 1)
        self.assertNotIn("1909", ends)                         # the engine used to let it go there
        for h in ends:
            k = g.clone()
            k.move_unit("R1A", h)
            k.refresh_control()
            self.assertTrue(k.in_supply("R1A") or any(k.M.is_city(x) for x in ends[h]), h)

    def test_20_5_a_garrison_in_a_city_passed_through(self):
        g = empty("8")
        put(g, "R1A", MOSCOW)
        act = T.Activation(g, g.M.front(MOSCOW), players(), set())
        for h, path in act.destinations("R1A").items():
            through = [x for x in path[1:-1] if g.M.is_city(x)]
            if through:
                break
        self.assertTrue(through)
        self.assertTrue(act.move("R1A", h))
        self.assertTrue(act.garrison("R1A", through[0]))
        self.assertTrue(act.garrison("R1A", MOSCOW), "and one where it began")
        self.assertFalse(act.garrison("R1A", MOSCOW), "one a city")

    def test_8_3_konarmiia_retreats_through_zoc(self):
        g = empty("8")
        for u, hurt in (("R1KON", False), ("R2KON", True)):
            k = g.clone()
            put(k, u, "2516")
            for w, h in (("WAFSR", "2515"), ("WCAUC", "2617"), ("WDON1", "2417")):
                put(k, w, h)
            ends = k.retreat_ends(u, "2516", ["WAFSR"])
            self.assertTrue(ends)
            self.assertEqual(any(extra or dies for _, extra, dies in ends.values()), hurt, u)


class Combat(unittest.TestCase):
    def test_11_6_8_units_that_fell_back_do_not_defend(self):
        g = empty("8")
        put(g, "WAFSR", "2717"), put(g, "WCAUC", "2717")
        g.fell_back.add("WAFSR")
        self.assertEqual(g.defenders("2717", "Red"), ["WCAUC"])
        act = T.Activation(g, "South", players(), set())
        put(g, "R1A", "2716"), put(g, "RLAT", "2716")
        act.units, act.supplied = ["R1A", "RLAT"], {"R1A": True, "RLAT": True}
        g.fell_back.add("WAFSR")
        r = act.attack(["R1A", "RLAT"], "2717", dice=(6, 1))
        self.assertIn("d", r["result"].lower())
        self.assertFalse(g.on_map("WAFSR"), "any result on the defender ends it")

    def test_11_6_2_a_retreat_ends_in_supply_if_it_can(self):
        """The owner is only offered the ends in supply while there are any."""
        shown = 0
        for h in ("2516", "2616", "2715", "2614", "2816", "2417", "2915", "3014", "3112"):
            for f in empty().M.neighbours(h):
                g = empty("8")
                put(g, "R1A", MOSCOW), put(g, "R2A", h), put(g, "WAFSR", f), put(g, "WCAUC", f)
                if not g.may_attack("WAFSR", h) or not g.in_supply("R2A"):
                    continue
                every = {e: v for e, v in g.retreat_ends("R2A", h, ["WAFSR", "WCAUC"]).items() if not v[1] and not v[2]}
                good = {e for e in every if g.supplied_after("R2A", [h, e])}
                if not good or len(good) == len(every):
                    continue
                red = Quiet()
                act = T.Activation(g, "AFSR", players(red), set())
                act.attack(["WAFSR", "WCAUC"], h, dice=(6, 1))
                if red.asked:
                    shown += 1
                    self.assertLessEqual(set(red.asked[0]), good)
        self.assertGreater(shown, 0)

    def test_17_3_the_baltic_flotilla_helps_latvia(self):
        g = empty("8")
        put(g, "NLATV", "1315"), put(g, "WVDG", "1314")
        g.move_unit("WNFBAL", "avail")
        g.freikorps = True                                     # his random event has come
        act = T.Activation(g, "Northwest", players(), set())
        act.units, act.supplied = ["WVDG"], {"WVDG": True}
        self.assertTrue(g.may_attack("WVDG", "1315"))
        act.attack(["WVDG"], "1315", dice=(3, 3))
        self.assertIn("WNFBAL", g.used)


class SeasAndSupply(unittest.TestCase):
    PORTS = ("Riga", "Kandalaksha", "Petrograd", "Taganrog", "Baku")

    def test_2_2_every_port_is_coastal(self):
        g = empty()
        for name in self.PORTS + ("Petrovsk",):
            v = g.M.hexes[named(g, name)]
            self.assertIn(v["port"], v["coast"], name)
        self.assertTrue(all(v["port"] in v["coast"] for v in g.M.hexes.values() if v["port"]))

    def test_12_6_supply_by_sea_in_baku(self):
        g = empty("8")
        put(g, "WSIB1", named(g, "Baku"))                      # no line of its own there but the coast
        g.sea["Caspian"] = "White"
        self.assertTrue(g.in_supply("WSIB1"))
        g.sea["Caspian"] = "Red"
        self.assertFalse(g.in_supply("WSIB1"))

    def test_13_3_a_sea_changes_hands_after_the_withdrawal(self):
        g = empty("12")
        g.withdrawal = 2
        g.sea["White"] = "White"
        put(g, "R1A", named(g, "Archangel"))
        g.refresh_control()
        self.assertEqual(g.sea["White"], "Red")

    def test_13_3_not_before_it(self):
        g = empty("8")
        g.withdrawal = 1
        g.sea["White"] = "White"
        put(g, "R1A", named(g, "Archangel"))
        g.refresh_control()
        self.assertEqual(g.sea["White"], "White")

    def test_14_1_red_reinforcements_need_moscow(self):
        g = empty("A")
        g.move_unit("R13A", "off")
        self.assertTrue(T.reinforcement_hexes(g, "R13A"))
        put(g, "WAFSR", MOSCOW)
        g.refresh_control()
        self.assertEqual(T.reinforcement_hexes(g, "R13A"), [], "a line to Tashkent is not enough")

    def test_14_1_polish_reinforcements_need_warsaw(self):
        g = empty("C")
        g.poland = "war"
        free = set(T.reinforcement_hexes(g, "PL1"))
        self.assertIn(WARSAW, free)
        self.assertGreater(len(free), 1)
        for h in g.M.neighbours(WARSAW):                       # Warsaw shut in: only Warsaw itself
            if g.M.is_land(h):
                g.move_unit(next(u for u in g.loc if g.loc[u] == "off" and g.U[u]["type"] == "infantry" and g.U[u]["side"] == "Red"), h)
        self.assertEqual(set(T.reinforcement_hexes(g, "PL1")), {WARSAW})


class Poland(unittest.TestCase):
    def test_15_1_white_moves_the_neutral_poles(self):
        g = empty("8")
        self.assertEqual(g.poland, "neutral")
        put(g, "PL1", WARSAW)
        act = T.Activation(g, "Polish", players(), set())
        self.assertIn("PL1", act.units)
        ends = act.destinations("PL1")
        self.assertGreater(len(ends), 1)
        for h in ends:
            self.assertTrue(g.M.region(h) == "Poland" or any(g.M.region(n) == "Poland" for n in g.M.neighbours(h)), h)
        act.end()
        self.assertEqual(g.side("PL1"), "Neutral")

    def test_15_1_neutral_poles_rally(self):
        n = 0
        for seed in range(60):
            g = empty("8", seed)
            put(g, "PL1", WARSAW, disordered=True)
            T.logistics(g, players())
            n += not g.dis["PL1"]
        self.assertTrue(1 <= n <= 30, n)                       # a 1 on one die

    def vistula(self, supplied):
        g = empty("16")
        g.poland = "war"
        put(g, "PL1", WARSAW, disordered=True)
        put(g, "R1A", "1320")
        if not supplied:
            for h in g.M.neighbours("1320"):
                if g.M.is_land(h) and not g.at.get(h):
                    g.move_unit(next(u for u in ("PL3", "PL4", "PL5", "PL6", "WAFSR", "WCAUC") if not g.on_map(u)), h)
        for u in ("WTANK1", "WAT1"):
            g.move_unit(u, "box")
        g.refresh_control()
        self.assertEqual(g.in_supply("R1A"), supplied)
        T.logistics(g, players())
        return g

    def test_15_3_the_miracle_needs_supplied_reds(self):
        self.assertFalse(self.vistula(False).vistula_used)

    def test_15_3_a_tank_and_a_train_come_with_it(self):
        g = self.vistula(True)
        self.assertTrue(g.vistula_used)
        self.assertTrue(g.on_map("WTANK1"))
        self.assertEqual(g.M.region(g.loc["WTANK1"]), "Poland")
        self.assertTrue(g.on_map("WAT1"))

    def test_15_5_riga_counts_for_nothing_after_peace(self):
        g = empty("F")
        riga = named(g, "Riga")
        g.control[riga] = "Red"
        self.assertTrue(g.counts_as_resource(riga))
        before = g.resources("Red")
        g.poland = "peace"
        self.assertFalse(g.counts_as_resource(riga))
        self.assertEqual(g.resources("Red"), before - 1)


class ComingBack(unittest.TestCase):
    def test_14_3_the_ukrainian_garrison(self):
        g = empty("D")
        put(g, "NUKR", KIEV)
        g.eliminate("NUKR")
        g.control[KIEV] = None
        T.replacements(g, players())
        self.assertEqual(g.loc["NUKR"], KIEV)

    def test_14_5_makhno_whichever_side_he_died_on(self):
        for side in ("Red", "White"):
            g = empty("D")
            put(g, "MAKHNO", "2522", disordered=True)
            g.makhno_side = side
            g.eliminate("MAKHNO")
            T.replacements(g, players())
            self.assertTrue(g.on_map("MAKHNO"), side)


class WhiteEvent5(unittest.TestCase):
    """20.2, 20.4: the two markers did nothing before."""

    def test_20_4_a_raider_rides_through_zoc_and_needs_no_supply(self):
        g = empty("8")
        put(g, "WDON1", "2720"), put(g, "R1A", MOSCOW), put(g, "R2A", "2718"), put(g, "R3A", "2618")
        act = T.Activation(g, "AFSR", players(), set())
        self.assertFalse(act.raid("WDON1"), "no marker yet")
        g.markers["cavalry_raid"] = True
        before = set(act.destinations("WDON1"))
        self.assertTrue(act.raid("WDON1"))
        self.assertFalse(g.markers["cavalry_raid"])
        self.assertIn("WDON1", g.raiding)
        self.assertGreater(len(set(act.destinations("WDON1")) - before), 0)
        self.assertTrue(g.in_supply("WDON1"))

    def test_20_4_the_marker_comes_off_when_white_likes(self):
        for off in (True, False):
            g = empty("8")
            put(g, "WDON1", named(g, "Rostov"))
            g.raiding.add("WDON1")
            white = Quiet()
            white.end_raid = lambda g, uid: off
            T.logistics(g, players(white=white))
            self.assertEqual("WDON1" in g.raiding, not off)

    def test_20_2_a_landing(self):
        g = empty("8")
        port = named(g, "Novorossiisk")
        put(g, "WAFSR", port), put(g, "WDON1", port)
        g.markers["amphib"] = True
        act = T.Activation(g, "AFSR", players(), set())
        hexes = act.landings("WAFSR")
        self.assertTrue(hexes)
        self.assertTrue(all("Black" in g.M.hexes[h]["coast"] and not g.at.get(h) for h in hexes))
        self.assertFalse(act.land(["WAFSR", "WDON1"], hexes[0]), "no mixed forces")
        self.assertTrue(act.land(["WAFSR"], hexes[0]))
        self.assertEqual(g.loc["WAFSR"], hexes[0])
        self.assertFalse(g.markers["amphib"])
        self.assertEqual(act.destinations("WAFSR"), {}, "it may not move after landing")

    def test_7_7_white_is_told_reds_chits(self):
        g = empty("8")
        put(g, "R1A", MOSCOW), put(g, "WAFSR", "2720")
        T.action_phase(g, players())
        self.assertTrue(any("Red's chits this turn (7.7)" in line for line in g.log))


if __name__ == "__main__":
    unittest.main(verbosity=1)
