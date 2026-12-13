"""End-to-end combat demo: move attackers into contact, then let the bot price the attacks."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "bridge", "AVA-AI-Bridge", "python"))
from ava_leningrad import Leningrad
import example_bot as bot

# seat as Solo so this window may move both sides (README section 2)
b = Leningrad()
b.b.new_game(boards={"Maps": "Leningrad"}, side="Solo", discard_current=True)
g = Leningrad()
v = g.view()
hm = g.hexmap
print(f"seated {v.me}  turn {v.turn()}")

# bring a few Axis attackers into contact with the nearest Soviet unit
sov_hexes = {u.hex for u in v.units("Soviet", "map")}
moved = []
for u in v.units("Axis", "map"):
    if not u.stats:
        continue
    reach = v.reachable(u)
    # a hex from which a Soviet unit is adjacent
    options = [h for h in reach if any(n in sov_hexes for n in hm.neighbours(h))]
    if not options:
        continue
    dest = min(options, key=lambda h: reach[h])
    r = g.move(u, dest)
    if r.get("ok"):
        moved.append(f"{u.label} {u.hex}->{dest}")
    if len(moved) >= 4:
        break
print("moved into contact:", moved or "none reachable")

v = g.view()
attackers = [p for p in v.units("Axis", "map") if p.stats]
print(f"\nAxis units with stats on map: {len(attackers)}")
plans = bot.choose_attacks(v, attackers)
print(f"attack plans available: {len(plans)}")
for p in plans[:6]:
    print(f"\n  target {p['target']}: attackers {p['attackers']}")
    print(f"    {p['attack']} vs {p['defense']}  ->  CRT column {p['column']}")
    if p["outcomes"]:
        odds = {k: round(v * 100) for k, v in sorted(p["outcomes"].items())}
        print(f"    die outcomes: {odds}")

# and show a defend-side calculation: the Soviet view of the same hex
if plans:
    tgt = plans[0]["target"]
    d = v.at(tgt)
    print(f"\n  defenders in {tgt}: {[x.label for x in d]}")
    print(f"  defender printed strengths: {[(x.label, x.attack, x.defense, x.movement) for x in d]}")
    print(f"  terrain {hm.terrain_of(tgt)} -> defender shifts {hm.defense_shifts(tgt)}")
