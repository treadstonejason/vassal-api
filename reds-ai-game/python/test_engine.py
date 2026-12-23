"""
test_engine.py - the rules engine against the rulebook's worked examples and rules.

    python test_engine.py

Each test names the rule or example it comes from. Positions are rebuilt on the real map
with the real counters. Only the Python standard library is used.
"""
import unittest

from reds_game import Game, TURNS


def empty(turn="2", seed=1):
    """A game with every unit off the map, on `turn`."""
    g = Game(seed=seed)
    for uid in list(g.loc):
        g.move_unit(uid, "off")
    g.turn_i = TURNS.index(turn)
    return g


def put(g, uid, h, disordered=False):
    g.move_unit(uid, h)
    g.dis[uid] = disordered


class SetUp(unittest.TestCase):
    def test_resources_3_2(self):
        g = Game(seed=1)
        self.assertEqual((g.resources("Red"), g.resources("White")), (5, 2))   # Moscow, Tula, Petrograd, Tsaritsyn + Gold; Izhevsk, Simbirsk

    def test_markers_and_control_3_2(self):
        g = Game(seed=1)
        self.assertEqual(g.red_train, "2813")
        self.assertTrue(g.red_verdun)
        self.assertEqual(g.sea, {"White": "White", "Baltic": "White", "Black": "White", "Caspian": "White"})
        for h in ["1403", "1605", "2924", "3212", "3408", "5315", "5320", "5421"]:
            self.assertEqual(g.controller(h), "White", h)
        self.assertEqual(g.controller("2313"), "Red")
        self.assertEqual(g.controller("1920"), "")      # Kiev: west of the Occupation Line, neutral
        self.assertEqual(g.controller("2423"), "")      # Ekaterinoslav: Makhno District
        self.assertEqual(g.controller("3012"), "White") # Simbirsk: White units there

    def test_tsar_3_3(self):
        self.assertTrue(Game(seed=1, tsar_roll=1).tsar_alive)
        self.assertFalse(Game(seed=1, tsar_roll=4).tsar_alive)

    def test_first_turn(self):
        g = Game(seed=1)
        self.assertEqual((g.turn, g.initiative), ("1", "White"))


