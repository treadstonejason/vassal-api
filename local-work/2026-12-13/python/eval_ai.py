import sys
import os

PKG = r"C:\Users\Evgenii\Desktop\ava ai\unpacked\bridge\AVA-AI-Bridge\python"
sys.path.insert(0, PKG)
from ava_ai import Policy, DEFAULT_WEIGHTS          # noqa: E402
from ava_ai_strong import StrongPolicy             # noqa: E402
from ava_sim import SimGame                        # noqa: E402
import ava_engine as E                             # noqa: E402


def play(seed, axis_pol, soviet_pol):
    g = SimGame(seed=seed)
    g.play(axis_pol, soviet_pol)
    score = E.vp_score(g.view(), breakthrough_hexes=g.breakthrough)
    return score["total"]


def run(name, axis_maker, soviet_maker, seeds=15):
    axis_pol = axis_maker()
    soviet_pol = soviet_maker()
    vps = []
    for seed in range(1, seeds + 1):
        vps.append(play(seed, axis_pol, soviet_pol))
    avg = sum(vps) / len(vps)
    wins = sum(1 for v in vps if v >= 54)
    print(f"{name:34s} Axis VP avg {avg:5.1f}  min {min(vps):3d}  max {max(vps):3d}  "
          f"Axis wins {wins}/{len(vps)}")
    return avg


base = lambda: Policy(DEFAULT_WEIGHTS)
strong = lambda: StrongPolicy(DEFAULT_WEIGHTS)

print("=== AI comparison, 15 seeds each (target 54 VP) ===")
run("old AI both seats", base, base)
run("NEW Axis  vs old Soviet", strong, base)
run("old Axis  vs NEW Soviet", base, strong)
run("NEW both seats", strong, strong)
