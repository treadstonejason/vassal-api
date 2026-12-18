#!/usr/bin/env python3
"""
vassal_map.py - how the game's units and places look in the Reds! VASSAL module: writes
data/reds_vassal.json for the sidecar (python/reds_control.py).

    python tools/vassal_map.py Reds_v4.31.vmod

From the module's own Scenario Setup (Setup.vsav) it finds the VASSAL piece of every unit of
data/reds_units.csv by its picture, and the markers by their names; from buildFile.xml the
boxes (zones) the off-map places use; from the map picture's layout the spaces of the turn and
resource tracks. Only the Python standard library is used.
"""
import csv
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import read_vmod as R          # noqa: E402

DATA = os.path.join(HERE, "..", "data")
TURNS = ["1", "A", "2", "3", "4", "B", "5", "6", "7", "C", "8", "9", "10", "D", "11", "12",
         "13", "E", "14", "15", "16", "F", "17", "18", "19", "G", "20", "21", "22", "23", "24"]


def setup_pieces(vmod):
    """Every piece of the Scenario Setup: id, name, front picture, map, x, y, and the state of its Flip layer."""
    text = R.deobfuscate(zipfile.ZipFile(vmod.open("Setup.vsav")).read("savedGame"))
    out = []
    for cmd in text.split("\x1b"):
        if not cmd.startswith("+/") or "/stack/" in cmd[:40]:
            continue
        pid = cmd[2:cmd.index("/", 2)]
        m = re.search(r"piece;[^;]*;[^;]*;([^;]*);([^/\t]*)", cmd)
        m2 = re.search(r"([A-Za-z /]+);(-?\d+);(-?\d+);[^;]*;[^;]*;OldZone", cmd)
        if not m or not m2:
            continue
        mp = {"/Rebuild": "Red Reinf/Rebuild"}.get(m2.group(1), m2.group(1))
        out.append({"id": pid, "image": m.group(1), "name": m.group(2).replace("\\/", "/"),
                    "map": mp, "x": int(m2.group(2)), "y": int(m2.group(3)), "flip": "emb2;Flip;" in cmd})
    return out


def centre(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return [round(sum(xs) / len(xs)), round(sum(ys) / len(ys))]


def main():
    vmod_path = sys.argv[1] if len(sys.argv) > 1 else None
    if not vmod_path:
        sys.exit(__doc__)
    with zipfile.ZipFile(vmod_path) as vmod:
        pieces = setup_pieces(vmod)
        zones = {(mp, name): poly for mp, name, poly in R.zones(vmod)}
    with open(os.path.join(DATA, "reds_units.csv"), newline="", encoding="utf-8") as f:
        units = list(csv.DictReader(f))
    by_image = {}
    for p in pieces:
        by_image.setdefault(p["image"], []).append(p)
    out_units, missing = {}, []
    for u in units:
        found = by_image.get(u["image"], [])
        if len(found) > 1:                               # the same picture twice: the copy where the unit starts
            want = {"box": "Main Map", "pool": "Countersheet"}.get(u["setup"], "Main Map" if u["setup"].isdigit() else None)
            if u["setup"].isdigit():
                found = [p for p in found if R.hex_at(p["x"], p["y"]) == u["setup"]] or found
            elif want:
                found = [p for p in found if p["map"] == want] or found
            if len(found) > 1 and u["setup"] == "box":    # in the holding box of its side
                box = zones[("Main Map", ("Red" if u["side"] == "Red" else "White") + " Special Units Holding Box")]
                found = [p for p in found if R.inside(p["x"], p["y"], box)] or found
        if len(found) != 1:
            missing.append((u["id"], u["image"], len(found)))
            continue
        p = found[0]
        out_units[u["id"]] = {"piece": p["id"], "name": p["name"], "image": p["image"], "map": p["map"], "x": p["x"], "y": p["y"],
                              "flip": p["flip"]}
    zone = lambda mp, name: {"map": mp, "xy": centre(zones[(mp, name)])}
    places = {
        "box Red": zone("Main Map", "Red Special Units Holding Box"),
        "box White": zone("Main Map", "White Special Units Holding Box"),
        "elim Red": zone("Red Reinf/Rebuild", "Red Rebuild"),
        "elim White": zone("WSU", "White Rebuild"),
        "out of play": {"map": "Countersheet", "xy": [120, 120]},
    }
    for box in ("Field Staff", "North", "West", "Southwest", "South", "East", "Central Asia"):
        places["leader " + box] = zone("Main Map", box)
    # the turn track: rows of ten spaces, 172.5 px wide, as the map picture shows them (1, A, 2 ... C / 8 ... 15 / 16 ... 23 / 24)
    turn_xy = []
    for i, t in enumerate(TURNS):
        row, col = divmod(i, 10)
        turn_xy.append([round(4078 + 172.5 * (col + .5)), [252, 490, 730, 955][row]])
    res_xy = [[round(4070.5 + 115.5 * (k + .5)), 1230] for k in range(15)]
    named = lambda n: [p for p in pieces if p["name"] == n]
    one = lambda n: named(n)[0]["id"] if named(n) else None
    markers = {
        "turn": one("TURN White Initiative"),
        "red resources": one("Red Resource"), "white resources": one("White Resource"),
        "tsar": one("Nicholas II"), "wrangel": one("AFSR Wrangel"),
        "seas": {s: one(s + " Sea") for s in ("White", "Baltic", "Black", "Caspian")},
        "gold": [p["id"] for p in named("Imperial Gold")],
        "control": [{"piece": p["id"], "hex": R.hex_at(p["x"], p["y"])} for p in named("Control")],
        "resource control": [{"piece": p["id"], "hex": R.hex_at(p["x"], p["y"])} for p in named("Resource Control")],
        "red terror": [p["id"] for p in named("Red Terror")],
        "events": {n: one(n) for n in ("AIF Offensive", "Amphib", "Cavalry Raid", "Minor Allied Withdrawal",
                                       "Semenov Cossack Raid", "White Corruption", "von der Glotz Freikorps")},
    }
    out = {"module": os.path.basename(vmod_path), "units": out_units, "places": places,
           "turnTrack": dict(zip(TURNS, turn_xy)), "resourceTrack": res_xy, "markers": markers}
    path = os.path.join(DATA, "reds_vassal.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(f"{len(out_units)} of {len(units)} units found in the setup -> {path}")
    for m in missing:
        print("  not found (unit, picture, pieces with it):", m)
    print("markers:", {k: (v if not isinstance(v, list) else len(v)) for k, v in markers.items() if k not in ("seas", "events")})
    print("seas:", markers["seas"], "\nevents:", markers["events"])


if __name__ == "__main__":
    main()
