"""Tile the counter number-strips into dense labelled sheets for reading."""
import csv, json, os
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))
IMAGES = os.path.join(ROOT, "vmod", "images")
DATA = os.path.join(ROOT, "bridge", "AVA-AI-Bridge", "data")
OUT = os.path.join(ROOT, "sheets")
os.makedirs(OUT, exist_ok=True)

ZOOM = 7
COLS, ROWS = 3, 7
PER_SHEET = COLS * ROWS

with open(os.path.join(DATA, "leningrad_units.csv"), newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

def strip(path, which):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    crop = im.crop((max(0, w // 2 - 27), int(h * 0.60), min(w, w // 2 + 27), h))
    return crop.resize((crop.width * ZOOM, crop.height * ZOOM), Image.NEAREST)

def sheet_for(items, label, idx):
    cellw = 54 * ZOOM + 10
    cellh = int(24 * ZOOM * 1.0) + 16
    img = Image.new("RGB", (COLS * cellw, ROWS * cellh + 26), "white")
    dr = ImageDraw.Draw(img)
    dr.text((4, 6), f"{label} {idx + 1}/{len(items)}", fill="black")
    for k, (unit, path) in enumerate(items):
        cx = (k % COLS) * cellw
        cy = 26 + (k // COLS) * cellh
        im = strip(path, label)
        im = im.resize((min(cellw - 6, im.width), cellh - 18), Image.NEAREST)
        img.paste(im, (cx + 3, cy + 14))
        dr.text((cx + 3, cy + 2), str(unit["index"]), fill="red")
    out = os.path.join(OUT, f"{label.lower()}_{idx + 1}.png")
    img.save(out)
    return out, img.size

for which in ("front", "back"):
    items = [({"index": i, "name": r["name"]}, os.path.join(IMAGES, r[f"{which}_image"]))
             for i, r in enumerate(rows)]
    for s in range((len(items) + PER_SHEET - 1) // PER_SHEET):
        out, size = sheet_for(items[s * PER_SHEET:(s + 1) * PER_SHEET], which, s)
        print(f"{out}  {size}  ({s*PER_SHEET}..{min((s+1)*PER_SHEET, len(items))-1})")

# the index -> unit table, for writing the CSV back
with open(os.path.join(OUT, "index.md"), "w", encoding="utf-8") as f:
    for i, r in enumerate(rows):
        f.write(f"{i:3d}  {r['name']:14s} {r['side']:7s} {r['kind']:5s}\n")
print("wrote", os.path.join(OUT, "index.md"))
