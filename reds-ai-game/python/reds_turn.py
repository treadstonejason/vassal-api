"""
reds_turn.py - the Reds! sequence of play (5, Expanded Sequence of Play) on top of reds_game.

    from reds_game import Game
    from reds_turn import play_game, Player
    g = Game(seed=7)
    play_game(g, {"Red": Player(), "White": Player()})
    g.winner

Every choice the rules leave to a player goes through a Player object; the base Player
here takes the first legal option and makes no optional moves (a stand-in for tests and
for the AI to override). The rules decide everything else, with the game's own dice.
Section numbers are the rulebook's. Only the Python standard library is used.
"""
from contextlib import contextmanager

from reds_game import (FRONT_BOXES, MARCH_APRIL, SCENARIO_END, STACK_LIMIT, TURNS, WITHDRAWAL_NUMBER,
                       Game, other)

WHITE_CHITS = ["AFSR", "AIF", "Siberian", "North & Islamic"]          # 7.5 at start
WHITE_CHITS_B = ["Northwest", "Polish"]                                # 7.5 from Turn B
CHIT_FACTIONS = {"AFSR": ("AFSR",), "AIF": ("AIF",), "Siberian": ("Siberian",),
                 "North & Islamic": ("North", "Islamic"), "Northwest": ("Northwest", "Estonia", "Freikorps"),
                 "Polish": ("Polish",)}
GARRISONS = {"Red": [f"RG{n}" for n in range(1, 13)], "AFSR": ["WAG1", "WAG2", "WAG3", "WAG4"],
             "Siberian": ["WSG5", "WSG6", "WSG7", "WSG8"], "Islamic": ["WIG9"], "Polish": ["PLG"]}
RED_STRAT_LIMIT = 9                     # 10.4
WHITE_STRAT_LIMIT = {"AFSR": 2, "Siberian": 2}
SEA_LIMIT = 4                           # 10.5
SPECIAL_MOVERS = ("armored_train", "river_flotilla", "tank")


# ======================================================================= players
class Player:
    """Makes every decision the rules leave open. The base class: first legal option, no
    optional moves, no attacks. Subclasses (AI, a person in VASSAL) override what they need."""

    def pick(self, g, what, options):
        """Generic choice among `options` (a list); return one of them or None."""
        return options[0] if options else None

    def red_chits(self, g, fronts):
        """7.7: two fronts without a leader."""
        return fronts[:2]

    def first_chit(self, g, side, chits):
        """7.8: the initiative player's first activation."""
        return chits[0]

    def field_staff(self, g, fronts):
        """7.11: a front not yet activated, or None."""
        return fronts[0] if fronts else None

    def leader_box(self, g, leader):
        """Random event 'Red Leader': 'Field Staff' or 'roll'."""
        return "roll"

    def strategic(self, g, side, sm):
        """10.2: use sm.rail(uid, hex) / sm.river(...) / sm.sea(...) / sm.gold(hex)."""

    def red_train(self, g, options):
        return g.red_train if g.red_train in options else (options[0] if options else None)

    def activate(self, g, act):
        """One activation: act.move(uid, hex), act.garrison(uid, hex), then act.attack(...)."""

    def loss(self, g, choices):
        """a/d result: which of the equal largest units is disordered."""
        return choices[0]

    def retreat(self, g, uid, ends):
        """11.6: pick an end hex from {hex: (path, extra disorders, dies)}; None = eliminated."""
        if not ends:
            return None
        nets = None
        best = sorted(ends.items(), key=lambda kv: (kv[1][2], kv[1][1], not g.in_supply(uid, at=kv[0], nets=nets)))
        return best[0][0]

    def advance(self, g, survivors, target):
        """11.8: which attacking units advance into the emptied hex."""
        return []

    def defend_support(self, g, plan):
        """11.3 C: the defender's aircraft and naval flotilla for this combat, or None."""
        return None, None

    def tsar_rally(self, g, options):
        return options[0] if options else None

    def remove_garrisons(self, g, side, garrisons):
        return []

    def reinforce(self, g, uid, hexes):
        return hexes[0] if hexes else None

    def replacements(self, g, side, options, n):
        """14.2: up to n eliminated units to bring back (disordered)."""
        return options[:n]

    def miracle(self, g):
        return True

    def try_peace(self, g):
        return True

    def event_as_leader(self, g):
        """21.4: a Red event that cannot happen becomes a Red leader."""
        return True

    def raid_or_amphib(self, g):
        return "cavalry_raid"

    def end_raid(self, g, uid):
        """20.4: take the marker off a raider that is in normal supply."""
        return True

    def excess(self, g, side, options):
        """9.1, 9.7, 11.6.4: which unit of an over-stacked hex of `side` goes."""
        return options[-1]


# ======================================================================= helpers
def d6(g):
    return g.rng.randint(1, 6)


def note(g, text):
    g.note(text)


@contextmanager
def poles_act(g, on=True):
    """While in it, neutral Poles count as White units: the White player moves them and attacks
    with them (15.1), checks their supply and places their reinforcements."""
    was = g.poles_act
    g.poles_act = was or on
    try:
        yield
    finally:
        g.poles_act = was


def with_inf_cav(g, uid):
    """20.3, 20.12, 20.13: what a train, flotilla or tank has to end with."""
    return any(g.side(o) == g.side(uid) and g.is_type(o, "infantry", "cavalry") for o in g.at[g.loc[uid]])


def active_white_chits(g):
    chits = list(WHITE_CHITS)
    if g.after("B"):
        chits += WHITE_CHITS_B
    if g.withdrawal >= 2 and "AIF" in chits:
        chits.remove("AIF")                                    # 7.6
    if g.poland in ("conquered", "peace") and "Polish" in chits:
        chits.remove("Polish")
    return chits


def group_of(g, chit):
    """7.10: the units a chit activates (Done units excluded)."""
    ids = []
    if chit in FRONT_BOXES:
        for uid in list(g.loc):
            if g.on_map(uid) and g.side(uid) == "Red" and uid not in g.done and g.M.front(g.loc[uid]) == chit:
                if not g.is_type(uid, "garrison"):
                    ids.append(uid)
        return ids
    facs = CHIT_FACTIONS[chit]
    for uid in list(g.loc):
        if not g.on_map(uid) or g.side(uid) != "White" or g.is_type(uid, "garrison"):
            continue
        if g.faction(uid) in facs:
            ids.append(uid)
    # White special units activate with the faction of a unit they are with (20.3, 20.12, 20.13)
    for uid in list(g.loc):
        if g.on_map(uid) and g.U[uid]["side"] == "White" and g.faction(uid) == "" and uid not in g.used:
            if any(o in ids for o in g.at[g.loc[uid]]):
                ids.append(uid)
    return ids


