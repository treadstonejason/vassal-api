"""
example_bot.py - a minimal AI player for the Leningrad scenario, to show the moving parts.

It watches the game. Whenever one of its own command chits is in the "Current Chit" box,
it activates that HQ (rule 8.1), moves each activated unit, lists the attacks it could make,
and then puts the chit in the used box. The strategy is a deliberately dumb placeholder
("step towards the nearest enemy"): replace choose_move() / choose_attacks() with your AI.

    python example_bot.py --side Soviet            # dry run: prints what it would do
    python example_bot.py --side Soviet --live     # actually moves pieces in VASSAL
    python example_bot.py --side Soviet --once     # handle the current chit and stop
"""
import argparse
import time

from ava_leningrad import (CHIT_HQ, CRT_COLUMNS, Leningrad, odds_column, result_distribution)
from vassal_bridge import BridgeError
import ava_engine as E


def nearest_enemy_distance(view, hexname, side):
    hm = view.game.hexmap
    enemy = "Soviet" if side == "Axis" else "Axis"
    ds = [hm.distance(hexname, e.hex) for e in view.units(enemy, "map")]
    return min(ds) if ds else 99


def choose_move(view, unit):
    """Placeholder: go to the reachable hex closest to an enemy unit (ties: cheapest)."""
    options = view.reachable(unit)
    if not options:
        return None
    best = min(options, key=lambda h: (nearest_enemy_distance(view, h, unit.side), options[h]))
    return None if best == unit.hex else best


def choose_attacks(view, active_units):
    """
    Placeholder planner, but with rule-legal numbers: each unit is assigned to a single hex
    (10.1), each hex is attacked once (10.1), and attack strength is halved for units
    attacking across a river hexside (10.3). The odds come from the engine, not hand-rolled.
    """
    if not active_units:
        return []
    enemy = "Soviet" if active_units[0].side == "Axis" else "Axis"
    hm = view.game.hexmap
    hexes = {}
    for u in active_units:
        for n in hm.neighbours(u.hex):
            if view.occupant_side(n) == enemy:
                hexes.setdefault(n, []).append(u)
    ranked = []
    for n, us in hexes.items():
        c = E.plan_combat(view, us, n)
        ranked.append((c.attack_total / max(c.defense_total, 1), n, us))
    ranked.sort(key=lambda t: -t[0])
    used, plans = set(), []
    for _, n, us in ranked:
        mine = [u for u in us if u.id not in used]
        if not mine:
            continue
        c = E.plan_combat(view, mine, n)
        used.update(u.id for u in mine)
        plans.append(dict(target=n, attackers=[u.label for u in mine],
                          attack=c.attack_total, defense=c.defense_total,
                          column=c.column_name, outcomes=c.results()))
    return plans


def handle_chit(game, chit, live):
    view = game.view()
    me = view.me
    code = chit.code
    hq = view.hq(CHIT_HQ.get(code, code))
    if hq is None or hq.hex is None:
        game_say(game, live, f"AI ({me}): chit {code} - no HQ on the map to activate.")
        return
    active = [hq] + view.activated_by(hq)
    print(f"\n{code}: HQ at {hq.hex} activates {len(active)} units")
    moved = 0
    for unit in active:
        view = game.view()                                  # refresh: earlier moves change stacking/ZOC
        unit = view.by_id.get(unit.id, unit)
        dest = choose_move(view, unit)
        if dest:
            print(f"  move {unit.label:10} {unit.hex} -> {dest}")
            if live:
                game.move(unit, dest)
            moved += 1
    for plan in choose_attacks(game.view(), [game.view().by_id.get(u.id, u) for u in active]):
        print(f"  could attack {plan['target']} with {plan['attackers']} "
              f"({plan['attack']} vs {plan['defense']}, column {plan['column']})")
    game_say(game, live, f"AI ({me}): {code} activation done, {moved} units moved.")


def game_say(game, live, text):
    print(text)
    if live:
        game.say(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--side", choices=["Axis", "Soviet"], required=True)
    ap.add_argument("--live", action="store_true", help="really move pieces (default: dry run)")
    ap.add_argument("--once", action="store_true", help="handle the current chit (if any) and exit")
    a = ap.parse_args()

    # Find the window already seated as our side first. Only fall back to claiming when no
    # window is seated there yet: with two windows open (README section 2) claiming on the
    # wrong port would take the side away from the opponent's window.
    try:
        game = Leningrad(side=a.side)
    except BridgeError:
        game = Leningrad()
        info = game.b.info()
        if info["mySide"] != a.side:
            print(f"VASSAL is seated as {info['mySide']}, not {a.side}. Claiming {a.side}...")
            game.b.claim_side(a.side)

    handled = set()
    rev = game.b.info()["revision"]
    while True:
        view = game.view()
        chit = view.current_chit()
        if chit and chit.side == a.side and chit.id not in handled:
            handled.add(chit.id)
            handle_chit(game, chit, a.live)
            if a.live:
                game.finish_chit(chit, a.side)
        if a.once:
            break
        w = game.b.wait(rev, timeout=30)       # sleep until something happens in VASSAL
        rev = w["revision"]
        time.sleep(0.3)


if __name__ == "__main__":
    main()
