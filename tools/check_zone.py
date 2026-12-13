"""Focus check: does the plugin's use of Zone/MapGrid still resolve on 3.7.20 vs 3.8.4?"""
import os, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_compat import parse_class, Jar

JARS = {v: rf"C:\Program Files\VASSAL-{v}\lib\Vengine.jar" for v in ("3.7.20", "3.8.4")}

def show(jar, dotted):
    c = jar.get(dotted)
    if c is None:
        print(f"   {dotted}: NOT IN JAR")
        return
    print(f"   {dotted}")
    print(f"      extends: {c['super']}")
    print(f"      implements: {c['interfaces']}")
    interesting = sorted(n for n, d in c['methods']
                         if any(k in n for k in ("Center", "Bounds", "Grid", "Board", "Name", "Location")))
    print(f"      relevant declared methods: {interesting}")
    if "getCenter" in [n for n, d in c['methods']]:
        print("      -> declares getCenter: YES", [d for n, d in c['methods'] if n == 'getCenter'])
    else:
        print("      -> declares getCenter: no (may be inherited)")

for ver, path in JARS.items():
    print("=" * 78)
    print(f"Vengine.jar {ver}")
    print("=" * 78)
    j = Jar(path)
    print(f"  classes in jar: {len(j.names)}")
    for cls in ("VASSAL.build.module.map.boardPicker.board.mapgrid.Zone",
                "VASSAL.build.module.map.boardPicker.board.mapgrid.Region",
                "VASSAL.build.module.map.boardPicker.board.MapGrid",
                "VASSAL.build.module.map.boardPicker.board.HexGrid",
                "VASSAL.build.module.PlayerRoster$PlayerInfo",
                "VASSAL.build.module.BasicLogger"):
        show(j, cls)
    # does anything in the jar load module-supplied classes?
    print("\n  classes in the jar that mention URLClassLoader:")
    hits = []
    for name in list(j.names):
        want = j.names[name]
        try:
            data = j.z.read(want)
        except KeyError:
            continue
        if b"URLClassLoader" in data:
            hits.append(name)
    print("   ", hits[:20], f"({len(hits)} total)")
