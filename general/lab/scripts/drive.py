import sys, re
sys.argv = ["x", "x", "C:/Users/YOU/Desktop/ava ai/github/vassal-api/python"]
exec(open("turn4.py", encoding="utf8").read().split("if __name__")[0])
LOG = open("C:/Users/YOU/Desktop/ava ai/general-work/results/game_2026-12-17_5_user_soviet_wins_52vp.txt", encoding="utf8").read().split("\n")
def undone(t):                                   # "Move undone: 11A184 back to LeninSovU - ..."
    m = re.match(r"Move undone: (.+?) back to (\S+) -", t)
    return f"* {m.group(1)} moves ? → {m.group(2)} *" if m else t
LOG = [undone(t) for t in LOG]
hm = None
def legal(text, n0):
    i = next(k for k in range(n0, len(LOG)) if LOG[k].startswith(text))
    g, odd = position(i + 1, 1); hm = g.hm
    m = re.match(r"\* (\S+(?: HQ)?) moves (\d+) → (\d+)", LOG[i]); name, a, b = m.groups()
    
    for q in g.pieces:                           # sent back into a box
        last = [re.match(r"\* (.+) moves (\S+) → (\S+) \*$", t) for t in LOG[:i]]
        last = [m2.group(3) for m2 in last if m2 and any(n in (q.label, "Sov " + q.label, q.name) for n in m2.group(1).split(", "))]
        if last and not re.fullmatch(r"\d{4}", last[-1]): q.hex = None
    p = next(x for x in g.pieces if name in (x.label, x.name) and x.hex); v = g.view(); u = v.by_id[p.id]
    normal = dict(v.reachable(u)); road = E.reachable_strategic(v, u); road = dict(road) if not isinstance(road, dict) else road
    near = [f"{q.label} {q.hex}" for q in g.pieces if q.side == "Soviet" and q.hex and q.kind in ("unit", "hq") and hm.distance(q.hex, b) <= 5]
    print(f"{name} {a}->{b}: board says it stands in {p.hex}, MP {u.movement}; distance {hm.distance(a, b)}; normal move reaches it: {b in normal}; by road (9.3): {b in road} {road.get(b) if hasattr(road,'get') else ''} | Soviets within 5 hexes of the goal: {near} | odd {sorted(odd)[:5]}")
    return g, i
g, i = legal("* 4Pz1Pz moves 2108 → 3603", 903); legal("* 4Pz6Pz moves 2210 → 3702", 903); legal("* 4Pz8Pz moves 2207 → 2705", 903)
out = E.Supply(g.view(), "Axis")
print("out of supply before the drive:", [f"{u.label} {u.hex}" for u in g.view().units("Axis", "map") if not out.in_supply(u)])
print("======")
v = g.view(); u = next(x for x in v.units("Axis", "map") if x.label == "4Pz1Pz")
n, r = dict(v.reachable(u)), dict(E.reachable_strategic(v, u))
print("normal", len(n), sorted(n)[:60]); print("road", len(r), sorted(r)[:80])
zoc = v.enemy_zoc("Axis"); print("starts next to an enemy:", u.hex in zoc, "| neighbours:", [(h, g.hm.edge(u.hex, h) if hasattr(g.hm, "edge") else "", h in zoc) for h in g.hm.neighbours(u.hex)])
print("Soviet units:", sorted((q.hex, q.label) for q in g.pieces if q.side == "Soviet" and q.hex and q.kind in ("unit", "hq")))
print("Axis:", sorted((q.hex, q.label, q.flipped) for q in g.pieces if q.side == "Axis" and q.hex and q.kind in ("unit", "hq")))