# ======================================================================= one activation
class Activation:
    """A front's or faction's activation: movement step, then combat step (7.10, 10.6, 11)."""

    def __init__(self, g, chit, players, activated_fronts):
        self.g, self.chit, self.players = g, chit, players
        if chit == "Polish":
            g.poles_act = True                                 # 15.1: the White player moves neutral Poles; until end()
        g.fell_back.clear()
        self.units = group_of(g, chit)
        self.side = "Red" if chit in FRONT_BOXES else "White"
        self.moved, self.attacked, self.hit = set(), set(), set()
        self.trail = []                                        # (unit, city it began in or entered this step) (20.5)
        self.combat_started = False
        self.activated_fronts = activated_fronts
        nets = g.supply_nets(self.side)
        self.supplied = {u: g.in_supply(u, nets=nets) for u in self.units}     # 12.3
        for u in self.units:
            if g.is_type(u, "armored_train", "river_flotilla", "tank") and g.U[u]["side"] == "White":
                g.used.add(u)                                  # once a turn (20.3)

    # movement step
    def destinations(self, uid):
        if uid not in self.units or self.combat_started or uid in self.moved:
            return {}
        return self.g.legal_destinations(uid, supplied_at_start=self.supplied[uid])

    def all_destinations(self, uid):
        """9.1: the stacking limits count at the end of the step, so a unit may also go where
        there is room only once units that have not moved yet have left. What is over the limits
        when the step ends is eliminated."""
        if uid not in self.units or self.combat_started or uid in self.moved:
            return {}
        stays = {u for u in self.g.loc if u not in self.units or u in self.moved}
        return self.g.legal_destinations(uid, supplied_at_start=self.supplied[uid], stays=stays)

    def move(self, uid, dest):
        g = self.g
        d = self.destinations(uid)
        if dest not in d:
            d = self.all_destinations(uid)
        if dest not in d:
            return False
        self.trail += [(uid, h) for h in d[dest] if g.M.is_city(h)]
        for h in d[dest][1:-1]:
            if not g.at.get(h):
                g._entered(uid, h)                             # 13.1: empty cities passed are entered
        g.move_unit(uid, dest)
        self.moved.add(uid)
        if self.side == "Red":
            f = g.M.front(dest)
            if f != self.chit and f not in self.activated_fronts:
                g.done.add(uid)                                # 10.9
        g.refresh_control()                                    # 13.1: a Red city is Red again once the last White unit leaves it
        return True

    def _free_garrisons(self, uid):
        g = self.g
        fac = "Red" if self.side == "Red" else g.faction(uid)
        return [x for x in GARRISONS.get(fac, ()) if not g.on_map(x) and g.loc[x] != "gone" and not g.U[x]["no_replace"]]

    def garrison_cities(self, uid):
        """20.5: an active infantry/cavalry unit may leave a garrison "in each city it begins in
        or enters" during the movement step."""
        g = self.g
        if uid not in self.units or self.combat_started or not g.on_map(uid) or not g.is_type(uid, "infantry", "cavalry"):
            return []
        if not self._free_garrisons(uid):
            return []
        out = []
        for h in [g.loc[uid]] + [h for u, h in self.trail if u == uid]:
            if g.M.is_city(h) and h not in out and not any(g.is_type(o, "garrison") for o in g.at.get(h, ())):
                out.append(h)
        return out

    def garrison(self, uid, city):
        g = self.g
        if city not in self.garrison_cities(uid):
            return False
        x = self._free_garrisons(uid)[0]
        g.move_unit(x, city)
        g.dis[x] = False
        return True

    # the markers of White event 5
    def can_raid(self, uid):
        """20.4, 12.9: any one activated, supplied cavalry unit."""
        g = self.g
        return (self.side == "White" and g.markers["cavalry_raid"] and uid in self.units and g.on_map(uid)
                and g.is_type(uid, "cavalry") and uid not in g.raiding and g.in_supply(uid))

    def raid(self, uid):
        g = self.g
        if not self.can_raid(uid):
            return False
        g.raiding.add(uid)
        g.markers["cavalry_raid"] = False
        note(g, f"{uid} goes raiding (20.4)")
        return True

    def landing_limit(self, uid):
        return 2 if self.g.is_type(uid, "cavalry") else 3      # 20.2: manpower of infantry or cavalry

    def landings(self, uid):
        """20.2: where the Amphibious Invasion marker can take a unit: any vacant coastal hex of
        the sea its port is on."""
        g = self.g
        if (self.side != "White" or not g.markers["amphib"] or self.combat_started or uid not in self.units
                or uid in self.moved or not g.on_map(uid) or not g.is_type(uid, "infantry", "cavalry")):
            return []
        sea = g.M.hexes[g.loc[uid]]["port"]
        if (not sea or g.sea[sea] != "White" or (g.winter() and sea in ("White", "Baltic"))
                or g.manpower(uid) > self.landing_limit(uid)):
            return []
        lines = g.supply_lines(uid)
        return [h for h, v in g.M.hexes.items() if sea in v["coast"] and not g.at.get(h) and g.may_enter(uid, h)
                and (not self.supplied[uid] or g.in_supply(uid, at=h, lines=lines))]

    def land(self, who, dest):
        g = self.g
        if not who or len(set(who)) != len(who):
            return False
        if any(dest not in self.landings(u) or g.U[u]["type"] != g.U[who[0]]["type"] or g.loc[u] != g.loc[who[0]] for u in who):
            return False
        if sum(g.manpower(u) for u in who) > self.landing_limit(who[0]) or not g.stacking_ok(dest, "White", who):
            return False
        note(g, f"{'+'.join(who)} land at {dest} (20.2)")
        g.markers["amphib"] = False
        for u in who:
            if g.M.is_city(g.loc[u]):
                self.trail.append((u, g.loc[u]))
            g.move_unit(u, dest)
            self.moved.add(u)
        g.refresh_control()
        return True

    def end_movement(self):
        """End of the movement step: stacking (9.1); trains, flotillas and tanks not with
        infantry or cavalry are eliminated (20.3, 20.12, 20.13)."""
        if self.combat_started:
            return
        self.combat_started = True
        g = self.g
        enforce_stacking(g, self.side, self.players, self.chit if self.chit in FRONT_BOXES else None)
        for u in list(self.units):
            if g.on_map(u) and g.is_type(u, *SPECIAL_MOVERS) and not with_inf_cav(g, u):
                g.eliminate(u)

    # combat step
    def attack(self, attackers, target, air=(None, None), naval=(None, None), dice=None):
        g = self.g
        self.end_movement()
        if any(a not in self.units or a in self.attacked for a in attackers) or target in self.hit:
            return None
        plan = g.combat_plan(attackers, target, air, naval)
        if not g.plan_ok(plan):
            return None
        if air[1] is None and naval[1] is None:
            da, dn = self.players[other(self.side)].defend_support(g, plan)
            if da and g.air_ok(da, plan["defenders"]):
                plan["air"] = (air[0], da)
            if dn and g.naval_ok(dn, target, plan["defenders"]):
                plan["naval"] = (naval[0], dn)
        if ("NLATV" in plan["defenders"] and "WVDG" in attackers and g.loc["WNFBAL"] == "avail"
                and "WNFBAL" not in g.used and not g.winter()):
            plan["naval"] = (None if plan["naval"][0] == "WNFBAL" else plan["naval"][0], "WNFBAL")     # 17.3
        air, naval = plan["air"], plan["naval"]
        a_die, d_die = dice if dice else (d6(g), d6(g))
        r = g.resolve(plan, a_die, d_die)
        note(g, f"{'+'.join(attackers)} attack {target} at {r['column']}: {r['att']}-{r['def']} = {r['diff']:+d}, {r['result']}")
        self.attacked.update(attackers)
        self.hit.add(target)
        for x in (air[0], air[1], naval[0], naval[1]):
            if x:
                g.used.add(x)
        apply_result(g, plan, r["result"], self.players, self)
        return r

    def end(self):
        g = self.g
        self.end_movement()
        enforce_stacking(g, self.side, self.players)           # 9.1: end of each step
        g.fell_back.clear()
        g.poles_act = False


