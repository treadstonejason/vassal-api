import sys, re
sys.argv = ["x", "x", "C:/Users/YOU/Desktop/ava ai/github/vassal-api/python"]
exec(open("turn4.py", encoding="utf8").read().split("if __name__")[0])
src = open("turn4.py", encoding="utf8").read().split("if __name__")[0]
src = src.replace("                    p.hex = h\n", """                    p.hex = h
                    for q in [q for q in g.pieces if q.hex == h and q.side != p.side and q.kind in ("unit", "hq")]: g.remove(q)
""").replace("        m = re.match(r\"COMBAT", """        m = re.match(r"(\\S+(?: HQ)?) is destroyed", t)
        if m and by.get(m.group(1)) is not None and by[m.group(1)].hex: g.remove(by[m.group(1)]); continue
        m = re.match(r"COMBAT""")
exec(src)
def undone(t):
    m = re.match(r"Move undone: (.+?) back to (\S+) -", t)
    return f"* {m.group(1)} moves ? → {m.group(2)} *" if m else t
for name in ("6_user_GERMAN_28vp", "7_user_GERMAN_33vp"):
    LOG = [undone(t) for t in open(f"C:/Users/YOU/Desktop/ava ai/general-work/results/game_2026-12-17_{name}.txt", encoding="utf8").read().split("\n")]
    for i, t in enumerate(LOG):
        m = re.match(r"11\.0 SUPPLY CHECK \(turn (\d)\)", t)
        if not m or int(m.group(1)) < 4: continue
        told = next((x for x in LOG[i:i+5] if x.startswith("11.1: Axis units out")), "")
        if not told: continue
        g, odd = position(i, 1); v = g.view(); s = E.Supply(v, "Axis"); hm = g.hm
        out = [(u.label, u.hex) for u in v.units("Axis", "map") if not s.in_supply(u)]
        zoc = v.enemy_zoc("Axis"); red = {u.hex: u.label for u in v.units("Soviet", "map")}
        rail = s._rail_reach() if hasattr(s, "_rail_reach") else None
        print(name, "turn", m.group(1), "| log:", told[60:200], "| replay:", out, "| odd", len(odd))
        # walk the railroad from the supply sources by the same rule
        seen, todo, ends = set(s.sources), list(s.sources), {}
        while todo:
            h = todo.pop()
            for n in hm.neighbours(h):
                if not E._rail(hm, h, n): continue
                if n in seen: continue
                if n in s._blocked:
                    ends[n] = red.get(n) or [red[x] + " " + x for x in hm.neighbours(n) if x in red]
                    continue
                seen.add(n); todo.append(n)
        print("   railroad cut at:", ends); print("   Soviets near:", sorted((u.hex,u.label) for u in v.units("Soviet","map") if min(hm.distance(u.hex,h) for _,h in out)<=6))
