"""
test_map.py - checks the map data against what the rulebook says, and against itself.

    python test_map.py

Every fact here comes from the rulebook (section numbers given) or from the map's own
legend; none is read back from the data. Only the Python standard library is used.
"""
import unittest
from collections import deque

from reds_map import RedsMap, neighbours_of, distance

M = RedsMap()


def connected(m, start, step):
    seen, q = {start}, deque([start])
    while q:
        h = q.popleft()
        for n in m.neighbours(h):
            if n not in seen and step(h, n):
                seen.add(n)
                q.append(n)
    return seen


class Rulebook(unittest.TestCase):
    def test_supply_sources_12_8(self):
        want = {"2313": "Red", "5412": "Red", "2124": "AFSR", "2525": "AFSR", "2825": "AFSR",
                "3326": "AFSR", "4301": "Siberian", "1201": "North", "1904": "North",
                "1312": "Northwest", "1221": "Polish", "4922": "Islamic", "5421": "Islamic"}
        got = {h: v["supply"] for h, v in M.hexes.items() if v["supply"]}
        self.assertEqual(got, want)
        self.assertFalse(M.is_city("5421"))            # "the one non-city supply source" (13.1)
        for h in want:
            if h != "5421":
                self.assertTrue(M.is_city(h), h)

    def test_named_cities(self):
        # set-up 3.2, Turn B 13.2, replacements 14.4, Makhno 13.1, Red Verdun 20.11, Poland 15.4
        for h, name in [("1403", "Kandalaksha"), ("1605", "Kem"), ("2924", "Ekaterinodar"),
                        ("3212", "Samara"), ("3408", "Ufa"), ("5315", "Samarkand"), ("5320", "Merv"),
                        ("1312", "Reval"), ("3326", "Batum"), ("2525", "Sevastopol"),
                        ("2313", "Moscow"), ("1611", "Petrograd"), ("2315", "Tula"),
                        ("2423", "Ekaterinoslav"), ("2522", "Gulai Pole"), ("3119", "Tsaritsyn"),
                        ("1221", "Warsaw"), ("4301", "Omsk"), ("2921", "Novocherkassk"),
                        ("5412", "Tashkent"), ("2124", "Odessa"), ("2825", "Novorossiisk"),
                        ("1201", "Murmansk"), ("1904", "Archangel"), ("4922", "Ashkabad"),
                        ("1920", "Kiev")]:
            self.assertEqual(M.hexes[h]["name"], name, h)
            self.assertTrue(M.is_city(h), h)

    def test_resources_13_5(self):
        res = {h for h in M.hexes if M.is_resource(h)}
        self.assertEqual(len(res), 13)                 # track runs 0-14: 13 cities + the Gold
        # set-up 3.2: Red starts with Moscow, Tula, Petrograd, Tsaritsyn (+Gold), White with
        # Izhevsk and Simbirsk; 15.5 names Riga as a resource
        for name in ["Moscow", "Tula", "Petrograd", "Tsaritsyn", "Izhevsk", "Simbirsk", "Riga"]:
            self.assertIn(M.by_name(name), res, name)

    def test_red_cities(self):
        # 11.4 example: Kazan is a Red city; 10.5 example: Rostov is a Red city;
        # 14.1 play note: Odessa is a Red city; 2.2: some cities are both Red and resource
        for name in ["Kazan", "Rostov", "Odessa", "Moscow"]:
            self.assertTrue(M.is_red_city(M.by_name(name)), name)
        self.assertEqual(M.city(M.by_name("Moscow")), "red_resource")
        self.assertFalse(M.is_red_city(M.by_name("Tsaritsyn")))

    def test_makhno_district_13_1(self):
        for h in ["2423", "2522"]:
            self.assertTrue(M.hexes[h]["makhno"], h)
        cities = {h for h, v in M.hexes.items() if v["makhno"] and v["city"]}
        self.assertEqual(cities, {"2423", "2522"})

    def test_garrisons_17_1(self):
        regions = {"4124": "Transcaucasus", "3625": "Transcaucasus", "1218": "Baltic",
                   "1315": "Baltic", "1920": "Russia"}
        for h, r in regions.items():
            self.assertTrue(M.is_city(h), h)
            self.assertEqual(M.region(h), r, h)
        self.assertTrue(M.hexes["1920"]["west_of_line"])     # Kiev: Ukraine was occupied

    def test_poland_and_baltics(self):
        self.assertEqual(M.region("1221"), "Poland")
        self.assertEqual(M.region("1312"), "Baltic")
        self.assertEqual(M.region("2313"), "Russia")
        for h, v in M.hexes.items():
            if v["region"] in ("Poland", "Baltic"):
                self.assertTrue(v["west_of_line"], h)        # both lay inside the line in 1918

    def test_krugs_10_12(self):
        self.assertEqual(M.hexes["4301"]["krug"], "S")       # Omsk: Siberian Cossacks
        self.assertEqual(M.hexes["2921"]["krug"], "D")       # Novocherkassk: both Don armies
        self.assertEqual(sorted(v["krug"] for v in M.hexes.values() if v["krug"]),
                         ["D", "K", "O", "S", "T", "U"])

    def test_red_train_and_verdun_20_10(self):
        self.assertTrue(M.is_rail_hex("2813"))               # Red Train starts on a rail hex
        self.assertEqual(M.by_name("Tsaritsyn"), "3119")

    def test_supply_example_12_5(self):
        # unit B traces down the river to Ekaterinoslav, then by rail to Sevastopol;
        # the 16 Army's ZOC blocks the rail line in 2422
        self.assertTrue(M.is_rail_hex("2422"))
        self.assertTrue(M.is_river_hex("2423") and M.is_rail_hex("2423"))
        rail = connected(M, "2423", lambda a, b: M.rail_link(a, b))
        self.assertIn("2525", rail)
        self.assertEqual(M.port_sea(M.by_name("Taganrog")), "Black")   # unit D: port to port

    def test_river_examples(self):
        self.assertTrue(M.is_volga_hex("2910"))              # Kazan (11.4 example)
        self.assertTrue(M.is_rail_hex("3408") and M.is_river_hex("3408"))  # Ufa (10.12 example)

    def test_sea_movement_example_10_5(self):
        self.assertEqual(M.port_sea("2124"), "Black")
        self.assertEqual(M.port_sea("2825"), "Black")

    def test_fronts_7_2(self):
        self.assertEqual({v["front"] for v in M.hexes.values() if M.is_land(v["hex"])},
                         {"North", "West", "Southwest", "South", "East", "Central Asia"})
        self.assertEqual(M.front(M.by_name("Izhevsk")), "East")     # 10.9 example

    def test_neutral_areas_3_4(self):
        for name in ["Batum", "Tiflis", "Baku", "Erevan"]:
            self.assertEqual(M.region(M.by_name(name)), "Transcaucasus", name)


