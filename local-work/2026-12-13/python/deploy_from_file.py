import csv
import os
import sys
import time

PKG = r"C:\Users\Evgenii\Desktop\ava ai\unpacked\bridge\AVA-AI-Bridge\python"
sys.path.insert(0, PKG)
import ava_control as C           # noqa: E402
from ava_leningrad import Leningrad   # noqa: E402

DATA = os.path.join(os.path.dirname(PKG), "data", "leningrad_deployment.csv")

# My placement, honouring every requirement from the deployment file:
#   * area hexes: each must contain at least one unit in that formation
#   * designated "hex" entries: at least one unit must set up there
#   * HQs: exactly on their HQ hex
#   * stacking: never more than two
PLAN = {
    # Axis 4PzG - durable mech forward, HQ with one division
    "4Pz3M": "0528", "4Pz36M": "0528",
    "4PzTot": "0629", "4Pz8Pz": "0629",
    "4Pz6Pz": "0729", "4Pz1Pz": "0729",
    "4Pz290": "0428", "4PzG HQ": "0429", "4Pz269": "0429",
    # Axis 16A - fill 0730-0733, HQ with one division
    "16A12": "0730", "16A30": "0730",
    "16A32": "0731", "16A121": "0731",
    "16A122": "0732", "16A123": "0732",
    "16A126": "0733", "16A HQ": "0332", "16A235": "0332",
    # Axis 18A
    "18A1": "0225", "18A11": "0225",
    "18A21": "0325", "18A58": "0325",
    "18A61": "0326", "18A217": "0326",
    "18A291": "0327", "18A HQ": "0226",
    # Soviet 8A - one per area hex AND one each in the designated hexes 0922 / 1025
    "8A67": "0628", "8A125": "0527", "8A10": "0427",
    "8A202": "0426", "8A23T": "0425", "8A28T": "0324",
    "8A90": "0922", "8A48": "1025", "8A HQ": "0724",
    # Soviet 11A
    "11A5": "0830", "11A184": "0830",
    "11A23": "0831", "11A188": "0831",
    "11A33": "0832", "11A126": "0832",
    "11A128": "0833", "11A179": "0728", "11A84": "0829",
    "11A HQ": "1231", "11A2T": "1231", "11A5T": "1529",
    # Soviet 27A - one division in EACH designated hex, HQ alone
    "27A11": "1221", "27A180": "1426", "27A181": "1704",
    "27A182": "1921", "27A183": "2324", "27A16": "2411",
    "27A HQ": "1419",
    # Soviet 23A - inside its deployment range
    "23A HQ": "3702", "23A1T": "3702", "23A3T": "3602",
    "23A11M": "3603", "23A163M": "3604", "23A70": "3703", "23A191": "3704",
    # Soviet N
    "111": "2914", "118": "2917", "235": "3021",
}

g = Leningrad()
g.b.new_game(boards={"Maps": "Leningrad"}, side="Solo", discard_current=True)
time.sleep(1)
print("fresh game")

v = g.view()
by = {}
for p in v.pieces:
    if p.hex:
        by.setdefault(p.label, []).append(p)
placed = 0
for label, dest in PLAN.items():
    piece = (by.get(label) or [None])[0]
    if piece is None:
        print("  missing counter:", label)
        continue
    if piece.hex == dest:
        continue
    g.b.move(piece.id, location=dest, map="Maps", board="Leningrad")
    placed += 1
print(f"placed {placed} counters")

# ---------------------------------------------------------------- verify against the CSV
required = {"area": [], "hex": [], "hq": []}
with open(DATA, encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        required.setdefault(row["kind"], []).append((row["hex"], row["formation"], row["side"]))

v = g.view()
problems = []
for kind in ("area", "hex"):
    for hexname, formation, side in required[kind]:
        occupants = [u for u in v.at(hexname) if u.side == side]
        if not occupants:
            problems.append(f"{kind} hex {hexname} ({side} {formation}) is EMPTY")
for hexname, formation, side in required["hq"]:
    occ = [u for u in v.at(hexname) if u.kind == "hq"]
    if not occ:
        problems.append(f"HQ hex {hexname} ({side} {formation}) has no HQ")
for h in sorted({p.hex for p in v.pieces if p.hex}):
    at = v.at(h)
    if len(at) > 2:
        problems.append(f"{h} overstacked ({len(at)})")
    if len({p.side for p in at}) > 1:
        problems.append(f"{h} mixed sides")

print("\n=== deployment requirement check ===")
print("problems:", problems or "none - every area hex, designated hex and HQ hex is occupied")
print("Axis counters:", len(v.units("Axis", "map", kinds=("unit", "hq"))),
      "| Soviet counters:", len(v.units("Soviet", "map", kinds=("unit", "hq"))))

