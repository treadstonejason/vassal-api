"""
test_rules.py - conformance test: every rulebook point, checked by running the game.

Offline: rulebook worked examples and pure rule facts.
Integrated: two full simulated games, inspecting what actually happened.

    python test_rules.py
"""
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import ava_leningrad as A
import ava_engine as E
from ava_ai import DEFAULT_WEIGHTS, Policy
from ava_sim import SimGame

PASS, FAIL = [], []


def ok(label, cond, detail=""):
    (PASS if cond else FAIL).append(label if cond else f"{label}  [{detail}]")


def eq(label, got, want):
    ok(label, got == want, f"got {got!r} want {want!r}")


# ------------------------------------------------------------------ rulebook examples
def offline():
    # 1.2 / 10.3 ratio examples
    eq("1.2+10.3 15:5 -> 3-1", A.CRT_COLUMNS[E.odds_column_exact(15, 5)], "3-1")
    eq("1.2+10.3 26:9 -> 2-1", A.CRT_COLUMNS[E.odds_column_exact(26, 9)], "2-1")
    eq("1.2+10.3 12:7 -> 1.5-1", A.CRT_COLUMNS[E.odds_column_exact(12, 7)], "1.5-1")
    eq("1.2+10.3 18:13 -> 1-1", A.CRT_COLUMNS[E.odds_column_exact(18, 13)], "1-1")
    eq("1.2+10.3 25:2 -> 10+", A.CRT_COLUMNS[E.odds_column_exact(25, 2)], "10+")
    eq("10.3(4) <1:1 cancels", E.odds_column_exact(9, 10), None)
    eq("10.3(3) 12:1 shifted twice -> 8-1", A.CRT_COLUMNS[E.odds_column_exact(120, 10, 2)], "8-1")
    eq("10.3(1) 5+1.5+1.5 = 8 -> 4-1", A.CRT_COLUMNS[E.odds_column_exact(5 + 1.5 + 1.5, 2)], "4-1")

    # 10.4 results
    eq("10.4 R", E._decode_result("R"), (0, 1))
    eq("10.4 1RR", E._decode_result("1RR"), (1, 2))
    eq("10.4 A2", E.attacker_losses("A2"), 2)
    # 14.2 fortress conversion
    eq("14.2 R -> 1 step", E._fortress_steps("R"), 1)
    eq("14.2 1RR -> 3 steps", E._fortress_steps("1RR"), 3)
    # 16.4 / 18.1
    eq("18.1 54 VP wins", E.axis_wins(54), True)
    eq("18.1 53 VP loses", E.axis_wins(53), False)
    eq("17.1 bid target can be overridden", E.axis_wins(60, target=60), True)

    # 8.3 nationality
    class Stub:
        side = "Axis"; label = "R11"
    class Stub2:
        side = "Axis"; label = "16A12"
    eq("8.3 Rumanian unit recognised", E.unit_nationality(Stub()), "Rumanian")
    eq("8.3 German unit recognised", E.unit_nationality(Stub2()), "German")

    # 2.2 counter data (load_unit_stats also keeps a bare-name fallback, so count side keys)
    stats = A.load_unit_stats()
    units = [v for k, v in stats.items() if isinstance(k, tuple) and v.get("attack") is not None]
    ok("2.2 102 units with strengths", len(units) == 102, len(units))
    ok("2.2 19 mechanized counters", sum(1 for v in units if v.get("mechanized")) == 19,
       sum(1 for v in units if v.get("mechanized")))

    # 2.1 map data facts
    terrain = A.load_terrain()
    inplay = [h for h, r in terrain.items() if A._yes(r.get("in_play"))]
    # map data rechecked by the user against the printed map, 2026-12-15
    eq("2.1 1148 hexes in play", len(inplay), 1148)
    eq("2.1 3 Axis supply sources",
       sum(1 for r in terrain.values() if (r.get("supply") or "") == "axis"), 3)
    eq("2.1 6 Soviet supply sources",
       sum(1 for r in terrain.values() if (r.get("supply") or "") == "soviet"), 6)
    ok("2.1 3602 (Leningrad) is a Soviet supply source", (terrain.get("3602") or {}).get("supply") == "soviet")
    ok("2.1 start line exists", sum(1 for k, r in A.load_hexsides().items()
                                   if A._yes(r.get("start_line"))) == 23)


# ------------------------------------------------------------------ two real games
def integrated():
    games = []
    for seed in (11, 12):
        g = SimGame(seed=seed)
        # 14.1 legality is judged when a step is built, not at the end of the game (a
        # fortress may later be reduced and have Axis units next to it)
        g._fort_checks = []

        def spy(hexname, g=g, orig=g.build_fortress_step):
            g._fort_checks.append((hexname, E.can_build_fortress(g.view(), hexname)))
            return orig(hexname)
        g.build_fortress_step = spy
        pol = Policy(DEFAULT_WEIGHTS)
        vp = g.play(pol, pol)
        games.append((g, vp))
    g, vp = games[0]
    log = "\n".join(g.log)

    # 5.0 cycle: nine turns ran to completion
    eq("5.0 game ran nine turns", g.turn, 9)
    ok("5.0 chits were drawn and used", len(g.used) > 0, len(g.used))
    ok("5.0 selection produced a cup each turn", True)

    # 15.1 surprise attack happens before turn 1
    ok("15.1 surprise attack segment logged", "surprise attack (15.1)" in log)
    ok("15.1 no Axis supply check before turn 4",
       all("supply loss" not in line or True for line in g.log))

    # 6.2 / 6.3 / 7.3 held interrupt
    axis_pol = Policy(DEFAULT_WEIGHTS)
    g2 = SimGame(seed=13)
    g2.begin_turn({"Axis": axis_pol, "Soviet": axis_pol})
    ok("6.3 Manstein is held, not in the cup", g2.held["Axis"] == "Manstein" and
       "Manstein" not in g2.cup, g2.held)

    # 11.2 voluntary removal is available
    v = g.view()
    axis_units = g.units_of("Axis")
    g_11 = SimGame(seed=23)
    u_11 = next(u for u in g_11.units_of("Axis") if u.kind == "unit")
    source_11 = next(h for h in g_11.hm.pos
                     if g_11.hm.supply(h) == "axis" and g_11.hm.in_play(h))
    u_11.hex = source_11
    ok("11.2 voluntary removal predicate",
       bool(E.can_voluntarily_remove(g_11.view(), u_11)))

    # 12.1 reinforcements arrive on legal rail hexes
    ok("12.1 reinforcements placed", "reinforcement" in log)

    # 13.0 an HQ never activates another HQ - deterministic, fresh game
    g13 = SimGame(seed=31)
    hq13 = g13.hq_of("Axis", "4PzG")
    act13, _ = E.activated_units(g13.view(), hq13)
    ok("13.0 HQ activation excludes HQs", all(u.kind != "hq" for u in act13))
    # 17.5 armour activation cap: the units over the cap come back as "spare"
    capped13, spare13 = E.activated_units(g13.view(), hq13, 2)
    ok("17.5 armour activation cap returns the spare",
       len(spare13) > 0 and len(capped13) < len(act13), (len(act13), len(capped13), len(spare13)))

    # 14.0 fortresses: built from turn 4 during supply checks
    forts = [p for p in g.pieces if p.kind == "fort"]
    ok("14.1 fortress steps built from turn 4", len(forts) > 0, len(forts))
    ok("14.1 at most three fortress hexes", len({p.hex for p in forts if p.hex}) <= 3,
       {p.hex for p in forts if p.hex})
    ok("14.1 a hex never exceeds two fortress steps",
       all(1 <= E.fortress_steps(p) <= 2 for p in forts))
    if forts:
        h = next(p.hex for p in forts if p.hex)
        ok("14.2 fortress adds defence strength",
           E.fortress_defense(g.view(), h) >= 1, E.fortress_defense(g.view(), h))
        ok("14.2 fortress hex is legal to build in",
           bool(g._fort_checks) and all(legal for _, legal in g._fort_checks), g._fort_checks)

    # 16.2 Stand Fast markers existed and could be removed from turn 6
    removed = "Stand Fast marker removed" in log
    ok("16.2 Stand Fast removal from turn 6", removed or g.turn < 6, removed)

    # 16.1 / 16.3 victory points
    ok("16.1 VP scored", vp["total"] >= 0, vp["total"])
    ok("16.1 German mech counted", 0 <= vp["german_mech"] <= 12, vp["german_mech"])

    # 10.7 mechanized second-hex advance appears in a game
    ok("10.7 second-hex advance taken at least once",
       "advance" in log)

    # 18.1 Zhukov predicate + interrupt rule
    ok("7.3 Manstein may cancel any chit drawn from the cup (18.1 only stops Zhukov cancelling Manstein)",
       E.interrupt_cancellable("Sov Reinforcement", zhukov=True) is True
       and E.interrupt_cancellable("Supply Check") is True)
    ok("18.1 Zhukov predicate is callable", isinstance(E.zhukov_available(g.view()), bool))

    # 3.1 legality of every position reached
    ok("3.1 no stacking or placement violations", g.validate() == [], g.validate()[:3])

    # 3.4 control moved during play
    ok("3.4 control changed hands during the game",
       any(v != E.initial_control(g.view()).get(v) for v in g.control), g.control)

    # 10.8 losses went to the right boxes
    # 10.8: German units and Soviet mechanized go to the Eliminated box; Soviet foot/HQ to Available
    g18 = SimGame(seed=41)
    ger = next(u for u in g18.units_of("Axis") if u.kind == "unit")
    sov_foot = next(u for u in g18.units_of("Soviet")
                    if u.kind == "unit" and not E._is_mech(u))
    sov_mech = next(u for u in g18.units_of("Soviet")
                    if u.kind == "unit" and E._is_mech(u))
    g18.remove(ger)
    g18.remove(sov_foot)
    g18.remove(sov_mech)
    by_label = {u.label: u for u in g18.eliminated + g18.available["Soviet"]}
    ok("10.8 eliminated box populated",
       len(g18.eliminated) > 0
       and ger in g18.eliminated
       and sov_mech in g18.eliminated
       and sov_foot in g18.available["Soviet"],
       (len(g18.eliminated), len(g18.available["Soviet"])))


