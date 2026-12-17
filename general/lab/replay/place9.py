exec(open("cut9.py", encoding="utf8").read().split("name = \"game 9\"")[0])
from collections import deque
g, odd = position(1185, 1)
v = g.view(); hm = g.hm
legal = set(E.reinforcement_hexes(v, "Soviet"))
print("0628 legal:", "0628" in legal, "| 0832 legal:", "0832" in legal, "| legal hexes west of column 10:", sorted(h for h in legal if int(h[:2]) < 10))
axis = [(p.label, p.hex) for p in v.units("Axis", "map")]
print("German units within 5 hexes of 0628/0832:", [(l, h) for l, h in axis if min(hm.distance(h, "0628"), hm.distance(h, "0832")) <= 5])
print("German HQs:", [(p.label, p.hex) for p in g.pieces if p.side == "Axis" and p.kind == "hq" and p.hex])
print("Kaunas control:", g.control.get("1231"), "| units in Kaunas:", [p.label for p in v.at("1231")])
# the Soviet rail path from a Soviet supply source to 0628
src = [h for h in hm.pos if hm.supply(h) == "soviet"]
prev = {s: None for s in src}; q = deque(src)
while q:
    h = q.popleft()
    for n in hm.neighbours(h):
        if n not in prev and E._rail(hm, h, n) and not E._start_line(hm, h, n): prev[n] = h; q.append(n)
p = ["0628"]
while p[-1] in prev and prev[p[-1]]: p.append(prev[p[-1]])
print("a Soviet railroad to 0628 (from a supply source, not over the start line):", " ".join(p[:14]), "...", p[-1], len(p), "hexes")
ez = v.enemy_zoc("Soviet"); red_block = {p.hex for p in v.units("Axis", "map")}
prev = {s: None for s in src if s not in ez and s not in red_block}; q = deque(prev)
while q:
    h = q.popleft()
    for n in hm.neighbours(h):
        if n not in prev and E._rail(hm, h, n) and not E._start_line(hm, h, n) and n not in ez and n not in red_block:
            prev[n] = h; q.append(n)
for end in ("0628", "0832"):
    p = [end]
    while p[-1] in prev and prev[p[-1]]: p.append(prev[p[-1]])
    print(end, "reached with 12.1 limits:", end in prev, "| route:", " ".join(p))
