"""
ava_sim.py - fast in-process simulator of the Leningrad scenario.

It reuses ava_engine for every rule (movement, ZOC, command range, supply, combat, retreat,
advance, reinforcement placement, victory points) so a policy trained here is playing the same
rules as the real bot. The only thing that changes is the backend: SimView stands in for the
live VASSAL View, and there is no HTTP, no Swing and no rendering, which is what makes it fast.

The simulator and the live game share every decision: chit selection, the surprise attack,
when Manstein / Zhukov interrupt, where fortresses go, which reinforcements enter and where.
Anything the policy learns here is exactly what it does on the real board.

Not modelled: the optional rules (17.x - Reserve/OKH is out for Leningrad anyway).
"""
import copy
import math
import random
import re

import ava_leningrad as A
import ava_engine as E

DX, DY = 68.6, 78.0            # the module's calibrated grid
ENEMY = E.enemy_of


def build_hexmap(terrain=None):
    """Rebuild the exact module hex grid from the terrain csv (same x/y as VASSAL)."""
    terrain = terrain or A.load_terrain()
    grid = [{"name": h, "x": int(r["x"]), "y": int(r["y"])} for h, r in terrain.items()]
    return A.HexMap(grid, DX, DY, terrain)


class SimView(A.View):
    """The subset of View that ava_engine uses, backed by the simulator's piece list."""

    def __init__(self, game):
        self.game = game
        self.info = {"mySide": None, "gameStarted": True}
        self.me = None
        self.pieces = game.pieces
        self.decks = []
        self.by_id = game.by_id

    def turn(self):
        return self.game.turn

    def major_city_hexes(self):
        return set(self.game.major)      # geography, not control