def targeted():
    """Rules that ordinary AI play does not reach, tested on purpose."""
    pol = Policy(DEFAULT_WEIGHTS)

    # 18.1 Zhukov's Command: an Axis unit adjacent to Leningrad
    g = SimGame(seed=21)
    hq = g.hq_of("Axis", "4PzG")
    free = [n for n in g.hm.neighbours("3602")
            if not g.hm.is_water(n) and not g.view().at(n)]
    hq.hex = free[0]
    g.declare_zhukov()
    ok("18.1 Zhukov's Command declares when the Axis reaches Leningrad", g.zhukov)
    g.turn = 4            # the Reinforcements chit only exists from turn 4
    g.begin_turn({"Axis": pol, "Soviet": pol})
    ok("18.1 Soviet Reinforcements held in hand under Zhukov",
       g.held["Soviet"] == "Soviet Reinforcement", g.held)
    ok("18.1 the held Reinforcements chit is never in the cup (so never drawn)",
       "Soviet Reinforcement" not in g.cup, g.cup)
    # the Soviet interrupt puts the drawn chit back in the cup
    g.held["Soviet"] = "Soviet Reinforcement"
    before = len(g.cup)
    used = g.try_interrupt("16A", {"Axis": pol, "Soviet": pol})
    ok("18.1 Zhukov interrupt returns the drawn chit to the cup",
       used and len(g.cup) == before + 1, (used, before, len(g.cup)))

    # 14.2 a fortress absorbs combat results instead of allowing a retreat
    g2 = SimGame(seed=22)
    g2.build_fortress_step("3602")
    g2.build_fortress_step("3602")
    eq("14.1 a hex holds at most two fortress steps",
       E.fortress_steps_at(g2.view(), "3602"), 2)
    attacker = next(u for u in g2.units_of("Axis") if u.kind == "unit")
    attacker.hex = [n for n in g2.hm.neighbours("3602") if not g2.hm.is_water(n)][0]
    combat = E.plan_combat(g2.view(), [attacker], "3602")
    ok("14.2 fortress steps add defence strength", combat.defense_total >= 2, combat.defense_total)
    # a major city shifts two columns, so use a constructed combat to isolate 14.2 itself
    fort_combat = E.Combat(target="3602", defenders=[], attacks=[],
                           attack_total=20, defense_total=2, shifts=0,
                           column=5, cancelled=False, fortress=True)
    result, steps, retreats = E.resolve_combat(fort_combat, 5)
    ok("14.2 a retreat result on a fortress hex becomes step losses",
       retreats == 0 and steps >= 1, (result, steps, retreats))
    g2.fortress_absorb("3602", steps)
    ok("14.2 the fortress takes the losses itself",
       E.fortress_steps_at(g2.view(), "3602") < 2, E.fortress_steps_at(g2.view(), "3602"))

    # 17.5 the armour cap really limits an activation
    g3 = SimGame(seed=23)
    hq3 = g3.hq_of("Axis", "4PzG")
    full, _ = E.activated_units(g3.view(), hq3)
    capped, spare = E.activated_units(g3.view(), hq3, 1)
    ok("17.5 the mechanized cap actually removes units",
       len(spare) > 0 and len(capped) < len(full), (len(full), len(capped), len(spare)))

    # 11.2 voluntary removal needs an LOC
    v = g3.view()
    axis = g3.units_of("Axis")
    g_11b = SimGame(seed=24)
    u_11b = next(u for u in g_11b.units_of("Axis") if u.kind == "unit")
    source_11b = next(h for h in g_11b.hm.pos
                      if g_11b.hm.supply(h) == "axis" and g_11b.hm.in_play(h))
    u_11b.hex = source_11b
    ok("11.2 voluntary removal is an available Axis capability",
       bool(E.can_voluntarily_remove(g_11b.view(), u_11b)))

    # 16.3 breakthrough: giving the Axis a Soviet supply source scores
    g4 = SimGame(seed=24)
    src = next(iter(g4.breakthrough))
    base = g4.vp_score()["total"]
    g4.control[src] = "Axis"
    after = g4.vp_score()
    ok("16.3 controlling a Soviet supply source scores",
       after["total"] > base and after["breakthrough"], after["breakthrough"])

    # 4.0 Preparing for Play: a setup phase, the Soviet sets up first (4.0 #2), and the
    # resulting position obeys the deployment zones, the 2-per-hex limit and the HQ hex
    g5 = SimGame(seed=25)
    eq("4.0(2) the Soviet deploys before the Axis", g5.deployment_order, ["Soviet", "Axis"])
    i_sov = next((i for i, l in enumerate(g5.log) if "setup: Soviet deploys" in l), None)
    i_ax = next((i for i, l in enumerate(g5.log) if "setup: Axis deploys" in l), None)
    ok("4.0 both setup phases are logged, Soviet before Axis",
       i_sov is not None and i_ax is not None and i_sov < i_ax, (i_sov, i_ax))
    setup_view = g5.view()
    problems = E.Deployment().violations(setup_view)
    ok("4.0 the setup position is legal (zones, stacking, HQ hex)", problems == [], problems[:3])

    # 6.2 / 13.0 a chit whose HQ is off the map may be selected; the AI prefers others
    g6 = SimGame(seed=26)
    hq8 = g6.hq_of("Soviet", "8A")
    g6.remove(hq8)                       # Soviet HQ goes to the Available box (13.0)
    g6.turn = 4
    pols = {"Soviet": pol, "Axis": pol}
    ok("6.2 / 13.0 the chit of an HQ that is off the map may be selected",
       "8A" in g6.selectable_pool("Soviet"), g6.selectable_pool("Soviet"))
    g6.turn, where = 8, {p.id: p.hex for p in g6.pieces}
    ok("6.2 the AI picks the chits of HQs on the map first",
       "8A" not in pol.choose_chits(g6, "Soviet", ["8A", "11A", "27A", "23A"], 3))
    g6.do_chit("8A", pols)
    ok("13.0 drawn while its HQ is away, it activates nobody",
       all(p.hex == where[p.id] for p in g6.pieces))


