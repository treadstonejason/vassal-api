"""
ava_actions.py - every action a player is allowed to take, enumerated and parameterised.

A catalogue of the legal options at each decision point, generated from ava_engine. The live
game uses attack_actions() for the right-click / Fight menus; test_rules.py checks the others
against the rulebook. (The AI does not pick from these lists: ava_ai plans its own moves and
attacks with the same engine functions, so whatever it does is legal too.)

The rulebook sequence (5.0) drives the decision points:

    selection       6.2     selection_actions()
    command draw    7.1     (no choice - draw is forced)
    interrupts      7.3     interrupt_actions()
                    18.1
    activation      8.x     activation_actions()
    movement        9.x     movement_actions()
    combat          10.1-4  attack_actions()
    results         10.7    advance_actions()
    supply/fortress 11.x    supply_actions()
                            14.1
    reinforcements  12.x    reinforcement_actions()
    voluntary      11.2     voluntary_removal_actions()
    end of turn     5.0(5)  end_turn_actions()

Every returned action is a dict with at least {"type": ..., "side": ...}. Extra keys carry the
information a chooser or a UI needs (destination hex and MP cost, CRT column and expected value,
step-loss options, retreat path, ...).
"""
import ava_leningrad as A
import ava_engine as E


def act(kind, side, **kw):
    d = {"type": kind, "side": side}
    d.update(kw)
    return d


# ------------------------------------------------------------------ 4.0 setup
# ------------------------------------------------------------------ 6.2 selection
def selection_actions(game, side):
    """The chits this side may put in the cup (6.2), respecting the turn-track count."""
    row = A.TURN_TRACK[game.turn]
    limit = row["ger"] if side == "Axis" else row["su"]
    pool = game.selectable_pool(side) if hasattr(game, "selectable_pool") else []
    out = []
    for c in pool:
        out.append(act("select_chit", side, chit=c, limit=limit, rule="6.2"))
    out.append(act("end_selection", side, limit=limit, rule="6.1"))
    return out


# ------------------------------------------------------------------ 7.3 / 18.1 interrupts
def interrupt_actions(game, drawn_chit, side):
    """A held interrupt may replace the drawn chit (7.3), except under Zhukov's Command (18.1)."""
    out = []
    if side == "Axis" and game.held.get("Axis") and E.interrupt_cancellable(drawn_chit, game.zhukov):
        out.append(act("play_interrupt", side, chit="Manstein", returns_to_cup=drawn_chit,
                       activates=E.INTERRUPT_HQ["Manstein"], rule="7.3"))
    if side == "Soviet" and game.held.get("Soviet"):
        out.append(act("play_interrupt", side, chit="Soviet Reinforcement",
                       returns_to_cup=drawn_chit, rule="18.1"))
    out.append(act("resolve_drawn_chit", side, chit=drawn_chit, rule="7.1"))
    return out


# ------------------------------------------------------------------ 8.x activation
def activation_actions(view, side):
    """Each on-map HQ that could be activated by a drawn HQ chit, with its reachable units."""
    out = []
    for hq in view.hqs(side, "map"):
        units, spare = E.activated_units(view, hq, E.MAX_MECH_ACTIVATION if side == "Axis" else None)
        out.append(act("activate", side, hq=hq.id, label=hq.label, hex=hq.hex,
                       units=[u.id for u in units] + [hq.id],
                       over_mechanized_cap=[u.id for u in spare], rule="8.1-8.2"))
    return out


# ------------------------------------------------------------------ 9.x movement
def movement_actions(view, unit, include_strategic=True):
    """Every hex the unit may move to now, normal and strategic (9.2, 9.3), with MP cost."""
    out = [act("stay", unit.side, unit=unit.id, label=unit.label, rule="9.1")]
    normal = A.View.reachable(view, unit)
    for h, mp in sorted(normal.items(), key=lambda kv: kv[1]):
        if h == unit.hex:
            continue
        out.append(act("move", unit.side, unit=unit.id, label=unit.label, to=h,
                       mp=mp, mode="normal", rule="9.2"))
    if include_strategic:
        for h, mp in sorted(E.reachable_strategic(view, unit).items(), key=lambda kv: kv[1]):
            if h == unit.hex or h in normal:
                continue
            out.append(act("move", unit.side, unit=unit.id, label=unit.label, to=h,
                           mp=mp, mode="strategic", rule="9.3"))
    return out