class SimGame:
    _SHARED = {}

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        shared = SimGame._SHARED
        if not shared:
            shared["terrain"] = A.load_terrain()
            shared["hm"] = build_hexmap(shared["terrain"])
            shared["stats"] = A.load_unit_stats()
            shared["zones"] = A.load_deployment()
            shared["rows"] = list(SimGame._rows())
        self.terrain = shared["terrain"]
        self.hm = shared["hm"]
        self.hexmap = self.hm          # ava_engine reaches this as view.game.hexmap
        self.unit_stats = shared["stats"]
        self.zones = shared["zones"]
        self._rows_cache = shared["rows"]
        self.turn = 1
        self.pieces = []
        self.by_id = {}
        self.control = {}
        self.eliminated = []
        self.log = []
        self._nid = 0
        self.major = sorted(h for h, r in self.terrain.items()
                            if (r.get("terrain") or "") == "major_city"
                            and A._yes(r.get("in_play")))
        self.cup = []
        self._setup()

    # ---------------------------------------------------------------- setup
    def _new_piece(self, row):
        name, side, kind = row["name"], row["side"], row["kind"]
        stats = (self.unit_stats.get((side, name)) or self.unit_stats.get(name))
        if not stats:
            return None
        self._nid += 1
        p = A.Piece(id=f"p{self._nid}", name=name, kind=kind, side=side,
                    hex=row["start"] if row["start"].isdigit() and len(row["start"]) == 4 else None,
                    box=None, flipped=False, stats=stats)
        return p

    def _setup(self):
        on_map, available, track = [], {"Axis": [], "Soviet": []}, {}
        for row in self._rows_cache:
            p = self._new_piece(row)
            if p is None:
                continue
            self.pieces.append(p)
            self.by_id[p.id] = p
            start = row["start"]
            if p.hex:
                on_map.append(p)
            elif "turn track" in start:
                turn_no = int(re.search(r"turn (\d+)\)", start).group(1))
                track.setdefault(turn_no, []).append(p)
            else:
                p.box = A.AVAILABLE_BOX[p.side]
                available[p.side].append(p)
        self.available = available
        self.track = track
        # 4.0 Preparing for Play: a setup phase, in which the SOVIET sets up first and the
        # Axis second (4.0 #2). Each side resolves its own deployment zones before the other
        # side's are resolved, so a policy can later be given the zones of its opponent.
        dep = E.Deployment(self.zones)
        vars = [E.UnitVar(p.id, p.name, p.side, p.kind, p.hex,
                          E.formation_of(p.name, p.side, p.hex, self.zones), p) for p in on_map]
        self.deployment_order = ["Soviet", "Axis"]
        for side in self.deployment_order:
            plan = dep.solve([v for v in vars if v.side == side])
            for v in vars:
                if v.id in plan:
                    v.piece.hex = plan[v.id]
            self.log.append(f"--- setup: {side} deploys (4.0 #2) ---")
        self.control = E.initial_control(self.view())
        # 16.2 the three Leningrad hexes start with a Stand Fast marker
        for h in ("3602", "3603", "3702"):
            self._nid += 1
            sf = A.Piece(id=f"p{self._nid}", name="Sov Stand Fast", kind="standfast",
                         side="Soviet", hex=h, box=None, flipped=False)
            self.pieces.append(sf)
            self.by_id[sf.id] = sf
        # 14.3: the fortress markers of the countermix wait in the Soviet Available box, as on
        # the live module; an eliminated one goes to the Eliminated box and never returns
        for _ in range(E.FORTRESS_MARKERS):
            self._nid += 1
            fm = A.Piece(id=f"p{self._nid}", name="Leningrad Fort", kind="fort", side="Soviet",
                         hex=None, box=A.AVAILABLE_BOX["Soviet"], flipped=False)
            self.pieces.append(fm)
            self.by_id[fm.id] = fm
        # 16.3 capturing a Soviet supply source is worth VPs to the Axis
        self.breakthrough = [h for h in self.hm.pos if self.hm.supply(h) == "soviet"]
        self.just_retreated = set()
        self.zhukov = False
        self.armies = []                    # 18.1: the Soviet army chits made available so far
        # what both players have seen of the chits (7.1 #4): every chit drawn so far, and those
        # an interrupt sent back into this turn's cup
        self.seen, self.returned = set(), set()
        self.held = {"Axis": None, "Soviet": None}
        self.attacked_hexes = set()       # 10.1 per combat segment
        self.attacked_unit_ids = set()    # 10.1 per combat segment
        self.used = []
        self.scenario = "Leningrad"
        self.axis_target = E.vp_target(self.scenario)
        self.vp_start = self.vp_score()["total"]

    def vp_score(self):
        return E.vp_score(self.view(), breakthrough_hexes=self.breakthrough)

    @staticmethod
    def _rows():
        import csv
        import os
        path = os.path.join(A.DATA, "leningrad_units.csv")
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    # ---------------------------------------------------------------- queries
    def view(self):
        v = SimView(self)
        return v

    def alive(self, side=None):
        return [p for p in self.pieces if p.hex and (side is None or p.side == side)]

    def units_of(self, side):
        return [p for p in self.pieces if p.hex and p.side == side
                and p.kind in ("unit", "hq")]

    def hq_of(self, side, code):
        for p in self.pieces:
            if p.hex and p.kind == "hq" and p.side == side and p.code == code:
                return p
        return None

    def set_control(self, hexname, side):
        if hexname in self.control:
            self.control[hexname] = side
        elif hexname in self.major:
            self.control[hexname] = side

    # ---------------------------------------------------------------- movement
    def move(self, piece, dest, why=""):
        src = piece.hex
        if why == "move" and src and src != dest:      # 3.4: cities entered on the way
            far = 2 * (piece.movement or 4)
            todo = [h for h, s in self.control.items() if s != piece.side and h != dest
                    and self.hm.distance(src, h) + self.hm.distance(h, dest) <= far]
            for h in E.cities_passed(self.view(), piece, src, dest, todo) if todo else ():
                self.set_control(h, piece.side)
                self.log.append(f"  {piece.label} passes through {h} and takes it (3.4)")
        piece.hex = dest
        if not self.zhukov and piece.side == "Axis" and dest in E.next_to_leningrad(self.hm):
            self.zhukov = True                         # 18.1: declared as the unit enters
            self.log.append("  Zhukov's Command declared (18.1)")
        self.set_control(dest, piece.side)
        self.log.append(f"{piece.label} {src}->{dest} {why}".strip())

    # ---------------------------------------------------------------- losses
    def remove(self, piece, supply=False):
        if piece.hex is None:                 # already gone: never double-count a loss
            return
        piece.hex = None
        if supply or E.broken_unit_goes_to(piece) == "eliminated":
            piece.box = A.ELIMINATED_BOX
            self.eliminated.append(piece)
        else:
            piece.box = A.AVAILABLE_BOX[piece.side]
            piece.flipped = False         # it comes back at full strength (12.3, user ruling)
            self.available[piece.side].append(piece)

    def validate(self):
        """Every position the sim reaches must be legal under 3.1: max 2 units, one side."""
        problems = []
        by_hex = {}
        for p in self.pieces:
            if p.hex and p.kind in ("unit", "hq"):     # markers do not count for stacking
                by_hex.setdefault(p.hex, []).append(p)
        for h, ps in by_hex.items():
            if h not in self.hm.pos:
                problems.append(f"{h}: off the map")
                continue
            if self.hm.is_water(h):
                problems.append(f"{h}: unit in water")
            if len(ps) > A.STACK_LIMIT:
                problems.append(f"{h}: {len(ps)} units (limit {A.STACK_LIMIT})")
            if len({p.side for p in ps}) > 1:
                problems.append(f"{h}: both sides stacked")
        return problems

    def apply_losses(self, view, units, steps, supply=False):
        """Rule 10.5 default plan: flip a full unit, then eliminate a reduced one. A unit with
        no reduced side is eliminated instead of flipped. Supply eliminations go to the
        Eliminated box and never return (11.1, 12.3)."""
        for how, u in E.step_loss_plan(view, units, steps):
            if how == "flip" and not u.flipped and (not u.stats or u.stats.get("has_reduced_side", True)):
                u.flipped = True
            else:
                how = "eliminate"
                self.remove(u, supply=supply)
            self.log.append(f"  loss {u.label} ({how})")

    def fortress_absorb(self, target, steps):
        """14.2: a fortress can take step losses from a combat result. The defender spends
        them there first, since a marker is worth less than a step of troops."""
        left = steps
        for p in list(self.pieces):
            if left <= 0:
                break
            if p.kind != "fort" or p.hex != target:
                continue
            if p.flipped:
                p.flipped = False        # +2 side down to +1
            else:
                p.hex = None             # 14.3: an eliminated marker never returns
                p.box = A.ELIMINATED_BOX
            left -= 1
            self.log.append(f"  fortress at {target} takes a step")
        return left

    # ---------------------------------------------------------------- combat
    def resolve_attack(self, view, attackers, target, die, ignore_rivers=False):
        # 10.3: units that already retreated this segment do not defend again
        if target in self.attacked_hexes:
            return None
        if any(a.id in self.attacked_unit_ids for a in attackers):
            return None
        combat = E.plan_combat(view, attackers, target, ignore_rivers=ignore_rivers,
                               excluded_from_defense=self.just_retreated)
        if combat.cancelled or not combat.defenders:
            return None
        result, def_steps, def_retreat = E.resolve_combat(combat, die)
        self.log.append(f"  combat {target}: {combat.attack_total:g} vs {combat.defense_total} "
                        f"on {combat.column_name} -> {result}"
                        + (" (rivers ignored)" if ignore_rivers else ""))
        defenders = [d for d in combat.defenders if d.hex]
        if def_steps:
            left = self.fortress_absorb(target, def_steps)
            if left:
                self.apply_losses(view, defenders, left)
        if def_retreat:
            for d in list(defenders):
                if not d.hex:
                    continue
                rp = E.retreat_plan(view, d, def_retreat)
                if rp["step_losses"]:
                    self.apply_losses(view, [d], rp["step_losses"])
                if rp["eliminated"] or not d.hex:
                    self.remove(d)
                    self.log.append(f"  retreat {d.label} destroyed")
                else:
                    for h in rp["path"][:-1]:          # 3.4: every city entered on the way
                        self.set_control(h, d.side)
                    self.move(d, rp["path"][-1], "retreat")
                    self.just_retreated.add(d.id)
        aloss = E.attacker_losses(result)
        if aloss:
            self.apply_losses(view, [a for a in attackers if a.hex], aloss)
        self.attacked_hexes.add(target)
        self.attacked_unit_ids.update(a.id for a in attackers)
        return combat

    # ---------------------------------------------------------------- phases
    def selectable_pool(self, side):
        """The chits this side may put in the cup this turn (6.2), before any policy picks."""
        if side == "Soviet":
            # 18.1 / turn track: "Soviet Army x1" on turns 4, 5, 6 and 7 - one more army chit
            # of the Soviet player's choice each of those turns (cumulative)
            armies = list(self.armies)
            while len(armies) < E.armies_available(self.turn):
                left = [c for c in E.ARMY_CHOICE if c not in armies]
                on_map = [c for c in left if self.hq_of("Soviet", c) is not None]
                armies.append((on_map or left)[0])
            self.armies = armies
        return E.chit_pool(side, self.turn, self.armies)

    def selection(self, side, policies=None):
        row = A.TURN_TRACK[self.turn]
        limit = row["ger"] if side == "Axis" else row["su"]
        pool = self.selectable_pool(side)
        policy = (policies or {}).get(side)
        choose = getattr(policy, "choose_chits", None)
        chosen = choose(self, side, pool, limit) if choose else self.default_chits(pool, limit)
        return list(chosen)[:limit]

    @staticmethod
    def default_chits(pool, limit):
        """Mandatory chit first (6.2), then the rest in the printed order."""
        mandatory = [c for c in pool if c.endswith("Reinforcement")]
        order = mandatory + [c for c in pool if c not in mandatory]
        return order[:limit]

    def begin_turn(self, policies=None):
        # 5.0(5): units sitting on the turn space being entered go to their Available box
        self.track_arrivals = []
        for p in self.track.pop(self.turn, []):
            p.box = A.AVAILABLE_BOX[p.side]
            self.available[p.side].append(p)
            self.track_arrivals.append(p.id)
        self.cup = (self.selection("Axis", policies) + self.selection("Soviet", policies)
                    + ["Supply Check"])
        # 6.3 / 7.3 / 18.1: interrupt chits are held in hand instead of going into the cup
        self.held = {"Axis": None, "Soviet": None}
        if "Manstein" in self.cup:
            self.cup.remove("Manstein")
            self.held["Axis"] = "Manstein"
        if self.zhukov and "Soviet Reinforcement" in self.cup:
            self.cup.remove("Soviet Reinforcement")
            self.held["Soviet"] = "Soviet Reinforcement"
        self.rng.shuffle(self.cup)
        self.cup_total = len(self.cup)
        self.used = []
        self.returned = set()

    def resolve_chit(self, chit, policies):
        self.just_retreated = set()          # a combat segment is one activation
        self.attacked_hexes = set()         # 10.1: one attack per hex per segment
        self.attacked_unit_ids = set()      # 10.1: one attack per unit per segment
        if self.try_interrupt(chit, policies):
            return
        self.do_chit(chit, policies)

    def try_interrupt(self, chit, policies):
        """7.3 Manstein replaces a drawn chit (which returns to the cup) and activates 4PzG.
        18.1 Zhukov's Command lets the Soviet do the same with its held Reinforcements chit,
        and Manstein may not cancel it."""
        owner = self.chit_owner(chit)
        left, total = len(self.cup) + 1, max(1, self.cup_total)
        if self.held.get("Soviet") and policies["Soviet"].wants_interrupt("Soviet", owner, left, total,
                                                                            game=self, chit=chit):
            self.held["Soviet"] = None
            self.cup.insert(self.rng.randint(0, len(self.cup)), chit)   # back into the cup (7.3)
            self.returned.add(chit)
            self.log.append("  Zhukov's Command: Soviet Reinforcements as an interrupt (18.1)")
            self.do_reinforcements("Soviet", policies)
            return True
        if self.held.get("Axis") and E.interrupt_cancellable(chit, self.zhukov) \
                and policies["Axis"].wants_interrupt("Axis", owner, left, total, game=self, chit=chit):
            self.held["Axis"] = None
            self.cup.insert(self.rng.randint(0, len(self.cup)), chit)   # back into the cup (7.3)
            self.returned.add(chit)
            self.log.append("  Manstein interrupt (7.3)")
            self.activate_hq("Axis", E.INTERRUPT_HQ["Manstein"], policies)
            return True
        return False

    @staticmethod
    def chit_owner(chit):
        if chit == "Supply Check":
            return "both"
        if chit.startswith("Axis") or chit in ("4PzG", "16A", "18A", "Manstein", "Guderian"):
            return "Axis"
        return "Soviet"

    def do_chit(self, chit, policies):
        self.used.append(chit)
        self.seen.add(chit)
        if chit == "Supply Check":
            self.do_supply(policies)
            return
        if chit.endswith("Reinforcement"):
            self.do_reinforcements("Axis" if chit.startswith("Axis") else "Soviet", policies)
            return
        side = "Axis" if chit in ("4PzG", "16A", "18A", "Manstein", "Guderian") else "Soviet"
        self.activate_hq(side, E.INTERRUPT_HQ.get(chit, chit), policies)

    def activate_hq(self, side, hq_code, policies):
        # 10.1 counts per combat segment, and every activation has its own (9.1, 10.0): also that
        # of a Manstein held until the cup is empty (7.3), right after another HQ's attacks
        self.just_retreated, self.attacked_hexes, self.attacked_unit_ids = set(), set(), set()
        hq = self.hq_of(side, hq_code)
        if hq is None:
            return
        view = self.view()
        mech_limit = E.MAX_MECH_ACTIVATION if side == "Axis" else None
        active, spare = E.activated_units(view, hq, mech_limit)
        # 13.0: the HQ is a combat unit and moves and fights with its own activation. Without
        # this it sits in its deployment hex while its units walk out of command range and
        # become permanently unactivatable.
        policies[side].activate(self, view, hq, [hq] + list(active))

    def do_supply(self, policies=None):
        # 11.1 #2: the Soviet checks first and its losses are taken before the Axis checks
        for side in ("Soviet", "Axis"):
            view = self.view()
            for u in E.supply_losses(view, side):
                if u.hex:
                    self.apply_losses(view, [u], 1, supply=True)
                    self.log.append(f"  supply loss {u.label} ({side})")
        # 11.2: the Axis may take units off the map; they wait in the Available box at full strength
        wants = getattr((policies or {}).get("Axis"), "withdrawals", None)
        for u in wants(self, self.view()) if wants else []:
            p = self.by_id[u.id]
            p.hex, p.box, p.flipped = None, A.AVAILABLE_BOX["Axis"], False
            self.available["Axis"].append(p)
            self.log.append(f"  withdrawn {p.label} (11.2)")
        # 11.3 / 14.1 / 18.1: during each Supply Check from turn 4 the Soviet builds
        # FORTRESS_STEPS_PER_CHECK["Leningrad"] = 1 step, in a friendly major city with an LOC
        if self.turn >= 4:
            for _ in range(E.FORTRESS_STEPS_PER_CHECK[self.scenario]):
                options = E.fortress_build_options(self.view(), self.scenario)
                if not options:
                    break
                self.build_fortress_step(E.fortress_choice(self.view(), options))
        # 16.2: from turn 6 the Soviet may remove one Stand Fast marker per map per check
        if self.turn >= 6:
            for h in E.stand_fast_hexes(self.view()):
                if E.can_remove_stand_fast(self.view(), h):
                    self.remove_stand_fast(h)
                    break

    def build_fortress_step(self, hexname):
        """14.1 #4/#5: place a marker on its +1 side, or flip a +1 marker to its +2 side."""
        for p in self.pieces:
            if p.kind == "fort" and p.hex == hexname:
                if not p.flipped:
                    p.flipped = True
                    self.log.append(f"  fortress {hexname} -> +2 side")
                return
        p = next((q for q in self.pieces if q.kind == "fort" and not q.hex
                  and q.box == A.AVAILABLE_BOX["Soviet"]), None)
        if p is None:                       # 14.3: no marker left in the countermix
            return
        p.hex, p.box, p.flipped = hexname, None, False
        self.log.append(f"  fortress built at {hexname} (+1 side)")

    def remove_stand_fast(self, hexname):
        for p in self.pieces:
            if p.kind == "standfast" and p.hex == hexname:
                p.hex = None
                self.log.append(f"  Stand Fast marker removed at {hexname} (16.2)")
                return

    def do_reinforcements(self, side, policies):
        arrivals = [i for i in getattr(self, "track_arrivals", []) if self.by_id[i].side == side
                    and self.by_id[i] in self.available[side]]
        due = E.reinforcements_due(self.turn, side) + len(arrivals)    # 18.1: 3PzG on top
        first = list(arrivals)
        if side == "Soviet":
            # an army HQ whose chit is selectable: on the map its chit activates troops
            hq = next((p for p in self.available[side] if p.kind == "hq"
                       and p.code in getattr(self, "armies", [])), None)
            if hq is not None:
                first.append(hq.id)
        self.available[side] = type(policies[side]).reinforcement_order(self.available[side], first)
        n = min(due, len(self.available[side]))
        if n <= 0:
            return
        view = self.view()
        hexes = E.reinforcement_hexes(view, side)
        if not hexes:
            return
        policy = policies[side]
        for _ in range(n):
            if not self.available[side]:
                break
            view = self.view()
            pick = getattr(policy, "choose_reinforcement_hex", None)
            dest = pick(self, view, side, hexes) if pick else None
            if dest is None or view.stack_room(dest, side) <= 0:
                dest = self.rng.choice([h for h in hexes if view.stack_room(h, side) > 0] or hexes)
            p = self.available[side].pop(0)
            p.box = None
            p.hex = dest
            self.set_control(dest, side)
            self.log.append(f"  reinforcement {p.label} -> {dest}")

    # ---------------------------------------------------------------- game
    def play(self, axis_policy, soviet_policy, on_turn=None):
        policies = {"Axis": axis_policy, "Soviet": soviet_policy}
        self.policies = policies
        self.run_surprise_attack(policies)    # 15.1, before turn 1
        self.begin_turn(policies)
        return self.finish(policies, on_turn)

    def finish(self, policies, on_turn=None, stop_before_turn=None):
        """Play on from wherever the game stands - the rest of this turn's cup, its end, and
        every later turn - and return the final score. play() is the surprise attack, turn 1's
        chit selection and then this; a look-ahead calls it on a clone() to see where a plan
        leads. With stop_before_turn=n it stops once turn n is reached, before its chits are
        selected (the position a turn-end evaluation looks at); self.over says whether the
        game ended instead."""
        last = E.last_turn(self.scenario)
        self.over = False
        while True:
            ended = False
            while self.cup:
                chit = self.cup.pop(0)
                self.declare_zhukov()
                self.resolve_chit(chit, policies)
                if self.turn == last and chit == "Supply Check" and "Supply Check" in self.used:
                    ended = True                # 18.1: the game ends after the turn 9 Supply Check
                    break
            if ended:
                break
            if self.held.get("Axis"):         # 7.3: played before the End Phase if unused
                self.held["Axis"] = None
                self.activate_hq("Axis", E.INTERRUPT_HQ["Manstein"], policies)
            if self.held.get("Soviet"):       # Zhukov: the held Reinforcements, like the live game
                self.held["Soviet"] = None
                self.do_reinforcements("Soviet", policies)
            if self.turn >= last:
                break
            self.turn += 1
            if on_turn:
                on_turn(self)
            if stop_before_turn is not None and self.turn >= stop_before_turn:
                return self.vp_score()
            self.begin_turn(policies)
        self.over = True
        return self.vp_score()

    @classmethod
    def from_live(cls, view, control, turn, cup, used=(), held=None, zhukov=False, armies=(),
                  attacked_hexes=(), attacked_unit_ids=(), just_retreated=(), seed=0,
                  seen=(), returned=()):
        """
        A simulator copy of a game in progress on the live module, for the look-ahead.
        `view` is the live board (ava_leningrad.View); the rest is what the sidecar knows:
        city control, the turn, the chit codes still in the cup and those used this turn, the
        held interrupts, Zhukov's Command, the Soviet armies in play and this combat segment's
        attacks (10.1). Piece ids are the live ones, so a plan worked out here can be played
        on the live board unit for unit.
        """
        g = object.__new__(cls)
        shared = cls._SHARED
        if not shared:
            cls(seed=0)                       # loads the map and unit data once
        g.rng = random.Random(seed)
        g.terrain = shared["terrain"]
        g.hm = g.hexmap = shared["hm"]
        g.unit_stats = shared["stats"]
        g.zones = shared["zones"]
        g._rows_cache = shared["rows"]
        g.major = sorted(h for h, r in g.terrain.items()
                         if (r.get("terrain") or "") == "major_city" and A._yes(r.get("in_play")))
        g.turn = int(turn or 1)
        g.pieces, g.by_id, g.eliminated, g.log = [], {}, [], []
        g.available = {"Axis": [], "Soviet": []}
        g.track = {}
        g._nid = 0
        for p in view.pieces:
            if p.kind not in ("unit", "hq", "fort", "standfast"):
                continue
            q = copy.copy(p)
            q.raw = None
            if q.kind in ("unit", "hq") and not q.stats:
                continue
            if q.hex:
                pass
            elif q.kind == "fort" and q.box == A.AVAILABLE_BOX.get("Soviet"):
                pass                          # 14.3: a marker that can still be built
            elif q.kind not in ("unit", "hq"):
                continue                      # other markers count only on the map
            elif q.kind == "fort":
                pass
            elif q.box == A.AVAILABLE_BOX.get(q.side):
                q.flipped = False             # it enters at full strength (12.3, user ruling)
                g.available[q.side].append(q)
            elif q.box == A.ELIMINATED_BOX:
                g.eliminated.append(q)
            elif q.kind in ("unit", "hq") and p.map == A.DISPLAY and (p.raw or {}).get("y") is not None:
                # 5.0(5): a unit waiting on the turn track arrives on its turn
                row = math.floor((float(p.raw["y"]) - A.TURN_MARKER_Y0) / A.TURN_ROW_HEIGHT + 0.5) + 1
                if row > g.turn:
                    g.track.setdefault(row, []).append(q)
                else:
                    continue
            else:
                continue
            g.pieces.append(q)
            g.by_id[q.id] = q
        g.control = dict(control or {})
        g.breakthrough = [h for h in g.hm.pos if g.hm.supply(h) == "soviet"]
        g.cup = list(cup)
        g.used = list(used)
        g.cup_total = max(1, len(g.cup) + len(g.used))
        g.held = {"Axis": None, "Soviet": None}
        g.held.update(held or {})
        g.zhukov = bool(zhukov)
        g.armies = list(armies)
        g.seen = set(seen) | set(used)
        g.returned = set(returned)
        g.track_arrivals = []
        g.just_retreated = set(just_retreated)
        g.attacked_hexes = set(attacked_hexes)
        g.attacked_unit_ids = set(attacked_unit_ids)
        g.deployment_order = ["Soviet", "Axis"]
        g.scenario = "Leningrad"
        g.axis_target = E.vp_target(g.scenario)
        g.vp_start = 0
        g.over = False
        return g

    def clone(self, seed=None):
        """An independent copy of the game as it stands, for a look-ahead to play forward.
        It has its own dice (`seed`), and the chits still in the cup are reshuffled: a player
        cannot know the order of the draws to come, so neither may a plan that is tried out.
        The map, unit data and distance caches are shared - they never change."""
        g = object.__new__(SimGame)
        g.__dict__.update(self.__dict__)
        g.rng = random.Random(seed)
        g.pieces = [copy.copy(p) for p in self.pieces]
        g.by_id = {p.id: p for p in g.pieces}
        m = g.by_id
        g.control = dict(self.control)
        g.eliminated = [m[p.id] for p in self.eliminated]
        g.available = {s: [m[p.id] for p in ps] for s, ps in self.available.items()}
        g.track = {t: [m[p.id] for p in ps] for t, ps in self.track.items()}
        g.cup = list(self.cup)
        g.rng.shuffle(g.cup)
        g.held = dict(self.held)
        g.used = list(self.used)
        g.log = []
        g.just_retreated = set(self.just_retreated)
        g.attacked_hexes = set(self.attacked_hexes)
        g.attacked_unit_ids = set(self.attacked_unit_ids)
        g.seen, g.returned = set(self.seen), set(self.returned)
        for name in ("track_arrivals", "armies"):
            if name in self.__dict__:
                g.__dict__[name] = list(self.__dict__[name])
        return g

    def hide_from(self, side, drawn=None):
        """
        6.1: "Players may not inspect the chits in the cup, nor face down chits held by their
        opponent." In a copy of the game that `side` uses to think ahead, replaces the other
        side's chits in the cup that `side` has not seen by a guess: as many chits, taken from
        those the other player could have selected and has not yet drawn this turn, likelier
        the more units their HQ activates now. Known are the number of chits, the mandatory
        Reinforcements (6.2), the ones drawn, and the ones an interrupt sent back (7.3). The
        guess uses this copy's dice and never looks at the real selection. `drawn` is the chit
        on the table, when the question is what to do about it.
        """
        opp = E.enemy_of(side)

        def known(c):
            return self.chit_owner(c) != opp or c.endswith("Reinforcement") or c in self.returned
        keep = sorted(c for c in self.cup if known(c))
        n = len(self.cup) - len(keep)
        view, units = self.view(), {}

        def weight(c):
            if c not in units:
                hq = self.hq_of(opp, c)
                units[c] = 0.2 if hq is None else 1.0 + len(E.activated_units(view, hq)[0])
            return units[c]

        def pick(codes, k):
            """k of the codes, at random, weighted by the units each HQ would activate."""
            codes, out = list(codes), []
            while codes and len(out) < k:
                c = self.rng.choices(codes, [weight(c) for c in codes])[0]
                codes.remove(c)
                out.append(c)
            return out
        if opp == "Soviet":                 # 18.1: which armies it has chosen is not announced
            shown = [c for c in E.ARMY_CHOICE if c in self.seen or c in self.returned or c == drawn]
            self.armies = shown + pick([c for c in E.ARMY_CHOICE if c not in shown],
                                       E.armies_available(self.turn) - len(shown))
        if n:
            gone = set(self.used) | set(keep) | {drawn, "Manstein", "Guderian"}
            could = [c for c in E.chit_pool(opp, self.turn, self.armies)
                     if c not in gone and not c.endswith("Reinforcement")]
            self.cup = keep + pick(could, n)
            self.rng.shuffle(self.cup)

    def declare_zhukov(self):
        """18.1: Zhukov's Command is declared once an Axis unit is adjacent to Leningrad."""
        if not self.zhukov and E.zhukov_available(self.view()):
            self.zhukov = True
            self.log.append("  Zhukov's Command declared (18.1)")

    def run_surprise_attack(self, policies):
        """15.1: before turn 1 the Axis fights one combat segment - no movement, only units
        of the Panzergruppe formation, rivers ignored. The attacks are the policy's choice."""
        self.log.append("--- surprise attack (15.1) ---")
        self.attacked_hexes, self.attacked_unit_ids = set(), set()
        policies["Axis"].surprise_attacks(
            self, lambda view, att, t: self.resolve_attack(view, att, t, self.rng.randint(1, 6),
                                                           ignore_rivers=True))

    def result(self):
        vp = self.vp_score()
        return vp["total"], E.axis_wins(vp["total"], target=self.axis_target)

