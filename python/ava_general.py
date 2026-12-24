"""
The generals (general/general.dll, C++; sources in general/src): the Germans' with the plans in general/,
the Soviets' with those in general/soviet/.

GeneralPolicy has the same doors as ava_ai.Policy, so the sidecar and the simulator use it like any
other policy. It does not think itself: it hands the board to the library and carries out the answer
(moves, attacks one at a time, advances, when to play Manstein, where reinforcements arrive) through the
ordinary rules of this program. The library tries the choices on copies of the game, played on with
other dice, and sees only what a player sees: the cup's order and the enemy's chits are guessed.

If the library is missing or an answer fails, the policy it is based on (ava_search.SearchPolicy) decides.
"""
import ctypes
import os
import threading

import ava_engine as E
import ava_leningrad as A
from ava_search import SearchPolicy

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "general")
CHITS = ["-", "Supply Check", "Manstein", "Soviet Reinforcement", "4PzG", "8A", "16A", "11A", "18A", "27A",
         "Axis Reinforcement", "23A", "-", "34A", "-", "3SA", "-", "52A", "-", "54A"]
CODE = {n: i for i, n in enumerate(CHITS) if n != "-"}
SIDES = {"Axis": 1, "Soviet": 2}
NOWHERE = 65535
# The share of the time for an activation that goes to the second look (think.hpp, refine): single units sent
# somewhere else than the plan says. 0 = off: it wins nothing with these plans (general/src/gain.cpp, 2026-12-17).
SECOND_LOOK = {"Axis": 0.0, "Soviet": 0.0}
# Seconds for choosing the plan of an activation; then for trying single units in other places, and in how many
# rounds (think.hpp, polish); and the share of the games in which it expects the answers that would hurt most now
# (think.hpp, findDanger).
PLAN_TIME = {"Axis": 1.8, "Soviet": 3.0}
UNIT_LOOK = {"Axis": (3.2, 6), "Soviet": (0.0, 6)}
EXPECT_WORST = {"Axis": 0.5, "Soviet": 0.0}


class Trouble(RuntimeError):
    pass


def library(folder=FOLDER):
    """The library, or None where it cannot run (not Windows, not built, processor too old)."""
    # On Linux (cloud sessions, tests) a general.so built on that machine: `bash general/build.sh general.so`, then copy it
    # next to general.dll. It is not in the repo; the game on Windows only ever loads general.dll.
    path = os.path.join(folder, "general.dll" if os.name == "nt" else "general.so")
    if not os.path.exists(path):
        return None
    try:
        if os.name == "nt" and not ctypes.windll.kernel32.IsProcessorFeaturePresent(40):   # AVX2, every PC since about 2015
            return None
        lib = ctypes.CDLL(path)
    except OSError:
        return None
    lib.openDesk.restype = ctypes.c_void_p
    lib.openDesk.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int,
                             ctypes.c_double, ctypes.c_double]
    lib.openSecond.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
    lib.closeDesk.argtypes = [ctypes.c_void_p]
    lib.lookTwice.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_int]
    lib.moveUnits.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_int, ctypes.c_int]
    lib.expectWorst.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_double]
    lib.fixDesk.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint]
    lib.ask.restype = ctypes.c_char_p
    lib.ask.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.lastTrouble.restype = ctypes.c_char_p
    return lib