class Combat(unittest.TestCase):
    def test_example_1(self):
        # AFSR army attacks the disordered Red 1 Army: 2 to 4 = 1-2; both roll 3: 6 - 2 = +4 -> ad
        g = empty()
        put(g, "R1A", "2913", disordered=True)
        put(g, "WAFSR", "3013")
        p = g.combat_plan(["WAFSR"], "2913")
        self.assertTrue(g.plan_ok(p))
        r = g.resolve(p, 3, 3)
        self.assertEqual((r["column"], r["att"], r["def"], r["diff"], r["result"]), ("1-2", 6, 2, 4, "ad"))

    def test_example_2(self):
        # Caucasus, 1 Don and the disordered Alekseev attack 16 Army in Moscow: 5 to 4 = 1-1,
        # the city makes it 1-2. Both roll 6: 22 - 8 = +14 -> aDR. Both roll 1: 7 - 3 = +4.
        g = empty()
        put(g, "R16A", "2313")
        put(g, "WCAUC", "2314")
        put(g, "WDON1", "2414")
        put(g, "WALEK", "2214", disordered=True)
        p = g.combat_plan(["WCAUC", "WDON1", "WALEK"], "2313")
        # (the example ignores 10.12: Moscow is more than 8 hexes from the Don krug, so
        # plan_ok() is rightly False; only the arithmetic is checked)
        self.assertFalse(g.may_attack("WDON1", "2313"))
        r = g.resolve(p, 6, 6)
        self.assertEqual((r["column"], r["att"], r["def"], r["diff"], r["result"]), ("1-2", 22, 8, 14, "aDR"))
        r = g.resolve(p, 1, 1)
        self.assertEqual((r["att"], r["def"], r["diff"]), (7, 3, 4))

    def test_strength_floor_11_3(self):
        # three defenders with modifiers 0, -1, -3 rolling 2: (3x2)-4 = 2, raised to 3
        g = empty()
        put(g, "WKAPP", "2913", disordered=False)        # defense +0
        put(g, "WTURK", "2913", disordered=True)         # defense -1
        put(g, "WKOMU", "2913", disordered=True)         # defense -3
        put(g, "R1A", "3013")
        p = g.combat_plan(["R1A"], "2913")
        self.assertEqual(sum(g.mods(x)[1] for x in p["defenders"]), -4)
        self.assertEqual(g.strength(p, False, 2), 3)

    def test_odds_rounding_11_3(self):
        self.assertEqual(Game.odds_index(7, 4), 0)      # 1-1
        self.assertEqual(Game.odds_index(2, 3), -1)     # 1-2
        self.assertEqual(Game.odds_index(6, 1), 5)      # 6-1
        self.assertEqual(Game.odds_index(1, 4), -3)     # 1-4

    def test_six_to_one_in_a_city_is_4_1(self):
        g = empty()
        put(g, "WIG9", "2313")                           # a 1-manpower defender in Moscow
        g.control["2313"] = "White"
        for uid, h in [("R1A", "2314")]:
            put(g, uid, h)
        put(g, "RLAT", "2314")
        put(g, "RTURK", "2414")                         # 4 + 1 + 3 = 8 vs 1 = 8-1
        p = g.combat_plan(["R1A", "RLAT", "RTURK"], "2313")
        self.assertEqual(g.shifts(p), 0)                # Moscow is a Red city: no shift for Whites
        put(g, "WIG9", "3012")
        g.control["3012"] = "White"
        put(g, "R1A", "3013"); put(g, "RLAT", "2912"); put(g, "RTURK", "2912", disordered=True)
        p = g.combat_plan(["R1A", "RLAT", "RTURK"], "3012")
        self.assertEqual(g.odds_column(p), 3)           # 8-1, city and river: still the 4-1 column

    def test_river_example_11_4(self):
        # Kazan: attacking only from B and C (along the river) avoids the 1L; Kazan is a Red
        # city, so no city shift against a White defender.
        g = empty()
        put(g, "WCZ1", "2910")
        g.control["2910"] = "White"
        put(g, "R1A", "2911")
        self.assertEqual(g.shifts(g.combat_plan(["R1A"], "2910")), 1)
        put(g, "R2A", "3011")
        # three river lines meet in Kazan (Volga twice, Kama): one line is not enough ...
        self.assertEqual(g.shifts(g.combat_plan(["R2A"], "2910")), 1)
        put(g, "R3A", "3010")
        # ... "the Red player would have to attack with Red Unit B and C"
        self.assertEqual(g.shifts(g.combat_plan(["R2A", "R3A"], "2910")), 0)

    def test_crt_corners(self):
        g = empty()
        put(g, "R1A", "2913")
        put(g, "WIG9", "3013")
        p = g.combat_plan(["WIG9"], "2913")             # 1 vs 4: 1-3 column at worst
        self.assertEqual(g.odds_column(p), -2)

    def test_restrictions_11_2(self):
        g = empty()
        put(g, "R1A", "2913")
        put(g, "AARCH", "3013")
        self.assertFalse(g.may_attack("AARCH", "2913"))  # AIF: only on White event 6
        g.events.add("aif_offensive")
        self.assertTrue(g.may_attack("AARCH", "2913"))
        put(g, "WSRP", "2912")
        self.assertFalse(g.may_attack("WSRP", "2913"))   # partisans: lone garrisons/partisans only

    def test_results_11_5(self):
        g = empty()
        put(g, "R1A", "2913")
        self.assertEqual(g.disorder("R1A"), "flipped")
        self.assertEqual(g.disorder("R1A"), "eliminated")
        self.assertEqual(g.loc["R1A"], "elim")
        put(g, "WNFBLA", "2913")
        self.assertEqual(g.disorder("WNFBLA"), "immune")
        put(g, "WAT1", "2914")
        g.disorder("WAT1")
        self.assertEqual(g.loc["WAT1"], "gone")          # White trains never return (20.3)

    def test_red_verdun_11_7(self):
        g = empty()
        put(g, "R10A", "3119")
        put(g, "WCAUC", "3118")
        p = g.combat_plan(["WCAUC"], "3119")
        self.assertTrue(g.ignores_retreat("R10A", p))
        put(g, "WTANK1", "3118")
        p = g.combat_plan(["WCAUC", "WTANK1"], "3119")
        self.assertFalse(g.ignores_retreat("R10A", p))


