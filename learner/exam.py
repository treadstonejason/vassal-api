"""The learner against the game's current AI, on the Python board the real game uses.

    python exam.py <run/file.npz, random or ai> <games per side> <workers> [ai|look] [temperature] [first seed]

ai = the current AI without look-ahead, look = with it (what plays in VASSAL; slow).
Every activation the learner plays is repeated on the Python board with the Python rules, and the
two boards must be the same afterwards.
"""
import ctypes, json, os, statistics, sys, time
from multiprocessing import Pool
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
# in the repository, or in the desktop folder next to it
RULES = next(p for p in (ROOT.parent / "python", ROOT.parent / "github/vassal-api/python") if (p / "ava_engine.py").exists())
sys.path.insert(0, str(RULES))
import ava_ai as A, ava_engine as E, ava_leningrad as L, ava_sim as S
from check_rules import LABELS

CODE = {n: i for i, n in enumerate(LABELS) if n != "-"}
SIDES = [None, "Axis", "Soviet"]
BOXES = {None: 0, L.AVAILABLE_BOX["Axis"]: 1, L.AVAILABLE_BOX["Soviet"]: 2, L.ELIMINATED_BOX: 3}
LIB = ctypes.CDLL(str(ROOT / "src" / os.getenv("LEARNER_DLL", "learner.dll")))
LIB.seat.restype = ctypes.c_void_p
LIB.ask.restype = ctypes.c_char_p
LIB.leave.argtypes = [ctypes.c_void_p]


class Seat:
    def __init__(self, weights, side, seed, temp=1.0, eps=0.0):
        self.w = np.ascontiguousarray(weights, np.float32)
        self.side = side
        c = np.array([eps, 1, 0, 0, temp], np.float32)
        self.s = ctypes.c_void_p(LIB.seat(ctypes.c_void_p(self.w.ctypes.data), SIDES.index(side), ctypes.c_uint(seed), ctypes.c_void_p(c.ctypes.data)))

    def __del__(self):
        LIB.leave(self.s)

    def wants_interrupt(self, side, owner, left, total, game=None, chit=None):
        return game.ask(side, 4, 0, cup=[chit] + list(game.cup))[0] == "Y"


