"""
test_units.py - checks the counter data against the rulebook, the map and itself.

    python test_units.py

The facts come from the rulebook's sample counters (2.3) and worked examples, and from
the holding-box notes printed on the map. Only the Python standard library is used.
"""
import unittest

from reds_map import RedsMap
from reds_units import Units

U = Units()
M = RedsMap()


class Rulebook(unittest.TestCase):
    def test_sample_counters_2_3(self):
        self.assertEqual(U.values("WCZ1"), (1, 3, 1))                  # 1 Czech, XX, dot, 3305
        self.assertEqual((U["WCZ1"]["setup"], U["WCZ1"]["no_replace"], U["WCZ1"]["move"]), ("3305", True, 3))
        self.assertEqual(U.values("WDON1"), (2, 2, 1))                 # 1 Don Cossack: 4 in a yellow box
        self.assertEqual(U.values("WDON1", disordered=True), (2, -1, -2))
        self.assertEqual((U["WDON1"]["krug"], U["WDON1"]["move"]), ("D", 4))
        self.assertEqual(U.values("WBASM"), (1, 0, 1))                 # Basmachi partisan
        self.assertEqual(U.values("WBASM", disordered=True), (1, -3, -2))
        self.assertEqual(U.values("WSG7"), (1, None, -3))              # garrison 7G, 3606
        self.assertEqual(U["WSG7"]["setup"], "3606")
        self.assertEqual(U["LTUKH"]["leader_stacking"], 2)             # Tukhachevskii
        self.assertEqual(U.values("AODES"), (4, 1, 4))                 # AIF Odessa, B2124
        self.assertEqual(U.values("AODES", disordered=True), (4, -2, 1))
        self.assertEqual(U["AODES"]["setup"], "B2124")
        self.assertEqual(U["WRF1"]["move"], "U")                       # river flotilla: unlimited

    def test_combat_examples_11(self):
        # example 1: AFSR army (2 manpower, attack +3) attacks the disordered 1 Army (4, defence -1)
        self.assertEqual(U.values("WAFSR")[:2], (2, 3))
        self.assertEqual(U.values("R1A", disordered=True), (4, 0, -1))
        # example 2: Caucasus, 1 Don and the disordered Alekseev (5 manpower, modifiers +3 +2 -1)
        # attack 16 Army in Moscow (4 manpower, defence +2)
        mp = U.values("WCAUC")[0] + U.values("WDON1")[0] + U.values("WALEK", True)[0]
        mods = U.values("WCAUC")[1] + U.values("WDON1")[1] + U.values("WALEK", True)[1]
        self.assertEqual((mp, mods), (5, 4))
        self.assertEqual(U.values("R16A")[::2], (4, 2))

    def test_stacking_example_9(self):
        # four White units with six manpower: Komuch, Kappel, 1 Siberian, 2 Czech
        self.assertEqual(sum(U.values(i)[0] for i in ["WKOMU", "WKAPP", "WSIB1", "WCZ2"]), 6)
        self.assertEqual(U.values("WKAPP"), (1, 2, 0))                 # as printed in the example

    def test_zoc_8_3(self):
        self.assertTrue(U["R1KON"]["ignores_zoc"])
        self.assertTrue(U["MAKHNO"]["ignores_zoc"])
        self.assertFalse(U["R2KON"]["ignores_zoc"])

    def test_holding_boxes_printed_on_map(self):
        def count(side, typ, faction=None):
            return len([i for i in U.holding_box(side) if U[i]["type"] == typ and (faction is None or U[i]["faction"] == faction)])
        # Red at start: 2 garrisons, 2 partisans, 2 air units, 5 armored trains, 3 river flotillas
        self.assertEqual([count("Red", t) for t in ["garrison", "partisan", "aircraft", "armored_train", "river_flotilla"]],
                         [2, 2, 2, 5, 3])
        # White: 5 garrisons (4 AFSR, 1 Siberian), 3 partisans, 3 air, 5 trains, 3 flotillas, 2 tanks
        self.assertEqual([count("White", t) for t in ["garrison", "partisan", "aircraft", "armored_train", "river_flotilla", "tank"]],
                         [5, 3, 3, 5, 3, 2])
        self.assertEqual((count("White", "garrison", "AFSR"), count("White", "garrison", "Siberian")), (4, 1))

    def test_counter_mix(self):
        self.assertEqual(len(U.of(side="Red", type="infantry", size="XXXX")), 17)   # 16 armies + Turkestan
        self.assertEqual(len(U.of(side="Red", type="garrison")), 12)
        self.assertEqual(len(U.of(type="leader")), 5)
        self.assertEqual(len(U.of(type="naval_flotilla")), 4)                        # 20.7: one + three on turn B
        self.assertEqual([U[i]["setup"] for i in U.of(type="naval_flotilla")].count("B"), 3)
        self.assertEqual(len(U.of(faction="Polish", type="infantry")), 6)
        self.assertEqual(len(U.of(faction="Nationalist")), 5)                        # 17.1
        self.assertEqual(len(U.of(faction="AIF", type="infantry")), 5)

    def test_minor_withdrawal_units_18_3(self):
        # removed at the Minor Withdrawal: AIF Odessa and both Czech divisions
        for i in ["AODES", "WCZ1", "WCZ2"]:
            self.assertIn(i, U.units)

    def test_nationalist_garrisons_17_1(self):
        want = {"NAZER": "B4124", "NGEOR": "B3625", "NLITH": "B1218", "NLATV": "B1315", "NUKR": "B1920"}
        self.assertEqual({i: U[i]["setup"] for i in want}, want)

    def test_reinforcement_turns(self):
        self.assertEqual(U.reinforcements("A"), {"R13A": "", "R14A": "", "R15A": "", "R16A": "", "WAFSR": ""})
        b = U.reinforcements("B")
        for i in ["MAKHNO", "WALEK", "WCAUC", "WSIB2", "WSIBC", "WVDG", "WESTO", "PL1", "AODES", "NUKR"]:
            self.assertIn(i, b)
        self.assertEqual(b["MAKHNO"], "2522")