def enforce_stacking(g, side, players, moved_front=None):
    """9.1: over-stacked units at the end of a step are eliminated, the owner choosing. 9.7:
    stacks a lost leader allowed may stay until the movement step of their own front
    (`moved_front`) ends; what is still over then goes by White's choice."""
    for h in list(g.at):
        keep, late = 0, False
        if side == "Red" and g.grace.get(h):
            mp = g.stack_manpower(h, "Red")
            late = g.M.front(h) == moved_front
            keep = 0 if late or mp <= STACK_LIMIT else min(g.grace[h], mp)
            g.grace[h] = keep
        while not g.stacking_ok(h, side, allowed=keep):
            ids = g.excess_units(h, side, keep)
            if not ids:
                break
            u = players["White" if late else side].excess(g, side, ids)
            if u not in ids:
                u = ids[-1]
            note(g, f"{u} over the stacking limit at {h}")
            g.eliminate(u)


def leader_gone(g, box):
    """9.7: his front's big stacks have until the end of its next movement step."""
    for h in g.at:
        if g.M.front(h) == box:
            mp = g.stack_manpower(h, "Red")
            if mp > STACK_LIMIT:
                g.grace[h] = mp


def specials_last(g, units):
    return sorted(units, key=lambda u: g.is_type(u, *SPECIAL_MOVERS))


def binding_ends(g, uid, ends, paid):
    """11.6.2: units "must end their retreat in supply if possible"; trains, flotillas and tanks
    with infantry or cavalry (20.3, 20.12, 20.13). What is left of retreat_ends(). `paid`: the
    stack has taken its extra disorder already."""
    last, gap = g.dis[uid] or g.U[uid]["steps"] == 1, g.leaves_gap(uid)
    lines = None if gap else g.supply_lines(uid)

    def lives(e):
        return not ends[e][2] and not (ends[e][1] and not paid and last)

    def narrow(some, ok):
        return [e for e in some if ok(e)] or some

    left = list(ends)
    if g.is_type(uid, *SPECIAL_MOVERS):
        left = narrow(left, lambda e: lives(e) and any(
            g.side(o) == g.side(uid) and g.is_type(o, "infantry", "cavalry") for o in g.at.get(e, ())))
    left = narrow(left, lambda e: lives(e) and (
        g.supplied_after(uid, [g.loc[uid], e]) if gap else g.in_supply(uid, at=e, lines=lines)))
    return {e: ends[e] for e in left}


def apply_result(g, plan, code, players, act=None):
    """11.5-11.8: apply a CRT result, asking the owners where choices exist."""
    on = (set(act.activated_fronts) | {act.chit}) if act else set()

    def crossed(u, a, b):
        """10.9 for retreats and advances: from an activated front into one that is not."""
        a, b = g.M.front(a), g.M.front(b)
        if g.side(u) == "Red" and a != b and a in on and b not in on:
            g.done.add(u)

    att, dfn = plan["attackers"], [d for d in plan["defenders"]]
    att_side, def_side = plan["side"], other(plan["side"])
    target = plan["target"]
    air_a, air_d = plan["air"]
    letters = code.replace("R", "")

    def single(units, side):
        ch = g.single_loss_choices(units)
        if ch:
            owner = players.get(g.side(ch[0]), Player())
            g.disorder(owner.loss(g, ch))

    if "d" in letters or "D" in letters or (code.endswith("R") and not code.startswith("A")):
        for u in g.stragglers(target, att_side):
            g.eliminate(u)                                     # 11.6.8
    if "a" in letters:
        single(att, att_side)
    if "A" in letters:
        for u in list(att) + ([air_a] if air_a else []):
            if g.on_map(u) or u == air_a:
                if u == air_a:
                    g.eliminate(u)
                else:
                    g.disorder(u)
    if "d" in letters:
        single(dfn, def_side)
    if "D" in letters:
        for u in list(dfn) + ([air_d] if air_d else []):
            if u == air_d:
                g.eliminate(u)
            elif g.on_map(u):
                g.disorder(u)
    # all defenders gone: garrisons in the hex go too (11.5 note)
    if not any(g.on_map(u) for u in dfn):
        for u in list(g.units_at(target)):
            if g.side(u) == def_side and g.is_type(u, "garrison"):
                g.eliminate(u)
    if code.endswith("R"):
        retreating = [u for u in (att if code.startswith("A") else dfn) if g.on_map(u)]
        enemies = dfn if code.startswith("A") else att
        side = att_side if code.startswith("A") else def_side
        if not code.startswith("A"):
            for u in list(g.units_at(target)):
                if g.side(u) == def_side and g.is_type(u, "garrison"):
                    g.eliminate(u)                             # R: garrisons are eliminated
        owner = players.get(side, Player())
        extra_paid = False
        retreating = specials_last(g, retreating)              # they have to end with infantry or cavalry
        for u in retreating:
            if not g.on_map(u) or g.is_type(u, "garrison") or g.ignores_retreat(u, plan):
                continue
            src = g.loc[u]
            ends = binding_ends(g, u, g.retreat_ends(u, src, enemies), extra_paid)
            pick = owner.retreat(g, u, ends)
            if pick is None or pick not in ends:
                g.eliminate(u)
                continue
            path, extra, dies = ends[pick]
            g.move_unit(u, pick)
            g.fell_back.add(u)
            crossed(u, src, pick)
            if extra and not extra_paid:
                # one extra disorder for the retreating stack per EZOC hex (11.6.5)
                for _ in range(extra):
                    g.disorder(u)
                extra_paid = True
            if dies and g.on_map(u):
                g.eliminate(u)
        enforce_stacking(g, side, players)
        for u in retreating:
            if g.on_map(u) and u in g.fell_back and g.is_type(u, *SPECIAL_MOVERS) and not with_inf_cav(g, u):
                g.eliminate(u)
    # advance (11.8) into an emptied hex
    if not any(g.side(u) == def_side for u in g.units_at(target)):
        surv = [u for u in att if g.on_map(u)]
        owner = players.get(att_side, Player())
        go = specials_last(g, owner.advance(g, surv, target))
        for u in go:
            if u in surv and g.advance_ok(u, target, act.supplied[u] if act else None) and g.stacking_ok(target, att_side, [u]):
                src = g.loc[u]
                g.move_unit(u, target)
                crossed(u, src, target)
        for u in go:
            if g.on_map(u) and g.loc[u] == target and g.is_type(u, "armored_train", "tank") and not with_inf_cav(g, u):
                g.eliminate(u)                                 # 20.3, 20.13
    g.refresh_control()