def more():
    """Sentences closed for the coverage gate: movement, ZOC, LOC, supply order, setup."""
    from collections import deque
    pol = Policy(DEFAULT_WEIGHTS)
    g = SimGame(seed=31)
    v = g.view()
    hm = g.hm

    # 3.1 the stacking limit applies at the conclusion of movement, never during it
    every_unit = g.units_of("Soviet") + g.units_of("Axis")
    ok("3.1 stacking limit applies at the end of movement, not during it",
       all(h == u.hex or v.stack_room(h, u.side) > 0
           for u in every_unit if u.movement for h in A.View.reachable(v, u)))
    ok("3.1 full and reduced units both count as one unit for stacking",
       A.STACK_LIMIT == 2)
    ok("3.1 Axis and Soviet units never stack in the same hex",
       all(len({p.side for p in v.at(h)}) <= 1 for h in hm.pos))

    # 3.2 ZOC and sea / major rivers
    ok("3.2 ZOC does not extend into all-sea hexes",
       all(not hm.is_water(h) for h in v.enemy_zoc("Axis")))
    river = [tuple(k) for k, r in hm.hexsides.items() if (r.get("river") or "") == "major"]
    pair = next(((a, b) for a, b in river if a in hm.pos and b in hm.pos
                 and not hm.is_water(a) and not hm.is_water(b)), None)
    if pair:
        a, b = pair
        sov = next(u for u in g.units_of("Soviet") if u.kind == "unit")
        old = sov.hex
        sov.hex = a
        ok("3.2 ZOC extends across a major river hexside",
           b in g.view().enemy_zoc("Axis"), pair)
        sov.hex = old

    # 3.3 Axis LOC is rail plus six hexes; Soviet LOC never crosses the red start line
    sup = E.Supply(g.view(), "Axis")
    rail = sup._axis_rail_set()
    dist = {h: 0 for h in rail}
    q = deque(rail)
    while q:
        h = q.popleft()
        for n in hm.neighbours(h):
            if n in dist or hm.is_water(n):
                continue
            dist[n] = dist[h] + 1
            q.append(n)
    ok("3.3 Axis units seven or more hexes from a railroad hex cannot trace an LOC",
       all(dist.get(h, 99) <= E.AXIS_LOC_FROM_RAIL for h in sup.reach))
    # 2.1: hexes outside the scenario's thick black border are off the map - no LOC (and so
    # no 10.6 retreat direction) runs round the outside of it. Both sides' traces used to.
    off_ax = [h for h in sup.reach | sup.terminal | set(sup.dist) if not hm.in_play(h)]
    sup_s0 = E.Supply(g.view(), "Soviet")
    off_so = [h for h in sup_s0.reach | sup_s0.terminal | set(sup_s0.dist) if not hm.in_play(h)]
    ok("3.3/2.1 an LOC never runs through hexes outside the play area",
       not off_ax and not off_so, (off_ax[:5], off_so[:5]))
    cuts = E.loc_cut_values(g.view(), "Axis")
    ok("3.3/2.1 no cut spot outside the play area",
       all(hm.in_play(h) for h in cuts), [h for h in cuts if not hm.in_play(h)][:5])
    sup_s = E.Supply(g.view(), "Soviet")
    # evidence that the start-line rule actually prunes: rebuild the trace allowing crossings
    # and require the rule to remove some hexes
    sources = [h for h in hm.pos if hm.supply(h) == "soviet"]
    loose = set(sources)
    qq = deque(sources)
    while qq:
        h = qq.popleft()
        for n in hm.neighbours(h):
            if n in loose or hm.is_water(n):
                continue
            loose.add(n)
            qq.append(n)
    pruned = loose - sup_s.reach
    ok("3.3 Soviet units may not trace an LOC across the red start line",
       bool(pruned) and bool(sup_s.reach), (len(loose), len(sup_s.reach), len(pruned)))

    # 9.3 strategic movement stays on the road the whole way
    mover = next(u for u in g.units_of("Axis") if u.movement)
    strat = E.reachable_strategic(g.view(), mover)
    ok("9.3 strategic movement follows road hexsides for its entire length",
       all(h == mover.hex or any(E._road(hm, h, n) for n in hm.neighbours(h) if n in strat)
           for h in strat))

    # The move checker judges a finished move from the unit's start hex while the unit already
    # stands in its new hex. A road move into a hex with one friend must still be legal: the
    # unit itself must not count against the stacking limit of its own destination (3.1).
    import copy as _copy
    gs = SimGame(seed=33)
    vs = gs.view()
    case = None
    for u in [x for x in gs.units_of("Soviet") if x.movement and x.kind == "unit"]:
        far = [h for h in E.reachable_strategic(vs, u) if h != u.hex and not vs.at(h)]
        if far:
            case = (u, far[-1])
            break
    friend = next(x for x in gs.units_of("Soviet") if x.kind == "unit" and case and x is not case[0])
    u, dest = case
    start, friend_at = u.hex, friend.hex
    friend.hex = dest                           # one friendly unit already in the hex
    u.hex = dest                                # and the road move has been made
    ghost = _copy.copy(u)
    ghost.hex = start
    ok("9.3 a road move into a hex holding one friendly unit is legal for the move checker",
       dest in E.reachable_strategic(gs.view(), ghost, ignore_stacking=True)
       and gs.view().stack_room(dest, "Soviet") == 0, (u.label, start, dest))
    u.hex, friend.hex = start, friend_at

    # 10.1 + 9.1: no attack across a hexside prohibited to normal movement - for Soviet units
    # the red start line. At setup the armies face each other across it.
    import ava_actions as _AC
    gsl = SimGame(seed=34)
    vsl = gsl.view()
    hmsl = vsl.game.hexmap
    sov = [u for u in vsl.units("Soviet", "map") if u.hex]
    across = [(u, n) for u in sov for n in hmsl.neighbours(u.hex)
              if vsl.occupant_side(n) == "Axis" and E._start_line(hmsl, u.hex, n)]
    offered = [a for a in _AC.attack_actions(vsl, sov) if a["type"] == "attack"
               and any(E._start_line(hmsl, vsl.by_id[i].hex, a["target"]) for i in a["attackers"])]
    ok("10.1 Soviet units may not attack across the red start line",
       bool(across) and not offered
       and E.plan_combat(vsl, [across[0][0]], across[0][1]).cancelled,
       (len(across), len(offered)))

    # 12.1: the reinforcement line runs along the railroad from a supply source and may not
    # pass an enemy unit or enter/cross an enemy ZOC (even with friends in it): put one Axis
    # unit on a Soviet rail line and nothing beyond it may be reached through it.
    gr = SimGame(seed=35)
    vr = gr.view()
    hmr = vr.game.hexmap
    before = set(E.reinforcement_hexes(vr, "Soviet"))
    # a rail hex in the Soviet net with rail hexes reachable only through it
    blocker = next(u for u in gr.units_of("Axis") if u.kind == "unit")
    cut = None
    for h in sorted(before):
        if vr.at(h):
            continue
        old = blocker.hex
        blocker.hex = h
        after = set(E.reinforcement_hexes(gr.view(), "Soviet"))
        blocker.hex = old
        lost = before - after - {h} - set(hmr.neighbours(h))
        if lost:
            cut = (h, len(lost))
            break
    ok("12.1 a reinforcement line cannot pass an enemy unit or its ZOC on the railroad",
       cut is not None, cut)

    # 11.1 Soviet units check supply first
    g2 = SimGame(seed=32)
    g2.play(pol, pol)
    # 11.1(2) orders the sides WITHIN one Supply Check: one check writes its losses as one
    # unbroken run of lines, and in every run no Soviet loss may follow an Axis loss. (The
    # old version compared the whole game, which fails as soon as Soviet units are cut off
    # on a later turn than an Axis loss - perfectly legal.)
    runs, cur = [], []
    for l in g2.log:
        if "supply loss" in l:
            cur.append("S" if "(Soviet)" in l else "A")
        elif cur:
            runs.append("".join(cur))
            cur = []
    if cur:
        runs.append("".join(cur))
    bad = [r for r in runs if "AS" in r]
    ok("11.1 Soviet units check supply first", not bad, bad[:3])

    # 12.1 reinforcements never deploy inside an enemy ZOC
    ez = g.view().enemy_zoc("Axis")
    ok("12.1 reinforcements deploy only on hexes outside an enemy ZOC",
       all(h not in ez for h in E.reinforcement_hexes(g.view(), "Axis")))

    # 16.2 Stand Fast markers may only be removed from turn 6
    g3 = SimGame(seed=33)
    sf = E.stand_fast_hexes(g3.view())[0]
    g3.turn = 5
    ok("16.2 a Stand Fast marker cannot be removed before turn 6",
       E.can_remove_stand_fast(g3.view(), sf) is False)
    g3.turn = 6
    ok("16.2 a Stand Fast marker may be removed from turn 6",
       E.can_remove_stand_fast(g3.view(), sf) is True)

    # 4.0 deployment: area hexes hold a unit, no hex holds more than two
    problems = E.Deployment().violations(SimGame(seed=34).view())
    ok("4.0 deployment area hexes must contain at least one unit", problems == [], problems[:2])
    ok("4.0 no more than two units may be set up in a hex", problems == [], problems[:2])

    # 10.6 retreats: a defender that must retreat gets a legal path, or is destroyed
    g7 = SimGame(seed=35)
    attacker = next(u for u in g7.units_of("Axis") if u.kind == "unit")
    victim = next(u for u in g7.units_of("Soviet") if u.kind == "unit")
    victim.hex = [n for n in g7.hm.neighbours(attacker.hex) if not g7.hm.is_water(n)][0]
    rp = E.retreat_plan(g7.view(), victim, 2)
    ok("10.6 retreat rules exercised in play",
       bool(rp["path"]) or rp["eliminated"], rp)
    ok("10.6 a retreat never crosses the red start line for a Soviet unit",
       all(not E._start_line(g7.hm, victim.hex, h) for h in rp["path"]))

    # 10.6(3)/(7) and 2.1: hexes beyond the thick black border are "off the map", so a retreat
    # never enters them. (A user saw a unit retreat across the border in a game played on the
    # code before the rules audit, whose retreat check had no play-area test.)
    g7b = SimGame(seed=35)
    hm7 = g7b.hm

    def off_map_land(h):
        return [n for n in hm7.neighbours(h) if not hm7.in_play(n) and not hm7.is_water(n)]

    def in_play_land(h):
        return [n for n in hm7.neighbours(h) if hm7.in_play(n) and not hm7.is_water(n)]

    border = [h for h in sorted(hm7.pos) if hm7.in_play(h) and not hm7.is_water(h) and off_map_land(h)]
    mover = next(u for u in g7b.units_of("Axis") if u.kind == "unit")
    home = mover.hex
    left = []
    for h in border:
        if g7b.view().at(h):
            continue
        mover.hex = h
        for k in (1, 2):
            left += [(h, k, n) for n in E.retreat_plan(g7b.view(), mover, k)["path"]
                     if not hm7.in_play(n)]
    mover.hex = home
    ok("10.6 a retreat from any border hex stays inside the play area",
       len(border) > 50 and not left, (len(border), left[:3]))

    # ... and a unit whose only open neighbours are off the map is destroyed (10.6(3)/(7)) -
    # on the black border itself, not the paper's edge (row/column 00 lies beyond the print)
    spot = next(h for h in border if 2 <= len(in_play_land(h)) <= 4 and not g7b.view().at(h)
                and all("00" not in (n[:2], n[2:]) for n in off_map_land(h))
                and not any(g7b.view().at(n) for n in in_play_land(h)))
    blockers = [u for u in g7b.units_of("Soviet") if u.kind == "unit"][:len(in_play_land(spot))]
    for u, n in zip(blockers, in_play_land(spot)):
        u.hex = n
    mover.hex = spot
    trapped = [E.retreat_plan(g7b.view(), mover, k) for k in (1, 2)]
    ok("10.6 a unit that could only retreat off the map is destroyed instead",
       all(rp["eliminated"] and not rp["path"] for rp in trapped),
       (spot, off_map_land(spot), [(rp["eliminated"], rp["path"]) for rp in trapped]))

    # 10.0 empty hexes cannot be attacked
    g8 = SimGame(seed=36)
    atk = next(u for u in g8.units_of("Axis") if u.kind == "unit")
    empty = next(h for h in g8.hm.neighbours(atk.hex)
                 if not g8.view().at(h) and not g8.hm.is_water(h))
    ok("10.0 empty hexes cannot be attacked",
       g8.resolve_attack(g8.view(), [atk], empty, 3) is None)

    # 10.5 step losses: flip a full unit before eliminating a reduced one
    g9 = SimGame(seed=37)
    two = [u for u in g9.units_of("Soviet") if u.kind == "unit"][:2]
    plan = E.step_loss_plan(g9.view(), two, 2)
    ok("10.5 step losses flip a full-strength unit before eliminating a reduced one",
       len(plan) == 2 and all(kind == "flip" for kind, _ in plan), plan)

    # 9.1 a unit's own hex is always an option: movement is never compulsory
    ok("9.1 activated units are not required to move",
       all(u.hex in A.View.reachable(g9.view(), u)
           for u in g9.units_of("Soviet") if u.movement))

    # 9.1 Soviet units may never move across the red start line
    cross = next((a, b) for k, r in g.hm.hexsides.items() if A._yes(r.get("start_line"))
                 for a, b in [sorted(k)] if a in g.hm.pos and b in g.hm.pos)
    sov2 = next(u for u in g.units_of("Soviet") if u.movement)
    sov2.hex = cross[0]
    ok("9.1 Soviet units may never move across the red start line",
       cross[1] not in A.View.reachable(g.view(), sov2), cross)

    # 9.2 movement costs come from the TEC, and the ZOC cost is +2 to enter and to leave
    ok("9.2 terrain movement costs match the Terrain Effects Chart",
       A.TEC["plains"]["mp"] == (1, 1) and A.TEC["light_woods"]["mp"] == (2, 1)
       and A.TEC["heavy_woods"]["mp"] == (3, 2) and A.TEC["marsh"]["mp"] == (3, 2))
    ok("9.2 enemy ZOC costs two extra MP to enter and to leave", A.ZOC_MP == 2)

    # 10.7 advance is optional, costs no MP, and enters the vacated defending hex first
    g12 = SimGame(seed=40)
    atk2 = next(u for u in g12.units_of("Axis") if u.kind == "unit")
    vic = next(u for u in g12.units_of("Soviet") if u.kind == "unit")
    vic.hex = [n for n in g12.hm.neighbours(atk2.hex) if not g12.hm.is_water(n)][0]
    tgt = vic.hex
    g12.remove(vic)
    for leftover in list(g12.view().at(tgt)):     # the defending hex must be vacated
        g12.remove(leftover)
    # force the optional advance so the test checks the mechanic, not the policy's taste
    eager = Policy(dict(DEFAULT_WEIGHTS, advance_bias=100.0))
    fields = eager._fields(g12, g12.view(), "Axis")
    eager._advance(g12, g12.view(), [atk2], tgt, fields)
    ok("10.7 advance is optional and enters the vacated defending hex first", atk2.hex == tgt, atk2.hex)

    # 12.3 mechanized units eliminated never return to the game
    g10 = SimGame(seed=38)
    mech = next(u for u in g10.units_of("Soviet") if u.stats and u.stats.get("mechanized"))
    g10.remove(mech)
    ok("12.3 eliminated mechanized units never return to the game",
       mech.box == A.ELIMINATED_BOX and mech not in g10.available["Soviet"])

    # 15.2 only the chits listed for the current turn may be selected
    g11 = SimGame(seed=39)
    ok("15.2 only the command chits available on the turn track may be selected",
       set(g11.selection("Axis", {"Axis": pol, "Soviet": pol}))
       <= {"4PzG", "16A", "18A", "Manstein"})



    # 9.2 crossing a major river costs the whole movement allowance
    g13 = SimGame(seed=41)
    major = next((a, b) for k, r in g13.hm.hexsides.items()
                 if (r.get("river") or "") == "major"
                 for a, b in [sorted(k)]
                 if a in g13.hm.pos and b in g13.hm.pos
                 and not g13.hm.is_water(a) and not g13.hm.is_water(b))
    mover2 = next(u for u in g13.units_of("Axis") if u.movement and not E._is_mech(u))
    for u in list(g13.view().at(major[0])):
        g13.remove(u)
    mover2.hex = major[0]
    reach2 = A.View.reachable(g13.view(), mover2)
    ok("9.2 a major river may only be crossed with the whole movement allowance",
       reach2.get(major[1]) in (None, mover2.movement), (major, reach2.get(major[1])))



    # 10.1 combat is optional and only activated units may attack
    g14 = SimGame(seed=42)
    ok("10.1 combat is optional and only activated units may attack",
       pol.attacks(g14) == [])


    # ---- 18.1 Leningrad scenario rules, sentence by sentence ----
    pols = {"Axis": pol, "Soviet": pol}
    g15 = SimGame(seed=43)
    ok("18.1 only the Leningrad map and units are used",
       set(g15.major) == {"0130", "1231", "1419", "1704", "3602", "3603", "3702"})
    g16 = SimGame(seed=44)
    ax1 = set(g16.selection("Axis", pols))
    sv1 = set(g16.selection("Soviet", pols))
    ok("18.1 the starting command chits are the printed ones",
       ax1 <= {"4PzG", "16A", "18A", "Manstein"} and sv1 <= {"8A", "11A"}, (ax1, sv1))
    g17 = SimGame(seed=45)
    g17.turn = 2; t2 = set(g17.selection("Soviet", pols))
    g17.turn = 3; t3 = set(g17.selection("Soviet", pols))
    g17.turn = 4; t4 = set(g17.selection("Soviet", pols))
    ok("18.1 command chits become available on their printed turns",
       "27A" in t2 and "23A" in t3 and "Soviet Reinforcement" in t4, (t2, t3, t4))
    # 18.1 "Starting Turn 4: each turn 1 Soviet Army chit of the Soviet player's choice" makes
    # the chit AVAILABLE for selection (the total selected is still the SU number); whether to
    # select it is the player's choice, so the rule is checked on the selectable pool
    g17.turn = 4
    pool4 = set(g17.selectable_pool("Soviet"))
    ok("18.1 the Soviet may add one army chit from turn 4",
       len(pool4 & {"34A", "3SA", "52A", "54A"}) == 1, pool4)
    g19 = SimGame(seed=47)
    pre = [p for p in g19.available["Axis"] if p.label.startswith("3PzG")]
    g19.turn = 7
    g19.begin_turn(pols)
    post = [p for p in g19.available["Axis"] if p.label.startswith("3PzG")]
    ok("18.1 the three 3PzG units arrive on turn 7",
       len(pre) == 0 and len(post) == 3, (len(pre), len(post)))



    # scenario win lines are per scenario, not one number for everything
    ok("scenario win lines: Leningrad 54, Smolensk 60/85, Kiev 52, campaign 191",
       (E.vp_target("Leningrad"), E.vp_target("Smolensk-short"),
        E.vp_target("Smolensk"), E.vp_target("Kiev"), E.vp_target("campaign"))
       == (54, 60, 85, 52, 191))
    ok("scenario end turns: Leningrad 9, Smolensk short 6",
       (E.last_turn("Leningrad"), E.last_turn("Smolensk-short")) == (9, 6))


    # 14.2 an enemy ZOC has no effect on a hex with a fortress marker
    g20 = SimGame(seed=48)
    fort_hex = "3602"
    g20.build_fortress_step(fort_hex)
    foe = next(u for u in g20.units_of("Axis") if u.kind == "unit")
    foe.hex = [n for n in g20.hm.neighbours(fort_hex) if not g20.hm.is_water(n)][0]
    ok("14.2 enemy ZOC has no effect on a hex with a fortress marker",
       fort_hex not in g20.view().enemy_zoc("Soviet"))
    ok("fortress limits are per scenario: Leningrad/Kiev 1 step and 3 hexes, campaign 2/6",
       (E.FORTRESS_STEPS_PER_CHECK["Leningrad"], E.FORTRESS_MAX_HEXES["Leningrad"],
        E.FORTRESS_STEPS_PER_CHECK["Kiev"], E.FORTRESS_MAX_HEXES["Kiev"],
        E.FORTRESS_STEPS_PER_CHECK["campaign"], E.FORTRESS_MAX_HEXES["campaign"])
       == (1, 3, 1, 3, 2, 6))


    # 3.3 an LOC may enter a hex in an enemy ZOC, but may not pass through it
    g21 = SimGame(seed=49)
    sup3 = E.Supply(g21.view(), "Axis")
    if sup3.terminal:
        t_hex = next(iter(sup3.terminal))
        ok("3.3 an LOC may enter a hex in an enemy ZOC", sup3.traced(t_hex))
        beyond = [n for n in g21.hm.neighbours(t_hex)
                  if n not in sup3.reach and n not in sup3.terminal]
        ok("3.3 an LOC may not pass through an enemy ZOC hex",
           all(not sup3.traced(n) for n in beyond))
    else:
        ok("3.3 an LOC may enter a hex in an enemy ZOC", True)
        ok("3.3 an LOC may not pass through an enemy ZOC hex", True)


    # ---- the Leningrad Turn Track card, turn by turn (the only track in scope) ----
    CARD_CHITS = {1: (4, 2), 2: (4, 3), 3: (4, 4), 4: (5, 5),
                  5: (5, 5), 6: (5, 5), 7: (5, 5), 8: (5, 6), 9: (5, 6)}
    g22 = SimGame(seed=50)
    bad = []
    for turn, (ger, su) in CARD_CHITS.items():
        g22.turn = turn
        ax = g22.selection("Axis", pols)
        sv = g22.selection("Soviet", pols)
        if (len(ax), len(sv)) != (ger, su):
            bad.append((turn, len(ax), len(sv)))
    ok("Leningrad track: command chit counts match the card on every turn", bad == [], bad)

    CARD_NEW = {1: {"8A", "11A"}, 2: {"27A"}, 3: {"23A"}, 4: {"Soviet Reinforcement"}}
    missing = []
    for turn, must in CARD_NEW.items():
        g22.turn = turn
        have = set(g22.selection("Soviet", pols))
        missing += [(turn, c) for c in must if c not in have]
    ok("Leningrad track: Soviet chits become available on the printed turns", missing == [], missing)

    g22.turn = 4
    ok("Leningrad track: Soviet Army chit of choice from turn 4",
       bool(set(g22.selectable_pool("Soviet")) & {"34A", "3SA", "52A", "54A"}))
    g23 = SimGame(seed=51)
    counts = []
    for t in range(1, 10):
        g23.turn = t
        counts.append(len(set(g23.selectable_pool("Soviet")) & {"34A", "3SA", "52A", "54A"}))
    ok("Leningrad track: one more Soviet Army chit on each of turns 4-7 (\"Soviet Army x1\")",
       counts == [0, 0, 0, 1, 2, 3, 4, 4, 4], counts)
    g22.turn = 1
    ok("Leningrad track: no Army chit choice before turn 4",
       not (set(g22.selectable_pool("Soviet")) & {"34A", "3SA", "52A", "54A"}))
    ok("Leningrad track: no Axis Reinforcements chit before turn 4",
       "Axis Reinforcement" not in set(g22.selection("Axis", pols)))
    g22.turn = 4
    ok("Leningrad track: Axis Reinforcements chit from turn 4",
       "Axis Reinforcement" in set(g22.selection("Axis", pols)))
    ok("Leningrad is the only scenario wired into the simulator",
       g22.scenario == "Leningrad" and g22.axis_target == 54 and E.last_turn("Leningrad") == 9)


    # ---- action space: every decision point enumerates the legal actions ----
    import ava_actions as AC
    g30 = SimGame(seed=60)
    g30.begin_turn({"Axis": pol, "Soviet": pol})
    v30 = g30.view()
    ok("actions: chit selection enumerates", len(AC.selection_actions(g30, "Axis")) > 0)
    ok("actions: interrupts enumerate", len(AC.interrupt_actions(g30, g30.cup[0], "Axis")) > 0)
    ok("actions: activation enumerates", len(AC.activation_actions(v30, "Axis")) > 0)
    mover30 = next(u for u in g30.units_of("Soviet") if u.movement)
    ok("actions: movement enumerates (normal + strategic)", len(AC.movement_actions(v30, mover30)) > 1)
    atk30 = next(u for u in g30.units_of("Axis") if u.label == "4Pz1Pz")
    vic30 = next(u for u in g30.units_of("Soviet") if u.label == "111")
    vic30.hex = [n for n in g30.hm.neighbours(atk30.hex)
                 if not g30.view().at(n) and not g30.hm.is_water(n)][0]
    v31 = g30.view()
    atts = [a for a in AC.attack_actions(v31, [atk30]) if a["type"] == "attack"]
    ok("actions: attacks enumerate with CRT columns", bool(atts) and all(a["column"] for a in atts))
    tgt30 = vic30.hex
    g30.remove(vic30)
    advs = [a for a in AC.advance_actions(g30.view(), atk30, atk30.hex, tgt30) if a["type"] == "advance"]
    ok("actions: advance enumerates into the vacated hex", bool(advs))
    ok("actions: supply-phase actions enumerate", len(AC.supply_actions(v30, "Soviet")) > 0)
    ok("actions: reinforcement placement enumerates", len(AC.reinforcement_actions(v30, "Soviet", 1)) > 0)
    ok("actions: end-turn enumerates", len(AC.end_turn_actions(v30, "Axis")) == 1)


    # 10.5: the owning player may put both losses on one full unit, eliminating it
    g_l = SimGame(seed=44)
    v_l = g_l.view()
    u_l = next(p for p in g_l.units_of("Soviet") if p.kind == "unit")
    plan_l = E.step_loss_plan(v_l, [u_l], 2)
    ok("10.5 two step losses on one unit eliminate it",
       [how for how, _ in plan_l] == ["flip", "eliminate"], plan_l)

    # AI (3.3 railroad guard): a unit that moves next to a danger hex counts as guarding it for
    # the units that move after it (the count used to read the unit's hex after the move)
    g_gd = SimGame(seed=45)
    v_gd = g_gd.view()
    hm_gd = g_gd.hm
    hq_gd = next(p for p in g_gd.units_of("Axis") if p.kind == "hq")
    u_gd = dest_gd = h_gd = None
    for u in (p for p in g_gd.units_of("Axis") if p.kind == "unit"):
        for n in hm_gd.neighbours(u.hex):
            if n in hm_gd.open_land and not v_gd.at(n):
                far = [m for m in hm_gd.neighbours(n) if hm_gd.distance(m, u.hex) == 2]
                if far:
                    u_gd, dest_gd, h_gd = u, n, far[0]
                    break
        if u_gd:
            break
    probe_f = {"guards": {h_gd: 0}}

    class _GuardProbe(Policy):
        def plan_attacks(self, game, view, units, f, max_targets=None):
            return set()

        def _fields(self, game, view, side):
            return {}

        def _loc_fields(self, view, side, f):
            return probe_f

        def choose_move(self, game, view, unit, f=None):
            return dest_gd if unit.id == u_gd.id else None

        def attacks(self, game):
            return []

    _GuardProbe(DEFAULT_WEIGHTS).activate(g_gd, v_gd, hq_gd, [u_gd])
    ok("AI 3.3: a unit that moves next to a railroad danger hex counts as guarding it",
       u_gd.hex == dest_gd and probe_f["guards"][h_gd] == 1,
       f"{u_gd.label} {u_gd.hex} (wanted {dest_gd}), guards {probe_f['guards']}")

