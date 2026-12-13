import sys

PKG = r"C:\Users\Evgenii\Desktop\ava ai\unpacked\bridge\AVA-AI-Bridge\python"
sys.path.insert(0, PKG)
import ava_ai_strong as S                       # noqa: E402
from ava_ai import Policy, DEFAULT_WEIGHTS      # noqa: E402
from ava_sim import SimGame                     # noqa: E402
import ava_engine as E                          # noqa: E402


def play(seed, axis_pol, soviet_pol):
    g = SimGame(seed=seed)
    g.play(axis_pol, soviet_pol)
    return E.vp_score(g.view(), breakthrough_hexes=g.breakthrough)["total"]


def measure(cfg, axis_is_strong, soviet_is_strong_of, seeds=10):
    S.CFG.update(cfg)
    axis = S.StrongPolicy(DEFAULT_WEIGHTS) if axis_is_strong else Policy(DEFAULT_WEIGHTS)
    if soviet_is_strong_of == "old":
        soviet = Policy(DEFAULT_WEIGHTS)
    else:
        soviet = S.StrongPolicy(DEFAULT_WEIGHTS)
    vps = [play(seed, axis, soviet) for seed in range(1, seeds + 1)]
    return sum(vps) / len(vps)


BASE = dict(def_step=1.0, atk_step=1.25, retreat=0.6, city_capture=9.0, city_defend=9.0,
            min_ev=0.45, contact_axis=0.35, contact_soviet=-0.45, pair_bonus=0.25,
            hq_moves=False)

VARIANTS = {
    "soft attacks": dict(BASE, atk_step=0.7, min_ev=0.0),
    "aggressive": dict(BASE, atk_step=0.6, min_ev=-0.3, contact_axis=0.8,
                       contact_soviet=-0.2, city_capture=14.0),
    "cautious soviet": dict(BASE, contact_soviet=-0.9, city_defend=14.0, min_ev=0.9),
    "fast push": dict(BASE, atk_step=0.6, min_ev=0.0, contact_axis=1.0, pair_bonus=0.6,
                      city_capture=14.0, city_defend=12.0),
}

print("=== tuning run: Axis VP (higher = Axis stronger; for Soviet rows lower = better) ===")
for name, cfg in VARIANTS.items():
    ax = measure(cfg, True, "old")
    sx = measure(cfg, False, "new")
    print(f"{name:16s} NEW-Axis vs old-Soviet: {ax:5.1f}   old-Axis vs NEW-Soviet: {sx:5.1f}")
