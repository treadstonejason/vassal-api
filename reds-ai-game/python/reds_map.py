"""
reds_map.py - the Reds! map: hexes, hexsides and the questions the rules ask of them.

    from reds_map import RedsMap
    m = RedsMap()                      # reads ../data/reds_hexes.csv and reds_hexsides.csv
    m.hexes["2313"]["name"]            # 'Moscow'
    m.neighbours("2313")               # the six hexes around it that are on the map
    m.is_rail_hex("2813"), m.rail_link("2313", "2314")
    m.distance("2313", "1611")

Hex numbers are the printed ones, CCRR. Columns are flat-topped and vertical; even
numbered columns (10, 12, ...) sit half a hex higher than odd ones, so 2313 touches 2213,
2214, 2413 and 2414. Only the Python standard library is used.

Data (see data/README.md for every column):
  reds_hexes.csv     one row per hex on the map, sea and lake hexes included
  reds_hexsides.csv  one row per hexside that has something on it: rail or river
                     running across it, all-water (sea or lake), a front border, a
                     national border, the Central Powers' Occupation Line
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")

LAND_TERRAIN = ("clear", "forest", "swamp", "mountain", "desert")
MOVE_COST = {"clear": 1, "forest": 2, "swamp": 2, "mountain": 2}   # desert: prohibited
RESOURCE_KINDS = ("resource", "red_resource")
RED_CITY_KINDS = ("red", "red_resource")


def side_key(a, b):
    return (a, b) if a < b else (b, a)


def neighbours_of(h):
    """The six hex numbers around h (some may be off the map)."""
    col, row = int(h[:2]), int(h[2:])
    if col % 2 == 0:            # even columns are the higher ones
        d = [(0, -1), (0, 1), (-1, -1), (-1, 0), (1, -1), (1, 0)]
    else:
        d = [(0, -1), (0, 1), (-1, 0), (-1, 1), (1, 0), (1, 1)]
    return ["%02d%02d" % (col + dc, row + dr) for dc, dr in d if row + dr >= 0]


def _axial(h):
    col, row = int(h[:2]), int(h[2:])
    return col, row - (col - (col & 1)) // 2


def distance(a, b):
    """Hexes from a to b, counting b but not a (neighbours are 1 apart)."""
    q1, r1 = _axial(a)
    q2, r2 = _axial(b)
    dq, dr = q2 - q1, r2 - r1
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2


class RedsMap:
    def __init__(self, data_dir=DATA):
        self.hexes = {}
        with open(os.path.join(data_dir, "reds_hexes.csv"), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["x"], r["y"] = int(r["x"]), int(r["y"])
                r["west_of_line"] = r["west_of_line"] == "Y"
                r["makhno"] = r["makhno"] == "Y"
                r["coast"] = [s for s in r["coast"].split(";") if s]
                if r["port"] and r["port"] not in r["coast"]:
                    r["coast"].append(r["port"])         # 2.2: a port is a coastal hex
                self.hexes[r["hex"]] = r
        self.sides = {}
        with open(os.path.join(data_dir, "reds_hexsides.csv"), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                for k in ("rail", "front", "national", "occupation"):
                    r[k] = r[k] == "Y"
                self.sides[side_key(r["hex_a"], r["hex_b"])] = r
        self._nb = {h: [n for n in neighbours_of(h) if n in self.hexes] for h in self.hexes}
        # precomputed per hex (the rules ask these millions of times a game)
        self._rail = {h: [n for n in self._nb[h] if self._flag(h, n, "rail")] for h in self.hexes}
        self._river = {h: [n for n in self._nb[h] if self._flag(h, n, "river")] for h in self.hexes}
        self._volga = {h for h in self.hexes if any(self._flag(h, n, "river") == "volga" for n in self._nb[h])}
        self._names = {v["name"]: h for h, v in self.hexes.items() if v["name"]}

    # ---- hexes
    def neighbours(self, h):
        return self._nb[h]

    def distance(self, a, b):
        return distance(a, b)

    def is_land(self, h):
        return self.hexes[h]["terrain"] in LAND_TERRAIN

    def terrain(self, h):
        return self.hexes[h]["terrain"]

    def city(self, h):
        return self.hexes[h]["city"]           # '', city, resource, red, red_resource

    def is_city(self, h):
        return bool(self.hexes[h]["city"])

    def is_resource(self, h):
        return self.hexes[h]["city"] in RESOURCE_KINDS

    def is_red_city(self, h):
        return self.hexes[h]["city"] in RED_CITY_KINDS

    def port_sea(self, h):
        return self.hexes[h]["port"]           # '' or White / Baltic / Black / Caspian

    def front(self, h):
        return self.hexes[h]["front"]

    def region(self, h):
        return self.hexes[h]["region"]         # Russia, Poland, Baltic, Transcaucasus

    def by_name(self, name):
        return self._names[name]

    # ---- hexsides
    def side(self, a, b):
        return self.sides.get(side_key(a, b))

    def _flag(self, a, b, f):
        s = self.sides.get(side_key(a, b))
        return s[f] if s else ("" if f in ("river", "water") else False)

    def rail_link(self, a, b):
        return self._flag(a, b, "rail")

    def river_link(self, a, b):
        """'' or river / volga / vistula: a river runs from a into b."""
        return self._flag(a, b, "river")

    def water_side(self, a, b):
        """'' or sea / lake: the whole hexside is water."""
        return self._flag(a, b, "water")

    def front_border(self, a, b):
        return self._flag(a, b, "front")

    def national_border(self, a, b):
        return self._flag(a, b, "national")

    def occupation_line(self, a, b):
        return self._flag(a, b, "occupation")

    def rail_links(self, h):
        return self._rail[h]

    def river_links(self, h):
        return self._river[h]

    def is_rail_hex(self, h):
        return bool(self._rail[h])

    def is_river_hex(self, h):
        return bool(self._river[h])

    def is_volga_hex(self, h):
        return h in self._volga