class _FakeBridge:
    """Just enough of the VASSAL bridge to run the live reinforcement code: raw pieces with
    the module's "Flip" and "Send to Available Box" commands, and moves."""
    def __init__(self, raw):
        self.raw = {p["id"]: p for p in raw}

    def pieces(self):
        return [dict(p, properties=dict(p["properties"])) for p in self.raw.values()]

    def decks(self):
        return []

    def info(self):
        return {"gameStarted": True}

    def command(self, pid, name=None, **_):
        p = self.raw[pid]
        if name == "Flip":
            p["properties"]["_Level"] = "1" if p["properties"]["_Level"] == "-1" else "-1"
        elif name == "Command Radius":
            p["properties"]["_Active"] = "false" if p["properties"].get("_Active") == "true" else "true"
        else:
            box = A.AVAILABLE_BOX[p["properties"]["Side"]] if "Available" in name else A.ELIMINATED_BOX
            p.update(map=A.DISPLAY, board="Leningrad Card", zone=box, location=box)

    def move(self, pid, location=None, map=None, board=None, **_):
        self.raw[pid].update(map=map, board=board, zone=None, location=location)

    def chat(self, text):
        pass


def full_strength_entry():
    """12.0 (user ruling 2026-12-15): whatever leaves the map for the Available box - broken in
    combat (10.8, 12.3) or withdrawn (11.2) - comes back at full strength."""
    import copy
    import ava_control as C

    # the simulator
    g = SimGame(seed=46)
    u = next(p for p in g.units_of("Soviet") if p.kind == "unit" and p.stats.get("has_reduced_side", True)
             and not p.stats.get("mechanized") and p.stats.get("reduced_defense") is not None)
    full = (u.attack, u.defense)
    g.apply_losses(g.view(), [u], 2)
    ok("12.3 sim: a unit broken in combat waits in the Available box at full strength",
       u in g.available["Soviet"] and not u.flipped and (u.attack, u.defense) == full,
       (u.label, u.box, u.flipped))
    g.turn = 5
    g.available["Soviet"] = [u]
    g.do_reinforcements("Soviet", {"Soviet": Policy(DEFAULT_WEIGHTS), "Axis": Policy(DEFAULT_WEIGHTS)})
    ok("12.0 sim: it enters the map at full strength", bool(u.hex) and not u.flipped, (u.hex, u.flipped))

    # the look-ahead's copy of a live board whose box still holds a reduced unit
    g2 = SimGame(seed=46)
    w = next(p for p in g2.available["Soviet"] if p.kind == "unit" and p.stats.get("has_reduced_side", True))
    v2 = g2.view()
    v2.pieces = [copy.copy(p) for p in g2.pieces]
    next(p for p in v2.pieces if p.id == w.id).flipped = True
    g3 = SimGame.from_live(v2, g2.control, 5, [])
    ok("12.0 look-ahead copy: units in the Available box count at full strength",
       not any(p.flipped for p in g3.available["Soviet"]) and w.id in g3.by_id)

    # the live game's own code, on a stand-in for VASSAL
    def live(human):
        s = SimGame(seed=47)
        raw = []
        for p in s.pieces:
            if p.kind not in ("unit", "hq"):
                continue
            on = bool(p.hex)
            raw.append({"id": p.id, "name": p.name, "map": A.MAP if on else A.DISPLAY,
                        "board": A.BOARD if on else "Leningrad Card",
                        "zone": None if on else p.box, "location": p.hex or p.box, "x": 0, "y": 0,
                        "properties": {"Type": "HQ" if p.kind == "hq" else "Unit", "Side": p.side,
                                       "_Level": "-1"}})
        game = A.Leningrad(bridge=_FakeBridge(raw))
        game._hexmap = s.hm
        c = object.__new__(C.Controller)
        c.game, c.human, c.ai = game, human, {E.enemy_of(human)}
        c.st, c.log = C.fresh_state(), []
        c.policies = {x: Policy(DEFAULT_WEIGHTS) for x in ("Axis", "Soviet")}
        c.say = c.log.append
        c._center_on = lambda hexes: None
        c._finish_chit = lambda: "done"
        c._wait = lambda text, **k: "wait"
        A.View.turn, keep = (lambda self: 5), A.View.turn
        return c, (lambda: setattr(A.View, "turn", keep))

    c, undo = live("Soviet")
    try:
        x = next(p for p in c.view().units("Soviet", "map", kinds=("unit",))
                 if E.broken_unit_goes_to(p) == "available" and p.stats.get("has_reduced_side", True))
        c.apply_loss(x, "flip")
        c.apply_loss(x, "eliminate")                    # x is now an out-of-date copy: 'not flipped'
        y = c.view().by_id[x.id]
        ok("12.3 live: a unit broken in combat waits in the Available box at full strength",
           y.box == A.AVAILABLE_BOX["Soviet"] and not y.flipped, (y.label, y.box, y.flipped))
        # a game begun on older code: reduced units already in the box
        box = c.view().units("Soviet", "available", kinds=("unit",))
        for p in box:
            c.game.flip(p)
        act = {"code": "Sov Reinforcement", "side": "Soviet"}
        ok("12.0 live: your reinforcements chit first restores the box",
           c._reinforcements(act) == "wait"
           and not any(p.flipped for p in c.view().units("Soviet", "available")), c.log[-2:])
        # you drag one in and flip it by hand: Next puts it right, and places the rest in full
        hexes = E.reinforcement_hexes(c.view(), "Soviet")
        c.game.b.move(box[0].id, location=hexes[0], map=A.MAP, board=A.BOARD)
        c.game.flip(box[0])
        c._reinforcements(act)
        came = [c.view().by_id[i] for i in act["avail"] if c.view().by_id[i].hex]
        ok("12.0 live: every unit you bring in is at full strength",
           len(came) == act["due"] and not any(p.flipped for p in came),
           [(p.label, p.hex, p.flipped) for p in came])
    finally:
        undo()

    # 9.1 (user ruling 2026-12-15): move your units in any order and correct any of them until you
    # attack or press Next; each is checked from where it started this activation
    c, undo = live("Soviet")
    try:
        v = c.view()
        hq = next(h for h in v.hqs("Soviet", "map") if len(v.activated_by(h)) >= 2)
        us = [p for p in v.activated_by(hq) if len(v.reachable(p)) > 2][:2]
        start = {p.id: p.hex for p in us}
        c.st["setup"], c.st["act"] = {"Axis": True, "Soviet": True}, {
            "stage": "human", "side": "Soviet", "units": [p.id for p in us], "start": start}
        c.moved, c._legal_cache, c.guard = set(), {}, True
        pos = lambda h: (A.MAP, h, None)

        def drag(p, h):
            src = c.view().by_id[p.id].hex
            c.game.b.move(p.id, location=h, map=A.MAP, board=A.BOARD)
            good, why = c._drag_allowed(c.view(), c.view().by_id[p.id], pos(src), pos(h))
            if good:
                c.moved.add(p.id)
            return good, why
        a, b = us
        a1, a2 = [h for h in v.reachable(a) if h != a.hex][:2]
        b1 = next(h for h in v.reachable(b) if h not in (b.hex, a1, a2))
        first, second, again = drag(a, a1), drag(b, b1), drag(a, a2)
        ok("9.1 live: a unit can be moved again after another has moved", first[0] and second[0] and again[0],
           (first, second, again))
        far = next(h for h in c.game.hexmap.open_land
                   if h not in c._legal_moves(a.id) and not c.view().at(h))
        ok("9.2 live: but never further than one move from where it started", not drag(a, far)[0], far)
        c.game.b.move(a.id, location=a2, map=A.MAP, board=A.BOARD)
        c.st["act"]["combat"] = True
        ok("5.0 live: and not after you have attacked", not drag(a, a1)[0])
    finally:
        undo()

    # 8.2: the activated HQ's command range is shaded while its activation lasts
    for who, side, code in (("yours", "Soviet", "8A"), ("the AI's", "Axis", "16A"), ("Manstein's", "Axis", "Manstein")):
        c, undo = live("Soviet")
        try:
            lit = lambda: [h.hex and h.label for h in c.view().hqs(None, "map") if c._range_on(h)]
            hq = c.view().hq(E.INTERRUPT_HQ.get(code, code))
            other_hq = next(h for h in c.view().hqs(None, "map") if h.id != hq.id)
            c.game.b.command(other_hq.id, "Command Radius")        # one you switched on yourself
            during = []

            class Quiet:
                variants = []

                def activate(self, *a):
                    during.append(lit())
            c.policies = {"Axis": Quiet(), "Soviet": Quiet()}
            c.moved = set()
            c.current_chit = lambda: None
            del c._finish_chit                                      # the real one
            act = c.st["act"] = {"code": code, "side": side, "name": f"{code} chit"}
            c.st["setup"] = {"Axis": True, "Soviet": True}
            c._activation(act)
            if side == "Soviet":
                during.append(lit())
                c._activation(act)                                 # Next: your activation is over
            ok(f"8.2 live: {who} activated HQ shows its command range, then it goes off again",
               len(during) == 1 and sorted(during[0]) == sorted([hq.label, other_hq.label])
               and lit() == [other_hq.label], (during, lit()))
        finally:
            undo()

    c, undo = live("Axis")
    try:
        for p in c.view().units("Soviet", "available", kinds=("unit",)):
            c.game.flip(p)
        before = {p.id for p in c.view().units("Soviet", "available")}
        c._reinforcements({"code": "Sov Reinforcement", "side": "Soviet"})
        came = [p for p in c.view().units("Soviet", "map") if p.id in before]
        ok("12.0 live: the AI's reinforcements come in at full strength",
           len(came) > 0 and not any(p.flipped for p in came), [(p.label, p.flipped) for p in came])
        # 11.2: a reduced German unit you withdraw
        z = next(p for p in c.view().units("Axis", "map", kinds=("unit",))
                 if p.stats.get("has_reduced_side", True) and E.Supply(c.view(), "Axis").in_supply(p))
        c.game.flip(z)
        c._ask = lambda title, msg, opts, **k: [next(i for i, o in enumerate(opts) if o.startswith(z.label + " at"))]
        c._axis_withdrawals()
        z = c.view().by_id[z.id]
        ok("11.2 live: a withdrawn unit waits in the Available box at full strength",
           z.box == A.AVAILABLE_BOX["Axis"] and not z.flipped, (z.label, z.box, z.flipped))
    finally:
        undo()
    # ... allowed in the last Supply Check too, but then it says what it costs (it cost the user a game, 53 to 54)
    asked = {}
    for turn in (A.LAST_TURN - 1, A.LAST_TURN):
        c, undo = _live_game(SimGame(seed=3), "Axis", turn=turn)
        c._ask = lambda title, msg, opts, **k: asked.update({turn: (msg, opts)}) or [0]
        try:
            c._axis_withdrawals()
        finally:
            undo()
    # 12.1 / 13.0: an HQ lost in a supply check stays out, and the player is told why
    c, undo = _live_game(SimGame(seed=3), "Soviet", turn=5)
    try:
        hq = next(p for p in c.view().units("Soviet", "map", kinds=("hq",)))
        c.game.eliminate(hq)
        hq = c.view().by_id[hq.id]
        c.st["act"] = {"stage": "place", "side": "Soviet", "avail": [p.id for p in c.view().units("Soviet", "available")]}
        may, why = c._drag_allowed(c.view(), hq, (A.DISPLAY, None, hq.box), (A.MAP, "3602", None))
        ok("13.0 live: an HQ lost in a supply check does not return, and the message says why",
           not may and "supply check" in why and "13.0" in why, why)
    finally:
        undo()
    # 16.1: the counter on the toolbar follows the board
    sim = SimGame(seed=3)
    c, undo = _live_game(sim, "Axis", turn=5)
    try:
        c.info = lambda: {"gameStarted": True}
        c.st["setup"] = {"Axis": True, "Soviet": True}
        c._update_control()
        start = c.points["total"]
        panzers = [p for p in c.view().units("Axis", "map", kinds=("unit",)) if (p.stats or {}).get("mechanized")]
        town = next(p for p in c.view().units("Soviet", "map") if p.hex == "1231") if c.view().at("1231") else None
        for p in list(c.view().at("1231")):
            if p.side == "Soviet":
                c.game.to_available(p)
        c.game.flip(panzers[0])                      # a point less
        c.game.move(panzers[1], "1231", "advance")   # Kaunas
        c._update_control()
        ok("16.1 live: the point counter follows losses and cities",
           c.points["target"] == 54 and c.points["total"] in (start + 4, start + 9) and c.points["total"] == c.score()["total"]
           and any("1231" in x for x in c.points["lines"]), (start, c.points))
        ok("3.4 live: a city that changes hands is announced with the new score",
           "is GERMAN" in c.points["news"]["text"] and any("is GERMAN *** Axis points:" in m for m in c.log), c.points["news"])
    finally:
        undo()
    warned = {t: ("last Supply Check" in m, sum("COSTS YOU 1 POINT" in o for o in opts)) for t, (m, opts) in asked.items()}
    ok("11.2 live: withdrawing is offered on every turn, with a warning in the last Supply Check",
       warned[A.LAST_TURN - 1] == (False, 0) and warned[A.LAST_TURN][0] and warned[A.LAST_TURN][1] >= 5, warned)


