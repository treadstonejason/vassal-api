"""The C++ programs carry their own copy of the hexsides (rivers, roads, railroads, start line).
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
        links = table((folder / "standalone/scenario.inc").read_text(), "adj")[1]
        file = folder / "standalone/rules.inc"
        text = file.read_text()
        m, flags = table(text, "flags")
        assert len(links) == len(flags) == len(names)
        new = []
        for h, row in zip(names, links):
            out = []
            for n in row:
                river, road, rail, line = hm.edge(h, names[n]) if n != 65535 else ("", False, False, False)
                out.append(1 * bool(road) + 2 * bool(rail) + 4 * bool(line) + {"minor": 8, "major": 16}.get(river, 0))
            new.append(out)
        changed = sorted({tuple(sorted((names[i], names[links[i][k]]))) for i in range(len(names)) for k in range(6) if new[i][k] != flags[i][k]})
        wrong += len(changed)
        print(f"{folder}: {len(changed)} hexsides differ from the map data", changed[:10])
        if changed and "--check" not in sys.argv:
            body = ",\n".join("{" + ",".join(map(str, r)) + "}" for r in new)
            file.write_text(text[:m.start(1)] + body + text[m.end(1):], newline="\n")
    return 1 if wrong and "--check" in sys.argv else 0


if __name__ == "__main__":
    sys.exit(main())
