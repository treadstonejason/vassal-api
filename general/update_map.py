"""The C++ programs carry their own copy of the hexsides (rivers, roads, railroads, start line) and of
which hexes are neighbours (none across a lake shore, see HexMap.lake_sides).
After a change in data/leningrad_hexsides.csv:

    python general/update_map.py [engine folder ...]      (default: general/engine and learner/engine)

then build general.dll again. --check only compares. test_rules.py checks the finished library too.
"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import ava_sim as S


def table(text, name):
    m = re.search(r"constexpr \w+ " + name + r"\[\]=\{(.*?)\};", text, re.S)
    return m, [[int(x) for x in row.split(",")] for row in re.findall(r"\{([\d,]+)\}", m.group(1))]


def main():
    args = [a for a in sys.argv[1:] if a != "--check"]
    hm = S.SimGame(1).hm
    names = sorted(hm.pos)
    wrong = 0
    for folder in [Path(a) for a in args] or [ROOT / "general/engine", ROOT / "learner/engine"]:
        sfile = folder / "standalone/scenario.inc"
        stext = sfile.read_text()
        sm, links = table(stext, "adj")
        file = folder / "standalone/rules.inc"
        text = file.read_text()
        m, flags = table(text, "flags")
        assert len(links) == len(flags) == len(names)
        index = {h: i for i, h in enumerate(names)}
        new_links, new = [], []
        for h, row in zip(names, links):
            ids = [index[n] for n in hm.neighbours(h) if not hm.is_water(n)]
            # the same order as before, only lake neighbours gone: a check that the tables match
            assert ids == [n for n in row if n != 65535 and n in ids], (h, row, ids)
            new_links.append(ids + [65535] * (6 - len(ids)))
            out = []
            for n in new_links[-1]:
                river, road, rail, line = hm.edge(h, names[n]) if n != 65535 else ("", False, False, False)
                out.append(1 * bool(road) + 2 * bool(rail) + 4 * bool(line) + {"minor": 8, "major": 16}.get(river, 0))
            new.append(out)
        gone = sorted({tuple(sorted((names[i], names[n]))) for i in range(len(names)) for n in links[i] if n != 65535 and n not in new_links[i]})
        old_flag = {(i, links[i][k]): flags[i][k] for i in range(len(names)) for k in range(6) if links[i][k] != 65535}
        changed = sorted({tuple(sorted((names[i], names[new_links[i][k]]))) for i in range(len(names)) for k in range(6)
                          if new_links[i][k] != 65535 and new[i][k] != old_flag[(i, new_links[i][k])]})
        wrong += len(changed) + len(gone)
        print(f"{folder}: {len(gone)} neighbours across a lake removed, {len(changed)} hexsides differ from the map data", gone[:6], changed[:6])
        if (changed or gone) and "--check" not in sys.argv:
            body = ",\n".join("{" + ",".join(map(str, r)) + "}" for r in new_links)
            sfile.write_text(stext[:sm.start(1)] + body + stext[sm.end(1):], newline="\n")
            body = ",\n".join("{" + ",".join(map(str, r)) + "}" for r in new)
            file.write_text(text[:m.start(1)] + body + text[m.end(1):], newline="\n")
    return 1 if wrong and "--check" in sys.argv else 0


if __name__ == "__main__":
    sys.exit(main())