# ======================================================================= phases
def initiative(g):
    """6.1."""
    if g.turn == "1":
        g.initiative = "White"
        return
    while True:
        r = d6(g) + (1 if "Field Staff" in g.leaders else 0)
        w = d6(g)
        if r != w:
            g.initiative = "Red" if r > w else "White"
            return


def random_events(g, players):
    """6.3: non-initiative player first."""
    g.events.clear()
    for side in (other(g.initiative), g.initiative):
        if g.turn in MARCH_APRIL:
            redeploy_flotillas(g, side, players)
        roll = d6(g) + d6(g)
        note(g, f"{side} random event {roll}")
        (red_event if side == "Red" else white_event)(g, roll, players)


def _supplied_inf_cav(g, side, factions=None, raiding_ok=False):
    out = []
    nets = g.supply_nets(side)
    for uid in g.loc:
        if g.on_map(uid) and g.side(uid) == side and g.is_type(uid, "infantry", "cavalry"):
            if factions and g.faction(uid) not in factions:
                continue
            if uid in g.raiding and not raiding_ok:
                continue
            if g.in_supply(uid, nets=nets):
                out.append(uid)
    return out


def _available(g, ids):
    return [u for u in ids if g.loc[u] == "box"]


def place_leader(g, players, forced_box=None):
    pool = [u for u in g.loc if g.U[u]["type"] == "leader" and g.loc[u] == "pool"]
    if not pool:
        return
    lid = g.rng.choice(pool)
    box = forced_box or ("Field Staff" if players["Red"].leader_box(g, lid) == "Field Staff" else FRONT_BOXES[d6(g) - 1])
    old = g.leaders.get(box)
    if old:
        g.move_unit(old, "pool")
    g.leaders[box] = lid
    g.move_unit(lid, box)
    if old:
        leader_gone(g, box)
    note(g, f"Red leader {lid} to {box}")


def red_event(g, roll, players):
    p = players["Red"]

    def cannot(possible):
        """21.4: an event that cannot happen may be taken as a Red leader; True when that settled it."""
        if not g.optional_rules or possible:
            return False
        if any(g.U[u]["type"] == "leader" and g.loc[u] == "pool" for u in g.loc) and p.event_as_leader(g):
            note(g, "the event cannot happen: a Red leader instead (21.4)")
            place_leader(g, players)
        return True

    if roll == 2:
        if cannot(g.initiative == "White" and g.turn != "1"):       # 6.1, 21.4: not on turn 1
            return
        if g.initiative == "White":
            g.initiative = "Red"
    elif roll in (3, 10, 12):
        place_leader(g, players)
    elif roll == 4:
        cands = [h for h, v in g.M.hexes.items() if v["city"] and g.controller(h) == "White" and not g.at.get(h)
                 and not v["krug"] and not v["supply"] and h not in g.zoc("White")]
        free = _available(g, ["RP1", "RP2"])
        if cannot(free and cands):
            return
        h = p.pick(g, "red_partisan_hex", cands)
        if free and h:
            g.move_unit(free[0], h)
            g.dis[free[0]] = False
    elif roll == 5:
        g.events.add("corruption")
    elif roll == 6:
        g.events.add("semenov")
    elif roll == 7:
        free = _available(g, [f"RAT{n}" for n in range(1, 6)])
        hexes = sorted({g.loc[u] for u in _supplied_inf_cav(g, "Red") if g.M.is_rail_hex(g.loc[u])
                        and not any(g.is_type(o, "armored_train") for o in g.at[g.loc[u]])})
        if cannot(free and hexes):
            return
        h = p.pick(g, "red_train_hex", hexes)
        if free and h:
            g.move_unit(free[0], h)
    elif roll == 8:
        cands = [h for h, v in g.M.hexes.items() if v["city"] and g.controller(h) == "Red" and not g.is_red_city(h)
                 and not v["krug"] and v["supply"] not in ("AFSR", "Siberian", "North", "Northwest", "Polish", "Islamic")
                 and v["region"] not in ("Baltic", "Poland")]
        if cannot(cands and g.red_terror_left > 0):
            return
        h = p.pick(g, "red_terror_city", cands)
        if h and g.red_terror_left > 0:
            g.red_terror.add(h)
            g.red_terror_left -= 1
    elif roll == 9:
        if cannot(not g.winter() and _free_flotillas(g, "Red") and _flotilla_hexes(g, "Red")):
            return
        if not g.winter():
            place_flotilla(g, "Red", players)
    elif roll == 11:
        free = _available(g, ["RAIR1", "RAIR2"])
        if cannot(free):
            return
        if free:
            g.move_unit(free[0], "avail")


def _free_flotillas(g, side):
    return _available(g, [f"RRF{n}" for n in (1, 2, 3)] if side == "Red" else [f"WRF{n}" for n in (1, 2, 3)])


def _flotilla_hexes(g, side):
    return sorted({g.loc[u] for u in _supplied_inf_cav(g, side) if g.M.is_river_hex(g.loc[u])
                    and not (side == "Red" and any(g.M.river_link(g.loc[u], n) == "vistula" for n in g.M.neighbours(g.loc[u])))
                    and not any(g.is_type(o, "river_flotilla") for o in g.at[g.loc[u]])})


def place_flotilla(g, side, players):
    free = _free_flotillas(g, side)
    hexes = _flotilla_hexes(g, side)
    h = players[side].pick(g, "flotilla_hex", hexes)
    if free and h:
        g.move_unit(free[0], h)


def redeploy_flotillas(g, side, players):
    """19.2, 20.12: flotillas held over winter come back in March-April."""
    for uid in [u for u in g.loc if g.loc[u] == "winter" and g.U[u]["side"] == side]:
        g.loc[uid] = "box"
        place_flotilla(g, side, players)