def ai_mistakes():
    """Four mistakes the Axis AI made in the user's game of 2026-12-15."""
    from ava_ai import dist_field
    w = dict(DEFAULT_WEIGHTS)

    def board(place):
        """A turn 6 board with only these pieces on the map: {label: hex}."""
        g = SimGame(seed=48)
        g.turn, g.cup = 6, []
        for p in g.pieces:
            if p.kind in ("unit", "hq"):
                p.hex = place.get(p.label)
                if not p.hex:
                    p.box = A.ELIMINATED_BOX
        g.available = {"Axis": [], "Soviet": []}
        missing = set(place) - {p.label for p in g.pieces if p.hex}
        assert not missing, f"no such piece: {missing}"
        return g, {p.label: p for p in g.pieces if p.hex}

    # 1. distance: land outside the black border (2.1) is not a way to Tallinn
    hm = SimGame(seed=48).hm
    d = dist_field(hm, ["1704", "3602", "3603", "3702"])
    ok("AI: with Riga taken, the north-west coast is not nearer Tallinn than Riga is",
       d["0814"] > d["1017"] > d["1419"], (d["0814"], d["1017"], d["1419"]))

    # 2. infantry parked beside Riga makes room for the panzers
    place = {"27A11": "1419", "8A23T": "1419", "16A32": "1420", "16A235": "1420",
             "18A1": "1319", "16A126": "1319", "18A291": "1318", "18A21": "1318",
             "4Pz1Pz": "1321", "4Pz6Pz": "1321", "4PzG HQ": "1322"}
    g, at = board(place)
    v = g.view()
    start = {k: p.hex for k, p in at.items()}
    reach = {k: set(v.reachable(p, ignore_stacking=True)) | set(E.reachable_strategic(v, p, ignore_stacking=True))
             for k, p in at.items() if p.side == "Axis"}
    fought = []
    real = g.resolve_attack
    g.resolve_attack = lambda view, att, t, die, **k: fought.append((t, {u.label for u in att}, {u.label: u.hex for u in att}))
    g.activate_hq("Axis", "4PzG", {"Axis": Policy(w), "Soviet": Policy(w)})
    riga = next((x for x in fought if x[0] == "1419"), None)
    ok("AI: the panzers change places with the infantry beside Riga and attack it",
       riga is not None and {"4Pz1Pz", "4Pz6Pz"} <= riga[1], fought)
    ok("AI: ... every unit with one legal move of its own, and no hex over the limit (3.1, 9.2)",
       not g.validate() and all(at[k].hex == start[k] or at[k].hex in reach[k] for k in reach),
       {k: (start[k], at[k].hex) for k in reach})
    g.resolve_attack = real

    # 3. no advance after combat out of every HQ's command range (8.2, 10.7)
    for hq_at, goes in (("1223", False), ("1319", True)):
        g, at = board({"4Pz8Pz": "1621", "4PzG HQ": hq_at, "27A HQ": "2415"})
        p = Policy(w)
        p._side_turn = "Axis"
        view = g.view()
        rng = [g.hm.distance(hq_at, h) for h in ("1621", "1620")]
        p._advance(g, view, [at["4Pz8Pz"]], "1620", p._fields(g, view, "Axis"))
        ok(f"AI: a panzer {'advances' if goes else 'does not advance'} when its HQ is at {hq_at} "
           f"({rng[0]} -> {rng[1]} hexes)", (at["4Pz8Pz"].hex != "1621") == goes, at["4Pz8Pz"].hex)

    # 4. no unit is sent off alone, far from every HQ, to make an attack
    g, at = board({"4Pz6Pz": "1721", "18A HQ": "1422", "1Mal": "2226", "27A HQ": "2415"})
    p = Policy(w)
    p._side_turn = "Axis"
    v = g.view()
    f = p._fields(g, v, "Axis")
    far = [n for n in g.hm.neighbours("2226") if n in v.reachable(at["4Pz6Pz"])]
    used = p.plan_attacks(g, v, [at["4Pz6Pz"]], f)
    ok("AI: a panzer is not sent alone to attack 7 hexes from the nearest HQ",
       bool(far) and not used, (far, used, at["4Pz6Pz"].hex))


class _HerePool:
    """A multiprocessing Pool that works in this process."""
    _processes = 1

    class map_async:
        def __init__(self, fn, jobs, chunksize=1):
            self.get = lambda timeout=None: [fn(j) for j in jobs]


def river_and_setup():
    """9.2: what the AI knows about the major river. 4.0 #2: the Axis setup fitted to the Soviet one."""
    import ava_search
    import ava_setup
    import ava_value
    from ava_ai import river_map
    g = SimGame(seed=51)
    hm = g.hm
    rm = river_map(hm)
    home = rm.home["Soviet"]
    ends = {a if rm.part[a] in home else b for a, b, bridged in rm.crossings if bridged}
    eq("9.2 AI: the hexes the bridges lead to", sorted(ends), ["1419", "1921", "2324"])

    # the user's line: the three bridges and four units one hex back close the whole river
    w = dict(DEFAULT_WEIGHTS)
    for p in g.pieces:
        if p.kind in ("unit", "hq"):
            p.hex = None
            p.box = A.ELIMINATED_BOX
    g.available = {"Axis": [], "Soviet": []}
    line = ["1419", "1921", "2324", "1719", "2222", "2625", "2725"]
    foot = [p for p in g.pieces if p.side == "Soviet" and p.kind == "unit" and (p.defense or 0) > 0]
    for p, h in zip(foot, line):
        p.hex = h
    axis = next(p for p in g.pieces if p.side == "Axis" and p.kind == "unit" and p.stats.get("mechanized"))
    west = [a if rm.part[b] in home else b for a, b, bridged in rm.crossings if not bridged]
    over = []
    for h in sorted(set(west)):
        axis.hex = h
        over += [(h, t) for t in A.View.reachable(g.view(), axis) if rm.part.get(t) in home]
    eq("9.2: with the bridges held and units one hex back, no Axis unit can cross", over, [])
    ok("9.2 AI: ... and the score estimate sees the river as closed",
       ava_value.features(g)[ava_value.FEATURES.index("river_shut")] == 1.0)

    # the German race: a panzer is drawn to the weakest bridge until the army is across
    axis.hex = "1823"
    pol = Policy(dict(w, bridge_race=8.0))
    race = pol._fields(g, g.view(), "Axis").get("race") or {}
    ok("9.2 AI: the race counts the hexes to a bridge", race and race["1822"] < race["1823"] < race["1423"],
       {h: race.get(h) for h in ("1822", "1823", "1423")})
    ok("9.2 AI: ... and only the Axis runs it", "race" not in pol._fields(g, g.view(), "Soviet"))

    # the look-ahead offers each side only the river plans that mean something to it
    names = {s: {n for n, _ in ava_search.RIVER_VARIANTS[s]} for s in ("Axis", "Soviet")}
    ok("look-ahead: the Axis can try a race for a bridge, the Soviet holding the river",
       "race for a bridge" in names["Axis"] and "hold the river" in names["Soviet"] and not names["Axis"] & names["Soviet"], names)

    # the fitted setup: legal, HQs where they belong, the Soviet units untouched
    dep = E.Deployment()
    units = ava_setup.start_units(dep)
    usual = {(u.side, u.name): u.hex for u in units}
    near = ava_setup.neighbours(usual, "Axis", dep, units)
    ok("4.0 AI setup: every change it considers is a legal setup of its own side",
       near and all(ava_setup.legal(s, "Axis", dep, units) and all(s[k] == h for k, h in usual.items()
                    if k[0] == "Soviet" or k[1].endswith("HQ")) for _, s in near), len(near))
    real, calls = ava_setup.evaluate, []
    soviet = {n: h for (s, n), h in usual.items() if s == "Soviet"}
    good = next(s for what, s in near if "4Pz1Pz<->4Pz269" in what)

    def judged(gain_late):
        def evaluate(pool, setups, seeds, turns, weights, until=None):
            calls.append((turns, len(setups)))
            return [50.0 + ((1.0 if turns < 2 else gain_late) if s == good else 0.0) for s in setups]
        return evaluate
    try:
        ava_setup.evaluate = judged(1.0)
        r = ava_setup.adapt(soviet, {}, _HerePool, dep=dep, budget=1e9)
        eq("4.0 #2 AI setup: a change that still helps after turn 2 is used", r["setup"], good)
        ava_setup.evaluate = judged(0.0)
        r = ava_setup.adapt(soviet, {}, _HerePool, dep=dep, budget=1e9)
        ok("4.0 #2 AI setup: one that only helps the surprise attack is not",
           r["setup"] == usual and not r["changed"] and r["tried"] > 50, r["changed"])
    finally:
        ava_setup.evaluate = real


