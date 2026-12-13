"""Start the Leningrad scenario in my own VASSAL window and inspect the live game."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "bridge", "AVA-AI-Bridge", "python"))
from vassal_bridge import Bridge
import ava_leningrad as A

b = Bridge()
print("starting Leningrad scenario as Soviet ...")
try:
    r = b.new_game(boards={"Maps": "Leningrad"}, side="Soviet")
    print("new_game:", json.dumps(r)[:400])
except Exception as e:
    print("new_game FAILED:", type(e).__name__, e)
    sys.exit(1)

print("\n=== maps after start ===")
for m in b.maps():
    print(f"map '{m['name']}' boards={[(bb['name'], bb.get('grid')) for bb in m['boards']]}"
          f" zones={[z['name'] for z in m['zones']][:12]}{'...' if len(m['zones'])>12 else ''}"
          f" ({len(m['zones'])} zones)")

grid = b.grid("Maps", "Leningrad")
print(f"\ngrid hexes: {len(grid)}  first: {grid[:3]}")

terrain = A.load_terrain()
csv_hexes = set(terrain)
names = {g['name'] for g in grid}
print(f"CSV {len(csv_hexes)} / module {len(names)}")
print(f"in CSV not module: {len(csv_hexes - names)} e.g. {sorted(csv_hexes - names)[:8]}")
print(f"in module not CSV: {len(names - csv_hexes)} e.g. {sorted(names - csv_hexes)[:8]}")
csvpos = {r['hex']: (int(r['x']), int(r['y'])) for r in terrain.values()}
modpos = {g['name']: (g['x'], g['y']) for g in grid}
common = csv_hexes & names
off = [(h, csvpos[h], modpos[h]) for h in common if csvpos[h] != modpos[h]]
print(f"shared {len(common)}; pixel mismatches {len(off)} e.g. {off[:5]}")

print("\n=== pieces ===")
pieces = b.pieces()
print(f"total visible pieces: {len(pieces)}")
from collections import Counter
print(Counter(p.get('map') for p in pieces))
props = Counter()
for p in pieces:
    for k in p.get('properties', {}):
        props[k] += 1
print("\nmost common properties:", props.most_common(20))

print("\n=== decks ===")
print(json.dumps(b.decks(), indent=1)[:1200])
