"""Integrity check of the AVA bridge data files. Read-only; prints findings."""
import csv, os, glob, collections

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "bridge", "AVA-AI-Bridge", "data")
IMAGES = os.path.join(HERE, "vmod", "images")

def rows(name):
    with open(os.path.join(DATA, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

terrain = rows("leningrad_terrain.csv")
hexsides = rows("leningrad_hexsides.csv")
units = rows("leningrad_units.csv")
deploy = rows("leningrad_deployment.csv")

print("=" * 70)
print("TERRAIN")
print("=" * 70)
print(f"rows: {len(terrain)}")
play = [r for r in terrain if (r["in_play"] or "").strip().upper() in ("Y", "YES", "1")]
print(f"in_play=Y: {len(play)}   (README claims 1,408)")
print("terrain values:", dict(collections.Counter((r["terrain"] or "<blank>") for r in terrain)))
print("supply values:", dict(collections.Counter((r["supply"] or "<blank>") for r in terrain)))
print("city values:  ", dict(collections.Counter((r["city"] or "<blank>") for r in terrain)))
print("checked:      ", dict(collections.Counter((r["checked"] or "<blank>") for r in terrain)))
print("borderline notes:", sum(1 for r in terrain if "borderline" in (r["notes"] or "").lower()))

# play-area gaps: are play hexes contiguous-ish / any blank terrain inside play area?
print("\nblank/unknown terrain inside play area:",
      sum(1 for r in play if not (r["terrain"] or "").strip()))

# --- hex geometry from the csv x,y: derive dx, dy and check 4-digit names
names = {r["hex"] for r in terrain}
pos = {r["hex"]: (int(r["x"]), int(r["y"])) for r in terrain}
xs = sorted({p[0] for p in pos.values()})
ys = sorted({p[1] for p in pos.values()})
dx = min((b - a) for a, b in zip(xs, xs[1:])) if len(xs) > 1 else None
dy = min((b - a) for a, b in zip(ys, ys[1:])) if len(ys) > 1 else None
print(f"\ncolumns x: {len(xs)} values, spacing {dx}; rows y: {len(ys)} values, spacing {dy}")
print(f"x range {min(xs)}..{max(xs)}   y range {min(ys)}..{max(ys)}")

# hex name should encode col,row roughly
badname = [n for n in names if not (len(n) == 4 and n.isdigit())]
print("malformed hex names:", badname[:10], "count", len(badname))

print()
print("=" * 70)
print("HEXSIDES")
print("=" * 70)
print(f"rows: {len(hexsides)}")
print("river:", dict(collections.Counter((r["river"] or "<blank>") for r in hexsides)))
print("road Y:", sum(1 for r in hexsides if r["road"].strip().upper() == "Y"),
      " railroad Y:", sum(1 for r in hexsides if r["railroad"].strip().upper() == "Y"),
      " start_line Y:", sum(1 for r in hexsides if r["start_line"].strip().upper() == "Y"),
      " border Y:", sum(1 for r in hexsides if r["border"].strip().upper() == "Y"))
orphan = [(r["hex_a"], r["hex_b"]) for r in hexsides if r["hex_a"] not in names or r["hex_b"] not in names]
print("hexsides referring to hexes missing from terrain csv:", len(orphan), orphan[:10])
dupe = [k for k, v in collections.Counter(frozenset((r["hex_a"], r["hex_b"])) for r in hexsides).items() if v > 1]
print("duplicate hexsides:", len(dupe), list(dupe)[:10])

# adjacency: a hexside must join two hexes that are actually neighbours on a column grid.
# For flat-topped columns: neighbour if |dcol|==1 and drow is 0 or +-1 depending on column parity.
def colrow(n):
    return int(n[:2]), int(n[2:])
bad_adj = []
for r in hexsides:
    a, b = r["hex_a"], r["hex_b"]
    if a not in names or b not in names:
        continue
    ca, ra = colrow(a)
    cb, rb = colrow(b)
    dcol, drow = cb - ca, rb - ra
    ok = (dcol == 0 and abs(drow) == 1) or (abs(dcol) == 1 and abs(drow) <= 1)
    if not ok:
        bad_adj.append((a, b, dcol, drow))
print("non-adjacent hexsides:", len(bad_adj), bad_adj[:10])

print()
print("=" * 70)
print("UNITS")
print("=" * 70)
print(f"rows: {len(units)}")
print("side:", dict(collections.Counter(r["side"] for r in units)))
print("kind:", dict(collections.Counter(r["kind"] for r in units)))
statcols = ["attack", "defense", "movement", "reduced_attack", "reduced_defense", "reduced_movement"]
for c in statcols:
    print(f"  {c:18} filled: {sum(1 for r in units if (r[c] or '').strip())}/{len(units)}")
print("mechanized Y:", sum(1 for r in units if r["mechanized"].strip().upper() == "Y"))
print("has_reduced_side N:", sum(1 for r in units if r["has_reduced_side"].strip().upper() in ("N", "NO")))

missing_img = []
existing = {os.path.basename(p).lower() for p in glob.glob(os.path.join(IMAGES, "*"))}
for r in units:
    for c in ("front_image", "back_image"):
        v = (r[c] or "").strip()
        if v and v.lower() not in existing:
            missing_img.append((r["name"], c, v))
print(f"unit image references not found in vmod/images: {len(missing_img)}")
for m in missing_img[:15]:
    print("   ", m)

# starting hexes of units vs terrain data
badstart = [(r["name"], r["start"]) for r in units if (r["start"] or "").strip() and r["start"] not in names]
print(f"unit start hexes missing from terrain csv: {len(badstart)}", badstart[:10])
notplay = [(r["name"], r["start"]) for r in units if r["start"] in names and r["start"] not in {p["hex"] for p in play}]
print(f"unit start hexes outside play area: {len(notplay)}", notplay[:10])

print()
print("=" * 70)
print("DEPLOYMENT")
print("=" * 70)
print(f"rows: {len(deploy)}   formations: {len({r['formation'] for r in deploy})}")
print("kind:", dict(collections.Counter(r["kind"] for r in deploy)))
print("side:", dict(collections.Counter(r["side"] for r in deploy)))
baddep = [(r["hex"], r["formation"]) for r in deploy if r["hex"] not in names]
print(f"deployment hexes missing from terrain csv: {len(baddep)}", baddep[:10])
units_forms = {r["name"].split(" ")[0][:100] for r in units}
print("\nformation list:", sorted({r['formation'] for r in deploy}))
print("units side/formation prefix sample:", sorted({r['name'][:4] for r in units})[:20])
