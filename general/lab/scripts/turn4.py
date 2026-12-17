"""The user's second game, turn 4: what does a general leave open behind its front before the Soviet reinforcements?
   turn4.py <general folder> <python dir with its ava_general.py> [times] [from line]"""
import sys, re, os
folder, rules = sys.argv[1], sys.argv[2]; times = int(sys.argv[3]) if len(sys.argv) > 3 else 5; start = int(sys.argv[4]) if len(sys.argv) > 4 else 674
sys.path.insert(0, rules)
import ava_engine as E, ava_ai as A, ava_sim as S, ava_general as G
LOG = open("C:/Users/YOU/Desktop/ava ai/general-work/results/game_2026-12-16_2_user_soviet_wins_41vp.txt", encoding="utf8").read().split("\n")
def position(line, seed):
    g = S.SimGame(seed=seed)
    by = {}
    for p in g.pieces:
        if p.kind in ("unit", "hq"): by[p.label] = p; by["Sov " + p.label] = p; by[p.name] = p
    odd = set()
    def step(p):
        if p.kind == "hq": return
        if p.flipped or p.stats.get("rstats", 1) is None: g.remove(p)
        else: p.flipped = True
    target = None
    for t in LOG[:line - 1]:
        m = re.match(r"\* (.+) moves (\S+) → (\S+) \*$", t)
        if m:
            for n in m.group(1).split(", "):
                p = by.get(n)
                if p is None: odd.add(n); continue
                h = m.group(3)
                if re.fullmatch(r"\d{4}", h) and h in g.hm.pos:
                    if p.box or not p.hex:
                        for q in g.available.values():
                            if p in q: q.remove(p)
                        if p in g.eliminated: g.eliminated.remove(p); p.flipped = False
                        p.box = None
                    p.hex = h
            continue
        m = re.match(r"COMBAT (\d{4})", t)
        if m: target = m.group(1)
        if "All units there are lost" in t:
            h = re.search(r"attack on (\d{4})", t).group(1)
            for p in [p for p in g.pieces if p.hex == h and p.kind in ("unit", "hq")]: g.remove(p)
            continue
        m = re.match(r"10\.5: .*step\(s\)\. (.+) takes the loss", t) or re.match(r"10\.[56].*?: (\S+) takes a step loss", t)
        if m: step(by[m.group(1)]); continue
        m = re.match(r"11\.1: \w+ units out of supply take a step loss: (.*)", t)
        if m:
            for n in re.findall(r"(.+?) \(\d{4}\)(?:, )?", m.group(1)): step(by[n])
            continue
        m = re.search(r"3\.4: .*?(Axis|Soviet) now controls \w+ \((\d{4})\)", t)
        if m: g.control[m.group(2)] = m.group(1)
        m = re.search(r"passes through \w+ \((\d{4})\) - the (Axis|Soviet)", t)
        if m: g.control[m.group(1)] = m.group(2)
    return g, odd
if __name__ == "__main__":
    W = {s: A.side_weights(s) for s in ("Axis", "Soviet")}
    gen = G.GeneralPolicy("Axis", W["Axis"], W["Soviet"], folder=folder, threads=10, plan_time=3.0, fight_time=0.7, say=print); assert gen.ready
    other = A.Policy(W["Soviet"])
    for k in range(times):
        g, odd = position(start, 100 + k)
        if k == 0:
            print("not placed:", sorted(odd)[:8], "| problems:", g.validate()[:4], "| control", g.control)
            print("Axis:", sorted(f"{p.hex} {p.label}" for p in g.pieces if p.side == "Axis" and p.hex and p.kind in ("unit", "hq")))
        g.turn = 4; g.armies = ["34A", "3SA"]; g.used = ["23A", "Axis Reinforcement", "8A", "27A", "Supply Check", "11A"]
        g.seen = set(g.used); g.returned = {"11A"}; g.held = {"Axis": None, "Soviet": None}
        g.cup = ["4PzG", "16A", "18A", "Soviet Reinforcement"]; g.cup_total = 10
        g.attacked_hexes, g.attacked_unit_ids, g.just_retreated = set(), set(), set()
        plans = []
        for code in ("4PzG", "16A", "18A"):
            g.cup.remove(code); g.activate_hq("Axis", code, {"Axis": gen, "Soviet": other}); g.used.append(code); plans.append((gen.last_plan or {}).get("plan"))
        v = g.view(); open_ = set(E.reinforcement_hexes(v, "Soviet"))
        towns = {"Kaunas": "1231", "Siauliai": "1025", "Panevezys": "1426", "Jelgava": "1221", "Radviliskis": "1126"}
        print(f"try {k + 1}: plans {plans}; Riga {g.control.get('1419')}; open to Soviet trains: {', '.join(n for n, h in towns.items() if h in open_) or 'nothing'}; Kaunas held by {[u.label for u in v.at('1231')] or 'nobody'}")
