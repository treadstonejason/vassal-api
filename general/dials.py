"""dials.py <in plan> <out plan> [name=value ...]: a plan file with all dials of today's general.hpp, some of them changed"""
import re, sys
info = [(n, float(s)) for n, s in re.findall(r'\{"(\w+)",([-\d.]+)f?,', open("src/general.hpp").read())]
a = open(sys.argv[1]).read().split("\n"); v = [float(x) for x in a[1].split()]; v += [s for _, s in info[len(v):]]
names = [n for n, _ in info]
for x in sys.argv[3:]: n, y = x.split("="); v[names.index(n)] = float(y)
open(sys.argv[2], "w", newline="\n").write(a[0].strip() + "\n" + " ".join(f"{x:g}" for x in v) + "\n")