def white_event(g, roll, players):
    p = players["White"]
    if roll == 2:
        if g.after("B"):
            g.freikorps = True
            g.refresh_control()                                # 13.6: his cities now count for White
    elif roll == 3:
        cands = [u for u in g.loc if g.on_map(u) and g.side(u) == "Red" and g.is_type(u, "infantry", "cavalry") and not g.dis[u]]
        u = p.pick(g, "typhus", cands)
        if u:
            g.disorder(u)
    elif roll == 4:
        if g.after("B") and g.withdrawal < 2:
            free = _available(g, ["WTANK1", "WTANK2"])
            hexes = sorted({g.loc[u] for u in _supplied_inf_cav(g, "White", ("AIF", "AFSR", "Northwest", "Polish"))
                            if not any(g.is_type(o, "tank") for o in g.at[g.loc[u]])})
            h = p.pick(g, "tank_hex", hexes)
            if free and h:
                g.move_unit(free[0], h)
    elif roll == 5:
        # 20.2, 20.4: a marker that is held, or on a raider, cannot be had twice
        raid, amphib = not g.markers["cavalry_raid"] and not g.raiding, not g.markers["amphib"]
        if raid and amphib:
            raid = p.raid_or_amphib(g) == "cavalry_raid"
        if raid:
            g.markers["cavalry_raid"] = True
            note(g, "the Whites take the Cavalry Raid marker (20.4)")
        elif amphib:
            g.markers["amphib"] = True
            note(g, "the Whites take the Amphibious Invasion marker (20.2)")
    elif roll == 6:
        g.events.add("aif_offensive")
    elif roll == 7:
        free = _available(g, [f"WAT{n}" for n in range(1, 6)])
        hexes = sorted({g.loc[u] for u in _supplied_inf_cav(g, "White", ("AFSR", "Siberian", "Polish", "AIF"))
                        if g.M.is_rail_hex(g.loc[u]) and not any(g.is_type(o, "armored_train") for o in g.at[g.loc[u]])})
        h = p.pick(g, "white_train_hex", hexes)
        if free and h:
            g.move_unit(free[0], h)
    elif roll == 8:
        place_white_partisan(g, players)
    elif roll == 9:
        if not g.winter():
            place_flotilla(g, "White", players)
    elif roll == 10:
        if g.withdrawal < 2:
            free = _available(g, ["WAIR1", "WAIR2", "WAIR3"])
            if free:
                g.move_unit(free[0], "avail")
    elif roll == 11:
        if g.leaders:
            box = g.rng.choice(sorted(g.leaders))
            g.move_unit(g.leaders.pop(box), "pool")
            leader_gone(g, box)
        if g.initiative == "Red":
            g.initiative = "White"
    elif roll == 12:
        if g.after("C"):
            g.wrangel = True


WHITE_PARTISANS = {"WSIBP": ("Siberian", "East"), "WSRP": ("AFSR", "South"), "WBASM": ("Islamic", "Central Asia")}


def place_white_partisan(g, players):
    """20.8."""
    whites = [g.loc[u] for u in g.loc if g.on_map(u) and g.side(u) == "White"]
    rz = g.zoc("Red")
    options = []
    for uid, (fac, front) in WHITE_PARTISANS.items():
        if g.loc[uid] != "box":
            continue
        if not any(g.on_map(u) and g.faction(u) == fac and g.is_type(u, "infantry", "cavalry") for u in g.loc):
            continue
        for h, v in g.M.hexes.items():
            if v["front"] != front or not g.M.is_land(h) or g.at.get(h) or g.is_red_city(h) or v["supply"] or v["krug"]:
                continue
            if h in rz or g.out_of_bounds(h) or v["terrain"] == "desert":
                continue
            if all(g.M.distance(h, w) >= 4 for w in whites):
                options.append((uid, h))
    pick = players["White"].pick(g, "white_partisan", options)
    if pick:
        g.move_unit(pick[0], pick[1])
        g.dis[pick[0]] = False


def makhno_allegiance(g):
    """16.1-16.2: from Turn B on, Makhno joins the side opposite the closest unit (ties:
    White counts as closer)."""
    if not g.after("B") or not g.on_map("MAKHNO"):
        return
    m = g.loc["MAKHNO"]
    dist = {"Red": 99, "White": 99}
    seen = {m: 0}
    frontier = [m]
    d = 0
    while frontier and d < 40 and (dist["Red"] == 99 or dist["White"] == 99):
        d += 1
        nxt = []
        for h in frontier:
            for n in g.M.neighbours(h):
                if n in seen or g.M.water_side(h, n) == "sea":
                    continue
                seen[n] = d
                nxt.append(n)
                for u in g.at.get(n, ()):
                    s = g.side(u)
                    if s in dist and u != "MAKHNO" and dist[s] == 99:
                        dist[s] = d
        frontier = nxt
    new = "Red" if dist["White"] <= dist["Red"] else "White"
    if new != g.makhno_side:
        g.makhno_side = new
        note(g, f"Makhno joins the {new}s")


class StrategicMove:
    """10.2-10.5 for one side's Strategic Movement Step, with the limits of 10.4-10.5."""

    def __init__(self, g, side):
        self.g, self.side = g, side
        self.rail_mp = 0
        self.fac_mp = {"AFSR": 0, "Siberian": 0}
        self.sea_mp = {}
        self.moved = set()
        self.gold_moved = False

    def _rail_ok(self, uid):
        g = self.g
        mp = g.manpower(uid)
        if self.side == "Red":
            return self.rail_mp + mp <= RED_STRAT_LIMIT
        f = g.faction(uid)
        return f in WHITE_STRAT_LIMIT and self.fac_mp[f] + mp <= WHITE_STRAT_LIMIT[f]

    def reach(self, uid, mode):
        """strat_reach with the cities that have room only once others have left (9.1)."""
        g = self.g
        return g.strat_reach(uid, mode, stays={u for u in g.loc if u in self.moved or not g.is_type(u, "infantry", "cavalry")})

    def _go(self, uid, dest, mode):
        g = self.g
        if uid in self.moved or g.side(uid) != self.side or (
                dest not in g.strat_reach(uid, mode) and dest not in self.reach(uid, mode)):
            return False
        mp = g.manpower(uid)
        if mode in ("rail", "river"):
            if not self._rail_ok(uid):
                return False
            if self.side == "Red":
                self.rail_mp += mp
            else:
                self.fac_mp[g.faction(uid)] += mp
        else:
            sea = g.M.hexes[g.loc[uid]]["port"]
            if self.sea_mp.get(sea, 0) + mp > SEA_LIMIT:
                return False
            self.sea_mp[sea] = self.sea_mp.get(sea, 0) + mp
        g.move_unit(uid, dest)
        self.moved.add(uid)
        g.refresh_control()
        return True

    def rail(self, uid, dest):
        return self._go(uid, dest, "rail")

    def river(self, uid, dest):
        return self._go(uid, dest, "river")

    def sea(self, uid, dest):
        return self._go(uid, dest, "sea")

    def gold(self, dest):
        """20.6: only the controlling side, by rail and/or river, from a friendly city."""
        g = self.g
        if self.gold_moved or g.gold["side"] != self.side:
            return False
        saved = g.loc.get("GOLD")
        g.loc["GOLD"] = g.gold["hex"]
        try:
            ok = dest in g.strat_reach("GOLD", "both")
        finally:
            del g.loc["GOLD"]
            if saved is not None:
                g.loc["GOLD"] = saved
        if ok:
            g.gold["hex"] = dest
            self.gold_moved = True
        return ok


def red_train_step(g, players):
    """20.10: anywhere on rail free of enemy units and EZOC, rail-connected to Moscow."""
    if g.turn == "1":
        return
    ez = g.enemy_zoc("Red")
    bad = lambda h: any(g.side(u) == "White" for u in g.at.get(h, ())) or (h in ez and not g.negated(h, "Red"))
    start = "2313"
    if bad(start) or g.controller(start) != "Red":
        return
    seen, q = {start}, [start]
    while q:
        h = q.pop()
        for n in g.M.rail_links(h):
            if n not in seen and not bad(n) and not g.out_of_bounds(n):
                seen.add(n)
                q.append(n)
    choice = players["Red"].red_train(g, sorted(seen))
    if choice in seen:
        g.red_train = choice


