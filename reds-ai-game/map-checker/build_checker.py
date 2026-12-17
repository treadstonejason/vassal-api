#!/usr/bin/env python3
"""
Build the two checker pages with the current data put inside them, so each page needs
nothing but the Reds! module to open:
  reds_map_checker.html   (template.html + data/reds_hexes.csv, reds_hexsides.csv)
  reds_unit_checker.html  (units_template.html + data/reds_units.csv)

    python build_checker.py

Run it again after the CSV files in ../data change. Only the standard library is used.
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")


def rows(name):
    with open(os.path.join(DATA, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    hexes = rows("reds_hexes.csv")
    for h in hexes:
        h["x"], h["y"] = int(h["x"]), int(h["y"])
    data = {"hexes": hexes, "sides": rows("reds_hexsides.csv")}
    html = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    html = html.replace("/*DATA*/", json.dumps(data, separators=(",", ":")))
    out = os.path.join(HERE, "reds_map_checker.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"{len(hexes)} hexes, {len(data['sides'])} hexsides -> {out}")
    units = rows("reds_units.csv")
    html = open(os.path.join(HERE, "units_template.html"), encoding="utf-8").read()
    html = html.replace("/*DATA*/", json.dumps(units, separators=(",", ":")))
    out = os.path.join(HERE, "reds_unit_checker.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"{len(units)} units -> {out}")


if __name__ == "__main__":
    main()
