#!/usr/bin/env python3
"""Write ../../data/reds_units.csv from units_source.py. Standard library only."""
import csv
import os
import units_source as S

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "..", "data", "reds_units.csv")
COLS = ["id", "name", "side", "faction", "type", "size", "manpower", "attack", "defense", "move",
        "manpower_d", "attack_d", "defense_d", "steps", "no_replace", "ignores_zoc", "krug",
        "leader_stacking", "setup", "start", "optional", "image", "note"]


def num(v):
    return "" if v is None else str(v)


def main():
    rows = []
    for u in S.U:
        f, b, fl = u["front"], u["back"], u["flags"].split()
        krug = next((x[2:] for x in fl if x.startswith("K:")), "")
        stack = next((x[6:] for x in fl if x.startswith("stack:")), "")
        rows.append({
            "id": u["id"], "name": u["name"], "side": u["side"], "faction": u["faction"], "type": u["type"],
            "size": u["size"], "manpower": num(f[0]), "attack": num(f[1]), "defense": num(f[2]), "move": num(f[3]),
            "manpower_d": num(b[0]) if b else "", "attack_d": num(b[1]) if b else "", "defense_d": num(b[2]) if b else "",
            "steps": "" if u["type"] == "leader" else ("2" if b else "1"),
            "no_replace": "Y" if "dot" in fl else "", "ignores_zoc": "Y" if "Z" in fl else "", "krug": krug,
            "leader_stacking": stack, "setup": u["setup"], "start": u["start"], "optional": "Y" if "opt" in fl else "",
            "image": u["image"], "note": u["note"]})
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "units ->", OUT)


if __name__ == "__main__":
    main()
