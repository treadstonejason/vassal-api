"""
update_data.py - write src/data.inc, the C++ general's copy of the map and the counters.

The C++ programs carry their own copy of data/reds_hexes.csv, reds_hexsides.csv and
reds_units.csv, read here through the Python loaders (reds_map, reds_units), so the two
engines can never read the data differently. After any change in data/:

    python general/update_data.py            (--check only compares)

then build again (build.sh). Only the Python standard library is used.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))
from reds_map import RedsMap                      # noqa: E402
from reds_units import Units                      # noqa: E402

TERRAIN = ["clear", "forest", "swamp", "mountain", "desert", "lake", "sea"]
FRONTS = ["", "North", "West", "Southwest", "South", "East", "Central Asia"]
REGIONS = ["", "Russia", "Poland", "Baltic", "Transcaucasus"]
CITY = ["", "city", "red", "red_resource", "resource"]
SEAS = ["", "White", "Baltic", "Black", "Caspian"]
KRUGS = ["", "D", "K", "O", "S", "T", "U"]
SUPPLY = ["", "Red", "AFSR", "Siberian", "North", "Islamic", "Northwest", "Polish"]
SIDES = ["", "Red", "White", "Neutral"]
FACTIONS = ["", "AFSR", "AIF", "Estonia", "Finnish", "Freikorps", "Islamic", "Makhno", "Nationalist", "North",
            "Northwest", "Polish", "Red", "Siberian", "Ukraine"]
TYPES = ["infantry", "cavalry", "partisan", "garrison", "armored_train", "river_flotilla", "naval_flotilla",
         "aircraft", "tank", "leader"]
SIZES = ["", "G", "X", "XX", "XXX", "XXXX"]
RIVER = ["", "river", "volga", "vistula"]
WATER = ["", "sea", "lake"]
NONE = -99                                        # an empty number column (None in Python)


def num(v):
    return NONE if v is None else v


def move(v):
    return {None: NONE, "U": 100, "*": -2}.get(v, v)


def q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def build():
    M, U = RedsMap(), Units(optional=True)
    hexes = list(M.hexes)
    assert hexes == sorted(hexes) and all(len(h) == 4 for h in hexes), "hex labels must be sorted CCRR"
    idx = {h: i for i, h in enumerate(hexes)}
    out = ["// Made by update_data.py from data/reds_hexes.csv, reds_hexsides.csv and reds_units.csv: do not edit.",
           "// Hexes are in the order of their labels (the order of the Python map), units in the order of the file.",
           "#pragma once", "namespace reds {",
           f"constexpr int NH={len(hexes)}, NU={len(U.units)}, NONE={NONE};"]
    out.append("constexpr HexInfo HEX[NH]={")
    for h in hexes:
        v = M.hexes[h]
        coast = sum(1 << SEAS.index(s) for s in v["coast"])
        out.append("{%s,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%s}," % (
            h, v["x"], v["y"], TERRAIN.index(v["terrain"]), FRONTS.index(v["front"]), REGIONS.index(v["region"]),
            CITY.index(v["city"]), SEAS.index(v["port"]), KRUGS.index(v["krug"]), SUPPLY.index(v["supply"]),
            int(v["west_of_line"]), int(v["makhno"]), coast, q(v["name"])))
    out.append("};")
    # neighbours in the Python order (reds_map.neighbours_of), and what is on each hexside
    out.append("constexpr std::int16_t NB[NH][6]={")
    sides = []
    for h in hexes:
        nb = [idx[n] for n in M.neighbours(h)]
        out.append("{" + ",".join(map(str, nb + [-1] * (6 - len(nb)))) + "},")
        row = []
        for n in M.neighbours(h):
            s = M.side(h, n)
            f = 0
            if s:
                f = (int(s["rail"]) | RIVER.index(s["river"]) << 1 | WATER.index(s["water"]) << 3 |
                     int(s["front"]) << 5 | int(s["national"]) << 6 | int(s["occupation"]) << 7)
            row.append(f)
        sides.append(row + [0] * (6 - len(row)))
    out.append("};")
    out.append("// hexside bits: 1 rail, 2-4 river kind (river/volga/vistula), 8-16 water (sea/lake), 32 front, 64 national, 128 occupation line")
    out.append("constexpr std::uint8_t SIDE[NH][6]={")
    out += ["{" + ",".join(map(str, r)) + "}," for r in sides]
    out.append("};")
    out.append("constexpr UnitInfo UNIT[NU]={")
    ranks = {uid: i for i, uid in enumerate(sorted(U.units))}
    for u in U:
        sea = SEAS.index(u["name"].split()[0]) if u["type"] == "naval_flotilla" else 0
        out.append("{%s,%s,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%s,%d,%d,%d,%d}," % (
            q(u["id"]), q(u["name"]), SIDES.index(u["side"]), FACTIONS.index(u["faction"]), TYPES.index(u["type"]),
            SIZES.index(u["size"]), num(u["manpower"]), num(u["attack"]), num(u["defense"]), move(u["move"]),
            num(u["manpower_d"]), num(u["attack_d"]), num(u["defense_d"]), num(u["steps"]), int(u["no_replace"]),
            int(u["ignores_zoc"]), KRUGS.index(u["krug"]), num(u["leader_stacking"]), q(u["setup"]),
            int(u["disordered_at_start"]), int(u["optional"]), sea, ranks[u["id"]]))
    out.append("};")
    out.append("}")
    return "\n".join(out) + "\n"


def main():
    text = build()
    path = HERE / "src" / "data.inc"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if "--check" in sys.argv:
        print("data.inc is up to date" if old == text else "data.inc differs from data/: run update_data.py")
        return 0 if old == text else 1
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {path} ({len(text) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
