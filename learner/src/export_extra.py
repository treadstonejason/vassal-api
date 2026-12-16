"""Tables the learner needs on top of the engine's own: where an advance stops after one hex (10.7)."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(next(p for p in (ROOT.parent / "python", ROOT.parent / "github/vassal-api/python") if (p / "ava_engine.py").exists())))
import ava_sim as S, ava_engine as E
g = S.SimGame(1); hm = g.hm
names = sorted(hm.pos)
cap = [int(hm.terrain_of(h) in E.ADVANCE_CAPPING_TERRAIN or hm.is_city(h)) for h in names]
mech = [int(bool(E._is_mech(p))) for p in g.pieces]
with open(ROOT / "src/extra.inc", "w") as f:
    print("constexpr unsigned char advanceCap[]={" + ",".join(map(str, cap)) + "};", file=f)
    print("constexpr unsigned char isMech[]={" + ",".join(map(str, mech)) + "};", file=f)
print(len(names), "hexes,", sum(cap), "stop an advance;", sum(mech), "mechanized; land", len(hm.open_land))