# ======================================================================= logistics (12)
def rally_number(g, uid):
    """Rally table: the highest die roll that rallies (0 = cannot, 6 = automatic)."""
    u = g.U[uid]
    side = g.side(uid)
    fac = g.faction(uid)
    if side == "Red":
        rt = g.red_train
        if rt and (g.loc[uid] == rt or g.loc[uid] in g.M.neighbours(rt)):
            if not (g.poland == "war" and g.controller(g.M.by_name("Warsaw")) == "" and g.M.distance(g.loc[uid], "1221") <= 6):
                return 6
        n = 2
    elif fac == "AIF":
        n = 3
    elif fac == "Polish":
        if g.poland == "neutral":
            n = 1
        else:
            n = 2
            reds_in_poland = any(g.on_map(r) and g.side(r) == "Red" and g.M.region(g.loc[r]) == "Poland" for r in g.loc)
            if reds_in_poland and (g.loc[uid] == "1221" or "1221" in g.M.neighbours(g.loc[uid])):
                n = 3
    else:
        n = 1 if g.withdrawal >= 2 else 2
    mod = 0
    if fac == "AFSR" and g.wrangel:
        mod -= 1
    if "semenov" in g.events and fac == "Siberian" and u["type"] in ("infantry", "cavalry"):
        mod += 1
    if "corruption" in g.events and fac in ("AFSR", "Siberian", "North", "Northwest") and u["type"] in ("infantry", "cavalry"):
        mod += 1
    return n - mod      # rallies when die + mod <= n, i.e. die <= n - mod


def logistics(g, players):
    """12.2: White supply and rally, then Red."""
    for side in ("White", "Red"):
        p = players[side]
        if side == "White" and g.nw_purge_due:
            for u in list(g.loc):                              # 18.4
                if g.on_map(u) and g.U[u]["faction"] == "Northwest" and g.M.region(g.loc[u]) == "Baltic":
                    g.move_unit(u, "gone")
            g.nw_purge_due = False
        if side == "White":
            for u in [u for u in g.loc if u in g.raiding]:     # 20.4: "may remove the marker" when in normal supply
                g.raiding.discard(u)
                normal = g.in_supply(u)
                g.raiding.add(u)
                if normal and p.end_raid(g, u):
                    g.raiding.discard(u)
        nets = g.supply_nets(side)
        poles = None
        supplied = {}
        for u in list(g.loc):
            if not g.on_map(u):
                continue
            with poles_act(g, side == "White" and g.U[u]["faction"] == "Polish"):    # 15.1, 15.3: White's while neutral, too
                if g.side(u) != side:
                    continue
                if g.poles_act and g.poland == "neutral":
                    poles = poles or g.supply_lines(u)
                    supplied[u] = g.in_supply(u, lines=poles)
                else:
                    supplied[u] = g.in_supply(u, nets=nets)
        for u, ok in supplied.items():
            if not ok and g.on_map(u):
                g.disorder(u)                                  # 12.9
                note(g, f"{u} out of supply")
        if side == "White" and g.tsar_alive and g.withdrawal < 2:
            opts = [u for u, ok in supplied.items() if ok and g.on_map(u) and g.dis[u]
                    and g.faction(u) in ("AFSR", "Siberian") and g.is_type(u, "infantry")]
            pick = p.tsar_rally(g, opts)
            if pick in opts:
                g.dis[pick] = False
        if side == "White" and g.poland == "war" and not g.vistula_used:             # 15.3
            reds_near = any(g.on_map(r) and g.side(r) == "Red" and g.M.distance(g.loc[r], "1221") <= 3 and g.in_supply(r) for r in g.loc)
            if (reds_near and g.controller("1221") in ("", "White") and not any(g.side(o) == "Red" for o in g.at.get("1221", ()))
                    and p.miracle(g)):
                g.vistula_used = True
                note(g, "the Miracle of the Vistula (15.3)")
                for u in list(g.loc):
                    if g.on_map(u) and g.faction(u) == "Polish" and (g.loc[u] == "1221" or "1221" in g.M.neighbours(g.loc[u])):
                        g.dis[u] = False
                dead = [u for u in g.loc if g.U[u]["faction"] == "Polish" and g.is_type(u, "infantry") and g.loc[u] == "elim"
                        and g.stacking_ok("1221", "White", [u])]
                u = p.pick(g, "miracle_army", dead) if dead else None
                if u:
                    g.move_unit(u, "1221")
                    g.dis[u] = False
                # "one White tank and armored train unit each"
                for what, free, typ, rail in (("miracle_tank", _available(g, ["WTANK1", "WTANK2"]), "tank", False),
                                              ("miracle_train", _available(g, [f"WAT{n}" for n in range(1, 6)]), "armored_train", True)):
                    hexes = sorted({g.loc[u] for u in _supplied_inf_cav(g, "White", ("Polish",)) if g.M.region(g.loc[u]) == "Poland"
                                    and (not rail or g.M.is_rail_hex(g.loc[u])) and not any(g.is_type(o, typ) for o in g.at[g.loc[u]])})
                    h = p.pick(g, what, hexes) if free and hexes else None
                    if h:
                        g.move_unit(free[0], h)
        for u, ok in supplied.items():
            if not g.on_map(u) or not g.dis[u] or g.U[u]["steps"] != 2:
                continue
            if not ok and not g.is_type(u, "partisan"):
                continue
            if u in g.raiding:
                continue
            if d6(g) <= rally_number(g, u):
                g.dis[u] = False
        gars = [u for u in g.loc if g.on_map(u) and (g.side(u) == side or (side == "White" and g.U[u]["faction"] == "Polish"))
                and g.is_type(u, "garrison")
                and g.U[u]["faction"] not in ("Nationalist",)]
        for u in p.remove_garrisons(g, side, gars) or []:
            if u in gars:
                g.move_unit(u, "box")
        if side == "Red" and g.poland == "war" and g.peace_tried != g.turn and p.try_peace(g):
            no_reds_baltic = not any(g.on_map(r) and g.side(r) == "Red" and g.M.region(g.loc[r]) == "Baltic" for r in g.loc)
            no_poles_out = not any(g.on_map(x) and g.faction(x) == "Polish" and g.M.region(g.loc[x]) not in ("Poland", "Baltic")
                                   and g.in_supply(x) for x in g.loc)
            if no_reds_baltic and no_poles_out:
                g.peace_tried = g.turn
                if d6(g) <= 3:
                    make_peace(g, players)
    g.refresh_control()


def make_peace(g, players):
    """15.5."""
    g.poland = "peace"
    for u in list(g.loc):
        if g.U[u]["faction"] == "Polish":
            g.move_unit(u, "gone")
    armies = [u for u in g.loc if g.on_map(u) and g.side(u) == "Red" and g.is_type(u, "infantry", "cavalry")
              and g.U[u]["size"] == "XXXX"]
    west = [u for u in armies if g.M.front(g.loc[u]) in ("West", "Southwest")]
    pick = players["Red"].pick(g, "peace_army", west or armies)
    if pick:
        g.move_unit(pick, "gone")
    note(g, "peace with Poland")