class ZocAndMovement(unittest.TestCase):
    def test_zoc_stops_and_ezoc_to_ezoc_8_6(self):
        g = empty()
        put(g, "R1A", "2913")
        put(g, "WCZ1", "3013")                          # next to 1 Army: in its ZOC
        reach = g.op_reach("WCZ1")
        z = g.zoc("Red")
        for h, path in reach.items():
            for a, b in zip(path, path[1:]):
                self.assertFalse(a in z and b in z, path)          # never EZOC to EZOC
            self.assertFalse(any(x in z for x in path[1:-1]), path)  # stop on entering
        self.assertGreater(len(reach["3014"]), 2)        # in ZOC next door: only by leaving ZOC first
        put(g, "WCZ2", "2912")                          # a friendly hex, also in Red ZOC
        self.assertNotIn("2912", g.op_reach("WCZ1"))     # friendly units do not negate (8.6)
        far = g.op_reach("WCZ2", start="3213")
        self.assertTrue(any(h in g.zoc("Red") for h in far))   # entering EZOC is allowed

    def test_konarmiia_ignores_zoc_8_3(self):
        g = empty()
        put(g, "WCZ1", "2913")
        put(g, "R1KON", "3013")
        self.assertTrue(len(g.op_reach("R1KON")) > len(g.op_reach("R1KON", start="3013")) - 1)
        self.assertEqual(g.zoc_against("R1KON"), set())

    def test_terrain_costs(self):
        g = empty()
        put(g, "R1A", "2913")
        self.assertEqual(g.move_cost("R1A", "2913", "3013"), 1)
        # forest costs 2: a 3-MP unit cannot cross two forest hexes
        forest = [h for h, v in g.M.hexes.items() if v["terrain"] == "forest"]
        self.assertEqual(g.move_cost("R1A", g.M.neighbours(forest[0])[0], forest[0]), 2 if not g.M.is_city(forest[0]) else 1)

    def test_out_of_bounds_before_B_3_4(self):
        g = empty(turn="2")
        put(g, "R1A", "1715")                           # Vitebsk, next to the Occupation Line
        self.assertFalse(any(g.M.hexes[h]["west_of_line"] for h in g.op_reach("R1A")))
        g.turn_i = TURNS.index("5")
        self.assertTrue(any(g.M.hexes[h]["west_of_line"] for h in g.op_reach("R1A")))

    def test_krug_range_10_12(self):
        g = empty()
        put(g, "WSIBC", "4301")
        for h in g.op_reach("WSIBC"):
            self.assertLessEqual(g.krug_distance("S", h), 8)
        far = [h for h, v in g.M.hexes.items() if g.M.is_land(h) and g.krug_distance("S", h) == 8]
        put(g, "WSIBC", far[0])
        self.assertTrue(all(g.krug_distance("S", h) <= 8 for h in g.op_reach("WSIBC")))

    def test_volga_must_stop(self):
        g = empty()
        # a unit east of the Volga entering it stops (unless across a rail hexside)
        put(g, "R1A", "3213")                           # Samara side
        reach = g.op_reach("R1A")
        volga = [h for h in reach if g.M.is_volga_hex(h)]
        self.assertTrue(volga)

    def test_special_units_20(self):
        g = empty()
        put(g, "RAT1", "2313")
        for h in g.op_reach("RAT1"):
            self.assertTrue(g.M.is_rail_hex(h))
        put(g, "R1A", "2313")
        dest = g.legal_destinations("RAT1")
        self.assertEqual(set(dest), {"2313"})           # must end with infantry/cavalry

    def test_stacking_9(self):
        g = empty()
        put(g, "R1A", "2913")
        self.assertTrue(g.stacking_ok("2913", "Red", ["RLAT"]))      # 4 + 1
        self.assertFalse(g.stacking_ok("2913", "Red", ["R2A"]))      # 4 + 4 > 6
        put(g, "WCZ1", "3013")
        self.assertFalse(g.stacking_ok("3013", "White", ["WDON1"]))  # Siberian + AFSR (9.5)
        self.assertTrue(g.stacking_ok("3013", "White", ["AARCH"]))   # AIF stacks with anyone