# ------------------------------------------------------------------ 10.1-10.4 combat
def attack_actions(view, activated_units):
    """
    Every legal attack: one target hex, with all activated units adjacent to it that have not
    already been committed (10.1), the CRT column after terrain shifts (10.3) and the raw
    result distribution (10.4) so a chooser can price it.
    """
    out = []
    side = activated_units[0].side if activated_units else None
    if side is None:
        return out
    targets = {}
    hm = view.game.hexmap
    for u in activated_units:
        for n in hm.neighbours(u.hex):
            if view.occupant_side(n) == E.enemy_of(side) and E.may_attack(hm, u, n):
                targets.setdefault(n, []).append(u)
    for target, attackers in sorted(targets.items()):
        combat = E.plan_combat(view, attackers, target)
        if combat.cancelled:
            continue
        out.append(act("attack", side, target=target,
                       attackers=[u.id for u in attackers], labels=[u.label for u in attackers],
                       hexes=sorted({u.hex for u in attackers}),
                       attack_total=combat.attack_total, defense_total=combat.defense_total,
                       column=combat.column_name, shifts=combat.shifts,
                       results=combat.results(), rule="10.1-10.4"))
    out.append(act("no_attack", side, rule="10.1"))
    return out


# ------------------------------------------------------------------ 10.5 step losses
# ------------------------------------------------------------------ 10.6 retreats
# ------------------------------------------------------------------ 10.7 advance
def advance_actions(view, unit, from_hex, target):
    """Rule 10.7: advance is optional; first hex must be the vacated defending hex."""
    out = [act("stay", unit.side, unit=unit.id, rule="10.7")]
    limit = E.max_advance(view.game.hexmap, unit, from_hex, target)
    if limit and not view.at(target) and view.stack_room(target, unit.side) > 0:
        out.append(act("advance", unit.side, unit=unit.id, label=unit.label, to=target,
                       max_hexes=limit, rule="10.7"))
    return out


# ------------------------------------------------------------------ 11.x supply, fortress, stand fast
def supply_actions(view, side):
    """Everything decided during a Supply Check: step losses (11.1), fortress steps (14.1/18.1),
    Stand Fast removals (16.2), and voluntary Axis removals (11.2)."""
    out = []
    unsupplied = E.supply_check(view)[side]
    for u in unsupplied:
        out.append(act("supply_step_loss", side, unit=u.id, label=u.label, rule="11.1"))
    if side == "Soviet" and (view.turn() or 1) >= 4:
        for h in E.fortress_build_options(view):
            out.append(act("build_fortress", side, hex=h,
                           steps=E.fortress_steps_at(view, h), rule="14.1 / 18.1"))
    if side == "Soviet" and (view.turn() or 1) >= 6:
        for h in E.stand_fast_hexes(view):
            if E.can_remove_stand_fast(view, h):
                out.append(act("remove_stand_fast", side, hex=h, rule="16.2"))
    if side == "Axis":
        for u in view.units("Axis", "map"):
            if E.can_voluntarily_remove(view, u):
                out.append(act("voluntary_remove", side, unit=u.id, label=u.label, rule="11.2"))
    out.append(act("end_supply", side, rule="11.0"))
    return out


# ------------------------------------------------------------------ 12.x reinforcements
def reinforcement_actions(view, side, count):
    """Rule 12.1: legal railway deployment hexes, one action per (unit, hex) pair."""
    hexes = E.reinforcement_hexes(view, side)
    out = []
    for u in view.game.available[side][:count]:
        for h in hexes:
            if view.stack_room(h, side) <= 0:
                continue
            out.append(act("place_reinforcement", side, unit=u.id, label=u.label, to=h,
                           rule="12.1"))
    out.append(act("skip_reinforcements", side, rule="12.2"))
    return out


# ------------------------------------------------------------------ 5.0(5) end of turn
def end_turn_actions(view, side):
    return [act("end_turn", side, turn=view.turn(), rule="5.0(5)")]


# ------------------------------------------------------------------ one entry point