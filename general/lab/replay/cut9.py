import sys, re
sys.argv = ["x", "x", "C:/Users/YOU/Desktop/ava ai/unpacked/bridge/AVA-AI-Bridge/python"]
src = open("./turn4.py", encoding="utf8").read().split("if __name__")[0]
src = src.replace("LOG = open(", "LOG0 = open(").replace("by[p.label] = p; by[\"Sov \" + p.label] = p", "by[\"Sov \" + p.label] = p\n        if p.kind in (\"unit\", \"hq\") and (p.side == \"Axis\" or p.label not in by): by[p.label] = p").replace("                    p.hex = h\n", """                    p.hex = h
                    for q in [q for q in g.pieces if q.hex == h and q.side != p.side and q.kind in ("unit", "hq")]: g.remove(q)
""").replace("        m = re.match(r\"COMBAT", """        m = re.match(r"(\\S+(?: HQ)?) is destroyed", t)
        if m and by.get(m.group(1)) is not None and by[m.group(1)].hex: g.remove(by[m.group(1)]); continue
        m = re.match(r"COMBAT""")
src = src.replace("                p = by.get(n)\n", """                cands = [q for q in g.pieces if q.kind in ("unit", "hq") and (q.label == n or "Sov " + q.label == n)]
                frm = m.group(2)
                p = next((q for q in cands if q.hex == frm), None) or next((q for q in cands if frm.startswith("LeninGer") and q.side == "Axis" and not q.hex), None) or next((q for q in cands if frm.startswith("LeninSov") and q.side == "Soviet" and not q.hex), None) or by.get(n)
""")
exec(src)
def undone(t):
    m = re.match(r"Move undone: (.+?) back to (\S+) -", t)
    return f"* {m.group(1)} moves ? → {m.group(2)} *" if m else t
LOG = [undone(t) for t in open("C:/Users/YOU/Desktop/ava ai/general-work/results/game_2026-12-17_9_user_SOVIET_axis17vp.txt", encoding="utf8").read().split("\n")]
name = "game 9"
if True:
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