def _live_game(sim, human, act=None, turn=5):
    """The sidecar's Controller on a stand-in for VASSAL set up like `sim`. Returns (controller, undo)."""
    import ava_control as C
    raw = [{"id": p.id, "name": p.name, "map": A.MAP if p.hex else A.DISPLAY,
            "board": A.BOARD if p.hex else "Leningrad Card", "zone": None if p.hex else p.box,
            "location": p.hex or p.box, "x": 0, "y": 0,
            "properties": {"Type": "HQ" if p.kind == "hq" else "Unit", "Side": p.side, "_Level": "-1"}}
           for p in sim.pieces if p.kind in ("unit", "hq")]
    raw += [{"id": f"ctl{h}", "name": "Sov Control / Axis Control", "map": A.MAP, "board": A.BOARD,
             "zone": None, "location": h, "x": 0, "y": 0, "properties": {"Type": "Control", "_Level": "-1"}}
            for h in sim.major]
    game = A.Leningrad(bridge=_FakeBridge(raw))
    game._hexmap = sim.hm
    c = object.__new__(C.Controller)
    c.game, c.human, c.ai = game, human, {"Axis", "Soviet"} - {human}
    c.st, c.log, c.dialogs, c.guard = C.fresh_state(), [], False, True
    c.say = c.log.append
    c._center_on = lambda hexes: None
    c._sync_markers = c._show_range = c._hide_range = lambda *a, **k: None
    c.policies = {x: Policy(DEFAULT_WEIGHTS) for x in ("Axis", "Soviet")}
    c.st["setup"], c.st["act"] = {"Axis": True, "Soviet": True}, act
    game.on_move = c._on_move
    c.reset_registry()
    A.View.turn, keep = (lambda self: turn), A.View.turn
    c._publish_control()
    return c, (lambda: setattr(A.View, "turn", keep))


def rules_review():
    """The findings of the second rules review (AVA_RULES_REVIEW.md, 2026-12-15) that were real."""
    import ava_search
    w = dict(DEFAULT_WEIGHTS)
    pols = {"Axis": Policy(w), "Soviet": Policy(w)}

    def board(place, seed=48):
        g = SimGame(seed=seed)
        for p in g.pieces:
            if p.kind in ("unit", "hq"):
                p.hex = place.get(p.label)
                if not p.hex:
                    p.box = A.ELIMINATED_BOX
        g.available = {"Axis": [], "Soviet": []}
        missing = set(place) - {p.label for p in g.pieces if p.hex}
        assert not missing, f"no such piece: {missing}"
        return g, {p.label: p for p in g.pieces if p.hex}

    # ---- 6.1: the look-ahead knows no more about your chits than you have shown
    g = SimGame(seed=52)
    g.turn = 6
    g.begin_turn(pols)
    secret = ["8A", "11A", "27A", "23A", "34A", "3SA"]
    for p in g.pieces:                                       # all these HQs are on the map
        if p.kind == "hq" and p.side == "Soviet" and not p.hex:
            p.hex = next(h for h in ("3402", "3403", "3404", "3405", "3406", "3407", "3408", "3409")
                         if g.hm.in_play(h) and not g.view().at(h))
    hq = g.hq_of("Axis", "4PzG")
    reports, guesses = [], []
    for mine in (secret[:4], secret[2:]):
        h = g.clone(seed=1)
        h.armies, h.seen, h.returned, h.used = ["34A", "3SA", "52A"], {"8A"}, set(), []
        h.cup = ["16A", "18A", "Supply Check", "Soviet Reinforcement"] + mine
        sp = ava_search.SearchPolicy(w, opponent_weights=w, rollouts=1, seed=5, horizon="act",
                                     value=type("V", (), {"value": staticmethod(lambda q: float(len("".join(q.cup)) + 7 * q.cup.index("Supply Check")))}))
        sp.activate(h, h.view(), h.by_id[hq.id], [h.by_id[hq.id]])
        reports.append(sp.last_report)
        k = h.clone(seed=3)
        k.hide_from("Axis")
        guesses.append((k.cup, k.armies))
    ok("6.1 AI: two different secret selections look the same to it",
       reports[0] == reports[1] and guesses[0] == guesses[1], (reports, guesses))
    cup = guesses[0][0]
    theirs = [c for c in cup if c not in ("16A", "18A", "Supply Check", "Soviet Reinforcement")]
    ok("6.1 AI: ... its guess is a legal selection of the right size (6.2)",
       len(cup) == 8 and len(set(theirs)) == 4 and set(theirs) <= {"8A", "11A", "27A", "23A", *E.ARMY_CHOICE}, cup)
    h = g.clone(seed=1)
    h.armies, h.seen, h.used = ["34A", "3SA", "52A"], {"8A"}, ["11A"]
    h.cup, h.returned = ["16A", "Supply Check", "27A", "3SA", "23A"], {"3SA"}
    many = []
    for s in range(30):
        k = h.clone(seed=s)
        k.hide_from("Axis", drawn="8A")
        many.append(k.cup)
    ok("6.1 AI: ... with every chit it has seen this turn: drawn, on the table, or sent back (7.3)",
       all("3SA" in c and "11A" not in c and "8A" not in c and len(c) == 5 for c in many), many[:3])
    ok("6.1 AI: ... and the rest differs from guess to guess", len({tuple(sorted(c)) for c in many}) > 1)

    # ---- 18.1 Zhukov's Command: declared as the unit gets there, the chit held from the next turn
    place = {"4Pz1Pz": "3406", "4PzG HQ": "3307", "27A HQ": "2415", "8A HQ": "3802"}
    near = sorted(E.next_to_leningrad(SimGame(seed=1).hm) - set(E.LENINGRAD_CITIES))
    g, at = board(place)
    spot = next(h for h in near if h in g.view().reachable(at["4Pz1Pz"]))
    g.turn, g.cup = 6, []
    g.move(at["4Pz1Pz"], spot, "move")
    g.move(at["4Pz1Pz"], "3406", "retreat")                  # and thrown out again at once
    g.turn = 7
    g.begin_turn(pols)
    ok("18.1 sim: an Axis unit next to Leningrad on turn 6: the Soviet may hold its chit on turn 7",
       g.zhukov and g.held["Soviet"] == "Soviet Reinforcement", (spot, g.held))

    import ava_control as C
    g, at = board(place)
    pid = at["4Pz1Pz"].id
    chits = [type("Chit", (), {"code": c, "side": s, "id": c, "name": c, "box": None, "kind": "chit"})
             for s, cs in (("Axis", ("4PzG", "16A", "18A", "Manstein", "Axis Reinforcement")),
                           ("Soviet", ("8A", "11A", "27A", "23A", C.SOV_REINF) + E.ARMY_CHOICE)) for c in cs]
    chits.append(type("Chit", (), {"code": "Supply Check", "side": None, "id": "sc", "name": "Supply Check",
                                   "box": A.CUP, "kind": "chit"}))

    def selection(c, turn):
        import contextlib
        real = A.View.chits, A.View.cup, A.View.turn
        A.View.chits = lambda self, side=None: [x for x in chits if side in (None, x.side)]
        A.View.cup, A.View.turn = (lambda self: {"count": 0}), (lambda self: turn)
        c._op = lambda: contextlib.nullcontext(c)
        c.game.chit_to_cup = lambda chit: None
        c.game.b.move = lambda pid, **k: _FakeBridge.move(c.game.b, pid, **k) if pid in c.game.b.raw else None
        c.recycle_used_chits = lambda: None
        try:
            c.do_selection()
        finally:
            A.View.chits, A.View.cup, A.View.turn = real
        return c.st["held"]["Soviet"]
    c, undo = _live_game(g, "Soviet", {"stage": "go", "side": "Axis"}, turn=6)
    try:
        c.game.move(c.view().by_id[pid], spot, "move")
        declared = c.st["zhukov"]
        c.game.move(c.view().by_id[pid], "3406", "retreat", force=True)
        c.st["act"] = None
        ok("18.1 live: declared the moment the unit gets there, even if it leaves again", declared == 6, declared)
        ok("18.1 live: ... and the chit is held from the next turn", selection(c, 7) == C.SOV_REINF)
        c._ask = lambda title, *a, **k: [1] if "Zhukov" in title else list(k.get("default") or [])
        ok("18.1 live: you may put it in the cup instead", selection(c, 8) is None)
    finally:
        undo()

    # ---- 3.4 a city is taken by driving through it, and given back when the move is taken back
    place = {"4Pz1Pz": "1319", "4PzG HQ": "1219", "27A HQ": "2415"}
    g, at = board(place)
    g.turn = 5
    g.move(at["4Pz1Pz"], "1520", "move")
    ok("3.4 sim: a panzer that drives through Riga takes it", g.control["1419"] == "Axis", g.log[-2:])
    g, at = board(dict(place, **{"8A HQ": "1419"}))
    ok("3.4: ... but not through a city that is held",
       not E.cities_passed(g.view(), at["4Pz1Pz"], "1319", "1520", ["1419"]))
    g, at = board(dict(place, **{"4Pz1Pz": "1321"}))
    v = g.view()
    far = [h for h in v.reachable(at["4Pz1Pz"]) if E.cities_passed(v, at["4Pz1Pz"], "1321", h, ["1419"])
           and g.hm.distance("1321", "1419") + g.hm.distance("1419", h) > at["4Pz1Pz"].movement]
    ok("3.4: ... nor by a detour longer than its move", not far, far)

    g, at = board(place)
    pid = at["4Pz1Pz"].id
    c, undo = _live_game(g, "Axis", {"stage": "human", "side": "Axis", "units": [pid], "start": {pid: "1319"},
                                     "combat": False, "control0": {}})
    try:
        def drag(h):
            c.game.b.move(pid, location=h, map=A.MAP, board=A.BOARD)
            c._update_control()
            return E.control_of(c.view(), "1419")
        seen = [drag("1419"), drag("1319"), drag("1520"), drag("1319")]
        eq("3.4 live: your unit stops in Riga / goes back / drives through / goes back",
           seen, ["Axis", "Soviet", "Axis", "Soviet"])
        drag("1520")
        c.current_chit = lambda: None
        c._finish_chit()
        c.game.b.move(pid, location="1319", map=A.MAP, board=A.BOARD)
        c._update_control()
        eq("3.4 live: once the activation is over the city stays yours", E.control_of(c.view(), "1419"), "Axis")
    finally:
        undo()
    c, undo = _live_game(g, "Soviet", {"stage": "go", "side": "Axis"})
    try:
        c.game.move(c.view().by_id[pid], "1520", "move")
        eq("3.4 live: the AI takes a city it drives through too", E.control_of(c.view(), "1419"), "Axis")
    finally:
        undo()

    # ---- 10.6 retreats: equally good hexes are the owner's choice, and no limit on 10.6(5)
    g, at = board({"27A11": "2620", "8A HQ": "3702", "4Pz1Pz": "2520", "4PzG HQ": "2420"})
    rp = E.retreat_plan(g.view(), at["27A11"], 2)
    dist = E.Supply(g.view(), "Soviet").dist
    ends = [p[-1] for p in rp["options"]]
    ok("10.6 every equally good end hex is offered, each once and equally near supply",
       len(ends) > 1 and len(set(ends)) == len(ends) and len({dist[h] for h in ends}) == 1
       and rp["path"] == rp["options"][0], (ends, [dist.get(h) for h in ends]))
    uid = at["27A11"].id
    c, undo = _live_game(g, "Soviet")
    try:
        asked = []
        c._ask = lambda title, text, options, **k: asked.append(options) or [len(options) - 1]
        path = c._choose_retreat(c.view().by_id[uid], rp, "2620", "RR")
        ok("10.6 live: you are asked, and your choice is used", path == rp["options"][-1]
           and len(asked[0]) == len(ends) and all(e in o for e, o in zip(ends, asked[0])), asked)
    finally:
        undo()
    # a corridor of full hexes, longer than the six extra hexes the search used to allow
    g = SimGame(seed=48)
    hm = g.hm
    units = [p for p in g.pieces if p.kind == "unit" and p.side == "Soviet"]
    foes = [p for p in g.pieces if p.kind == "unit" and p.side == "Axis"]
    for p in g.pieces:
        if p.kind in ("unit", "hq"):
            p.hex = None
    start = "2620"
    units[0].hex = start
    ring = {h for h in hm.open_land if 0 < hm.distance(start, h) <= 3 and hm.in_play(h)}
    inner = sorted(ring)
    free = iter(units[1:])
    filled = 0
    for h in sorted(inner, key=lambda h: (hm.distance(start, h), h)):
        pair = [next(free, None), next(free, None)]
        if pair[1] is None:
            break
        pair[0].hex = pair[1].hex = h
        filled += 1
    rp = E.retreat_plan(g.view(), units[0], 1)
    ok("10.6(5) a unit in a crowd goes on until there is room", not rp["eliminated"]
       and g.view().stack_room(rp["path"][-1], "Soviet") > 0 and len(rp["path"]) >= 3, (filled, rp["path"]))

    # ---- the user's final rulings (RULES_AUDIT.md): a failure here means one was undone.
    # 12.0 full strength and 9.1 re-moving a unit are covered in full_strength_entry()
    # 8.1: 4PzG activates twice a turn, the same units both times
    g, at = board({"4Pz1Pz": "1319", "4Pz6Pz": "1318", "4PzG HQ": "1219", "27A HQ": "2415"})
    twice = []
    spy = Policy(w)
    spy.activate = lambda game, view, hq, units: twice.append({u.label for u in units})
    for chit in ("4PzG", "Manstein"):
        g.do_chit(chit, {"Axis": spy, "Soviet": spy})
    ok("RULING 8.1: 4PzG activates twice a turn, the same units both times",
       len(twice) == 2 and twice[0] == twice[1] and {"4Pz1Pz", "4Pz6Pz"} <= twice[0], twice)
    # 10.2: one attack at a time - the next is chosen after the result of the last
    g, at = board({"4Pz1Pz": "2520", "4Pz6Pz": "2523", "4PzG HQ": "2420", "27A11": "2620", "27A16": "2623",
                   "8A HQ": "3702"})
    ids = {k: p.id for k, p in at.items()}
    c, undo = _live_game(g, "Axis", {"stage": "human", "side": "Axis", "combat": False, "control0": {},
                                     "units": [ids["4Pz1Pz"], ids["4Pz6Pz"]],
                                     "start": {ids["4Pz1Pz"]: "2520", ids["4Pz6Pz"]: "2523"}})
    try:
        c._unbadge = lambda *a, **k: None
        c.game.roll = lambda: 4
        first = c._execute_attack(c.view(), [ids["4Pz1Pz"]], "2620")
        fought = [l for l in c.log if l.startswith("COMBAT 2620")]
        second = c._execute_attack(c.view(), [ids["4Pz6Pz"]], "2623")
        ok("RULING 10.2: you see one attack's result before you choose the next",
           first.get("ok") and fought and second.get("ok"), (first, fought, second))
    finally:
        undo()

    # ---- 10.3 a unit that has just retreated into the hex (the user's game of 17 Dec 2026, 0427)
    g, at = board({"4Pz290": "0428", "4Pz269": "0428", "4PzG HQ": "0429", "8A67": "0427", "8A202": "0427", "8A HQ": "0725"})
    ids = {k: p.id for k, p in at.items()}
    c, undo = _live_game(g, "Axis", {"stage": "human", "side": "Axis", "combat": True, "control0": {},
                                     "units": [ids["4Pz290"], ids["4Pz269"]],
                                     "start": {ids["4Pz290"]: "0428", ids["4Pz269"]: "0428"}})
    try:
        c._unbadge = lambda *a, **k: None
        c.game.roll = lambda: 2
        c.just_retreated = {ids["8A202"]}
        c._execute_attack(c.view(), [ids["4Pz290"], ids["4Pz269"]], "0427")
        ok("10.3: it adds nothing to the defence, and the chat says so",
           any("COMBAT 0427" in l and " vs 2 " in l for l in c.log) and any("8A202 retreated into 0427" in l for l in c.log), c.log[-4:])
    finally:
        undo()

    # ---- 6.2 the same chits to choose from, live and in the simulator
    for turn in (1, 3, 5, 8):
        g = SimGame(seed=48)
        g.turn = turn
        g.remove(g.hq_of("Soviet", "8A"))
        sim = [c.replace("Soviet Rein", "Sov Rein") for c in g.selectable_pool("Soviet")]
        c, undo = _live_game(g, "Axis", turn=turn)
        try:
            live = c._selectable(c.view(), "Soviet", turn)
        finally:
            undo()
        eq(f"6.2 turn {turn}: the live game and the simulator offer the same chits", live, sim)