def poland_check(g, players):
    """15.2 when the Polish chit is drawn; 15.4 conquest at the end of a Polish activation."""
    if g.poland != "neutral" or not g.after("B"):
        return
    reds_baltic = [r for r in g.loc if g.on_map(r) and g.side(r) == "Red" and not g.is_type(r, "partisan")
                   and g.M.region(g.loc[r]) == "Baltic"]
    red_baltic_city = any(g.controller(h) == "Red" for h, v in g.M.hexes.items() if v["region"] == "Baltic" and v["city"])
    poland_hexes = [h for h, v in g.M.hexes.items() if v["region"] == "Poland"]
    near = sum(g.manpower(r) for r in g.loc if g.on_map(r) and g.side(r) == "Red" and g.is_type(r, "infantry", "cavalry")
               and min(g.M.distance(g.loc[r], p) for p in poland_hexes) <= 5 and g.in_supply(r))
    if len(reds_baltic) >= 2 or red_baltic_city or near < 4 or (g.withdrawal >= 2 and g.initiative == "White"):
        g.poland = "war"
        note(g, "Poland enters the war")


def poland_conquest(g):
    if g.poland == "war" and g.controller("1221") == "Red":
        g.poland = "conquered"
        for u in list(g.loc):
            if g.U[u]["faction"] == "Polish":
                g.move_unit(u, "gone")
        note(g, "Poland conquered")


# ======================================================================= action phase (7)
def action_phase(g, players):
    side_chits = {}
    red_auto = ["Field Staff"] + [b for b in FRONT_BOXES if b in g.leaders]
    free_fronts = [b for b in FRONT_BOXES if b not in g.leaders]
    red_pick = players["Red"].red_chits(g, free_fronts)
    side_chits["Red"] = red_auto + [f for f in red_pick if f in free_fronts][:2]
    note(g, "Red's chits this turn (7.7): " + ", ".join(side_chits["Red"]))      # "must be revealed to the White player"
    side_chits["White"] = active_white_chits(g)
    ini = g.initiative
    first = players[ini].first_chit(g, ini, side_chits[ini])
    if first not in side_chits[ini]:
        first = side_chits[ini][0]
    chosen = [first]
    if g.optional_rules and g.turn == "1" and ini == "White":     # 21.2: the first two action phases of turn 1
        others = [c for c in side_chits[ini] if c != first]
        if others:
            second = players[ini].first_chit(g, ini, others)
            chosen.append(second if second in others else others[0])
    pool = [c for c in side_chits[ini] if c not in chosen] + side_chits[other(ini)] + ["Logistics"]
    g.rng.shuffle(pool)
    activated = set()
    set_aside = set()
    order = chosen + pool
    for chit in order:
        if g.winner:
            return
        if chit in set_aside:
            continue
        if chit == "Logistics":
            logistics(g, players)
            continue
        if chit == "Field Staff":
            options = [f for f in FRONT_BOXES if f not in activated]
            f = players["Red"].field_staff(g, options)
            if f not in options:
                continue
            set_aside.add(f)
            chit = f
        if chit in FRONT_BOXES:
            if chit in activated:
                continue
            activated.add(chit)
        if chit == "Polish":
            poland_check(g, players)
        act = Activation(g, chit, players, activated)
        players[act.side].activate(g, act)
        act.end()
        if chit == "Polish":
            poland_conquest(g)
        g.refresh_control()
    g.done.clear()                                             # 5.1 V.D
    g.used.clear()


# ======================================================================= strategic turn (5.2)
def victory_check(g, final=False):
    """4.2-4.5 (and 15.4: Red must keep 4 manpower in a conquered Poland)."""
    M = g.M
    cities = [h for h, v in M.hexes.items() if v["city"] and v["region"] not in ("Poland", "Baltic")]
    resources = [h for h, v in M.hexes.items() if v["city"] in ("resource", "red_resource")]
    red_all_cities = all(g.controller(h) == "Red" for h in cities)
    red_all_res = all(g.controller(h) == "Red" for h in resources) and g.poland == "conquered"
    if g.poland == "conquered":
        mp = sum(g.manpower(u) for u in g.loc if g.on_map(u) and g.side(u) == "Red" and M.region(g.loc[u]) == "Poland")
        if mp < 4:
            g.winner = "White"
            return
    if red_all_cities or red_all_res:
        g.winner = "Red"
        return
    moscow = g.controller("2313") == "Red"
    other_res = sum(1 for h in resources if h != "2313" and g.controller(h) == "Red" and g.counts_as_resource(h))
    if not (moscow and other_res >= 2):
        g.winner = "White"
        return
    if final:
        if g.scenario == "1918-19":
            g.winner = "Red" if g.withdrawal >= 2 else "White"
        else:
            g.winner = "White"


def allied_withdrawal(g):
    """18.1-18.5."""
    need = WITHDRAWAL_NUMBER.get(g.turn)
    if not need or g.withdrawal >= 2 or g.resources("White") >= need:
        return
    g.withdrawal += 1
    if g.withdrawal == 1:
        for u in ("AODES", "WCZ1", "WCZ2"):
            g.move_unit(u, "gone")
        note(g, "Minor Allied Withdrawal")
    else:
        for u in list(g.loc):
            t, f, s = g.U[u]["type"], g.U[u]["faction"], g.U[u]["side"]
            if f == "AIF" or (s == "White" and t in ("aircraft", "tank", "naval_flotilla")):
                g.move_unit(u, "gone")
        g.nw_purge_due = True
        note(g, "Major Allied Withdrawal")
        g.take_seas()
        if g.scenario == "1918-19":
            victory_check(g)
            if not g.winner:
                g.winner = "Red"                               # 18.5


def turn_b(g):
    """13.2 and the turn track's Turn B notes."""
    for h, v in g.M.hexes.items():
        if v["west_of_line"] and g.M.is_red_city(h) and not g.at.get(h):
            g.control[h] = "Red"
    for name in ("Reval", "Batum", "Sevastopol"):
        g.control[g.M.by_name(name)] = "White"


def traces(g, h, net, blocked):
    """12.4 for a hex: on a connected rail/river line or one hex from it."""
    if h in net:
        return True
    return any(n in net and n not in blocked and g.M.water_side(h, n) != "sea" for n in g.M.neighbours(h))


def reinforcement_hexes(g, uid):
    """14.1."""
    with poles_act(g, g.U[uid]["faction"] == "Polish"):
        return _reinforcement_hexes(g, uid)