class GeneralPolicy(SearchPolicy):
    general = True

    def __init__(self, side="Axis", weights=None, opponent_weights=None, seed=0, folder=FOLDER, threads=None,
                 plan_time=None, fight_time=0.7, ahead=None, say=None):
        super().__init__(weights, opponent_weights=opponent_weights, seed=seed)
        self.side, self.say = side, say or (lambda text: None)
        self.lib = library(folder)
        self.desk = None
        self.gate = threading.Lock()
        self.failures = 0
        self.last_plan = None
        if self.lib is None:
            return
        if side == "Soviet":
            folder = os.path.join(folder, "soviet")
            if not os.path.exists(os.path.join(folder, "soviet.txt")):
                return
        # its own ways of playing (axis.txt first, then axis2.txt ...); the kinds of enemy it expects (foe*.txt and, as "-", the ordinary AI); the judge
        def path(name):
            f = os.path.join(folder, name)
            return os.path.abspath(f).encode() if os.path.exists(f) else b""
        foes = [path(f) for f in sorted(os.listdir(folder)) if f.startswith("foe") and f.endswith(".txt")]
        def plans(start):
            return [path(f) for f in sorted(os.listdir(folder)) if f.startswith(start) and f.endswith(".txt")]
        own = plans(side.lower())
        files = [b"|".join(own), b"|".join(foes + ([b"-"] if side == "Axis" else [])), path("judge.bin")]
        plan_time = PLAN_TIME[side] if plan_time is None else plan_time
        threads = threads or max(1, (os.cpu_count() or 4) - 2)
        ahead = ahead or (3 if side == "Axis" else 2)      # whole turns the look-ahead plays before the judge is asked
        self.desk = self.lib.openDesk(SIDES[side], *files, ahead, threads, plan_time, fight_time) or None
        if self.desk is None:
            self.say(f"The C++ general could not start: {self.lib.lastTrouble().decode(errors='replace')}")
            return
        self.lib.lookTwice(self.desk, SECOND_LOOK[side], 1)
        # the same for when the enemy leaves Leningrad empty (it then goes there, and expects him behind its front)
        if plans("open_" + side.lower()) and path("open_judge.bin") and not self.lib.openSecond(
                self.desk, b"|".join(plans("open_" + side.lower())), b"|".join(plans("open_foe")), path("open_judge.bin")):
            self.say(f"The general has no plan for an open Leningrad: {self.lib.lastTrouble().decode(errors='replace')}")
        # (after the second way to think is there: both get it)
        self.lib.moveUnits(self.desk, UNIT_LOOK[side][0], 0, UNIT_LOOK[side][1])
        enemy = path(os.path.join("soviet", "soviet.txt")) if side == "Axis" else b""
        if EXPECT_WORST[side] and enemy and not self.lib.expectWorst(self.desk, enemy, 56, EXPECT_WORST[side]):
            self.say(f"The general does not look for the worst answers: {self.lib.lastTrouble().decode(errors='replace')}")
        import ava_sim as S
        names = sorted(S.SimGame(seed=0).hm.pos)
        self.hexes = [f"{self.lib.hexName(i):04d}" for i in range(self.lib.hexCount())]
        assert self.hexes == names, "the map of the general and the map of the game differ"
        self.hex_no = {h: i for i, h in enumerate(self.hexes)}
        self.order_of_battle = [(p.name, p.side, p.kind, p.hex if p.kind == "standfast" else None)
                                for p in S.SimGame(seed=0).pieces]
        assert len(self.order_of_battle) == self.lib.pieceCount(), "the units of the general and of the game differ"
        out = (ctypes.c_int * 32)()
        self.sources = [self.hexes[out[i]] for i in range(self.lib.sources(out))]

    def __del__(self):
        if getattr(self, "desk", None):
            self.lib.closeDesk(self.desk)
            self.desk = None

    @property
    def ready(self):
        return self.desk is not None and self.failures < 5

    # ---------------------------------------------------------------- the board for the library
    def _match(self, sim):
        """{number of the piece in the library: piece of `sim`}: units and HQs by name, Stand Fast markers
        by hex, fortress markers as they come."""
        units, forts, marks = {}, [], {}
        for p in sim.pieces:
            if p.kind in ("unit", "hq"):
                units[(p.name, p.side)] = p
            elif p.kind == "fort":
                forts.append(p)
            elif p.kind == "standfast" and p.hex:
                marks[p.hex] = p
        out, seen = {}, 0
        for i, (name, side, kind, h) in enumerate(self.order_of_battle):
            p = units.get((name, side)) if kind in ("unit", "hq") else marks.get(h) if kind == "standfast" \
                else forts.pop(0) if forts else None
            if p is not None:
                out[i] = p
                seen += kind in ("unit", "hq")
        if seen != len(units):
            raise Trouble(f"{len(units) - seen} unit(s) of the board are unknown to the general")
        return out

    def _ask(self, sim, what, arg=0, cup=None, active=(), skip=(), extra=None):
        pieces = self._match(sim)
        number = {p.id: i for i, p in pieces.items()}
        boxes = {A.AVAILABLE_BOX["Axis"]: 1, A.AVAILABLE_BOX["Soviet"]: 2, A.ELIMINATED_BOX: 3}
        table = [int(bool(sim.zhukov))]
        for i in range(len(self.order_of_battle)):
            p = pieces.get(i)
            if p is None:
                table += [NOWHERE, 0, 0]
            else:
                table += [self.hex_no[p.hex] if p.hex else NOWHERE, 0 if p.hex else boxes.get(p.box, 0), int(bool(p.flipped))]
        table += [SIDES.get(sim.control.get(h), 2) for h in sim.major]
        for line in (sim.eliminated, sim.available["Axis"], sim.available["Soviet"]):
            row = [number[p.id] for p in line if p.id in number]
            table += row + [NOWHERE] * (len(self.order_of_battle) - len(row))

        def listed(items):
            items = list(items)
            return [len(items), *items]
        chits = [CODE[c] for c in (sim.cup if cup is None else cup) if c in CODE]
        order = [sim.turn, 1, max(1, getattr(sim, "cup_total", 1), len(chits)), CODE.get(sim.held.get("Axis"), 0),
                 CODE.get(sim.held.get("Soviet"), 0)]
        order += listed(CODE[a] for a in sim.armies)
        for group in (sim.used, sim.seen, sim.returned):
            order += listed(CODE[c] for c in set(group) if c in CODE)
        order += listed(SIDES.get(sim.control.get(h), 2) for h in self.sources)
        order += listed(chits)
        if what >= 2:
            order += listed(number[i] for i in active if i in number)
            order += listed(number[i] for i in sim.attacked_unit_ids if i in number)
            order += listed(number[i] for i in sim.just_retreated if i in number)
            order += listed(self.hex_no[h] for h in set(sim.attacked_hexes) | set(skip))
            if what == 3:
                order += listed(number[i] for i in extra if i in number)
            if what == 5:
                order += listed(self.hex_no[h] for h in extra)
        if what == 5:
            arg = number[arg]
        if what == 3:
            arg = self.hex_no[arg]
        b = (ctypes.c_uint16 * len(table))(*table)
        o = (ctypes.c_int * len(order))(*order)
        with self.gate:
            text = self.lib.ask(self.desk, b, o, len(order), what, arg).decode(errors="replace")
        if "ERROR" in text:
            raise Trouble(text[-200:])
        return text.split("\n"), {i: p.id for i, p in pieces.items()}

    def _failed(self, what, problem):
        self.failures += 1
        self.say(f"The C++ general could not decide ({what}: {problem}); the ordinary AI does it instead.")

    # ---------------------------------------------------------------- the decisions
    def activate(self, game, view, hq, units):
        sim = self._sim_of(game) if self.ready else None
        if sim is None:
            return super().activate(game, view, hq, units)
        try:
            lines, ids = self._ask(sim, 1, CODE[hq.code])
        except Exception as problem:
            self._failed("moves", problem)
            return super().activate(game, view, hq, units)
        self._side_turn = hq.side
        self.last_choice, self.last_report = None, None
        for line in lines:
            tag, *t = line.split(" ", 3) if line.startswith("P") else line.split()
            if tag == "M":
                cur = game.view().by_id.get(ids[int(t[0])])
                if cur is not None and cur.hex:
                    try:
                        game.move(cur, self.hexes[int(t[1])], "move")
                    except Exception as problem:
                        self.say(f"  {cur.label} stays where it is: {problem}")
            elif tag == "P":
                self.last_plan = {"good": float(t[0]), "tried": int(t[1]), "plan": t[2]}
        self._fight(game, [u.id for u in units])

    def _fight(self, game, active, resolve=None, opening=False):
        """The combat segment: one attack after the other, each chosen on the board as it is then."""
        skip, made = set(), 0
        for _ in range(40):
            sim = self._sim_of(game)
            try:
                if sim is None:
                    raise Trouble("no copy of the board")
                lines, ids = self._ask(sim, 2, int(opening), active=active, skip=skip)
            except Exception as problem:
                self._failed("attacks", problem)
                return made
            tag, *t = lines[0].split()
            if tag != "A":
                return made
            view, target = game.view(), self.hexes[int(t[0])]
            attackers = [view.by_id[ids[int(i)]] for i in t[1:] if ids[int(i)] in view.by_id]
            skip.add(target)
            if resolve is not None:
                resolve(view, attackers, target)
            elif getattr(self, "resolver", None) is not None:
                self.resolver(view, attackers, target)
            else:
                game.resolve_attack(view, attackers, target, game.rng.randint(1, 6))
            made += 1
            view = game.view()
            who = [u.id for u in attackers if u.id in view.by_id and view.by_id[u.id].hex]
            if view.at(target) or not who:
                continue
            try:
                lines, ids = self._ask(self._sim_of(game), 3, target, active=active, skip=skip, extra=who)
            except Exception as problem:
                self._failed("advance", problem)
                continue
            for line in lines:
                if line.startswith("V"):
                    _, i, h = line.split()
                    cur = game.view().by_id.get(ids[int(i)])
                    if cur is not None and cur.hex:
                        try:
                            game.move(cur, self.hexes[int(h)], "advance")
                        except Exception as problem:
                            self.say(f"  {cur.label} does not advance: {problem}")
        return made

    def surprise_attacks(self, game, resolve):
        sim = self._sim_of(game) if self.ready else None
        if sim is None:
            return super().surprise_attacks(game, resolve)
        try:
            lines, ids = self._ask(sim, 0)
        except Exception as problem:
            self._failed("surprise attack", problem)
            return super().surprise_attacks(game, resolve)
        self._side_turn = "Axis"
        return self._fight(game, [ids[int(i)] for i in lines[0].split()[1:]], resolve, opening=True)

    def wants_interrupt(self, side, drawn_owner, cup_left, cup_total, game=None, chit=None):
        # the Supply Check too: put back, it leaves time for the chits still in the cup (on turn 9 it ends the game)
        sim = self._sim_of(game) if self.ready and chit in CODE and drawn_owner in (E.enemy_of(side), "both") else None
        if sim is not None:
            try:
                return self._ask(sim, 4, cup=[chit] + [c for c in sim.cup])[0][0] == "Y"
            except Exception as problem:
                self._failed("Manstein", problem)
        return super().wants_interrupt(side, drawn_owner, cup_left, cup_total, game, chit)

    def withdrawals(self, game, view):
        """11.2: the units to take off the map after this Supply Check, so that they come back by rail later."""
        sim = self._sim_of(game) if self.ready else None
        if sim is None or sim.turn < 3 or sim.turn >= E.last_turn("Leningrad"):
            return []
        try:
            lines, ids = self._ask(sim, 6)
            chosen = [view.by_id.get(ids[int(i)]) for i in lines[0].split()[1:]]
        except Exception as problem:
            self._failed("withdrawals", problem)
            return []
        return [u for u in chosen if u is not None and E.can_voluntarily_remove(view, u)]

    def choose_chits(self, game, side, pool, limit):
        """6.2: the Soviet tries every set of HQs on copies of the game; the Germans have nothing to choose from."""
        usual = super().choose_chits(game, side, pool, limit)
        sim = self._sim_of(game) if self.ready and side == "Soviet" == self.side and len(pool) > limit else None
        if sim is None:
            return usual
        try:
            chosen = [CHITS[int(c)] for c in self._ask(sim, 7, cup=[])[0][0].split()[1:]]
        except Exception as problem:
            self._failed("chits", problem)
            return usual
        must = [c for c in pool if c.endswith("Reinforcement")]
        good = len(set(chosen)) == len(chosen) == len(usual) and set(must) <= set(chosen) <= set(pool)
        return chosen if good else usual

    def fortress_site(self, game, usual, options):
        """14.1: the hex for this Supply Check's fortress step, tried out on copies of the game."""
        sim = self._sim_of(game) if self.ready and len(options) > 1 and self.side == "Soviet" else None
        if sim is None:
            return usual
        try:
            site = self.hexes[int(self._ask(sim, 8, self.hex_no[usual])[0][0].split()[1])]
        except Exception as problem:
            self._failed("fortress", problem)
            return usual
        return site if site in options else usual

    def choose_reinforcement_hex(self, game, view, side, hexes, f=None):
        sim = self._sim_of(game) if self.ready and len(hexes) > 1 else None
        if sim is not None and sim.available[side]:
            try:
                piece = getattr(self, "_arriving", None) or sim.available[side][0].id
                room = [h for h in hexes if view.stack_room(h, side) > 0]
                if room:
                    return self.hexes[int(self._ask(sim, 5, piece, extra=room)[0][0].split()[1])]
            except Exception as problem:
                self._failed("reinforcements", problem)
        return super().choose_reinforcement_hex(game, view, side, hexes, f)

    @staticmethod
    def loss_order(unit):
        """10.5, the owner decides: infantry first, HQs last. A full-strength mechanized unit is also a point."""
        return (2 if unit.kind == "hq" else 1 if unit.stats and unit.stats.get("mechanized") else 0, unit.attack or 0)
