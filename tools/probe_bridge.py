"""End-to-end probe of the live bridge (my own VASSAL process, not LO's)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "bridge", "AVA-AI-Bridge", "python"))
from vassal_bridge import Bridge, BridgeError, find_bridge

b = Bridge()
print("=== info ===");  print(json.dumps(b.info(), indent=1)[:600])

print("\n=== maps ===")
for m in b.maps():
    print(f"map '{m['name']}' boards={[bb['name'] for bb in m['boards']]}")
    print(f"   reported dx/dy: {[bb.get('grid') for bb in m['boards']]}")
    print(f"   possibleBoards: {m.get('possibleBoards')}")
    print(f"   zones ({len(m['zones'])}): {[z['name'] for z in m['zones']]}")

print("\n=== grid (Leningrad) ===")
grid = b.grid("Maps", "Leningrad")
print(f"hexes returned: {len(grid)}")
print("first 5:", grid[:5])
names = {g["name"] for g in grid}
print("sample names:", sorted(names)[:6], "...", sorted(names)[-3:])

# --- cross-check the module's real grid against the CSV map data
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "bridge", "AVA-AI-Bridge", "python"))
from ava_leningrad import load_terrain
csv_hexes = set(load_terrain())
print(f"\nCSV hexes      : {len(csv_hexes)}")
print(f"module hexes   : {len(names)}")
print(f"in CSV not module: {len(csv_hexes - names)}  e.g. {sorted(csv_hexes - names)[:8]}")
print(f"in module not CSV: {len(names - csv_hexes)}  e.g. {sorted(names - csv_hexes)[:8]}")

# position agreement: same hex should land on the same pixel centre
csvpos = {r["hex"]: (int(r["x"]), int(r["y"])) for r in load_terrain().values()}
modpos = {g["name"]: (g["x"], g["y"]) for g in grid}
common = csv_hexes & names
off = [(h, csvpos[h], modpos[h]) for h in common if csvpos[h] != modpos[h]]
print(f"shared hexes: {len(common)}; pixel-centre mismatches: {len(off)}  e.g. {off[:5]}")
