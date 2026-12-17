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
LOG = [undone(t) for t in open("C:/Users/YOU/Desktop/ava ai/general-work/results/game_2026-12-17_8_user_SOVIET_axis59vp.txt", encoding="utf8").read().split("\n")]
for name, line, frm, to in (("16A HQ", 1429, "2210", "3702"), ("3PzG12Pz", 1465, "2414", "3603")):
    g, odd = position(line, 1)
    v = g.view(); hm = g.hm
    u = next(p for p in g.pieces if p.label == name)
    red = [(p.hex, p.label, p.flipped) for p in v.units("Soviet", "map") if hm.distance(p.hex, u.hex) <= 2]
    print(name, "at", u.hex, "| Soviets within 2:", red, "| in enemy ZOC:", u.hex in v.enemy_zoc("Axis"), "| odd", sorted(odd)[:5])
    st = E.reachable_strategic(v, u)
    print("   strategic reach to", to, ":", st.get(to))