class Table(S.SimGame):
    """The simulator, with the learner sitting in for one side (or both)."""
    seats = {}

    def _ids(self):
        if not hasattr(self, "_names"):
            self._names = sorted(self.hm.pos)
            self._id = {h: i for i, h in enumerate(self._names)}
            self._at = {p.id: i for i, p in enumerate(self.pieces)}

    def picture(self):
        self._ids()
        out = [int(self.zhukov)]
        for p in self.pieces:
            out += [self._id.get(p.hex, 65535), BOXES[p.box], int(p.flipped)]
        return out + [SIDES.index(self.control[h]) for h in self.major]

    def ask(self, side, what, arg=0, cup=None):
        board = self.picture()
        for q in (self.eliminated, self.available["Axis"], self.available["Soviet"]):
            row = [self._at[p.id] for p in q]
            board += row + [65535] * (len(self.pieces) - len(row))
        cup = self.cup if cup is None else cup
        armies = [CODE[a] for a in getattr(self, "armies", [])]
        order = [self.turn, 1 if what != 3 else 0, max(1, getattr(self, "cup_total", 1)), CODE.get(self.held["Axis"], 0), CODE.get(self.held["Soviet"], 0),
                 len(armies), *armies, *[CODE[c] for c in cup]]
        if what in (0, 3):
            order = order[:6 + len(armies)]
        b, o = np.array(board, np.uint16), np.array(order, np.int32)
        text = LIB.ask(self.seats[side].s, ctypes.c_void_p(b.ctypes.data), ctypes.c_void_p(o.ctypes.data), len(o), what, arg).decode()
        if "ERROR" in text:
            raise RuntimeError(text[-300:])
        return text

    def follow(self, text, opening=False):
        """Make the learner's choices on this board, by this board's own rules."""
        busy = False
        for line in text.splitlines():
            tag, *t = line.split()
            if tag == "!":
                h, die, col, _, *att = map(int, t)
                c = self.resolve_attack(self.view(), [self.pieces[i] for i in att], self._names[h], die, ignore_rivers=opening)
                assert c is not None and c.column == col, line
                busy = True
            elif tag == "F":
                self.build_fortress_step(self._names[int(t[0])])
            elif tag == "R":
                self.remove_stand_fast(self._names[int(t[0])])
            elif tag == "=":
                assert [int(x) for x in t] == self.picture(), "the boards differ"
                busy = False
            elif tag == "@" and not busy and t[0] in "MVW":
                self.move(self.pieces[int(t[2])], self._names[int(t[3])], "move" if t[0] == "M" else "advance")
            elif tag == "@" and not busy and t[1] == "3":
                p, side = self.pieces[int(t[2])], self.pieces[int(t[2])].side
                self.available[side].remove(p)
                p.hex, p.box = self._names[int(t[3])], None
                self.set_control(p.hex, side)

    def run_surprise_attack(self, policies):
        if "Axis" not in self.seats:
            return super().run_surprise_attack(policies)
        self.attacked_hexes, self.attacked_unit_ids, self.just_retreated = set(), set(), set()
        self.follow(self.ask("Axis", 0), opening=True)

    def selection(self, side, policies=None):
        if side not in self.seats or side == "Axis":
            return super().selection(side, policies if side not in self.seats else None)
        text = self.ask(side, 3).splitlines()[0].split()
        cut = text.index("/")
        self.armies = [LABELS[int(x)] for x in text[cut + 1:]]
        pool = E.chit_pool(side, self.turn, self.armies)
        return [c for c in (LABELS[int(x)] for x in text[1:cut]) if c in pool]

    def activate_hq(self, side, code, policies):
        # 10.1 counts per combat segment, also when a held Manstein is played at the end of the turn
        self.just_retreated, self.attacked_hexes, self.attacked_unit_ids = set(), set(), set()
        if side not in self.seats:
            return super().activate_hq(side, code, policies)
        self.follow(self.ask(side, 1, CODE[code]))

    def do_reinforcements(self, side, policies):
        if side not in self.seats:
            return super().do_reinforcements(side, policies)
        self.follow(self.ask(side, 2, SIDES.index(side)))

    def do_supply(self):
        if "Soviet" not in self.seats:
            return super().do_supply()
        for side in ("Soviet", "Axis"):
            view = self.view()
            for u in E.supply_losses(view, side):
                if u.hex:
                    self.apply_losses(view, [u], 1, supply=True)
        self.follow(self.ask("Soviet", 5))


def weights():
    w = json.loads((RULES / "weights_trained.json").read_text(encoding="utf8"))
    return {s: dict(A.DEFAULT_WEIGHTS, **{k: v for k, v in w[s].items() if k in A.DEFAULT_WEIGHTS}) for s in ("Axis", "Soviet")}


def game(job):
    file, side, seed, foe, temp = job
    size = (ctypes.c_int * 13)()
    LIB.shape(size)
    z = np.load(file) if file not in ("random", "ai") else dict(axis=np.zeros(size[10]), soviet=np.zeros(size[10]))
    W, other = weights(), "Soviet" if side == "Axis" else "Axis"
    if foe == "look":
        import ava_search as SS
        rival = SS.SearchPolicy(W[other], opponent_weights=W[side], seed=seed)
    else:
        rival = A.Policy(W[other])
    me = Seat(z[side.lower()], side, seed * 7919 + 13, temp) if file != "ai" else A.Policy(W[side])
    g = Table(seed=seed)
    g.seats = {side: me} if file != "ai" else {}
    t = time.time()
    vp = g.play(*((me, rival) if side == "Axis" else (rival, me)))["total"]
    return side, seed, vp, time.time() - t


if __name__ == "__main__":
    file, n, workers = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    foe, temp, first = (sys.argv[4:] + ["ai", "0.5", "880000"][len(sys.argv) - 4:])[:3]
    jobs = [(file, side, int(first) + i, foe, float(temp)) for i in range(n) for side in ("Axis", "Soviet")]
    with Pool(workers) as p:
        out = list(p.imap_unordered(game, jobs))
    for side in ("Axis", "Soviet"):
        v = [x[2] for x in out if x[0] == side]
        won = sum((x >= 54) == (side == "Axis") for x in v)
        print(f"{'learner' if file.endswith('npz') else file} as {side:6}: wins {won}/{len(v)}, Axis VP {statistics.mean(v):.1f} +- {statistics.stdev(v) / len(v) ** .5:.1f} (target 54)")
