"""
Read the AVA unit strengths straight off the module's counter art.

Why this works: every counter is exported from the same source, so a given digit is the
same little bitmap everywhere. Segment the digits in the bottom band, cluster identical
glyphs, label each cluster once by eye, then reassemble every number. No transcription
drift across 204 counters, and any glyph that does not match a labelled cluster is
reported instead of being quietly guessed.

  python read_counters.py analyse   -> structure + glyph clusters + montage
  python read_counters.py build     -> writes leningrad_units_filled.csv
"""
import csv, json, os, sys, collections
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))
IMAGES = os.path.join(ROOT, "vmod", "images")
DATA = os.path.join(ROOT, "bridge", "AVA-AI-Bridge", "data")
WORK = os.path.join(ROOT, "glyphs")
GLYPHMAP = os.path.join(WORK, "glyph_labels.json")
os.makedirs(WORK, exist_ok=True)


def load(path):
    im = Image.open(path).convert("RGBA")
    a = np.asarray(im).astype(np.int16)
    rgb, alpha = a[:, :, :3], a[:, :, 3]
    # composite over white so transparent corners do not look like ink
    fg = alpha[..., None] / 255.0
    rgb = (rgb * fg + 255 * (1 - fg)).astype(np.int16)
    return rgb


def ink_mask(rgb):
    """Ink = pixels far from the local background colour (the counter's band)."""
    h, w, _ = rgb.shape
    lum = rgb.sum(axis=2)
    # background estimate: the most common coarse colour bucket
    buckets = collections.Counter(((rgb[:, :, 0] // 32) * 100 + (rgb[:, :, 1] // 32) * 10 + rgb[:, :, 2] // 32).ravel())
    common = buckets.most_common(1)[0][0]
    bg = np.zeros(3)
    cnt = 0
    for y in range(h):
        for x in range(w):
            v = (rgb[y, x, 0] // 32) * 100 + (rgb[y, x, 1] // 32) * 10 + rgb[y, x, 2] // 32
            if v == common:
                bg += rgb[y, x]; cnt += 1
    bg = bg / max(cnt, 1)
    dist = np.abs(rgb - bg[None, None, :]).sum(axis=2)
    return dist > 110


def components(mask):
    """4-connected components -> list of (x0,y0,x1,y1,area)."""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            pts = []
            while stack:
                cy, cx = stack.pop()
                pts.append((cy, cx))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            ys = [p[0] for p in pts]; xs = [p[1] for p in pts]
            out.append((min(xs), min(ys), max(xs), max(ys), len(pts)))
    return out


def bottom_row(path):
    """Return (digit_components, dash_components, blank?) for the numbers band."""
    rgb = load(path)
    h, w, _ = rgb.shape
    mask = ink_mask(rgb)
    comps = components(mask)
    digits, dashes = [], []
    for (x0, y0, x1, y1, area) in comps:
        cw, ch = x1 - x0 + 1, y1 - y0 + 1
        cy = (y0 + y1) / 2
        if cy < h * 0.60:                       # Map ID, unit ID, symbol: not the values
            continue
        if ch <= 3 and cw >= 2:                 # the "-" separators
            dashes.append((x0, y0, x1, y1, area)); continue
        if 5 <= ch <= 15 and 2 <= cw <= 12 and area >= 6:   # a digit
            digits.append((x0, y0, x1, y1, area))
    ink = sum(c[4] for c in digits) + sum(c[4] for c in dashes)
    blank = ink < 20
    digits.sort(key=lambda c: c[0])
    dashes.sort(key=lambda c: c[0])
    return mask, digits, dashes, blank


def glyph_key(mask, comp):
    x0, y0, x1, y1, _ = comp
    sub = mask[y0:y1 + 1, x0:x1 + 1]
    return (sub.shape[1], sub.shape[0], "".join("1" if v else "0" for v in sub.ravel()))


def split_groups(digits, dashes):
    """Split digits into number-groups at the dash separators."""
    groups, cur = [], []
    cut_x = sorted((d[0] + d[2]) / 2 for d in dashes)
    for d in digits:
        cx = (d[0] + d[2]) / 2
        if any(abs(cx - k) < 6 for k in cut_x) and cur:
            groups.append(cur); cur = []
        cur.append(d)
    if cur:
        groups.append(cur)
    return groups


def units():
    with open(os.path.join(DATA, "leningrad_units.csv"), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def analyse():
    rows = units()
    clusters = {}
    report = []
    for r in rows:
        entry = dict(name=r["name"], side=r["side"], kind=r["kind"], start=r["start"])
        for which in ("front", "back"):
            fname = (r.get(which + "_image") or "").strip()
            path = os.path.join(IMAGES, fname)
            if not fname or not os.path.exists(path):
                entry[which] = None; continue
            mask, digits, dashes, blank = bottom_row(path)
            if blank:
                entry[which] = dict(blank=True)
                continue
            groups = split_groups(digits, dashes)
            info = dict(blank=False, n=len(groups), groups=[len(g) for g in groups], unknown=[])
            for g in groups:
                for d in g:
                    k = glyph_key(mask, d)
                    clusters.setdefault(k, []).append((r["name"], which))
                    info["unknown"].append(k)
            entry[which] = info
        report.append(entry)

    with open(os.path.join(WORK, "structure.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)

    print(f"units: {len(rows)}")
    fronts = [e["front"] for e in report if e["front"]]
    backs = [e["back"] for e in report if e["back"]]
    print(f"fronts: {len(fronts)}  blanks among fronts: {sum(1 for f in fronts if f['blank'])}")
    print(f"backs : {len(backs)}  blank backs: {sum(1 for b in backs if b['blank'])}")
    print("front value-group counts:", collections.Counter(f.get('n') for f in fronts if not f['blank']))
    print("back  value-group counts:", collections.Counter(b.get('n') for b in backs if not b['blank']))
    print("group shapes (digits per number):", collections.Counter(tuple(f['groups']) for f in fronts if not f['blank']))
    print(f"\ndistinct digit glyphs: {len(clusters)}")
    sizes = collections.Counter(len(v) for v in clusters.values())
    print("glyph cluster sizes:", dict(sorted(sizes.items())))

    # label each unit with the cluster ids so the structure can be read back
    keys = sorted(clusters, key=lambda k: (k[1], k[0], k[2]))
    kid = {k: i for i, k in enumerate(keys)}
    for e in report:
        for which in ("front", "back"):
            if e[which] and not e[which]["blank"]:
                e[which]["ids"] = [kid[k] for k in e[which].pop("unknown")]
    with open(os.path.join(WORK, "structure.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)

    # montage of one representative per glyph, in id order
    cell = 90
    cols = 12
    rows_n = (len(keys) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows_n * (cell + 14)), "white")
    dr = ImageDraw.Draw(sheet)
    for i, k in enumerate(keys):
        wpx, hpx = k[0], k[1]
        pix = np.array([1 if c == "1" else 0 for c in k[2]], dtype=np.uint8).reshape(hpx, wpx)
        img = Image.fromarray((1 - pix) * 255).convert("L")
        scale = max(1, min((cell - 8) // max(wpx, 1), (cell - 8) // max(hpx, 1)))
        img = img.resize((wpx * scale, hpx * scale), Image.NEAREST)
        cx = (i % cols) * cell; cy = (i // cols) * (cell + 14)
        sheet.paste(img, (cx + 4, cy + 16))
        dr.text((cx + 4, cy + 2), f"{i}", fill="red")
    out = os.path.join(WORK, "glyph_sheet.png")
    sheet.save(out)
    print(f"\nwrote {out}  ({sheet.width}x{sheet.height})")
    print("cluster usage counts:", {kid[k]: len(v) for k, v in sorted(clusters.items(), key=lambda kv: -len(kv[1]))[:15]})


if __name__ == "__main__":
    analyse()