def _reinforcement_hexes(g, uid):
    M = g.M
    u = g.U[uid]
    side = u["side"] if u["faction"] != "Makhno" else g.makhno_side
    fac = u["faction"]
    if u["type"] == "naval_flotilla":
        return ["avail"]
    if u["krug"]:
        cand = [h for h, v in M.hexes.items() if v["krug"] == u["krug"]]
    elif side == "Red":
        blocked = g.supply_blocked("Red")
        net = g.supply_net("Red", blocked, only="2313")        # "that can trace supply to Moscow"
        cand = [h for h, v in M.hexes.items() if v["city"] and g.controller(h) == "Red" and traces(g, h, net, blocked)]
    elif fac == "Polish":                                      # "at Warsaw or any city in Poland in supply to Warsaw"
        blocked = g.supply_blocked("White")
        net = g.supply_net("Polish", blocked)
        cand = [h for h, v in M.hexes.items() if v["region"] == "Poland" and v["city"] and (h == "1221" or traces(g, h, net, blocked))]
    else:
        srcfac = {"AFSR": "AFSR", "North": "North", "Siberian": "Siberian", "Northwest": "Northwest",
                  "Estonia": "Northwest", "Freikorps": "Northwest", "Islamic": "Islamic", "AIF": "AIF"}.get(fac)
        if srcfac is None:
            cand = [h for h, v in M.hexes.items() if v["city"] and g.controller(h) == "White"]
        else:
            net, blocked = g.supply_net(srcfac), g.supply_blocked("White")
            cand = [h for h, v in M.hexes.items() if v["city"] and g.controller(h) == "White" and not g.is_red_city(h)
                    and traces(g, h, net, blocked)]
            if srcfac == "AFSR":
                cand = [h for h in cand if h != "2525"] or [h for h in cand]       # Sevastopol last
    out = []
    for h in cand:
        if any(g.side(o) == other(side) for o in g.at.get(h, ())) or g.controller(h) == other(side):
            continue
        if not g.may_enter(uid, h) or not g.stacking_ok(h, side, [uid]):
            continue
        out.append(h)
    return out


def reinforcements(g, players):
    """14.1: White then Red, the units due this strategic turn; no room: next strategic turn."""
    letters = [t for t in TURNS if not t.isdigit()]
    nxt = letters[letters.index(g.turn) + 1] if letters.index(g.turn) + 1 < len(letters) else None
    for side in ("White", "Red"):
        due = [u for u, (t, h) in g.arrive.items() if t == g.turn and g.loc[u] == "reinf"
               and (g.U[u]["side"] == side or (g.U[u]["side"] == "Neutral" and side == "White"))]
        for uid in due:
            want = g.arrive[uid][1]
            if g.U[uid]["type"] == "naval_flotilla":
                g.move_unit(uid, "avail")
                continue
            with poles_act(g, g.U[uid]["faction"] == "Polish"):
                if want:
                    hexes = [want] if (g.stacking_ok(want, g.side(uid), [uid]) and not any(
                        g.side(o) not in (g.side(uid),) for o in g.at.get(want, ()))) else []
                else:
                    hexes = reinforcement_hexes(g, uid)
                h = players[side].reinforce(g, uid, hexes) if hexes else None
                if h in hexes:
                    g.move_unit(uid, h)
                    g.dis[uid] = False
                elif nxt:
                    g.arrive[uid] = (nxt, want)                # 14.1: next strategic turn


def replacements(g, players):
    """14.2-14.5."""
    for side in ("White", "Red"):
        dead = [u for u in g.loc if g.loc[u] == "elim" and g.U[u]["side"] == side and not g.U[u]["no_replace"]
                and g.is_type(u, "infantry", "cavalry") and g.U[u]["setup"] != "optional"]
        picks = []
        if side == "White":
            for fac in ("AFSR", "Siberian"):
                if g.withdrawal < 2:
                    picks += players[side].replacements(g, side, [u for u in dead if g.faction(u) == fac], 1)
            picks += players[side].replacements(g, side, [u for u in dead if g.faction(u) == "Polish"], 1)
            if g.loc.get("NUKR") == "box" and g.controller("1920") != "Red" and all(g.side(o) == "White" for o in g.at.get("1920", ())):
                g.move_unit("NUKR", "1920")                    # 17.2: it may stand with White units
                note(g, "the Ukrainian garrison is back in Kiev (14.3)")
        else:
            blocked = g.supply_blocked("Red")
            net = g.supply_net("Red", blocked, only="2313")
            ok = lambda h: traces(g, h, net, blocked)
            n = 1 if g.controller("2313") == "Red" else 0
            for h in ("1611", "2315"):
                if g.controller(h) == "Red" and ok(h):
                    n += 1
            others = sum(1 for h in g.M.hexes if g.counts_as_resource(h)
                         and h not in ("2313", "1611", "2315") and g.controller(h) == "Red" and ok(h))
            if g.gold["side"] == "Red" and ok(g.gold["hex"]):
                others += 1
            n += others // 3
            picks = players[side].replacements(g, side, dead, n)
        for uid in picks:
            with poles_act(g, g.U[uid]["faction"] == "Polish"):
                hexes = reinforcement_hexes(g, uid)
                h = players[side].reinforce(g, uid, hexes) if hexes else None
                if h in hexes:
                    g.move_unit(uid, h)
                    g.dis[uid] = True                          # back on the disordered side
    if not g.makhno_replaced and g.loc["MAKHNO"] == "box":      # 14.5: whichever side he died on; the next Makhno phase decides
        cands = [h for h, v in g.M.hexes.items() if g.makhno_distance(h) <= 1 and g.M.is_land(h) and not g.at.get(h)]
        h = players["Red"].pick(g, "makhno_hex", cands)
        if h:
            g.makhno_side = "Red"
            g.move_unit("MAKHNO", h)
            g.dis["MAKHNO"] = True
            g.makhno_replaced = True
            note(g, f"Makhno is back at {h} (14.5)")


def strategic_turn(g, players):
    victory_check(g)
    if g.winner:
        return
    if g.turn == "B":
        turn_b(g)
    allied_withdrawal(g)
    if g.winner:
        return
    reinforcements(g, players)
    if not (g.turn == "A" and g.optional_rules):               # 21.3
        replacements(g, players)
    if SCENARIO_END.get(g.scenario) == g.turn:
        victory_check(g, final=True)


def winter_check(g):
    """19.2: flotillas leave in winter; units on all-lake hexes drown at the thaw."""
    if g.winter():
        for u in list(g.loc):
            if g.on_map(u) and g.is_type(u, "river_flotilla"):
                g.move_unit(u, "winter")
    if g.turn in MARCH_APRIL:
        for u in list(g.loc):
            if g.on_map(u) and g.M.terrain(g.loc[u]) == "lake":
                g.eliminate(u)
    g.refresh_control()


def operational_turn(g, players):
    """5.1."""
    initiative(g)
    random_events(g, players)
    makhno_allegiance(g)
    if g.turn != "1":
        for side in (other(g.initiative), g.initiative):
            sm = StrategicMove(g, side)
            players[side].strategic(g, side, sm)
            enforce_stacking(g, side, players)
        red_train_step(g, players)
    action_phase(g, players)
    if SCENARIO_END.get(g.scenario) == g.turn:
        victory_check(g, final=True)


def play_turn(g, players):
    """Play the current turn on the track, then step to the next one."""
    if g.turn.isdigit():
        operational_turn(g, players)
    else:
        strategic_turn(g, players)
    if not g.winner:
        if g.turn_i + 1 >= len(TURNS):
            victory_check(g, final=True)
        else:
            g.turn_i += 1
            winter_check(g)                                    # the season changes with the turn
            if g.red_train is None and g.turn.isdigit():
                g.red_train = "2313" if g.controller("2313") == "Red" else None   # 20.10: back next turn


def play_game(g, players, max_turns=None):
    n = 0
    while not g.winner and (max_turns is None or n < max_turns):
        play_turn(g, players)
        n += 1
    return g.winner