class AgainstMap(unittest.TestCase):
    def test_start_hexes_on_land_and_inside_the_line(self):
        for uid, h in U.at_start().items():
            self.assertIn(h, M.hexes, uid)
            self.assertTrue(M.is_land(h), uid)
            self.assertFalse(M.hexes[h]["west_of_line"], uid)     # 3.4: nothing starts there

    def test_reinforcement_hexes(self):
        for t in "ABCDEFG":
            for uid, h in U.reinforcements(t).items():
                if h:
                    self.assertTrue(M.is_land(h), uid)

    def test_cossacks_start_within_8_of_krug_10_12(self):
        krug = {v["krug"]: h for h, v in M.hexes.items() if v["krug"]}
        for u in U:
            if u["krug"]:
                self.assertIn(u["krug"], krug, u["id"])
                if u["setup"].isdigit():
                    self.assertLessEqual(M.distance(u["setup"], krug[u["krug"]]), 8, u["id"])

    def test_start_stacking_9(self):
        stacks = {}
        for uid, h in U.at_start().items():
            u = U[uid]
            if u["type"] in ("infantry", "cavalry", "partisan"):
                mp = U.values(uid, u["disordered_at_start"])[0]
                stacks[h] = stacks.get(h, 0) + mp
        for h, mp in stacks.items():
            self.assertLessEqual(mp, 6, h)

    def test_white_factions_do_not_stack_at_start_9_5(self):
        by_hex = {}
        for uid, h in U.at_start().items():
            u = U[uid]
            if u["side"] == "White" and u["type"] in ("infantry", "cavalry") and u["faction"] != "AIF":
                by_hex.setdefault(h, set()).add(u["faction"])
        for h, f in by_hex.items():
            self.assertEqual(len(f), 1, (h, f))


class Consistency(unittest.TestCase):
    def test_two_step_units_have_both_faces(self):
        for u in U:
            if u["type"] in ("infantry", "cavalry", "partisan"):
                self.assertEqual(u["steps"], 2, u["id"])
                self.assertIsNotNone(u["manpower_d"], u["id"])
            elif u["type"] != "leader":
                self.assertEqual(u["steps"], 1, u["id"])

    def test_setup_codes(self):
        for u in U:
            s = u["setup"]
            ok = s in ("box", "pool", "start") or s.isdigit() or (s[0] in "ABCDEFG" and (len(s) == 1 or s[1:].isdigit()))
            self.assertTrue(ok, (u["id"], s))

    def test_ids_unique(self):
        ids = [r for r in U.units]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main(verbosity=1)
