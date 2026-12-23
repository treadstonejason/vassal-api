"""
reds_general.py - the C++ general (rules engine and AI) for the VASSAL sidecar, through its library:
general/reds_general.dll on Windows, general/reds_general.so on Linux (made by general/build.sh lib).

It is the same engine as the game page's (general/src/web.cpp): a game is a seed and a record, one line
for every decision of either side; step() plays the record again with the same dice, lets the general
decide for its side, and stops at the next decision of the person, answering with the board, the log,
the record and the question (see web.cpp). Only the Python standard library is used.

    g = General()                       # loads the library and the judge next to it
    v = g.step(seed=7, scenario="1918-21", human="red", think=0, plans=g.plans(), record=[])
    v["pending"]                        # the question, or None when the game is over
"""
import ctypes
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "general")


class GeneralError(RuntimeError):
    pass


RULES = 2        # 1: the rules as built up to 22 December 2026; 2: the rule errors of REVIEW-2026-12-22.md put right


class General:
    def __init__(self, folder=FOLDER, rules=RULES):
        """rules=1: the library as it was before, for games begun with it: their record plays back only there."""
        name = ("reds_general" if rules == RULES else f"reds_general_{rules}") + (".dll" if os.name == "nt" else ".so")
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            raise GeneralError(f"the general's library is missing: {path} (build it with general/build.sh lib)")
        self.lib = ctypes.CDLL(path)
        self.lib.reds_step.restype = ctypes.c_char_p
        self.lib.reds_step.argtypes = [ctypes.c_char_p]
        self.lib.reds_data.restype = ctypes.c_char_p
        self.lib.reds_set_judge.restype = ctypes.c_int
        self.lib.reds_set_judge.argtypes = [ctypes.POINTER(ctypes.c_float), ctypes.c_int]
        self.folder = folder
        self.old = "" if rules == RULES else f"_{rules}"     # an old library keeps the judge and plans of its day
        self.judged = False
        judge = os.path.join(folder, f"judge{self.old}.bin")
        if os.path.exists(judge):
            with open(judge, "rb") as f:
                raw = f.read()
            n = len(raw) // 4
            buf = (ctypes.c_float * n).from_buffer_copy(raw)
            self.judged = bool(self.lib.reds_set_judge(buf, n))

    def plans(self):
        """The trained weights of both sides (general/red.txt, white.txt), as the engine reads them."""
        out = {}
        for side in ("red", "white"):
            path = os.path.join(self.folder, f"{side}{self.old}.txt")
            lines = []
            if os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    lines = [x.strip() for x in f if x.strip() and not x.startswith("#")]
            out[side] = lines
        return out

    @staticmethod
    def request(seed, scenario, human, think, plans, record, extra="", optional=True):
        text = f"seed {seed}\nscenario {scenario}\nhuman {human}\nthink {think}\noptional {int(optional)}\n"
        for side in ("red", "white"):
            text += f"plan {side}\n" + "\n".join(plans.get(side, [])) + "\nend\n"
        return text + extra + "record\n" + "\n".join(record) + "\n"

    def step(self, seed, scenario, human, think, plans, record, pause=None, optional=True):
        """The game played up to the person's next decision (a dict: see web.cpp). With pause=N
        it also stops before the general's next activation once the record holds N lines
        (pending kind "pause"), so each of the general's activations can be shown on its own.
        optional: the optional rules 21.1-21.4 (False only for a game begun before they were in)."""
        extra = f"pause {pause}\n" if pause is not None else ""
        out = self.lib.reds_step(self.request(seed, scenario, human, think, plans, record, extra, optional).encode("utf-8"))
        v = json.loads(out.decode("utf-8"))
        if "fatal" in v:
            raise GeneralError(v["fatal"])
        return v

    def odds(self, seed, scenario, human, think, plans, record, target, attackers, air="-", naval="-", optional=True):
        """The odds of an attack the person is putting together, on the board as it stands."""
        extra = f"odds {target} {'+'.join(attackers)} {air or '-'} {naval or '-'}\n"
        out = self.lib.reds_step(self.request(seed, scenario, human, think, plans, record, extra, optional).encode("utf-8"))
        return json.loads(out.decode("utf-8"))

    def data(self):
        """The map and the counters: {"hexes": [...], "sides": [...], "units": [...]} (see web.cpp)."""
        return json.loads(self.lib.reds_data().decode("utf-8"))
