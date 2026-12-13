"""Exercise ava_leningrad.py against the live game: classification, stats, rules maths."""
import os, sys, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "bridge", "AVA-AI-Bridge", "python"))
import ava_leningrad as A
from ava_leningrad import Leningrad

g = Leningrad(side="Soviet")
v = g.view()
print(f"me={v.me}  turn={v.turn()}  pieces={len(v.pieces)}")

print("\n=== classification ===")
print(collections.Counter(p.kind for p in v.pieces))
print("by side:", collections.Counter((p.kind, p.side) for p in v.pieces).most_common(12))
print("\n'other' pieces:", [(p.name, p.map) for p in v.pieces if p.kind == 'other'][:20])
print("\nmisclassified candidates (name says marker):")
for p in v.pieces:
    n = p.name.lower()
    if any(k in n for k in ("stand fast", "ooc", "out of command", "fort", "control")):
        print(f"   {p.name!r:28} kind={p.kind:10} side={p.side}  hex={p.hex} box={p.box}")

print("\n=== units on map ===")
for side in ("Soviet", "Axis"):
    us = v.units(side, "map")
    print(f"{side}: {len(us)} units on map   e.g. {[u.label for u in us[:6]]}")

print("\n=== unit stats lookup (the units.csv join) ===")
stats = g.unit_stats
print(f"unit_stats entries: {len(stats)}")
hit = miss = 0
missing_names = []
for p in v.units("Soviet", "any") + v.units("Axis", "any"):
    if p.stats:
        hit += 1
    else:
        miss += 1
        missing_names.append((p.side, p.name))
print(f"units with stats object: {hit}   without: {miss}")
print("without-stats names sample:", missing_names[:12])

print("\n=== hqs and chits ===")
print("HQs on map:", [(h.code, h.label, h.hex, h.side) for h in v.hqs(None, "map")])
print("chits:", [(c.name, c.side, c.box, c.hidden) for c in v.chits()][:15])
print("cup:", v.cup())
print("current chit:", v.current_chit())
print("zones seen on pieces:", collections.Counter(p.box for p in v.pieces if p.box).most_common(12))

print("\n=== rules maths ===")
# odds_column / CRT sanity
for att, dfn, sh in [(10, 10, 0), (15, 10, 0), (14, 10, 0), (20, 10, 0), (9, 10, 0), (100, 10, 0), (12, 10, 2)]:
    col = A.odds_column(att, dfn, sh)
    print(f"  {att}:{dfn} shifts={sh} -> column {A.CRT_COLUMNS[col] if col is not None else None}")
print("  distribution at 3-1:", A.result_distribution(3))

# hex geometry: distance / neighbours
hm = g.hexmap
print(f"\nhexmap: dx={hm.dx} dy={hm.dy} hexes={len(hm.pos)}")
probe = "0724"
print(f"  neighbours of {probe}: {hm.neighbours(probe)}")
print(f"  distance {probe}->0900: {hm.distance(probe, '0900')}")
print(f"  terrain {probe}: {hm.terrain_of(probe)}  in_play={hm.in_play(probe)}")
print(f"  within({probe}, 1) count: {len(hm.within(probe, 1))}")
# adjacency sanity: does distance(neighbour) == 1 always hold?
bad = [(h, n) for h in list(hm.pos)[:200] for n in hm.neighbours(h) if hm.distance(h, n) != 1]
print(f"  neighbour/distance inconsistencies (200 hexes): {len(bad)} {bad[:5]}")
print(f"  within({probe},2) contains all distance-2 hexes?: {len(hm.within(probe,2))}")

print("\n=== reachable() ===")
sov = v.units("Soviet", "map")
for u in sov[:3]:
    r = v.reachable(u)
    print(f"  {u.label:10} at {u.hex} mp={u.movement} -> {len(r)} hexes, e.g. {list(r.items())[:5]}")
print("\n=== activated_by ===")
for h in v.hqs(None, "map")[:3]:
    act = v.activated_by(h)
    print(f"  HQ {h.code} at {h.hex} activates {len(act)} units: {[x.label for x in act][:8]}")