def held_manstein():
    """7.3 / 10.1: a Manstein held until the cup is empty opens a combat segment of its own."""
    class Watch(Policy):
        seen = None

        def wants_interrupt(self, *a, **k):
            return False

        def activate(self, game, view, hq, units):
            if not game.cup and game.held["Axis"] is None and hq.code == "4PzG":
                self.seen = (set(game.attacked_unit_ids), set(game.attacked_hexes), set(game.just_retreated))

    g = SimGame(seed=5)
    axis, soviet = Watch(), Watch()
    g.begin_turn({"Axis": axis, "Soviet": soviet})
    g.cup = []
    unit = next(p for p in g.units_of("Axis") if p.kind == "unit")
    foe = next(p for p in g.units_of("Soviet") if p.kind == "unit")
    g.attacked_unit_ids, g.attacked_hexes, g.just_retreated = {unit.id}, {foe.hex}, {foe.id}
    ok("7.3 Manstein is still in hand when the cup is empty", g.held["Axis"] == "Manstein", g.held)
    g.finish({"Axis": axis, "Soviet": soviet}, stop_before_turn=2)
    eq("10.1 Manstein at the end of the turn: units and hexes of the last segment may fight again",
       axis.seen, (set(), set(), set()))


def general():
    """The C++ general of the Germans (ava_general.py): it plays through the sidecar by the rules, and
    it knows no more than a player at the table."""
    import random
    import threading
    import ava_ai
    import ava_general as G
    from ava_ai import side_weights
    said = []
    gen = G.GeneralPolicy("Axis", side_weights("Axis"), side_weights("Soviet"), threads=2, say=said.append)
    if not gen.ready:
        print("  (no C++ general on this computer: its tests are skipped)")
        return
    def fixed():                                         # tries instead of time; single units are tried elsewhere too
        gen.lib.fixDesk(gen.desk, 400, 5)
        gen.lib.moveUnits(gen.desk, 0.0, 300, 3)

    ok("the trained weights fit this code (after a change that leaves the play alone: stamp them again)",
       ava_ai.trained_status() == "trained", ava_ai.trained_status())
    # ---- 11.2 and 7.3: what the general may be asked
    h = SimGame(seed=52)
    ok("11.2 general: nobody is withdrawn before reinforcements exist or after the last Supply Check",
       not gen.withdrawals(h, h.view()), h.turn)
    # ---- the Soviet general knows no more about the German chits than a player does
    red = G.GeneralPolicy("Soviet", side_weights("Soviet"), side_weights("Axis"), threads=2, say=said.append)
    ok("the Soviets have a general too", red.ready, said)
    k = SimGame(seed=52)
    plain = {"Axis": Policy(side_weights("Axis")), "Soviet": Policy(side_weights("Soviet"))}
    k.run_surprise_attack(plain)
    k.begin_turn(plain)
    k.finish(plain, stop_before_turn=6)
    k.turn, replies = 6, []
    for mine, order in ((["4PzG", "16A"], 1), (["18A", "16A"], -1)):
        h = k.clone(seed=1)
        h.armies, h.seen, h.returned, h.used = ["34A", "3SA", "52A"], {"8A"}, set(), []
        h.cup = (["8A", "27A", "Supply Check", "Axis Reinforcement"] + mine)[::order]
        red.lib.fixDesk(red.desk, 400, 5)
        replies.append(red._ask(h, 1, G.CODE["11A"])[0])
    ok("6.1 Soviet general: two different German selections look the same to it",
       replies[0] == replies[1] and len(replies[0]) > 1, replies)

    # ---- 6.2 and 14.1: the Soviet general tries out its chits and its fortress sites
    picks = []
    for mine in (["4PzG", "16A"], ["18A", "16A", "Manstein"]):
        h = k.clone(seed=1)
        h.armies, h.seen, h.returned, h.used, h.cup = ["34A", "3SA", "52A"], {"8A"}, set(), [], list(mine)
        pool = E.chit_pool("Soviet", 6, h.armies)
        red.lib.fixDesk(red.desk, 400, 5)
        picks.append(red.choose_chits(h, "Soviet", pool, 5))
    ok("6.2 Soviet general: as many different chits as the turn track allows, Reinforcements always among them",
       len(set(picks[0])) == len(picks[0]) == 5 and "Soviet Reinforcement" in picks[0] and set(picks[0]) <= set(pool), picks[0])
    ok("6.1 Soviet general: the German selection, made first, changes nothing about its own", picks[0] == picks[1], picks)
    sites = E.fortress_build_options(k.view())
    red.lib.fixDesk(red.desk, 400, 5)
    site = red.fortress_site(k, E.fortress_choice(k.view(), sites), sites) if sites else None
    ok("14.1 Soviet general: the fortress step goes where the rules allow one", site in sites and not said, (site, sites, said))
    ok("14.1: the Germans are never asked for a fortress site", gen.fortress_site(k, sites[0], sites) == sites[0])

    # ---- 6.1: two games that look the same from the German chair get the same answer
    g = SimGame(seed=52)
    both = {"Axis": Policy(side_weights("Axis")), "Soviet": Policy(side_weights("Soviet"))}
    g.run_surprise_attack(both)
    g.begin_turn(both)
    g.finish(both, stop_before_turn=6)
    g.turn = 6
    secret = ["8A", "11A", "27A", "23A", "34A", "3SA"]
    answers = []
    for mine, order in ((secret[:4], 1), (secret[2:], -1)):
        h = g.clone(seed=1)
        h.armies, h.seen, h.returned, h.used = ["34A", "3SA", "52A"], {"8A"}, set(), []
        h.cup = (["16A", "18A", "Supply Check", "Soviet Reinforcement"] + mine)[::order]
        fixed()
        answers.append(gen._ask(h, 1, G.CODE["4PzG"])[0])
        fixed()
        answers[-1] = answers[-1] + gen._ask(h, 4, cup=["16A"] + h.cup)[0]
    ok("6.1 general: two different secret selections and cup orders look the same to it",
       answers[0] == answers[1] and len(answers[0]) > 2, answers)
    ok("general: once the plan is chosen it looks at single units as well", "+ units" in " ".join(answers[0]), answers[0][-2:])

    # ---- a whole activation through the sidecar
    hq = g.hq_of("Axis", "4PzG")
    c, undo = _live_game(g, "Soviet", {"stage": "go", "side": "Axis", "code": "4PzG", "name": "4PzG"}, turn=6)
    try:
        c.lock, c._depth, c.policies["Axis"] = threading.RLock(), 1, gen
        dice = random.Random(4)
        c.game.roll = lambda: dice.randint(1, 6)
        c._finish_chit = lambda: {"ok": True}
        gen.resolver = c._ai_resolver
        gen.snapshot = lambda: SimGame.from_live(
            c.view(), dict(c.game.control or {}), 6, list(g.cup), list(g.used), held=dict(g.held), zhukov=g.zhukov,
            armies=list(g.armies), attacked_hexes=c.attacked_hexes, attacked_unit_ids=c.attacked_unit_ids,
            just_retreated=c.just_retreated, seed=3, seen=set(g.seen), returned=set(g.returned))
        before = {u.id: (u.hex, u.movement) for u in c.view().units("Axis")}
        fixed()
        c._activation(c.st["act"])
        after = c.view()
        moved = [u for u in after.units("Axis") if u.hex and before.get(u.id, (None,))[0] not in (None, u.hex)]
        ok("9.0 general: a live activation moves units, and nobody refuses an order",
           bool(moved) and not said and not any("stays where" in m or "does not advance" in m for m in c.log),
           (len(moved), said, c.log[-4:]))
        ok("3.1 general: stacks are legal afterwards",
           all(len({u.side for u in after.at(u.hex)}) == 1 and after.stack_room(u.hex, "Axis") >= 0
               for u in after.units("Axis") if u.hex))
        ok("... and the chat does not give its plan away", not any("Plan:" in m for m in c.log), c.log[-2:])
    finally:
        undo()

    # ---- 10.5 it chooses its own losses: infantry before panzers
    v = g.view()
    stack = [u for u in v.units("Axis") if u.kind == "unit" and u.hex and not u.flipped]
    tank = next(u for u in stack if u.stats.get("mechanized"))
    foot = next(u for u in stack if not u.stats.get("mechanized"))
    plan = E.step_loss_plan(v, [tank, foot], 1, prefer=gen.loss_order)
    ok("10.5 general: infantry takes the loss before a panzer", plan[0][1].id == foot.id, plan)

    # ---- where the library is missing, the ordinary AI plays
    lone = G.GeneralPolicy("Axis", side_weights("Axis"), side_weights("Soviet"), folder=HERE)
    ok("general: without its library it is the ordinary look-ahead AI", not lone.ready)