class Consistency(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(sorted(neighbours_of("2313")), ["2213", "2214", "2312", "2314", "2413", "2414"])
        self.assertEqual(sorted(neighbours_of("2413")), ["2312", "2313", "2412", "2414", "2512", "2513"])
        for h in M.hexes:
            for n in M.neighbours(h):
                self.assertIn(h, M.neighbours(n))
                self.assertEqual(distance(h, n), 1)
        self.assertEqual(distance("2313", "2313"), 0)
        self.assertEqual(distance("2313", "2315"), 2)

    def test_sides_are_adjacent(self):
        for a, b in M.sides:
            self.assertIn(b, M.neighbours(a), (a, b))

    def test_cities_on_land_ports_on_coast(self):
        for h, v in M.hexes.items():
            if v["city"]:
                self.assertTrue(M.is_land(h), h)
                self.assertTrue(v["name"], h)
            if v["port"]:
                self.assertTrue(v["city"], h)

    def test_every_land_hex_has_front_and_region(self):
        for h, v in M.hexes.items():
            if M.is_land(h):
                self.assertTrue(v["front"], h)
                self.assertTrue(v["region"], h)

    def test_fronts_change_only_across_front_borders(self):
        for h in M.hexes:
            if not M.is_land(h):
                continue
            for n in M.neighbours(h):
                if M.is_land(n) and M.front(h) != M.front(n):
                    self.assertTrue(M.front_border(h, n), (h, n))

    def test_rail_net_is_one_piece(self):
        rail = [h for h in M.hexes if M.is_rail_hex(h)]
        self.assertEqual(connected(M, "2313", lambda a, b: M.rail_link(a, b)), set(rail))

    def test_volga_runs_nizhnii_to_astrakhan(self):
        v = connected(M, "2612", lambda a, b: M.river_link(a, b) == "volga")
        self.assertIn("3620", v)
        for name in ["Kazan", "Simbirsk", "Samara", "Saratov", "Tsaritsyn", "Astrakhan"]:
            self.assertIn(M.by_name(name), v, name)
        self.assertFalse(M.is_volga_hex(M.by_name("Tver")))  # upstream it is drawn as a plain river

    def test_rail_and_river_only_on_land(self):
        for (a, b), s in M.sides.items():
            if s["rail"] or s["river"]:
                self.assertTrue(M.is_land(a) and M.is_land(b), (a, b))


if __name__ == "__main__":
    unittest.main(verbosity=1)
