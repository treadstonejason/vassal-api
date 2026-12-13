"""Proof that the filled strengths change what the AI can actually see and plan."""
import os, sys, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "bridge", "AVA-AI-Bridge", "python"))
import ava_leningrad as A
from ava_leningrad import Leningrad
import example_bot

# note: side= can only be used once a seat is claimed, so bootstrap without it
b = Leningrad()
info = b.b.info()
if not info["gameStarted"]:
    print("starting Leningrad scenario as Soviet ...")
    b.b.new_game(boards={"Maps": "Leningrad"}, side="Soviet")
    b = Leningrad()
    print("seated as:", b.b.info()["mySide"])

v = b.view()
print(f"turn {v.turn()}   pieces {len(v.pieces)}   me {v.me}")

stats = b.unit_stats
print(f"\nunit_stats entries now: {len(stats)}  (was 0)")

with_stats = [p for p in v.units("Soviet", "any") + v.units("Axis", "any") if p.stats]
print(f"units with a stats row: {len(with_stats)} / 102")

print("\n=== what the AI can now see (attack/defence/move, reduced) ===")
for name in ("8A HQ", "8A23T", "8A10", "8A23T", "4Pz1Pz", "3PzG18M", "16A12", "1Mal", "25C", "207"):
    for side in ("Soviet", "Axis"):
        u = next((p for p in v.units(side, "any") if p.label == name), None)
        if u:
            print(f"  {u.label:10} {u.side:6} A{u.attack} D{u.defense} M{u.movement}"
                  f"   reduced A{u.stats.get('reduced_attack')} D{u.stats.get('reduced_defense')} M{u.stats.get('reduced_movement')}"
                  f"   mech={u.stats.get('mechanized')}")
            break

print("\n=== movement now differs by type (was: everyone 4 MP) ===")
for label, side in (("8A23T", "Soviet"), ("8A10", "Soviet"), ("4Pz1Pz", "Axis"), ("16A12", "Axis"), ("8A HQ", "Soviet")):
    u = next((p for p in v.units(side, "map") if p.label == label), None)
    if not u:
        print(f"  {label}: not on map"); continue
    r = v.reachable(u)
    mech = bool(u.stats and u.stats.get("mechanized"))
    print(f"  {u.label:8} {'mech' if mech else 'foot':4} MA{u.movement} at {u.hex}: {len(r)} hexes reachable")

print("\n=== the bot's attack planner, which used to output nothing ===")
hq = v.hq("8A")
active = [hq] + v.activated_by(hq)
plans = example_bot.choose_attacks(v, active)
print(f"8A activates {len(active)} units; adjacent enemy hexes: {len(plans)}")
for p in plans[:8]:
    print(f"  attack {p['target']}: {p['attackers']} {p['attack']} vs {p['defense']} -> column {p['column']}")
    if p["outcomes"]:
        print("      odds:", {k: f"{v*100:.0f}%" for k, v in sorted(p['outcomes'].items())})

print("\n=== rules check: odds_column vs the CRT ===")
for att, dfn in ((9, 10), (10, 10), (15, 10), (20, 10), (30, 10)):
    col = A.odds_column(att, dfn, 0)
    print(f"  {att}:{dfn} -> {A.CRT_COLUMNS[col] if col is not None else 'no attack'}")
