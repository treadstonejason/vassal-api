#!/usr/bin/env python3
"""
read_vmod.py - list where every piece starts in the Reds! VASSAL module.

    python read_vmod.py Reds_v4.31.vmod                 # prints a table
    python read_vmod.py Reds_v4.31.vmod --csv out.csv   # writes it as CSV
    python read_vmod.py Reds_v4.31.vmod --save "Setup 3.vsav"

Reads the module's own setup (Setup.vsav, the "Scenario Setup" the module offers)
or any other saved game inside it. Only the Python standard library is used.

Main Map positions are turned into the printed hex numbers (CCRR, e.g. Moscow 2313),
or into the name of the box/track they sit in (holding boxes, turn track ...).
"""
import argparse
import csv
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

# Main Map hex grid, from buildFile.xml (HexGrid + HexGridNumbering): flat-topped hexes in
# vertical columns, odd columns (counted from 0) half a hex higher; printed number =
# column+9, row-1. Checked against the setup hexes printed on the counters.
X0, Y0, DX, DY = 61, 57, 111.01727708819261, 127.70000000000007
COL_OFF, ROW_OFF = 9, -1


def hex_at(x, y):
    """Printed hex number (CCRR) of a Main Map pixel."""
    col = round((x - X0) / DX)
    row = round((y - Y0 + (DY / 2 if col % 2 else 0)) / DY)
    return f"{col + COL_OFF:02d}{row + ROW_OFF:02d}"


def hex_center(label):
    """Main Map pixel of a printed hex number (inverse of hex_at)."""
    col, row = int(label[:2]) - COL_OFF, int(label[2:]) - ROW_OFF
    return X0 + col * DX, Y0 + row * DY - (DY / 2 if col % 2 else 0)


def deobfuscate(data):
    """VASSAL saved games are hex-encoded and XORed with a one-byte key ("!VCSK" + key)."""
    s = data.decode("latin-1")
    if not s.startswith("!VCS"):
        return s
    key = int(s[5:7], 16)
    h = "".join(c for c in s[7:] if c not in "\r\n\t ")
    return bytes(int(h[i:i + 2], 16) ^ key for i in range(0, len(h) - 1, 2)).decode("utf-8", "replace")


def zones(vmod):
    """(map name, zone name, polygon) for every zone in the module."""
    root = ET.fromstring(vmod.read("buildFile.xml"))
    out = []
    for m in root.iter():
        if not m.tag.endswith(".Map"):
            continue
        for z in m.iter():
            if z.tag.endswith(".Zone") and z.get("path"):
                pts = [tuple(int(v) for v in p.split(",")) for p in z.get("path").split(";")]
                out.append((m.get("mapName"), z.get("name"), pts))
    return out


def inside(x, y, poly):
    n, hit = len(poly), False
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def pieces(save_text, zone_list):
    rows = []
    for cmd in save_text.split("\x1b"):
        if not cmd.startswith("+/") or "/stack/" in cmd[:40]:
            continue
        m = re.search(r"piece;[^;]*;[^;]*;([^;]*);(.*?)/\t", cmd) or \
            re.search(r"piece;[^;]*;[^;]*;([^;]*);([^/]*)/", cmd)
        if not m:
            continue
        image, name = m.group(1), m.group(2).replace("\\/", "/")
        m2 = re.search(r"([A-Za-z /]+);(-?\d+);(-?\d+);[^;]*;[^;]*;OldZone", cmd)
        if not m2:
            continue
        mp, x, y = m2.group(1), int(m2.group(2)), int(m2.group(3))
        mp = {"/Rebuild": "Red Reinf/Rebuild"}.get(mp, mp)
        where = ""
        for zmap, zname, poly in zone_list:
            if zmap == mp and inside(x, y, poly):
                where = zname
                break
        if not where and mp == "Main Map":
            where = hex_at(x, y)
        rows.append({"name": name, "image": image, "map": mp, "where": where, "x": x, "y": y})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vmod")
    ap.add_argument("--save", default="Setup.vsav", help="saved game inside the module (default Setup.vsav)")
    ap.add_argument("--csv", help="write a CSV file instead of printing")
    a = ap.parse_args()
    with zipfile.ZipFile(a.vmod) as vmod:
        text = deobfuscate(zipfile.ZipFile(vmod.open(a.save)).read("savedGame"))
        rows = pieces(text, zones(vmod))
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["name", "image", "map", "where", "x", "y"])
            w.writeheader()
            w.writerows(rows)
        print(f"{len(rows)} pieces -> {a.csv}")
    else:
        for r in sorted(rows, key=lambda r: (r["map"], r["where"], r["name"])):
            print(f"{r['map'][:18]:18} {r['where'][:30]:30} {r['name']}")


if __name__ == "__main__":
    sys.exit(main())
