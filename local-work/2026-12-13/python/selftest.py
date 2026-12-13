"""
selftest.py - checks ava_engine.py against the rulebook and against the live module.

Offline section: rulebook examples and pure logic, no VASSAL needed.
Live section: needs the AI module open in VASSAL; exercises the engine against a real game.

    python selftest.py            # offline only
    python selftest.py --live     # offline + live (starts a Solo Leningrad game)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# works whether this file sits next to the library or above the package folder
for cand in (HERE, os.path.join(HERE, "bridge", "AVA-AI-Bridge", "python")):
    if cand not in sys.path:
        sys.path.insert(0, cand)

import ava_leningrad as A
import ava_engine as E

PASS = []
FAIL = []


def check(label, got, want):
    if got == want:
        PASS.append(label)
    else:
        FAIL.append(f"{label}: got {got!r}, wanted {want!r}")


def check_true(label, cond, detail=""):
    if cond:
        PASS.append(label)
    else:
        FAIL.append(f"{label}: {detail}")


class Stub:
    def __init__(self, ident, name, side, kind, hexname, stats=None, flipped=False):
        self.id = ident
        self.name = name
        self.side = side
        self.kind = kind
        self.hex = hexname
        self.stats = stats or {}
        self.flipped = flipped

    @property
    def label(self):
        return self.name


# ============================================================ offline: rulebook examples
def offline():
    # 10.3 combat ratio examples, verbatim from the rulebook
    check("10.3 15:5 -> 3-1", A.CRT_COLUMNS[E.odds_column_exact(15, 5)], "3-1")
    check("10.3 26:9 -> 2-1", A.CRT_COLUMNS[E.odds_column_exact(26, 9)], "2-1")
    check("10.3 12:7 -> 1.5-1", A.CRT_COLUMNS[E.odds_column_exact(12, 7)], "1.5-1")
    check("10.3 18:13 -> 1-1", A.CRT_COLUMNS[E.odds_column_exact(18, 13)], "1-1")
    check("10.3 25:2 -> 10+", A.CRT_COLUMNS[E.odds_column_exact(25, 2)], "10+")
    check("10.3 below 1:1 cancelled", (A.CRT_COLUMNS[E.odds_column_exact(9, 10)]
                                       if E.odds_column_exact(9, 10) is not None else None),
          None)
    # 10.3(3)+10.3(4): the rulebook's own example - 3:1 shifted twice lands on 1.5:1
    check("10.3 3:1 with 2 shifts -> 1.5-1", A.CRT_COLUMNS[E.odds_column_exact(30, 10, 2)], "1.5-1")
    check("10.3 shifts can cancel an attack", E.odds_column_exact(12, 10, 2), None)
    # the rulebook's own combat example: 8 = 5 + 1.5 + 1.5 vs defense 2 -> 4-1
    check("10.3 halved units sum as 5+1.5+1.5=8 -> 4-1",
          A.CRT_COLUMNS[E.odds_column_exact(5 + 1.5 + 1.5, 2)], "4-1")
    # 1.2: drop fractions at the end of the calculation
    check("1.2 3 halved is 1.5, not 1", E.odds_column_exact(1.5, 2), None)

    # 10.4 results
    check("10.4 R", E._decode_result("R"), (0, 1))
    check("10.4 RR", E._decode_result("RR"), (0, 2))
    check("10.4 1RR", E._decode_result("1RR"), (1, 2))
    check("10.4 3RR", E._decode_result("3RR"), (3, 2))
    check("10.4 -", E._decode_result("-"), (0, 0))
    check("10.4 A2 is an attacker loss", E.attacker_losses("A2"), 2)
    check("10.4 R is not an attacker loss", E.attacker_losses("R"), 0)
    # 14.2 fortress conversion of retreats into step losses
    check("14.2 R -> 1 step", E._fortress_steps("R"), 1)
    check("14.2 RR -> 2 steps", E._fortress_steps("RR"), 2)
    check("14.2 1RR -> 3 steps", E._fortress_steps("1RR"), 3)

    # 4.0 deployment formation matching
    check("4.0 4Pz1Pz is 4PzG", E.formation_of("4Pz1Pz", "Axis"), "4PzG")
    check("4.0 16A12 is 16A", E.formation_of("16A12", "Axis"), "16A")
    check("4.0 Sov 8A23T is 8A", E.formation_of("Sov 8A23T", "Soviet"), "8A")
    check("4.0 111 falls back to its set-up zone (N)", E.formation_of("111", "Soviet", "2917"), "N")
    check("4.0 an Available-box unit has no zone", E.formation_of("206", "Axis"), None)

    # 12.2 reinforcement counts off the scenario turn track
    check("12.2 turn 4 Soviet reinforcements", E.reinforcements_due(4, "Soviet"), 6)
    check("12.2 turn 1 has none", E.reinforcements_due(1, "Axis"), 0)

    # 7.3 / 18.1 interrupts
    check("7.3 Manstein can cancel a normal chit", E.interrupt_cancellable("16A chit"), True)
    check("18.1 Zhukov protects Soviet Reinforcements",
          E.interrupt_cancellable("Sov Reinforcement", zhukov=True), False)
    check("18.1 without Zhukov they are cancellable",
          E.interrupt_cancellable("Sov Reinforcement", zhukov=False), True)

    # 18.1 victory
    check("18.1 54 VP wins", E.axis_wins(54), True)
    check("18.1 53 VP does not", E.axis_wins(53), False)

    # 10.8 where broken units go
    check("10.8 Soviet foot -> Available",
          E.broken_unit_goes_to(Stub("a", "Sov 8A10", "Soviet", "unit", "0101")), "available")
    check("10.8 Soviet mech -> Eliminated",
          E.broken_unit_goes_to(Stub("b", "Sov 8A23T", "Soviet", "unit", "0101",
                                     {"mechanized": True})), "eliminated")
    check("10.8 German -> Eliminated",
          E.broken_unit_goes_to(Stub("c", "16A12", "Axis", "unit", "0101")), "eliminated")

    # 10.5 step loss default order
    full = Stub("f", "A", "Axis", "unit", "0101", flipped=False)
    red = Stub("r", "B", "Axis", "unit", "0101", flipped=True)
    plan = E.step_loss_plan(None, [red, full], 2)
    check("10.5 flips the full unit first", plan[0], ("flip", full))
    check("10.5 then eliminates the reduced one", plan[1], ("eliminate", red))

    # 10.7 advance after combat
    dx, dy = 68, 78
    grid = []
    for q in range(8):
        for r in range(8):
            x = 36 + q * dx
            y = 26 + int(dy * (r + q / 2))
            grid.append({"name": f"{q}{r}", "x": x, "y": y})
    terrain = {f"{q}{r}": {"terrain": "plains"} for q in range(8) for r in range(8)}
    terrain["11"] = {"terrain": "light_woods"}
    hm = A.HexMap(grid, dx, dy, terrain)
    foot = Stub("x", "16A12", "Axis", "unit", None)
    mech = Stub("y", "4Pz1Pz", "Axis", "unit", None, {"mechanized": True})
    check("10.7 foot advances 1", E.max_advance(hm, foot, "10", "20"), 1)
    check("10.7 mechanized advances 2 over plains", E.max_advance(hm, mech, "10", "20"), 2)
    check("10.7 mechanized capped to 1 into light woods", E.max_advance(hm, mech, "10", "11"), 1)
    hm.hexsides = {frozenset(("10", "20")): {"river": "minor"}}
    check("10.7 mechanized capped to 1 across a minor river", E.max_advance(hm, mech, "10", "20"), 1)
    check("10.7 foot still 1 across the same river", E.max_advance(hm, foot, "10", "20"), 1)

    # 4.0 deployment solving on a synthetic zone
    zones = {"X": {"side": "Axis", "area": ["0101", "0102"], "range": [], "hex": ["0103"],
                   "hq": "0104"}}
    dep = E.Deployment(zones)
    rows = [("1", "X1", "Axis", "unit", "0103"),
            ("2", "X2", "Axis", "unit", "0103"),
            ("3", "X3", "Axis", "unit", "0103"),
            ("4", "X4 HQ", "Axis", "hq", "0103")]
    bad = dep.from_rows(rows)
    v = dep.violations(bad)
    check_true("4.0 a 4-deep pile is reported", any("stacking limit" in x for x in v), v)
    check_true("4.0 an empty area hex is reported", any("0101" in x for x in v), v)
    plan = dep.solve(bad)
    placed = {p: plan[p] for p in plan}
    check("4.0 solver puts the HQ on its hex", placed["4"], "0104")
    ok = dep.violations([E.UnitVar(r[0], r[1], r[2], r[3], plan[r[0]], "X") for r in rows])
    check("4.0 solved deployment is legal", ok, [])


# ============================================================ live section
def live():
    from ava_leningrad import Leningrad
    g = Leningrad()
    if g.b.info()["gameStarted"]:
        g.b.new_game(boards={"Maps": "Leningrad"}, side="Solo", discard_current=True)
    else:
        g.b.new_game(boards={"Maps": "Leningrad"}, side="Solo")
    g = Leningrad()
    v = g.view()
    print(f"  live: turn {v.turn()}, {len(v.pieces)} pieces, seated {v.me}")
    check("live: scenario is at turn 1", v.turn(), 1)

    # --- 3.4 control: the module's markers start inactive, so rule 3.4 decides
    levels = E.check_control_levels(v)
    ic = E.initial_control(v)
    east = E.east_of_start_line(v)
    print(f"  control marker levels (module ships them unset): {sorted(set(levels.values()))}")
    print(f"  3.4 initial control: {ic}")
    check_true("3.4 the Leningrad hexes are east of the start line",
               all(h in east for h in E.LENINGRAD_CITIES), E.LENINGRAD_CITIES)
    check("3.4 Konigsberg starts Axis-controlled", ic.get("0130"), "Axis")
    check("3.4 Riga/Tallinn/Kaunas start Soviet-controlled",
          [ic.get(h) for h in ("1419", "1704", "1231")], ["Soviet"] * 3)

    # --- 8.2 command range is a path, not a radius
    hm = g.hexmap
    hq = v.hq("8A")
    reach = E.command_range_hexes(v, hq.hex, 4)
    radius = set(hm.within(hq.hex, 4))
    check_true("8.2 every in-range hex is within 4 hexes",
               all(hm.distance(hq.hex, h) <= 4 for h in reach))
    blocked = radius - set(reach)
    print(f"  8A command range: {len(reach)} hexes; {len(blocked)} hexes inside the radius are blocked")
    check_true("8.2 water hexes never count", not any(hm.is_water(h) for h in reach))
    act = v.activated_by(hq)
    check_true("8.2 activation uses the path", all(u.hex in reach for u in act))
    # does the path ever actually differ from the old radius answer on this map?
    worst = (0, None)
    for h in hm.pos:
        if not hm.in_play(h):
            continue
        gap = len(set(hm.within(h, 4)) - set(E.command_range_hexes(v, h, 4)))
        if gap > worst[0]:
            worst = (gap, h)
    print(f"  8.2 worst path-vs-radius gap: {worst[0]} hexes at {worst[1]}")
    check_true("8.2 the path differs from a radius somewhere on this map", worst[0] > 0, worst)

    # --- 9.3 strategic movement
    strat_units = [u for u in v.units("Axis", "map") if u.movement]
    got = [(u, E.reachable_strategic(v, u)) for u in strat_units]
    nonempty = [(u, r) for u, r in got if len(r) > 1]
    print(f"  9.3 strategic movement: {len(nonempty)} of {len(got)} Axis units can move at all by road")
    check_true("9.3 strategic movement ignores rail-only hexsides/water",
               all(not hm.is_water(h) for _, r in got for h in r))
    check_true("9.3 no strategic move lands in an enemy ZOC",
               all(h not in v.enemy_zoc(u.side) for u, r in got for h in r))

    # --- 11.0 supply
    unsupplied = E.supply_check(v)
    print(f"  11.0 unsupplied on turn 1: Soviet {len(unsupplied['Soviet'])}, "
          f"Axis {len(unsupplied['Axis'])} (Axis do not check until turn 4)")
    check("15.1 Axis do not check supply on turn 1", unsupplied["Axis"], [])
    check_true("11.0 Soviet supply trace returns a list", isinstance(unsupplied["Soviet"], list))

    # --- 15.1 surprise attack
    sa = E.surprise_attack(v)
    print(f"  15.1 surprise attack: {[(k, len(x['units']), len(x['targets'])) for k, x in sa.items()]}")
    check_true("15.1 4PzG is a Panzergruppe HQ with matching units",
               "4PzG" in sa and len(sa["4PzG"]["units"]) > 0, sa.keys())

    # --- 16.x victory points
    vp = E.vp_score(v)
    print(f"  16.1 Axis VP at start: {vp['total']} "
          f"(cities {vp['major_cities']}, german mech {vp['german_mech']})")
    check("16.1 one VP per full-strength German mechanized unit", vp["german_mech"], 6)
    check("16.1 only Konigsberg is Axis-controlled at the start",
          [c[0] for c in vp["major_cities"]], ["0130"])
    check("16.1 Axis start-of-game VP", vp["total"], 16)

    # --- 10.2-10.4 combat maths on real counters
    sov = next(u for u in v.units("Soviet", "map") if u.label == "8A23T")
    axis = next(u for u in v.units("Axis", "map") if u.label == "4Pz1Pz")
    adj = [n for n in hm.neighbours(axis.hex) if view_ok(v, n)][0]
    g.b.move(sov.id, location=adj, map=A.MAP, board=A.BOARD)   # raw bridge move
    v = g.view()
    attacker = v.by_id[axis.id]
    target = v.at(adj)
    c = E.plan_combat(v, [attacker], adj)
    print(f"  10.2 {attacker.label} vs {[d.label for d in target]} at {adj}: "
          f"{c.attack_total} vs {c.defense_total} -> {c.column_name}")
    check_true("10.2 combat plan has both totals", c.attack_total > 0 and c.defense_total > 0)
    results = c.results()
    check_true("10.4 the CRT distribution sums to 1", abs(sum(results.values()) - 1) < 1e-9, results)

    # --- 3.1 stacking guard
    try:
        g.move(v.by_id[axis.id], hm.neighbours(axis.hex)[0][:0] or "0724")
        check_true("3.1 the stacking guard refuses an over-full hex", False, "no error raised")
    except ValueError:
        PASS.append("3.1 the stacking guard refuses an over-full hex")
    except Exception as e:
        FAIL.append(f"3.1 guard raised the wrong error: {e!r}")

    # --- 4.0 deployment: report, solve, apply, re-check
    dep = E.Deployment()
    before = dep.violations(v)
    print(f"  4.0 setup violations before solving: {len(before)}")
    for line in before[:6]:
        print("      -", line[:150])
    check_true("4.0 the module's initial setup is not legal", len(before) > 0)
    units = dep.build(v)
    plan = dep.solve(v)
    moves = dep.moves(units, plan)
    print(f"  4.0 solver wants to move {len(moves)} units")
    dep.apply(g, plan)
    v = g.view()
    after = dep.violations(v)
    for line in after[:8]:
        print("      !", line[:150])
    check("4.0 solved deployment is legal", after, [])
    print(f"  4.0 after solving: {len(dep.moves(dep.build(v), dict()))} pieces further to move")


def view_ok(view, hexname):
    return not view.at(hexname) and not view.game.hexmap.is_water(hexname)


def main():
    print("=" * 70)
    print("OFFLINE (rulebook examples, no bustle)")
    print("=" * 70)
    offline()
    if "--live" in sys.argv:
        print("=" * 70)
        print("LIVE (against VASSAL)")
        print("=" * 70)
        live()
    print()
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    for f in FAIL:
        print("  FAIL", f)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
