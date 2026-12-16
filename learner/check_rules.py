"""Does the learner's game follow the rules exactly? Every step of whole games, against the Python rules.

    python check_rules.py <first seed> <games> <workers> [axis weights .bin] [soviet weights .bin]

For every choice it asks two things: is everything on offer legal, and is everything legal on offer?
It also plays the same moves, dice and losses on the Python board and compares the two boards after
every combat and supply check, the chits in the cup, and the score of every turn.
Without weights both sides pick at random, which reaches far stranger positions than good play.
"""
import ctypes, os, sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# in the repository, or in the desktop folder next to it
RULES = next(p for p in (ROOT.parent / "python", ROOT.parent / "github/vassal-api/python") if (p / "ava_engine.py").exists())
LABELS = ['-', 'Supply Check', 'Manstein', 'Soviet Reinforcement', '4PzG', '8A', '16A', '11A', '18A', '27A',
          'Axis Reinforcement', '23A', '-', '34A', '-', '3SA', '-', '52A', '-', '54A']
SUPPLY, MANSTEIN, REINF = 1, 2, 3


def check(job):
    seed, files = job
    sys.path.insert(0, str(RULES))
    import ava_ai as A, ava_engine as E, ava_leningrad as L, ava_sim as S
    lib = ctypes.CDLL(str(ROOT / "src/learner.dll"))
    lib.story.restype = ctypes.c_void_p
    lib.words.restype = ctypes.c_char_p
    lib.words.argtypes = lib.drop.argtypes = [ctypes.c_void_p]
    shape = (ctypes.c_int * 13)()
    lib.shape(shape)
    size = shape[10]
    nets = []
    for f in files:
        raw = Path(f).read_bytes() if f else bytes(4 * size)
        assert len(raw) == 4 * size
        nets.append((ctypes.c_float * size).from_buffer_copy(raw))
    story = lib.story(nets[0], nets[1], ctypes.c_uint(seed), (ctypes.c_float * 5)(0.02, 1, 0, 0, 1))
    text = lib.words(story).decode()
    lib.drop(story)

    g = S.SimGame(seed)
    names = sorted(g.hm.pos)
    ids = {h: i for i, h in enumerate(names)}
    sides = [None, "Axis", "Soviet"]
    boxes = {None: 0, L.AVAILABLE_BOX["Axis"]: 1, L.AVAILABLE_BOX["Soviet"]: 2, L.ELIMINATED_BOX: 3}
    stats = Counter()
    s = dict(line="", active=set(), moved=set(), armies=[], picks=[], cup=Counter(), held=set(), side=None,
             resolving=False, fought=set(), advance=None, second=None, remaining=0, legal=[], arrivals=[], built=None,
             removed=None, over=False, turn=0)

    def need(ok, why):
        if not ok:
            raise AssertionError(f"seed {seed} turn {g.turn}: {why} | {s['line'][:150]}")

    def board():
        out = [int(g.zhukov)]
        for p in g.pieces:
            out += [ids.get(p.hex, 65535), boxes[p.box], int(p.flipped)]
        return out + [sides.index(g.control[h]) for h in g.major]

    def compare(values):
        mine = board()
        need(values == mine, f"boards differ {[(i, x, y) for i, (x, y) in enumerate(zip(values, mine)) if x != y][:6]}")
        stats["boards"] += 1

    def finish_advance():
        s["advance"] = s["second"] = None

    for line in text.splitlines():
        s["line"] = line
        tag, *tok = line.split()
        if tag == "ERROR":
            need(False, "the engine stopped")
        elif tag == "C":                                   # chits chosen for the coming turn
            cut = tok.index("/")
            s["picks"], s["armies_new"] = [int(x) for x in tok[:cut]], [int(x) for x in tok[cut + 1:]]
        elif tag == "T":
            g.turn = int(tok[0])
            need(g.turn == s["turn"] + 1, "turn order")
            s["turn"] = g.turn
            zhukov = g.zhukov
            g.begin_turn()
            s["arrivals"] = list(g.track_arrivals)
            armies = [LABELS[x] for x in s["armies_new"]]
            need(len(armies) == E.armies_available(g.turn) == len(set(armies)), "number of army chits")
            need(armies[:len(s["armies"])] == s["armies"] and set(armies) <= set(E.ARMY_CHOICE), "army chits")
            s["armies"] = g.armies = armies
            picks = [LABELS[x] for x in s["picks"]]
            row = A.TURN_TRACK[g.turn] if hasattr(A, "TURN_TRACK") else S.A.TURN_TRACK[g.turn]
            for side, key in (("Axis", "ger"), ("Soviet", "su")):
                pool = E.chit_pool(side, g.turn, armies)
                mine = [c for c in picks if c in pool]
                need(len(mine) == len(set(mine)) == min(row[key], len(pool)), f"{side} chit count")
                need(all(c in mine for c in pool if c.endswith("Reinforcement")), f"{side} mandatory chit (6.2)")
                picks = [c for c in picks if c not in mine]
                stats["chits"] += len(mine)
            need(not picks, "a chit that may not be chosen")
            s["cup"] = Counter(s["picks"] + [SUPPLY])
            s["held"] = {MANSTEIN} if MANSTEIN in s["cup"] else set()
            if zhukov and REINF in s["cup"]:
                s["held"].add(REINF)
            s["cup"] -= Counter(s["held"])
        elif tag == "K":                                   # what the turn order does next
            event, drawn = map(int, tok)
            finish_advance()
            if event == 7:                                 # over, right after turn 9's Supply Check (18.1)
                need(g.turn == 9 and drawn == SUPPLY and not s["cup"][SUPPLY], "ended too early")
            elif event == 1:                               # a chit is drawn and used
                need(s["cup"][drawn] > 0, "drew a chit that is not in the cup")
                s["cup"][drawn] -= 1
            elif event in (2, 3):                          # held chit instead; the drawn one goes back
                chit = MANSTEIN if event == 2 else REINF
                need(chit in s["held"] and s["cup"][drawn] > 0, "interrupt")
                s["held"].remove(chit)
                stats["interrupts"] += 1
            elif event in (4, 5):
                chit = MANSTEIN if event == 4 else REINF
                need(chit in s["held"] and not +s["cup"], "held chit at the end of the turn")
                s["held"].remove(chit)
            elif event == 6:
                need(not +s["cup"] and not s["held"], "turn ended with chits left")
            stats["events"] += 1
        elif tag == "#":
            finish_advance()
            g.just_retreated, g.attacked_hexes, g.attacked_unit_ids = set(), set(), set()
            code = int(tok[0])
            if code:
                hq = g.hq_of("Soviet" if code & 1 else "Axis", LABELS[code])
                s["active"] = {p.id for p in E.activated_units(g.view(), hq)[0]} | {hq.id} if hq and hq.hex else set()
                s["side"] = "Soviet" if code & 1 else "Axis"
            else:
                s["active"] = {u.id for d in E.surprise_attack(g.view()).values() for u in d["units"] if u.hex}
                s["side"] = "Axis"
            s["opening"], s["moved"], s["fought"] = not code, set(), set()
        elif tag == "o":                                   # everything on offer for one choice
            kind, *rest = tok
            rest = [int(x) for x in rest]
            view = g.view()
            if kind == "M":
                p, offer = g.pieces[rest[0]], {names[h] for h in rest[1:]}
                need(p.id in s["active"] and p.id not in s["moved"] and not s["fought"] and not s["opening"], "may not move")
                can = set(view.reachable(p)) | set(E.reachable_strategic(view, p))
                can = {h for h in can if h != p.hex and view.stack_room(h, p.side) > 0}
                need(offer == can, f"moves: not legal {sorted(offer - can)[:5]}, missing {sorted(can - offer)[:5]}")
                stats["move choices"] += 1
                stats["moves offered"] += len(offer)
            elif kind == "T":
                finish_advance()
                offer, can = {names[h] for h in rest}, set()
                live = [p for p in g.pieces if p.id in s["active"] and p.hex and p.id not in g.attacked_unit_ids]
                for h in {n for p in live for n in g.hm.neighbours(p.hex)}:
                    if h in g.attacked_hexes or not any(q.side != s["side"] for q in view.at(h)):
                        continue
                    att = [p for p in live if h in g.hm.neighbours(p.hex) and E.may_attack(g.hm, p, h) and (p.attack or 0) > 0]
                    if att:
                        c = E.plan_combat(view, att, h, ignore_rivers=s["opening"], excluded_from_defense=g.just_retreated)
                        if not c.cancelled and c.defenders:
                            can.add(h)
                need(offer == can, f"targets: not legal {sorted(offer - can)}, missing {sorted(can - offer)}")
                stats["target choices"] += 1
            elif kind == "S":
                p = g.pieces[rest[0]]
                offer = {names[h] for h in rest[1:]}
                can = set(E.second_advance_hexes(view, p, p.hex)) if s["second"] == p.id else set()
                need(offer == can, f"second hex: {sorted(offer ^ can)}")
            elif kind == "P":
                offer = {names[h] for h in rest}
                can = {h for h in s["legal"] if view.stack_room(h, s["side"]) > 0}
                need(offer == can, f"placement: {sorted(offer ^ can)[:6]}")
                stats["placement choices"] += 1
            elif kind == "F":
                offer = {names[h] for h in rest}
                can = set(E.fortress_build_options(view, g.scenario))
                need(offer == can, f"fortress: {sorted(offer ^ can)}")
                s["built"] = bool(can)
        elif tag == "D":
            finish_advance()
            side = s["side"] = sides[int(tok[0])]
            s["legal"] = E.reinforcement_hexes(g.view(), side)
            here = [i for i in s["arrivals"] if g.by_id[i] in g.available[side]]
            s["due"] = here
            s["remaining"] = E.reinforcements_due(g.turn, side) + len(here)
        elif tag == "!":
            h, die, column, opening, *att = map(int, tok)
            target, attackers = names[h], [g.pieces[i] for i in att]
            need(all(p.id in s["active"] and target in g.hm.neighbours(p.hex) and E.may_attack(g.hm, p, target)
                     for p in attackers), "who attacks (10.1)")
            need(target not in g.attacked_hexes and not any(p.id in g.attacked_unit_ids for p in attackers), "attacked twice (10.2)")
            fro = {p.id: p.hex for p in attackers}
            c = g.resolve_attack(g.view(), attackers, target, die, ignore_rivers=bool(opening))
            need(c is not None and c.column == column, "odds column")
            s.update(resolving=True, advance=(target, {p.id for p in attackers}, fro), second=None)
            s["fought"].add(target)
            stats["combats"] += 1
        elif tag == "$":
            finish_advance()
            for side in ("Soviet", "Axis"):
                view = g.view()
                for u in E.supply_losses(view, side):
                    if u.hex:
                        g.apply_losses(view, [u], 1, supply=True)
            s.update(resolving=True, built=None, removed=None, check=True)
            stats["supply checks"] += 1
        elif tag == "F":
            need(E.can_build_fortress(g.view(), names[int(tok[0])], g.scenario), "fortress (14.1)")
            g.build_fortress_step(names[int(tok[0])])
            s["built"] = "yes"
            stats["fortress steps"] += 1
        elif tag == "R":
            need(E.can_remove_stand_fast(g.view(), names[int(tok[0])]), "Stand Fast (16.2)")
            g.remove_stand_fast(names[int(tok[0])])
            s["removed"] = True
            stats["stand fast"] += 1
        elif tag == "=":
            if s.get("check"):
                if g.turn >= 4 and s["built"] is None:
                    need(not E.fortress_build_options(g.view(), g.scenario), "could have built a fortress")
                if g.turn >= 6 and not s["removed"]:
                    need(not any(E.can_remove_stand_fast(g.view(), h) for h in E.stand_fast_hexes(g.view())), "could have removed a marker")
                s["check"] = False
            compare([int(x) for x in tok])
            s["resolving"] = False
        elif tag == "@" and not s["resolving"]:
            mode = tok[0]
            op, i, h, *path = map(int, tok[1:])
            p, dest, view = g.pieces[i], names[h], g.view()
            if mode == "M":
                need(p.id in s["active"] and p.id not in s["moved"], "moved twice")
                s["moved"].add(p.id)
                before = dict(g.control)
                g.move(p, dest, "move")
                took = {x for x in g.control if g.control[x] != before[x] and x != dest}
                need(took == {names[x] for x in path if before[names[x]] != p.side}, "cities taken on the way (3.4)")
                stats["moves"] += 1
            elif mode == "V":
                target, who, fro = s["advance"] or (None, (), {})
                need(p.id in who and dest == target and view.stack_room(dest, p.side) > 0
                     and not any(q.side != p.side for q in view.at(dest)), "advance (10.7)")
                who.discard(p.id)
                s["second"] = p.id if E.max_advance(g.hm, p, fro[p.id], dest) == 2 else None
                g.move(p, dest, "advance")
                stats["advances"] += 1
            elif mode == "W":
                need(s["second"] == p.id and dest in E.second_advance_hexes(view, p, p.hex), "second hex (10.7)")
                s["second"] = None
                g.move(p, dest, "advance")
                stats["second hexes"] += 1
            elif op == 3:
                side = s["side"]
                need(s["remaining"] > 0 and dest in s["legal"] and view.stack_room(dest, side) > 0 and p in g.available[side], "reinforcement (12.1)")
                if s["due"]:
                    need(p.id in s["due"], "arrivals come first")
                    s["due"].remove(p.id)
                g.available[side].remove(p)
                need(not p.flipped, "comes back at full strength (12.3)")
                s["remaining"] -= 1
                p.hex, p.box = dest, None
                g.set_control(dest, side)
                stats["reinforcements"] += 1
            else:
                need(False, "unexpected step")
        elif tag == "S":
            turn, vp = map(int, tok)
            need(turn == g.turn and g.vp_score()["total"] == vp, f"score {g.vp_score()['total']}")
            need(not g.validate(), "stacking")
            stats["scores"] += 1
    need(stats["scores"] == 9 and stats["supply checks"] == 9, "unfinished game")
    stats["games"] = 1
    return stats


if __name__ == "__main__":
    if os.getenv("PYTHONHASHSEED") != "0":
        sys.exit("Set PYTHONHASHSEED=0 first")
    first, games, workers = (int(x) for x in sys.argv[1:4])
    files = (sys.argv[4:] + [None, None])[:2]
    total = Counter()
    bad = 0
    with ProcessPoolExecutor(workers) as pool:
        jobs = [pool.submit(check, (seed, files)) for seed in range(first, first + games)]
        for j in jobs:
            try:
                total.update(j.result())
            except AssertionError as e:
                bad += 1
                if bad <= 8:
                    print("WRONG", e)
    print(f"{games - bad} of {games} games follow the rules exactly")
    print(dict(total))