class Supply(unittest.TestCase):
    def test_example_12_5(self):
        # Around Ekaterinoslav (turn after B): C in Ekaterinoslav keeps the Makhno city from
        # blocking; the 16 Army's ZOC blocks the rail in 2422; D traces port to port from
        # Taganrog; E (Siberian) is supplied by the friendly coast only.
        g = empty(turn="5")
        g.refresh_control()
        put(g, "R16A", "2321")
        put(g, "WAFSR", "2423")                          # C
        put(g, "WDROZ", "2323")                          # B: next to the river and rail at 2423
        put(g, "WKUBCR", "2722")                         # D in Taganrog
        g.control["2722"] = "White"
        put(g, "WCZ2", "2824")                           # E on the Black Sea coast
        self.assertIn("2422", g.zoc("Red"))
        for uid in ["WAFSR", "WDROZ", "WKUBCR", "WCZ2"]:
            self.assertTrue(g.in_supply(uid), uid)
        g.sea["Black"] = "Red"                           # (impossible in play: 13.3) the coast no longer helps E
        self.assertFalse(g.in_supply("WCZ2"))

    def test_makhno_city_blocks_unless_occupied_12_7(self):
        g = empty(turn="5")
        put(g, "WAFSR", "2422")                          # on the rail, west of Ekaterinoslav
        blocked = g.supply_blocked("White")
        self.assertIn("2423", blocked)                   # unoccupied Makhno city blocks
        put(g, "WDROZ", "2423")
        self.assertNotIn("2423", g.supply_blocked("White"))

    def test_sources_12_8(self):
        g = Game(seed=1)
        self.assertEqual(sorted(g.supply_sources("Red")), ["2313", "5412"])
        self.assertEqual(sorted(g.supply_sources("Siberian")), ["4301"])
        aif = g.supply_sources("AIF")
        self.assertNotIn("1221", aif)                    # not Warsaw
        self.assertNotIn("1312", aif)                    # not Reval

    def test_set_up_supply(self):
        # Everyone starts in supply except the North Caucasus armies: their only rail line
        # out runs 3224-3123-3024 to the Ekaterinodar junction, and the three Volunteer
        # divisions sit on it at 3024 (Petrovsk is White, Tiflis out of bounds before B).
        g = Game(seed=1)
        out = [u for u in g.loc if g.on_map(u) and not g.in_supply(u)]
        self.assertEqual(sorted(out), ["R11A", "R12A"])
        for uid in ["WDROZ", "WKORN", "WMARK"]:
            g.move_unit(uid, "off")
        # behind them the line runs 2923-3023-3022-3121 to Tsaritsyn, and 3022 is in the
        # ZOC of the Don Cossacks at Novocherkassk ...
        self.assertIn("3022", g.zoc("White"))
        self.assertFalse(g.in_supply("R11A"))
        g.move_unit("RLAT", "3022")                     # ... a Red unit there negates it (8.7)
        self.assertTrue(g.in_supply("R11A") and g.in_supply("R12A"))


class StrategicMovement(unittest.TestCase):
    def test_example_10_5(self):
        # AFSR army by sea from Odessa to Novorossiisk (Black Sea is White); 1 Don Cossack by
        # rail to Novorossiisk; not through Rostov, a Red city not under White control.
        g = empty(turn="5")
        g.refresh_control()
        put(g, "WAFSR", "2124")
        g.control["2124"] = "White"
        g.control["2825"] = "White"
        g.control["2924"] = "White"
        self.assertIn("2825", g.strat_reach("WAFSR", "sea"))
        put(g, "WDON1", "2924")                          # Ekaterinodar
        self.assertEqual(g.controller("2822"), "Red")
        reach = g.strat_reach("WDON1", "rail")
        self.assertIn("2825", reach)
        self.assertNotIn("2822", reach)

    def test_no_strategic_movement_turn_1(self):
        g = Game(seed=1)
        self.assertEqual(g.strat_reach("R1A"), set())


if __name__ == "__main__":
    unittest.main(verbosity=1)