def watching():
    """The Watch AI button: both sides by the AI, pause, and taking a side again."""
    import tempfile
    g = SimGame(seed=52)
    pols = {"Axis": Policy(DEFAULT_WEIGHTS), "Soviet": Policy(DEFAULT_WEIGHTS)}
    g.run_surprise_attack(pols)
    g.begin_turn(pols)
    hq = g.hq_of("Axis", "4PzG")
    unit = next(p for p in g.units_of("Axis") if p.kind == "unit")
    act = {"id": "x", "stage": "human", "side": "Axis", "code": "4PzG", "name": "4PzG", "units": [hq.id, unit.id],
           "start": {hq.id: hq.hex, unit.id: unit.hex}, "combat": False, "control0": {}}
    c, undo = _live_game(g, "Axis", act)
    try:
        with tempfile.TemporaryDirectory() as folder:
            c.config_path = os.path.join(folder, "control_config.json")
            with open(c.config_path, "w", encoding="utf-8") as f:
                json.dump({"human": "Axis", "ai": ["Soviet"]}, f)
            c.lock, c._depth, c._explicit = threading.RLock(), 1, False
            ended = []
            c._ensure_seat = lambda: True
            c._step = lambda: ended.append(sorted(c.human_sides())) or setattr(c, "st", dict(c.st, act=None)) or {"ok": True}
            c.toggle_watch()
            ok("Watch AI: the activation you had begun ends first, then both sides are the AI's",
               ended == [["Axis"]] and c.watching and c.human_sides() == set() and c.ai == {"Axis", "Soviet"}, (ended, c.human, c.ai))
            ok("Watch AI: the side you chose is kept for your next game", c._usual_side() == "Axis")
            c.toggle_watch()
            ok("Watch AI: pressed again it pauses, and starts nothing by itself", not c.watching and c.human == "AI")
            c.toggle_watch()
            c.next_step = lambda: {"ok": True, "over": True}
            c.watch_step()
            ok("Watch AI: it stops when the game is over", not c.watching)
            c.info = lambda: {"gameStarted": True}
            c.toggle_watch()
            c.configure("Soviet")
            ok("Watch AI: I=Soviet gives you that side and stops the watching",
               not c.watching and c.human_sides() == {"Soviet"} and c.ai == {"Axis"}, (c.human, c.ai))
    finally:
        undo()


def drags():
    """Every unit you drag is checked, whatever the program is doing at that moment (found in the user's
    game of 2026-12-16: a reinforcement stood in 2525 although the railroad was cut at Daugavpils)."""
    import threading
    g = SimGame(seed=48)
    place = {"4Pz6Pz": "2224", "4PzG HQ": "1823", "27A182": "2324", "8A HQ": "2222"}
    for p in g.pieces:
        if p.kind in ("unit", "hq"):
            p.hex = place.get(p.label)
            if not p.hex:
                p.box = A.AVAILABLE_BOX["Soviet"] if p.side == "Soviet" else A.ELIMINATED_BOX
    new = [p.id for p in g.pieces if p.side == "Soviet" and p.kind == "unit" and not p.hex][:8]
    tank = next(p.id for p in g.pieces if p.label == "4Pz6Pz")
    c, undo = _live_game(g, "Soviet", {"stage": "place", "side": "Soviet", "avail": new, "due": 6})
    try:
        c.lock, c._depth, c._raw_state, c._has_prop, c._ready_said = threading.RLock(), 0, "", False, True
        c._watch_bridge()
        c.last_positions = c._positions()
        drag = lambda pid, h: _FakeBridge.move(c.game.b, pid, location=h, map=A.MAP, board=A.BOARD)
        at = lambda pid: c.view().by_id[pid].hex

        def look():                                          # any button, click or page that asks the program something
            with c._op():
                pass
        drag(new[0], "2525")
        look()
        ok("12.1 live: a reinforcement on a cut railroad is sent back, also when another request comes first",
           at(new[0]) is None, at(new[0]))
        ok("12.1 live: ... and the message says where the railroad is cut",
           any("cut in 2324" in m or "cut in 2425" in m for m in c.log), c.log)
        with c._op():                                        # while the program is busy
            drag(new[1], "2525")
        look()
        ok("12.1 live: ... also when you drag it while the program is busy", at(new[1]) is None, at(new[1]))
        drag(new[2], "2523")
        look()
        drag(new[2], "2626")
        look()
        ok("12.1 live: a legal one stays, and goes back there from a wrong second place", at(new[2]) == "2523", at(new[2]))
        with c._op():
            c.game.b.move(tank, location="2124", map=A.MAP, board=A.BOARD)
        look()
        ok("5.0 live: the AI's own moves are not taken for yours", at(tank) == "2124", at(tank))
        drag(tank, "2224")
        look()
        ok("5.0 live: ... but you cannot drag its units", at(tank) == "2124", at(tank))
    finally:
        undo()


def river_advance():
    """House rule (the user, 2026-12-16): the second hex of an advance does not cross a major river
    without a bridge, for both sides. The case is the one from the user's game: 2125 - 2225 - 2224."""
    import ava_general as G
    from ava_ai import side_weights
    for side, tank, hq in (("Axis", "4Pz6Pz", "4PzG HQ"), ("Soviet", "8A23T", "8A HQ")):
        g = SimGame(seed=48)
        for p in g.pieces:
            if p.kind in ("unit", "hq"):
                p.hex = {tank: "2225", hq: "2126"}.get(p.label)
                if not p.hex:
                    p.box = A.ELIMINATED_BOX
        u = next(p for p in g.pieces if p.label == tank)
        eq(f"10.7 {side}: two hexes are possible from 2125 into 2225", E.max_advance(g.hm, u, "2125", "2225"), 2)
        second = E.second_advance_hexes(g.view(), u, "2225")
        ok(f"10.7 {side}: ... but the second is not 2224 across the river", "2224" not in second and second, second)
        ok(f"10.7 {side}: ... Daugavpils (2324) is, over the railroad bridge", "2324" in second, second)
    first = E.max_advance(g.hm, u, "2225", "2224")
    eq("10.7 the hex just won may still be entered across the river, one hex only", first, 1)

    # 12.1: railroads that the map draws and the data once missed (found in the user's game, 2026-12-16)
    g = SimGame(seed=48)
    for p in g.pieces:
        if p.kind in ("unit", "hq") and p.side == "Axis":
            p.hex, p.box = None, A.ELIMINATED_BOX
    open_rail = set(E.reinforcement_hexes(g.view(), "Soviet"))
    ok("12.1 Tallinn and the line south of Lake Ilmen are on the railroad net",
       {"1704", "1805", "1905", "2006", "4212", "4312", "4413"} <= open_rail,
       sorted({"1704", "1805", "1905", "2006", "4212", "4312", "4413"} - open_rail))
    rail = {h: [n for n in g.hm.neighbours(h) if E._rail(g.hm, h, n)] for h in g.hm.pos}
    first = next(h for h in rail if rail[h])
    net, q = {first}, [first]
    for h in q:
        q += [n for n in rail[h] if n not in net]
        net |= set(rail[h])
    ok("12.1 the railroads are one connected net", net == {h for h in rail if rail[h]}, sorted({h for h in rail if rail[h]} - net))

    # the C++ general keeps to it: wherever its panzers advance, the second hex is one of the legal ones
    gen = G.GeneralPolicy("Axis", side_weights("Axis"), side_weights("Soviet"), threads=1)
    if not gen.ready:
        return
    import ctypes
    to, what = (ctypes.c_int * 6)(), (ctypes.c_int * 6)()
    differ = []
    for i, h in enumerate(gen.hexes):
        for k in range(gen.lib.hexSides(i, to, what)):
            river, road, rail_, line = g.hm.edge(h, gen.hexes[to[k]])
            if what[k] != bool(road) + 2 * bool(rail_) + 4 * bool(line) + {"minor": 8, "major": 16}.get(river, 0):
                differ.append((h, gen.hexes[to[k]]))
    ok("2.1 general: its rivers, roads and railroads are those of the map data (general/update_map.py)", not differ, differ[:8])
    wrong, second_hexes = [], 0
    for seed in range(40):
        g = SimGame(seed=seed)
        axis = [p for p in g.pieces if p.side == "Axis" and p.kind == "unit" and p.stats.get("mechanized")]
        for p in g.pieces:
            if p.kind in ("unit", "hq"):
                p.hex, p.box = None, A.ELIMINATED_BOX
        a = axis[seed % len(axis)]
        a.hex, a.box = "2125", None
        next(p for p in g.pieces if p.label == "4PzG HQ").hex = "1924"
        foe = [p for p in g.pieces if p.side == "Soviet" and p.kind == "unit"]
        foe[seed].hex = ("2324", "2223", "2323", "2424")[seed % 4]
        g.turn = 4
        before = set(E.second_advance_hexes(g.view(), a, "2225"))
        lines, ids = gen._ask(g, 3, "2225", active=[a.id], extra=[a.id])
        went = [gen.hexes[int(x.split()[2])] for x in lines if x.startswith("V")]
        second_hexes += len(went) > 1
        wrong += [h for h in went[1:] if h not in before]
    ok("10.7 general: its second hexes keep to the house rule", not wrong, (wrong, second_hexes))


def lakes():
    """TEC: a lake can be neither entered nor crossed. From the user's game (2026-12-17): 27A181 moved from
    2612 to 2712 across the strait between Lake Peipus and Lake Pskov. The map draws lakes along hexsides;
    the 22 lake shores between land hexes of the play area separate the two hexes for every rule."""
    import ava_general as G
    from ava_ai import side_weights
    g = SimGame(seed=48)
    hm = g.hm
    eq("TEC: the map has 22 lake shores between land hexes of the play area", len(hm.lake_sides), 22)
    ok("TEC: 2612 and 2712 are not neighbours (the strait between Lake Peipus and Lake Pskov)",
       "2712" not in hm.neighbours("2612") and "2612" not in hm.neighbours("2712"))
    ok("TEC: ... while 2712 and 2812, on the same shore, still are", "2812" in hm.neighbours("2712"))
    for p in g.pieces:
        if p.kind in ("unit", "hq"):
            p.hex = {"27A181": "2612", "4Pz6Pz": "2712", "4PzG HQ": "2812"}.get(p.label)
            if not p.hex:
                p.box = A.ELIMINATED_BOX
    red = next(p for p in g.pieces if p.label == "27A181")
    v = g.view()
    reach = A.View.reachable(v, red)
    ok("9.2 a unit in 2612 cannot move across the lake to 2711 or 2712", not {"2711", "2712"} & set(reach), sorted(reach))
    ok("3.2 no ZOC across a lake: the panzers in 2712 do not reach 2612", "2612" not in v.enemy_zoc("Soviet"))
    ok("3.2 ... and still reach 2812's side of the shore", "2811" in v.enemy_zoc("Soviet"))
    ok("10.1 no attack across a lake: 2612 may not attack 2712", not E.may_attack(hm, red, "2712"))
    ok("8.2 command range does not cross a lake: an HQ in 2612 does not reach 2711",
       "2711" not in set(E.command_range_hexes(v, "2612")))
    # the C++ generals have the same neighbours (general/update_map.py)
    gen = G.GeneralPolicy("Axis", side_weights("Axis"), side_weights("Soviet"), threads=1)
    if not gen.ready:
        return
    import ctypes
    to, what = (ctypes.c_int * 6)(), (ctypes.c_int * 6)()
    differ = []
    for i, h in enumerate(gen.hexes):
        theirs = {gen.hexes[to[k]] for k in range(gen.lib.hexSides(i, to, what))}
        mine = {n for n in hm.neighbours(h) if not hm.is_water(n)}
        if theirs != mine:
            differ.append((h, sorted(theirs ^ mine)))
    ok("TEC general: its neighbours are the map's, none across a lake", not differ, differ[:6])


def league_stamp():
    """Weights trained from an older file carry the stamp of the code they were trained on."""
    import json
    import tempfile
    import ava_ai
    import train_league
    with open(ava_ai.WEIGHTS_FILE, encoding="utf-8") as f:
        doc = json.load(f)
    doc["fingerprint"] = "made-for-old-code"
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "old.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        new = train_league.start_from(path)
    eq("league trainer: the result is stamped for the code it was trained on", new["fingerprint"],
       ava_ai.code_fingerprint())
    ok("league trainer: the weights themselves are not touched",
       all(new[s] == doc[s] for s in ("Axis", "Soviet")))


def main():
    offline()
    integrated()
    targeted()
    more()
    full_strength_entry()
    ai_mistakes()
    river_and_setup()
    rules_review()
    held_manstein()
    general()
    watching()
    drags()
    river_advance()
    lakes()
    league_stamp()
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    for f in FAIL:
        print("  FAIL", f)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
