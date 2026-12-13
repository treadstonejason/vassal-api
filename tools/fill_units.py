"""
Fill data/leningrad_units.csv from the counter art, per rule 2.2.

Counter layout (AVA rulebook 2.2, p.3):
  Mechanized  A-D-M  : attack strength - defense strength - movement allowance
  Foot / HQ   C-M    : single combat strength (used for BOTH attack and defence) - movement
Every unit's back is its reduced side; no blank backs in this scenario.

Values below were read off the module's counter images (vmod/images/<front_image>).
"""
import csv, os, shutil, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "bridge", "AVA-AI-Bridge", "data")
CSV_PATH = os.path.join(DATA, "leningrad_units.csv")
BACKUP = os.path.join(ROOT, "leningrad_units.original.csv")

# index -> (front values, back values) exactly as printed
READINGS = {
     0: ("2-10", "1-10"),   1: ("2-10", "1-10"),   2: ("2-10", "1-10"),   # Axis HQs
     3: ("3-5", "2-5"),     4: ("3-5", "2-5"),     5: ("3-5", "2-5"),
     6: ("3-5", "2-5"),     7: ("3-5", "2-5"),     8: ("3-5", "2-5"),
     9: ("3-5", "2-5"),    10: ("3-5", "2-5"),    11: ("3-5", "2-5"),
    12: ("3-5", "2-5"),    13: ("3-5", "2-5"),    14: ("3-5", "2-5"),
    15: ("3-5", "2-5"),    16: ("3-5", "2-5"),    17: ("3-5", "2-5"),
    18: ("3-5", "2-5"),
    19: ("2-3", "2-3"),                                                    # 207 Security
    20: ("3-5", "2-5"),    21: ("3-5", "2-5"),
    22: ("2-3", "2-3"),    23: ("2-3", "2-3"),                             # 281/285 Security
    24: ("8-4-10", "7-3-10"),  25: ("5-5-10", "4-4-10"),  26: ("5-5-10", "4-4-10"),
    27: ("8-4-10", "7-3-10"),  28: ("3-5", "2-5"),        29: ("3-5", "2-5"),
    30: ("5-5-10", "4-4-10"),  31: ("5-5-10", "4-4-10"),  32: ("8-4-10", "7-3-10"),
    33: ("8-4-10", "7-3-10"),  34: ("6-5-10", "5-4-10"),  35: ("3-5", "2-5"),
    36: ("2-8", "1-8"),    37: ("2-8", "1-8"),    38: ("2-8", "1-8"),
    39: ("2-8", "1-8"),    40: ("2-8", "1-8"),    41: ("2-8", "1-8"),
    42: ("2-8", "1-8"),    43: ("2-8", "1-8"),
    44: ("2-4", "1-4"),    45: ("2-4", "1-4"),    46: ("2-4", "1-4"),
    47: ("2-4", "1-4"),    48: ("2-4", "1-4"),    49: ("2-4", "1-4"),   # 1Mal = Marine
    50: ("2-4", "1-4"),    51: ("2-4", "1-4"),    52: ("2-4", "1-4"),
    53: ("2-4", "1-4"),    54: ("2-4", "1-4"),    55: ("2-4", "1-4"),
    56: ("2-4", "1-4"),    57: ("2-4", "1-4"),    58: ("2-4", "1-4"),
    59: ("2-4", "1-4"),    60: ("2-5", "1-5"),    61: ("2-4", "1-4"),   # 25C = Cavalry
    62: ("2-4", "1-4"),    63: ("2-4", "1-4"),    64: ("2-4", "1-4"),
    65: ("2-4", "1-4"),    66: ("2-4", "1-4"),    67: ("2-4", "1-4"),
    68: ("2-4", "1-4"),    69: ("2-4", "1-4"),    70: ("2-4", "1-4"),
    71: ("2-4", "1-4"),    72: ("2-4", "1-4"),    73: ("2-4", "1-4"),
    74: ("2-4", "1-4"),    75: ("2-4", "1-4"),    76: ("2-4", "1-4"),
    77: ("4-2-6", "3-1-6"),  78: ("2-4", "1-4"),  79: ("2-4", "1-4"),
    80: ("4-2-6", "3-1-6"),  81: ("2-3-6", "1-2-6"),  82: ("2-3-6", "1-2-6"),
    83: ("2-3-6", "1-2-6"),  84: ("2-4", "1-4"),  85: ("4-2-6", "3-1-6"),
    86: ("4-2-6", "3-1-6"),  87: ("2-4", "1-4"),  88: ("2-4", "1-4"),
    89: ("2-4", "1-4"),    90: ("2-4", "1-4"),    91: ("2-4", "1-4"),
    92: ("2-4", "1-4"),    93: ("2-4", "1-4"),    94: ("2-4", "1-4"),
    95: ("2-4", "1-4"),    96: ("2-3-6", "1-2-6"),  97: ("4-2-6", "3-1-6"),
    98: ("4-2-6", "3-1-6"),  99: ("2-4", "1-4"),  100: ("2-4", "1-4"),  101: ("2-4", "1-4"),
}


def parse(values):
    return [int(v) for v in values.split("-")]


def main():
    if not os.path.exists(BACKUP):
        shutil.copyfile(CSV_PATH, BACKUP)
        print(f"kept the unfilled original at {BACKUP}")
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys())

    assert len(rows) == 102, len(rows)
    problems = []
    for i, r in enumerate(rows):
        front, back = READINGS[i]
        fv, bv = parse(front), parse(back)
        mech = len(fv) == 3
        r["mechanized"] = "Y" if mech else "N"
        r["has_reduced_side"] = "Y"
        if mech:
            if len(bv) != 3:
                problems.append((r["name"], "front is 3 values, back is not"))
            r["attack"], r["defense"], r["movement"] = fv
            r["reduced_attack"], r["reduced_defense"], r["reduced_movement"] = bv
        else:
            if len(bv) != 2:
                problems.append((r["name"], "front is 2 values, back is not"))
            # rule 2.2: the solitary combat strength is used on attack AND defence
            r["attack"] = r["defense"] = fv[0]
            r["movement"] = fv[1]
            r["reduced_attack"] = r["reduced_defense"] = bv[0]
            r["reduced_movement"] = bv[1]
        # sanity: a reduced side never gets stronger
        if int(r["reduced_attack"]) > int(r["attack"]) or int(r["reduced_defense"]) > int(r["defense"]):
            problems.append((r["name"], f"reduced side stronger: {front} -> {back}"))
        note = []
        if r["kind"] == "hq":
            note.append("HQ; 13.0 gives it a combat strength and MA, not classified as mechanized by 2.2")
        if mech:
            note.append("mechanized (attack-defence-MA)")
        if front == back:
            note.append(f"module art prints the same values on the reduced side ({front})")
        r["notes"] = "; ".join(note)

    if problems:
        print("PROBLEMS:")
        for p in problems:
            print("   ", p)
        sys.exit(1)

    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    mech = [r["name"] for r in rows if r["mechanized"] == "Y"]
    print(f"filled {len(rows)} units")
    print(f"  mechanized: {len(mech)}  {mech}")
    print(f"  foot/HQ   : {len(rows) - len(mech)}")
    print(f"  distinct front values: {sorted({f'{a}-{d}-{m}' if r['mechanized']=='Y' else f'{a}-{m}' for r in rows for a, d, m in [(r['attack'], r['defense'], r['movement'])]})}")


if __name__ == "__main__":
    main()
