"""
reds_game.py - the Reds! rules engine: the game state and the rules that read it.

    from reds_game import Game
    g = Game(seed=1)                    # the set-up of 3.1-3.3, both scenarios
    g.zoc("Red")                        # hexes in Red ZOC (8.1)
    g.in_supply("WCZ1")                 # 12.4-12.8
    g.op_reach("R1A")                   # where 1 Army can move (10.6): {hex: path}
    plan = g.combat_plan(["WAFSR"], "2913")
    g.odds_column(plan), g.resolve(plan, 3, 3)

Like the AVA engine, this file holds the rules and nothing else: what is legal and what a
decision leads to. Which choice to make is left to the caller (player, AI, tests).
Section numbers are the rulebook's (rules/REDS-RULES-2012.pdf); RULES_SPEC.md has them in
short, and "Rulings" there lists where the rulebook leaves room and what this file does.
Only the Python standard library is used.
"""
import random
from collections import defaultdict, deque

from reds_map import RedsMap, side_key
from reds_units import Units

# ------------------------------------------------------------------ turn track (5.0)
TURNS = ["1", "A", "2", "3", "4", "B", "5", "6", "7", "C", "8", "9", "10", "D", "11", "12",
         "13", "E", "14", "15", "16", "F", "17", "18", "19", "G", "20", "21", "22", "23", "24"]
WINTER = {"4", "5", "13", "14", "22", "23"}                 # Nov-Dec and Jan-Feb (19.1)
MARCH_APRIL = {"6", "15", "24"}                             # thaw, flotillas return (19.2, 20.12)
WITHDRAWAL_NUMBER = {"C": 3, "D": 4, "E": 5, "F": 6, "G": 7}   # 18.2
SCENARIO_END = {"1918-19": "E", "1918-21": "24"}            # 4.4, 4.5

# ------------------------------------------------------------------ combat (11.3, CRT)
# Odds columns as an index: 1-3 = -2, 1-2 = -1, 1-1 = 0, 2-1 = 1, 3-1 = 2, 4-1 = 3.
COLUMNS = ["1-3", "1-2", "1-1", "2-1", "3-1", "4-1"]
CRT_ROWS = [(-99, -7), (-6, -4), (-3, -1), (0, 0), (1, 3), (4, 6), (7, 9), (10, 12), (13, 99)]
CRT = [  # rows = differential bands above, columns = COLUMNS
    ["AR", "AR", "AR", "AR", "AR", "a"],
    ["AR", "AR", "AR", "AR", "a", "ad"],
    ["AR", "AR", "AR", "a", "ad", "adR"],
    ["AR", "AR", "a", "ad", "adR", "dR"],
    ["AR", "a", "ad", "adR", "dR", "aDR"],
    ["a", "ad", "adR", "dR", "aDR", "DR"],
    ["ad", "adR", "dR", "aDR", "DR", "DR"],
    ["adR", "dR", "aDR", "DR", "DR", "DR"],
    ["dR", "aDR", "DR", "DR", "DR", "DR"],
]

# ------------------------------------------------------------------ stacking (9)
STACK_LIMIT = 6
STACK_LIMIT_LEADER = 9
NO_STACK_TYPES = ("garrison", "armored_train", "river_flotilla", "naval_flotilla", "aircraft", "tank")
COMBAT_TYPES = ("infantry", "cavalry", "partisan")

# ------------------------------------------------------------------ set-up (3.2)
WHITE_CONTROL_AT_START = ["1403", "1605", "2924", "3212", "3408", "5315", "5320", "5421"]
GOLD_START = "2910"                      # People's Gold in Kazan (counter; strategy notes)
RED_TRAIN_START = "2813"                 # 20.10
RED_VERDUN = "3119"                      # 20.11
FRONT_BOXES = ["North", "West", "Southwest", "South", "East", "Central Asia"]   # dr 1-6
SEAS = ["White", "Baltic", "Black", "Caspian"]

# White factions and their supply sources (12.8); AIF: any White source outside Poland/Baltics
FACTION_SOURCES = {"AFSR": ("AFSR",), "Siberian": ("Siberian",), "North": ("North",),
                   "Islamic": ("Islamic",), "Northwest": ("Northwest",), "Estonia": ("Northwest",),
                   "Freikorps": ("Northwest",), "Polish": ("Polish",),
                   "AIF": ("AFSR", "Siberian", "North", "Islamic"), "Red": ("Red",)}


B_INDEX = TURNS.index("B")


def other(side):
    return "White" if side == "Red" else "Red"


class Game:
    """One game of Reds!. Map and counters are shared; everything that changes is here."""
    M = None
    U = None

    def __init__(self, scenario="1918-21", seed=None, optional_units=False, tsar_roll=None, optional_rules=True):
        if Game.M is None:
            Game.M, Game.U = RedsMap(), Units(optional=True)
        self.rng = random.Random(seed)
        self.scenario = scenario
        self.turn_i = 0
        self.initiative = "White"                           # 6.1: White on turn 1
        # unit state
        self.loc = {}             # id -> hex, or 'box' (holding box / not yet in play), 'avail'
                                  # (air and naval units ready off map), 'pool' (Red leaders),
                                  # a front box (leaders), 'reinf', 'elim', 'gone', 'off'
        self.dis = {}             # id -> disordered
        self.done = set()         # Red units marked Done (10.9)
        self.raiding = set()      # White cavalry under the Cavalry Raid marker (20.4)
        self.used = set()         # air / naval flotillas used this turn
        self.left_baltic = set()  # Northwest units that left the Baltic Republics (10.11)
        self.arrive = {}          # id -> (turn letter, hex or '') for reinforcements
        self.makhno_side = "White"
        # board
        self.control = {}         # city hex (and 5421) -> 'Red' / 'White'; missing = neutral
        self.red_terror = set()   # 20 Random Event 8: cities treated as Red cities
        self.sea = {s: "White" for s in SEAS}                # 3.2, 13.3
        self.gold = {"hex": GOLD_START, "side": "Red"}       # 20.6
        self.red_train = RED_TRAIN_START                     # 20.10 (None while off map)
        self.red_verdun = True                               # 20.11
        self.leaders = {}         # box ('Field Staff' or a front) -> leader id
        self.red_terror_left = 6  # Red Terror markers in the counter mix (2.7)
        self.makhno_replaced = False   # 14.5
        self.vistula_used = False      # 15.3
        self.peace_tried = None        # turn of the last peace attempt (15.5)
        self.nw_purge_due = False      # 18.4: first Logistics after the Major Withdrawal
        self.winner = None             # 'Red' / 'White' once decided
        self.log = []
        # political state
        self.tsar_alive = False
        self.wrangel = False
        self.withdrawal = 0       # 0 none, 1 minor, 2 major (18)
        self.poland = "neutral"   # neutral / war / conquered / peace (15)
        self.freikorps = False    # White event 2 (17.1, 10.11)
        self.events = set()       # this turn: 'aif_offensive', 'corruption', 'semenov'
        self.markers = {"amphib": False, "cavalry_raid": False}   # White event 5, while White holds them (20.2, 20.4)
        self.fell_back = set()    # retreated in the combat step going on (11.6.8)
        self.grace = {}           # hex -> manpower a stack may keep since its front lost its leader (9.7)
        self.poles_act = False    # neutral Poles moving, fighting or supplied by the White player (15.1)
        self.optional_units = optional_units
        self.optional_rules = optional_rules      # 21.1-21.4, all four together
        self._setup(tsar_roll)

    # ------------------------------------------------------------------ set-up (3)
    def _setup(self, tsar_roll):
        for u in self.U:
            uid, s = u["id"], u["setup"]
            if u["optional"] and not self.optional_units:
                self.loc[uid] = "off"
            elif s.isdigit():
                self.loc[uid] = s
            elif s in ("box", "pool"):
                self.loc[uid] = s
            elif s == "start":
                self.loc[uid] = "avail"                  # White Sea flotilla: available (3.1)
            elif s == "optional":
                self.loc[uid] = "reinf"
                self.arrive[uid] = ("", "")
            else:
                self.loc[uid] = "reinf"
                self.arrive[uid] = (s[0], s[1:])
            self.dis[uid] = u["disordered_at_start"]
            if self.optional_rules and u["faction"] == "AFSR" and u["type"] == "infantry" and self.loc[uid].isdigit():
                self.dis[uid] = False                    # 21.1
        self._index()
        roll = tsar_roll if tsar_roll is not None else self.rng.randint(1, 6)
        self.tsar_alive = roll == 1                      # 3.3
        self.tsar_die = roll
        if self.optional_rules:
            self.log.append(f"[1] The fate of the Tsar: rolled {roll}" + (
                " - the Whites have rescued him; he helps them rally (12.12)" if roll == 1 else " - the Reds have executed him"))
            self.log.append("[1] Optional rules 21.1-21.4 are in play")
        # 3.2 city control: White markers; occupied cities go to the occupier; Red markers on
        # every other unoccupied non-Red city in Russia east of the Occupation Line.
        for h, v in self.M.hexes.items():
            if not v["city"] and h != "5421":
                continue
            occ = self.occupant_side(h)
            if occ:
                self.control[h] = occ
            elif h in WHITE_CONTROL_AT_START:
                self.control[h] = "White"
            elif self.M.is_red_city(h) and v["region"] == "Russia" and not v["west_of_line"]:
                self.control[h] = "Red"
            elif v["region"] == "Russia" and not v["west_of_line"] and not v["makhno"]:
                self.control[h] = "Red"

    def _index(self):
        self.at = defaultdict(list)
        for uid, l in self.loc.items():
            if l and l[0].isdigit():
                self.at[l].append(uid)

    def clone(self):
        g = Game.__new__(Game)
        g.__dict__.update(self.__dict__)
        for k in ("loc", "dis", "arrive", "control", "sea", "gold", "leaders", "markers", "grace"):
            setattr(g, k, dict(getattr(self, k)))
        for k in ("done", "raiding", "used", "left_baltic", "red_terror", "events", "fell_back"):
            setattr(g, k, set(getattr(self, k)))
        g.log = list(self.log)
        g.rng = random.Random()
        g.rng.setstate(self.rng.getstate())
        g._index()
        return g

    def note(self, text):
        self.log.append(f"[{self.turn}] {text}")

    def move_unit(self, uid, dest):
        """Put a unit somewhere (a hex or a box) and keep the index right. No rule checks."""
        src = self.loc[uid]
        if src and src[0].isdigit():
            self.at[src].remove(uid)
            if (dest and dest[0].isdigit() and self.U[uid]["faction"] == "Northwest"
                    and self.M.region(src) == "Baltic" and self.M.region(dest) != "Baltic"):
                self.left_baltic.add(uid)                # 10.11
        self.loc[uid] = dest
        if dest and dest[0].isdigit():
            self.at[dest].append(uid)
            self._entered(uid, dest)

    # ------------------------------------------------------------------ turn track
    @property
    def turn(self):
        return TURNS[self.turn_i]

    def after(self, letter):
        """True from strategic turn `letter` on (e.g. after('B'): Turn B has happened)."""
        if letter == "B":
            return self.turn_i >= B_INDEX
        return self.turn_i >= TURNS.index(letter)

    def winter(self):
        return self.turn in WINTER

    # ------------------------------------------------------------------ who is who
    def unit(self, uid):
        return self.U[uid]

    def side(self, uid):
        u = self.U[uid]
        if u["faction"] == "Makhno":
            return self.makhno_side
        if u["faction"] == "Polish" and self.poland == "neutral":
            return "White" if self.poles_act else "Neutral"        # 15.1
        return u["side"]

    def faction(self, uid):
        u = self.U[uid]
        if u["faction"] == "Makhno":
            return "Red" if self.makhno_side == "Red" else "AFSR"      # 16.3
        return u["faction"]

    def on_map(self, uid):
        l = self.loc[uid]
        return bool(l) and l[0].isdigit()

    def units_at(self, h, side=None):
        if side is None:
            return list(self.at.get(h, ()))
        return [u for u in self.at.get(h, ()) if self.side(u) == side]

    def occupant_side(self, h):
        """'Red' / 'White' / 'Neutral' / '' for the units in a hex (Ukrainian garrison with
        White units counts as White, 17.2)."""
        sides = {self.side(u) for u in self.at.get(h, ())}
        if "Red" in sides:
            return "Red"
        if "White" in sides:
            return "White"
        return "Neutral" if sides else ""

    def manpower(self, uid):
        u = self.U[uid]
        return (u["manpower_d"] if self.dis[uid] and u["steps"] == 2 else u["manpower"]) or 0

    def mods(self, uid):
        """(attack, defense) modifiers of the face that is up."""
        u = self.U[uid]
        if self.dis[uid] and u["steps"] == 2:
            return u["attack_d"] or 0, u["defense_d"] or 0
        return u["attack"] or 0, u["defense"] or 0

    def is_type(self, uid, *types):
        return self.U[uid]["type"] in types

    # ------------------------------------------------------------------ control (13)
    def is_red_city(self, h):
        return self.M.is_red_city(h) or h in self.red_terror

    def controller(self, h):
        """'Red' / 'White' / '' (neutral) for a city or 5421; '' for any other hex."""
        return self.control.get(h, "")

    def _entered(self, uid, h):
        """13.1: a city belongs to the last side to enter it (with the exceptions)."""
        v = self.M.hexes[h]
        side = self.side(uid)
        if self.U[uid]["faction"] == "Nationalist":
            return
        if side == "Neutral":
            if self.U[uid]["faction"] == "Polish":
                self.control.pop(h, None)              # Polish-held cities are neutral (13.1)
            return
        if self.U[uid]["faction"] == "Polish" and (v["city"] or h == "5421"):
            if not any(self.U[o]["faction"] != "Polish" and self.side(o) == "White" for o in self.at.get(h, ())):
                self.control.pop(h, None)              # Polish-held cities are neutral (13.1)
            return
        if self.U[uid]["faction"] == "Freikorps" and not self.freikorps:
            return                                     # 13.6: counts for nobody
        if self.U[uid]["faction"] == "Makhno":
            return                                     # Makhno never takes cities over (13.1, 16)
        if v["city"] or h == "5421":
            self.control[h] = side
        if h == self.gold["hex"]:
            self.gold["side"] = side                   # 20.6
        if h == RED_VERDUN and side == "White":
            self.red_verdun = False                    # 20.11
        if h == self.red_train and side == "White":
            self.red_train = None                      # 20.10: back next turn

    def _takes_cities(self, uid):
        """Units whose presence decides who holds a city (13.1, 13.6)."""
        f = self.U[uid]["faction"]
        if f in ("Makhno", "Nationalist", "Polish") or self.side(uid) == "Neutral":
            return False
        return not (f == "Freikorps" and not self.freikorps)

    def refresh_control(self):
        """A city held by one side's units is that side's (the last to enter it); Red cities
        (and Red Terror cities) free of White units revert to Red; Makhno District cities are
        neutral unless occupied by non-Makhno units (13.1)."""
        if Game._cities is None:
            Game._cities = [h for h, v in self.M.hexes.items() if v["city"] or h == "5421"]
        for h in Game._cities:
            self._settle(h)
        self.take_seas()

    def _settle(self, h):
        """refresh_control for one city, by who stands in it now."""
        v = self.M.hexes[h]
        holders = {self.side(u) for u in self.at.get(h, ()) if self._takes_cities(u)}
        if len(holders) == 1:
            self.control[h] = holders.pop()
            return
        occ = [u for u in self.at.get(h, ()) if self.U[u]["faction"] not in ("Makhno", "Nationalist")]
        if self.is_red_city(h) and not any(self.side(u) == "White" for u in occ):
            if v["region"] == "Russia" and (not v["west_of_line"] or self.after("B") or h in self.red_terror):
                self.control[h] = "Red"
        if v["makhno"] and not occ and h not in self.red_terror:
            self.control.pop(h, None)

    def take_seas(self, quiet=False):
        """13.3: at the Major Withdrawal "or any time after", a Red port on it gives Red the
        Baltic, White or Caspian Sea."""
        if self.withdrawal < 2:
            return
        for sea in ("Baltic", "White", "Caspian"):
            if self.sea[sea] != "Red" and any(v["port"] == sea and self.control.get(h) == "Red" for h, v in self.M.hexes.items()):
                self.sea[sea] = "Red"
                if not quiet:
                    self.note(f"the Reds take control of the {sea} Sea (13.3)")

    def counts_as_resource(self, h):
        """3.2; Riga stops counting after peace with Poland (15.5)."""
        return self.M.hexes[h]["city"] in ("resource", "red_resource") and not (h == self.M.by_name("Riga") and self.poland == "peace")

    def resources(self, side):
        """13.5: resource cities plus the Gold that `side` controls (neutral ones count for
        nobody, 13.6)."""
        n = sum(1 for h, s in self.control.items() if s == side and self.counts_as_resource(h))
        if self.gold["side"] == side and self.gold["hex"]:
            n += 1
        return n

    # ------------------------------------------------------------------ territory (3.4, 10.10-10.13)
    def out_of_bounds(self, h):
        """Before Turn B the area west of the Occupation Line and the Transcaucasus are out of
        bounds for movement, supply and ZOC (3.4, 10.13)."""
        if self.turn_i >= B_INDEX:
            return False
        oob = Game._oob
        if oob is None:
            oob = Game._oob = {x for x, v in self.M.hexes.items() if v["west_of_line"] or v["region"] == "Transcaucasus"}
        return h in oob

    def crosses_line(self, a, b):
        return not self.after("B") and self.M.occupation_line(a, b)

    # ------------------------------------------------------------------ stacking (9)
    def stack_manpower(self, h, side):
        return sum(self.manpower(u) for u in self.at.get(h, ())
                   if self.side(u) == side and not self.is_type(u, *NO_STACK_TYPES))

    def stack_limit(self, h, side):
        if side == "Red":
            front = self.M.front(h)
            if front in self.leaders and self._leader_hex_ok(h, front):
                return STACK_LIMIT_LEADER
        return STACK_LIMIT

    def _leader_hex_ok(self, h, front):
        """9.7: a leader lets N hexes of his front stack 9; the hexes already over 6 count."""
        lid = self.leaders[front]
        n = self.U[lid]["leader_stacking"] or 0
        hexes = self.M.hexes
        found = 0
        for x in self.at:
            if found >= n:
                return False
            if hexes[x]["front"] == front and self.stack_manpower(x, "Red") > STACK_LIMIT:
                if x == h:
                    return True
                found += 1
        return found < n

    def stacking_ok(self, h, side, extra=(), allowed=0):
        """Manpower limit (9.1, 9.7), one special unit of each type (9.3), partisans alone
        (9.4), different White factions apart (9.5). `extra` = units about to arrive,
        `allowed` = manpower the stack may keep for now (9.7)."""
        ids = [u for u in self.at.get(h, ()) if self.side(u) == side] + list(extra)
        return self._together_ok(h, side, ids, allowed)

    def stacking_later(self, h, side, uid, stays):
        """9.1: the limits count at the end of the step. May the unit go to h, if all that can
        still leave h (everything not in `stays`) does?"""
        here = [u for u in self.at.get(h, ()) if self.side(u) == side]
        ids = [u for u in here if u in stays]
        return len(ids) < len(here) and self._together_ok(h, side, ids + [uid])

    def excess_units(self, h, side, allowed=0):
        """9: the units one of which has to go from an over-stacked hex."""
        here = [u for u in self.at.get(h, ()) if self.side(u) == side and not self.is_type(u, "garrison")]
        mp = sum(self.manpower(u) for u in here if not self.is_type(u, *NO_STACK_TYPES))
        over = mp > STACK_LIMIT and mp > allowed and mp > self.stack_limit(h, side)
        counts = {u for u in here if side == "White" and self.U[u]["faction"] not in ("AIF", "") and self.is_type(u, *COMBAT_TYPES)}
        mixed = len({self.faction(u) for u in counts}) > 1         # different White factions (9.5)
        partisans = any(self.is_type(u, "partisan") for u in here) and len(here) > 1
        types = [self.U[u]["type"] for u in here]
        out = []
        for u in here:
            special = self.is_type(u, *NO_STACK_TYPES)
            if ((special and types.count(self.U[u]["type"]) > 1) or (over and not special and self.manpower(u) > 0)
                    or (mixed and u in counts) or partisans):
                out.append(u)
        return out or here

    def _together_ok(self, h, side, ids, allowed=0):
        mp = sum(self.manpower(u) for u in ids if not self.is_type(u, *NO_STACK_TYPES))
        if mp > STACK_LIMIT and mp > allowed and mp > self.stack_limit(h, side):
            return False
        types = [self.U[u]["type"] for u in ids if self.is_type(u, *NO_STACK_TYPES)]
        if len(types) != len(set(types)):
            return False
        if any(self.is_type(u, "partisan") for u in ids) and len(ids) > 1:
            return False
        if side == "White":
            fac = {self.faction(u) for u in ids if self.U[u]["faction"] not in ("AIF", "")
                   and self.is_type(u, *COMBAT_TYPES)}
            if len(fac) > 1:
                return False
        return True

    # ------------------------------------------------------------------ ZOC (8)
    def has_zoc(self, uid):
        """8.1-8.2: infantry and cavalry; not raiding cavalry, garrisons, partisans, specials."""
        return self.on_map(uid) and self.is_type(uid, "infantry", "cavalry") and uid not in self.raiding

    def own_zone(self, uid):
        """8.3: the 1st Konarmiia, which no enemy ZOC touches, its supply line's included."""
        u = self.U[uid]
        return bool(u["ignores_zoc"]) and u["faction"] != "Makhno"

    def zoc_against(self, uid):
        """8.3: the enemy ZOC that counts for this unit, moving or retreating: none for the 1st
        Konarmiia and raiders; for Makhno none within the Makhno District."""
        if uid in self.raiding or self.own_zone(uid):
            return set()
        z = self.enemy_zoc(self.side(uid))
        if self.U[uid]["faction"] == "Makhno":
            z = {h for h in z if not self.M.hexes[h]["makhno"]}
        return z

    def zoc_crosses(self, uid, a, b):
        """May the ZOC of a unit in `a` reach `b`? (8.1)"""
        w = self.M.water_side(a, b)
        if w == "sea" or (w == "lake" and not self.winter()):
            return False
        if self.crosses_line(a, b) or self.out_of_bounds(b):
            return False
        va, vb = self.M.hexes[a], self.M.hexes[b]
        if self.poland == "neutral" and self.after("B") and (va["region"] == "Poland") != (vb["region"] == "Poland"):
            return False                                    # border of neutral Poland
        if self.U[uid]["faction"] == "Estonia" and vb["region"] != "Baltic":
            return False                                    # 8.1, 10.11
        return True

    def zoc(self, side):
        """Hexes in the ZOC of `side` ('Red', 'White' or 'Neutral')."""
        out = set()
        for h, ids in self.at.items():
            for uid in ids:
                if self.side(uid) == side and self.has_zoc(uid):
                    for n in self.M.neighbours(h):
                        if self.zoc_crosses(uid, h, n):
                            out.add(n)
        return out

    def enemy_zoc(self, side):
        """Hexes in enemy or neutral ZOC, for `side`."""
        return self.zoc(other(side)) | self.zoc("Neutral")

    def negated(self, h, side):
        """8.4: friendly units negate enemy ZOC (strategic movement, retreat, supply)."""
        return any(self.side(u) == side for u in self.at.get(h, ()))

    # ------------------------------------------------------------------ supply (12)
    def supply_sources(self, faction):
        """12.8. Port sources work whoever controls the sea (12.8 play note); a source held by
        the enemy is no source. After the Major Withdrawal, Batum is none (18.4)."""
        kinds = FACTION_SOURCES.get(faction, ())
        side = "Red" if faction == "Red" else "White"
        out = []
        for h, v in self.M.hexes.items():
            if v["supply"] in kinds:
                if faction == "AIF" and v["region"] in ("Poland", "Baltic"):
                    continue
                if self.withdrawal >= 2 and h == self.M.by_name("Batum"):
                    continue
                if self.control.get(h, side if h == "5421" else "") == other(side):
                    continue
                if self.occupant_side(h) == other(side):
                    continue
                out.append(h)
        return out

    def supply_blocked(self, side, ezoc=None):
        """12.7: the hexes a supply line of `side` may not pass."""
        if ezoc is None:
            ezoc = self.enemy_zoc(side)
        blocked = set()
        for h, ids in self.at.items():
            for u in ids:
                s = self.side(u)
                if s != side:
                    if side == "White" and self.U[u]["id"] == "NUKR" and any(self.side(x) == "White" for x in ids):
                        continue                         # 12.7 exception
                    blocked.add(h)
        for h in ezoc:
            if not self.negated(h, side):
                blocked.add(h)
        for h, s in self.control.items():
            if s == other(side):
                blocked.add(h)
        if Game._makhno_cities is None:
            Game._makhno_cities = [x for x, v in self.M.hexes.items() if v["makhno"] and v["city"]]
        for h in Game._makhno_cities:
            if not self.at.get(h) and not (side == "Red" and h in self.red_terror):
                blocked.add(h)
        if self.turn_i < B_INDEX:
            self.out_of_bounds("0000") if Game._oob is None else None
            blocked |= Game._oob
        return blocked

    def supply_net(self, faction, blocked=None, only=None):
        """Hexes connected to a source of `faction` by at most two segments, one all rail and
        one all river (ports on a friendly sea joining river segments), meeting in a common
        hex (12.5, 12.6). `only`: from this source alone (14.1, 14.4)."""
        side = "Red" if faction == "Red" else "White"
        if blocked is None:
            blocked = self.supply_blocked(side)
        M = self.M
        ports = defaultdict(list)
        for h, v in M.hexes.items():
            if v["port"] and self.sea.get(v["port"]) == side and h not in blocked:
                ports[v["port"]].append(h)

        line = not self.after("B")
        occ = M.occupation_line

        def spread(starts, kind):
            seen = set(starts)
            q = deque(starts)
            while q:
                h = q.popleft()
                nxt = []
                if kind == "rail":
                    nxt = [n for n in M.rail_links(h)]
                else:
                    nxt = [n for n in M.river_links(h)]
                    p = M.hexes[h]["port"]
                    if p and h in ports.get(p, ()):
                        nxt += ports[p]
                for n in nxt:
                    if n not in seen and n not in blocked and not (line and occ(h, n)):
                        seen.add(n)
                        q.append(n)
            return seen

        src = [h for h in self.supply_sources(faction) if h not in blocked and (only is None or h == only)]
        rail1 = spread(src, "rail")
        river1 = spread(src, "river")
        rail2 = spread([h for h in river1 if M.is_rail_hex(h)], "rail")
        river2 = spread([h for h in rail1 if M.is_river_hex(h) or M.hexes[h]["port"]], "river")
        return rail1 | river1 | rail2 | river2

    def supply_faction(self, uid):
        """Whose sources a unit uses. White special units use the faction of a White
        infantry/cavalry unit with them, else any White source (AIF list)."""
        f = self.faction(uid)
        if self.U[uid]["side"] == "White" and f in ("", None):
            for o in self.at.get(self.loc[uid], ()):
                if self.side(o) == "White" and self.is_type(o, "infantry", "cavalry"):
                    return self.faction(o)
            return "AIF"
        if f == "Makhno":
            return "Red" if self.makhno_side == "Red" else "AFSR"
        return f

    def supply_lines(self, uid, nets=None):
        """(network, blocked hexes) of the unit's supply lines; from `nets` (supply_nets) if given."""
        own, fac = self.own_zone(uid), self.supply_faction(uid)
        if nets is not None and ("own zone" if own else fac) in nets:
            return nets["own zone" if own else fac]
        blocked = self.supply_blocked(self.side(uid), set() if own else None)
        return self.supply_net(fac, blocked), blocked

    def leaves_gap(self, uid):
        """Does the hex the unit stands in stop its side's supply lines once it has left (12.7, 13.1)?"""
        h, s, v = self.loc[uid], self.side(uid), self.M.hexes[self.loc[uid]]
        mates = any(o != uid and self.side(o) == s for o in self.at.get(h, ()))
        if mates:
            return False
        if s == "White" and self.is_red_city(h):
            return True                                   # reverts to the Reds
        if v["makhno"] and v["city"] and not (s == "Red" and h in self.red_terror):
            return True                                   # an unoccupied Makhno District city
        return not self.own_zone(uid) and h in self.enemy_zoc(s)

    def supplied_after(self, uid, path):
        """12.3: in supply once the unit has gone along `path`? The ZOC it held off where it
        stood counts again, a city it leaves goes back to whom 13.1 gives it, and the empty
        cities on its way are its side's. The board is put back before this returns."""
        src, to, s = self.loc[uid], path[-1], self.side(uid)
        ez = set() if self.own_zone(uid) else self.enemy_zoc(s)
        known = to in self.at
        at_src, at_to, control, sea = list(self.at[src]), list(self.at.get(to, ())), self.control, self.sea
        self.control, self.sea = dict(control), dict(sea)
        try:
            self.at[src].remove(uid)
            self.loc[uid] = to
            self.at[to].append(uid)
            if self._takes_cities(uid):
                for h in path[1:]:
                    if (h == to or not self.at.get(h)) and (self.M.is_city(h) or h == "5421"):
                        self.control[h] = s
            for h in path:
                if self.M.is_city(h):
                    self._settle(h)
            self.take_seas(quiet=True)
            blocked = self.supply_blocked(s, ez)
            return self.in_supply(uid, at=to, lines=(self.supply_net(self.supply_faction(uid), blocked), blocked))
        finally:
            self.at[src], self.loc[uid], self.control, self.sea = at_src, src, control, sea
            if known:
                self.at[to] = at_to
            else:
                del self.at[to]

    def in_supply(self, uid, at=None, nets=None, lines=None):
        """12.4-12.10 for a unit (optionally as if it stood in hex `at`)."""
        u = self.U[uid]
        h = at or self.loc[uid]
        side = self.side(uid)
        if u["type"] in ("partisan", "garrison") or uid in self.raiding:
            return True                                   # 12.10
        if u["krug"] and self.M.hexes[h]["krug"] == u["krug"]:
            return True                                   # 12.10: Cossacks at home
        if side == "White" and self.withdrawal >= 2 and self.M.region(h) == "Transcaucasus":
            return False                                  # 18.4
        for s in self.M.hexes[h]["coast"]:
            if self.sea.get(s) == side:
                return True                               # 12.6: coast of a friendly sea
        net, blocked = lines or self.supply_lines(uid, nets)
        if h in net:
            return True
        for n in self.M.neighbours(h):
            if n in net and n not in blocked and self.M.water_side(h, n) != "sea" and not self.crosses_line(h, n):
                return True                               # 12.4: one hex to the line
        return False

    def supply_nets(self, side):
        """Precomputed {faction: (net, blocked)} for every faction of a side (speed)."""
        blocked = self.supply_blocked(side)
        facs = ["Red"] if side == "Red" else ["AFSR", "Siberian", "North", "Islamic", "Northwest", "Estonia",
                                             "Freikorps", "Polish", "AIF"]
        nets = {f: (self.supply_net(f, blocked), blocked) for f in facs}
        if side == "Red":                                 # 8.3 "for all purposes": the 1st Konarmiia's own
            free = self.supply_blocked(side, set())
            nets["own zone"] = (self.supply_net("Red", free), free)
        return nets

    # ------------------------------------------------------------------ movement (10)
    def krug_distance(self, krug, h):
        """Hexes from a Cossack home krug, not across all-sea hexsides (10.12)."""
        key = ("krug", krug)
        cache = Game._dist_cache
        if key not in cache:
            start = next(x for x, v in self.M.hexes.items() if v["krug"] == krug)
            cache[key] = self._land_distances([start])
        return cache[key].get(h, 99)

    def makhno_distance(self, h):
        key = ("makhno",)
        cache = Game._dist_cache
        if key not in cache:
            cache[key] = self._land_distances([x for x, v in self.M.hexes.items() if v["makhno"]])
        return cache[key].get(h, 99)

    def _land_distances(self, starts):
        dist = {s: 0 for s in starts}
        q = deque(starts)
        while q:
            h = q.popleft()
            for n in self.M.neighbours(h):
                if n not in dist and self.M.is_land(n) and self.M.water_side(h, n) != "sea":
                    dist[n] = dist[h] + 1
                    q.append(n)
        return dist

    def may_enter(self, uid, h):
        """Everything that forbids a unit to be in hex h, whatever the route: terrain, units
        there, neutral and out-of-bounds areas, Cossack and Makhno ranges (10.10-10.13)."""
        M, u = self.M, self.U[uid]
        v = M.hexes.get(h)
        if v is None:
            return False
        t = v["terrain"]
        if t in ("desert", "sea") or (t == "lake" and not self.winter()):
            return False
        if u["type"] == "tank" and t in ("forest", "swamp"):
            return False                                          # 20.13
        if self.out_of_bounds(h):
            return False
        side, fac = self.side(uid), u["faction"]
        for o in self.at.get(h, ()):
            if o == uid:
                continue
            os_ = self.side(o)
            if os_ != side and os_ != "Neutral":
                return False                                      # enemy units
            if os_ == "Neutral" and not (side == "White" and o == "NUKR"):
                return False                                      # 9.6, 17.1-17.2
            if self.U[o]["faction"] == "Polish" and fac != "Polish":
                return False                                      # 15.1: nobody stacks with Poles
            if self.is_type(o, "partisan") or u["type"] == "partisan":
                return False                                      # 9.4
        reg = v["region"]
        if reg == "Poland":
            if fac != "Polish" and side == "White":
                return False                                      # 10.10
            if side == "Red" and self.poland in ("neutral", "peace"):
                return False
        if fac == "Polish" and self.poland == "neutral" and reg != "Poland":
            if not any(M.region(n) == "Poland" for n in M.neighbours(h)):
                return False                                      # within one hex of Poland
        if reg == "Baltic":
            if fac == "AIF" or uid in self.left_baltic:
                return False                                      # 10.11
        else:
            if fac == "Estonia" or (fac == "Freikorps" and not self.freikorps):
                return False
        if u["krug"] and self.krug_distance(u["krug"], h) > 8:
            return False                                          # 10.12
        if fac == "Makhno" and self.makhno_distance(h) > 2:
            return False                                          # 10.13
        return True

    def move_cost(self, uid, a, b):
        """MP to go from a to b in operational movement, None if the hexside forbids it."""
        w = self.M.water_side(a, b)
        if w == "sea" or (w == "lake" and not self.winter()):
            return None
        if self.crosses_line(a, b):
            return None
        v = self.M.hexes[b]
        if v["city"]:
            return 1
        return {"clear": 1, "forest": 2, "swamp": 2, "mountain": 2, "lake": 1}.get(v["terrain"])

    def op_reach(self, uid, start=None, with_infantry=False):
        """10.6-10.8 and 8.6: {hex: path} of every hex the unit can reach this movement step,
        the start included. Not checked here (the caller checks the end hex): stacking (9),
        ending in supply (10.8) and special units ending with infantry/cavalry."""
        import heapq
        M, u = self.M, self.U[uid]
        s = start or self.loc[uid]
        side = self.side(uid)
        typ = u["type"]
        if typ in ("garrison", "aircraft", "naval_flotilla", "leader"):
            return {s: [s]}
        ezoc = self.zoc_against(uid)
        unlimited = u["move"] == "U"
        budget = 999 if unlimited else (u["move"] or 0)
        began_volga = M.is_volga_hex(s)
        best = {(s, False): 0}
        path = {s: [s]}
        heap = [(0, s, False, [s])]
        while heap:
            c, h, vstop, p = heapq.heappop(heap)
            if best.get((h, vstop), 1e9) < c:
                continue
            if h != s and h in ezoc:
                continue                                          # 8.6: stop on entering EZOC
            for n in M.neighbours(h):
                if typ == "armored_train" and not M.rail_link(h, n):
                    continue
                if typ == "river_flotilla" and not M.river_link(h, n):
                    continue
                if vstop and not M.rail_link(h, n):
                    continue                                      # Volga: must stop (TEC **)
                if h in ezoc and n in ezoc:
                    continue                                      # 8.6: never EZOC to EZOC
                if not self.may_enter(uid, n):
                    continue
                if typ in ("armored_train", "river_flotilla") and not with_infantry and self.controller(n) == other(side) and M.is_city(n):
                    continue                                      # 10.7
                cost = 0 if unlimited else self.move_cost(uid, h, n)
                if cost is None or (unlimited and self.move_cost(uid, h, n) is None):
                    continue
                nc = c + cost
                if nc > budget:
                    continue
                nv = M.is_volga_hex(n) and not began_volga
                if best.get((n, nv), 1e9) <= nc:
                    continue
                best[(n, nv)] = nc
                if n not in path or len(path[n]) > len(p) + 1:
                    path[n] = p + [n]
                heapq.heappush(heap, (nc, n, nv, p + [n]))
        return path

    def legal_destinations(self, uid, supplied_at_start=None, nets=None, stays=None):
        """op_reach filtered by the end-of-move rules: stacking (9), an in-supply unit may not
        end out of supply (10.8), special units end with infantry/cavalry (20.3, 20.12, 20.13).
        `stays` = the units that cannot leave any more this step: with it, the hexes that are
        over the stacking limits only until others leave them are in, too (9.1)."""
        side, src = self.side(uid), self.loc[uid]
        reach = self.op_reach(uid)
        if supplied_at_start is None:
            supplied_at_start = self.in_supply(uid)
        lines = None
        # after the Major Withdrawal a Red port left to itself gives Red its sea, and with it the coast (13.3)
        port = self.M.hexes[src]["port"]
        sea_too = (supplied_at_start and self.withdrawal >= 2 and side == "White" and bool(port)
                   and self.sea[port] == "White" and self.leaves_gap(uid))
        if supplied_at_start:
            lines = self.supply_lines(uid, nets)
            if src in lines[0] and self.leaves_gap(uid):            # the lines without the hex it leaves
                blocked = lines[1] | {src}
                lines = (self.supply_net(self.supply_faction(uid), blocked), blocked)

        def takes_a_city(p):                                        # on its way, which may open a line
            return self._takes_cities(uid) and any(
                (self.M.is_city(x) or x == "5421") and self.control.get(x) != side and not self.at.get(x) for x in p[1:])

        out = {}
        for h, p in reach.items():
            if h != src:
                if not self.stacking_ok(h, side, [uid]) and not (stays is not None and self.stacking_later(h, side, uid, stays)):
                    continue
                if sea_too:
                    if not self.supplied_after(uid, p):
                        continue
                elif supplied_at_start and not self.in_supply(uid, at=h, lines=lines):
                    if not takes_a_city(p) or not self.supplied_after(uid, p):
                        continue
                if self.is_type(uid, "armored_train", "river_flotilla", "tank") and not any(
                        self.side(o) == side and self.is_type(o, "infantry", "cavalry") for o in self.at.get(h, ())):
                    continue
            out[h] = p
        return out

    # strategic movement (10.2-10.5)
    def strat_reach(self, uid, mode="rail", stays=None):
        """Hexes a unit (infantry, cavalry or the Gold) can reach by strategic movement in
        `mode` 'rail', 'river' or 'sea'. Begin and end in a friendly-controlled city; no
        enemy hexes or enemy cities on the way; no unnegated EZOC except at both ends.
        `stays`: as in legal_destinations."""
        M = self.M
        s = self.loc[uid]
        side = self.side(uid) if uid != "GOLD" else self.gold["side"]
        if self.turn == "1":
            return set()                                          # 10.2: none on turn 1
        if uid != "GOLD":
            if not self.is_type(uid, "infantry", "cavalry") or not self.in_supply(uid):
                return set()                                      # 10.2, 12.9
            if uid in self.raiding:
                return set()
        if self.controller(s) != side or not M.is_city(s):
            return set()

        def room(h):
            return self.stacking_ok(h, side, [uid]) or (stays is not None and self.stacking_later(h, side, uid, stays))

        if mode == "river" and self.winter():
            return set()                                          # 19.2
        if mode == "sea":
            p = M.hexes[s]["port"]
            if uid == "WVDG" or not p or self.sea.get(p) != side:
                return set()
            if self.winter() and p in ("White", "Baltic"):
                return set()
            return {h for h, v in M.hexes.items() if v["port"] == p and h != s and self.controller(h) == side
                    and self.may_enter(uid, h) and room(h)}
        ezoc = self.enemy_zoc(side) if uid == "GOLD" else self.zoc_against(uid)    # 8.3, 8.5

        def passable(h):
            if self.controller(h) == other(side):
                return False
            for o in self.at.get(h, ()):
                os_ = self.side(o)
                if os_ == other(side):
                    return False
                if os_ == "Neutral" and not (side == "White" and o == "NUKR"):
                    return False
            v = M.hexes[h]
            if v["makhno"] and v["city"] and not (self.occupant_side(h) == side or (side == "Red" and h in self.red_terror)):
                return False                                      # 10.3
            if self.out_of_bounds(h):
                return False
            return uid == "GOLD" or self.may_enter(uid, h)

        def links(h):
            if mode == "rail":
                return M.rail_links(h)
            if mode == "river":
                return M.river_links(h)
            return M.rail_links(h) + (M.river_links(h) if not self.winter() else [])   # the Gold: both

        out, seen, q = set(), {s}, deque([s])
        while q:
            h = q.popleft()
            for n in links(h):
                if n in seen or not passable(n) or self.crosses_line(h, n):
                    continue
                seen.add(n)
                if M.is_city(n) and self.controller(n) == side and (uid == "GOLD" or room(n)):
                    out.add(n)
                if n in ezoc and not self.negated(n, side):
                    continue                                      # may end there, not pass
                q.append(n)
        return out

    # ------------------------------------------------------------------ combat (11)
    def may_attack(self, uid, target):
        """11.1-11.2, 10.10-10.12, 15.1, 17.1, 20: can this (active) unit attack `target`?"""
        M, u = self.M, self.U[uid]
        h = self.loc[uid]
        if not self.on_map(uid) or target not in M.neighbours(h):
            return False
        if u["type"] in ("garrison", "leader", "aircraft", "naval_flotilla"):
            return False
        w = M.water_side(h, target)
        if w == "sea" or (w == "lake" and not self.winter()) or self.crosses_line(h, target):
            return False
        if M.terrain(target) in ("desert", "sea"):
            return False
        side, fac = self.side(uid), u["faction"]
        defenders = [d for d in self.at.get(target, ()) if self.side(d) != side]
        if not defenders:
            return False
        dsides = {self.side(d) for d in defenders}
        dfacs = {self.U[d]["faction"] for d in defenders}
        if "Nationalist" in dfacs and side == "White" and not (fac == "Freikorps" and self.freikorps and M.region(target) == "Baltic"):
            return False                                          # 17.1
        if side == "Red" and ("Polish" in dfacs and self.poland == "neutral"):
            return False                                          # 15.1
        if side == "Red" and M.region(target) == "Poland" and self.poland in ("neutral", "peace"):
            return False
        if fac == "Polish" and self.poland == "neutral" and not any(M.region(n) == "Poland" for n in M.neighbours(target)) and M.region(target) != "Poland":
            return False
        if fac == "AIF" and "aif_offensive" not in self.events:
            return False                                          # 11.2
        if fac == "Estonia" and M.region(target) != "Baltic":
            return False                                          # 10.11
        if u["krug"] and self.krug_distance(u["krug"], target) > 8:
            return False                                          # 10.12
        if u["type"] == "armored_train" and not M.rail_link(h, target):
            return False                                          # 20.3
        if u["type"] == "river_flotilla" and not M.river_link(h, target):
            return False                                          # 20.12
        if u["type"] == "tank" and M.terrain(target) in ("forest", "swamp"):
            return False
        lone_minor = all(self.is_type(d, "garrison", "partisan") for d in defenders) and len(defenders) == 1
        if (u["type"] == "partisan" and fac != "Makhno") or uid in self.raiding:
            if not lone_minor:
                return False                                      # 11.2, 20.4, 20.8
        if "Neutral" in dsides and "Nationalist" not in dfacs and side == "White":
            return False
        return True

    def stragglers(self, target, att_side):
        """11.6.8: units that came to the hex by a retreat in this combat step; they add
        nothing to its defence."""
        return [d for d in self.at.get(target, ()) if self.side(d) != att_side and d in self.fell_back]

    def defenders(self, target, att_side):
        """All units in the hex take part; a garrison only if alone (11.1)."""
        ids = [d for d in self.at.get(target, ()) if self.side(d) != att_side and d not in self.fell_back]
        non_g = [d for d in ids if not self.is_type(d, "garrison")]
        return non_g if non_g else ids

    def combat_plan(self, attackers, target, air=(None, None), naval=(None, None)):
        """A combat as declared (11.3 A-C): attackers, target hex, and the air units and
        naval flotillas committed by (attacker, defender)."""
        side = self.side(attackers[0])
        return {"attackers": list(attackers), "target": target, "side": side,
                "defenders": self.defenders(target, side),
                "air": air, "naval": naval}

    def plan_ok(self, plan):
        a = plan["attackers"]
        if not a or len({self.side(x) for x in a}) != 1:
            return False
        if any(not self.may_attack(x, plan["target"]) for x in a):
            return False
        if len(a) > 1 and any(self.is_type(x, "partisan") for x in a):
            return False                                          # 11.2: partisans attack alone
        aa, da = plan["air"]
        if aa and not self.air_ok(aa, a):
            return False
        if da and not self.air_ok(da, plan["defenders"]):
            return False
        an, dn = plan["naval"]
        if an and not self.naval_ok(an, plan["target"], a):
            return False
        if dn and not self.naval_ok(dn, plan["target"], plan["defenders"]):
            return False
        return bool(plan["defenders"] or self.stragglers(plan["target"], plan["side"]))

    def _participants(self, plan, attacker):
        ids = list(plan["attackers"] if attacker else plan["defenders"])
        k = 0 if attacker else 1
        for extra in (plan["air"][k], plan["naval"][k]):
            if extra:
                ids.append(extra)
        return ids

    def river_shift(self, plan):
        """11.4: 1L when the defender is on a river and no attacker attacks along it; with
        three river lines meeting in the hex, attackers must come along two of them."""
        t = plan["target"]
        lines = self.M.river_links(t)
        if not lines:
            return 0
        along = {self.loc[a] for a in plan["attackers"] if self.M.river_link(self.loc[a], t)}
        need = 2 if len(lines) >= 3 else 1
        return 0 if len(along) >= need else 1

    def shifts(self, plan):
        """Column shifts left for the defender's hex (TEC, cumulative)."""
        t = plan["target"]
        n = 0
        if self.M.terrain(t) == "mountain":
            n += 1
        if self.M.is_city(t):
            if self.is_red_city(t):
                n += 1 if any(self.side(d) == "Red" for d in plan["defenders"]) else 0
            else:
                n += 1
        n += self.river_shift(plan)
        return n

    @staticmethod
    def odds_index(att, dfn):
        """Manpower ratio, rounded in the defender's favour (11.3 D), as a column index
        (1-1 = 0, 2-1 = 1, 1-2 = -1 ...), before clamping."""
        if dfn <= 0:
            return 9
        if att <= 0:
            return -9
        if att >= dfn:
            return att // dfn - 1
        return -((dfn + att - 1) // att - 1)

    def odds_column(self, plan):
        att = sum(self.manpower(x) for x in self._participants(plan, True))
        dfn = sum(self.manpower(x) for x in self._participants(plan, False))
        i = self.odds_index(att, dfn) - self.shifts(plan)
        return max(-2, min(3, i))

    def strength(self, plan, attacker, die):
        """11.3 F: die x number of units + their modifiers, never below the number of units."""
        ids = self._participants(plan, attacker)
        n = len(ids)
        m = sum(self.mods(x)[0 if attacker else 1] for x in ids)
        return max(n, die * n + m)

    def resolve(self, plan, att_die, def_die):
        """11.3 D-H: the CRT result for these two die rolls."""
        a = self.strength(plan, True, att_die)
        d = self.strength(plan, False, def_die)
        diff = a - d
        row = next(i for i, (lo, hi) in enumerate(CRT_ROWS) if lo <= diff <= hi)
        col = self.odds_column(plan)
        return {"result": CRT[row][col + 2], "column": COLUMNS[col + 2], "att": a, "def": d, "diff": diff}

    # combat results (11.5)
    def disorder(self, uid):
        """Flip a two-step unit, eliminate a disordered or one-step one. Naval flotillas
        never suffer results (20.7). Returns 'flipped' / 'eliminated' / 'immune'."""
        u = self.U[uid]
        if u["type"] == "naval_flotilla":
            return "immune"
        if u["steps"] == 2 and not self.dis[uid]:
            self.dis[uid] = True
            return "flipped"
        self.eliminate(uid)
        return "eliminated"

    def eliminate(self, uid):
        u = self.U[uid]
        self.dis[uid] = False
        self.done.discard(uid)
        self.raiding.discard(uid)
        self.fell_back.discard(uid)
        if u["type"] == "aircraft" and u["side"] == "White" or u["type"] == "armored_train" and u["side"] == "White":
            self.move_unit(uid, "gone")                            # 20.1, 20.3: never return
        elif u["type"] in ("armored_train", "river_flotilla", "aircraft", "partisan", "garrison", "tank"):
            self.move_unit(uid, "box")                             # may come back by event / 20.5
        else:
            self.move_unit(uid, "elim")

    def single_loss_choices(self, units):
        """a / d: the largest-manpower non-garrison unit; the owner picks among equals."""
        cand = [u for u in units if self.on_map(u) and not self.is_type(u, "garrison", "naval_flotilla")]
        if not cand:
            return []
        top = max(self.manpower(u) for u in cand)
        return [u for u in cand if self.manpower(u) == top]

    def retreat_ends(self, uid, from_hex, enemies, enemy_hexes=None):
        """11.6: where a unit could end a two-hex retreat. {end hex: (path, extra disorders,
        dies_there)}: 2 hexes from `from_hex`, 2 or more from every enemy unit in the combat,
        only through hexes it may enter; each unnegated EZOC hex passed costs a disorder;
        ending in one eliminates it."""
        M, side = self.M, self.side(uid)
        ezoc = self.zoc_against(uid)
        if enemy_hexes is None:
            enemy_hexes = {self.loc[e] for e in enemies if self.on_map(e)}
        out = {}
        for a in M.neighbours(from_hex):
            if not self._retreat_step(uid, from_hex, a):
                continue
            for b in M.neighbours(a):
                if b == from_hex or M.distance(b, from_hex) != 2 or not self._retreat_step(uid, a, b):
                    continue
                if any(M.distance(b, e) < 2 for e in enemy_hexes):
                    continue
                cost = 1 if (a in ezoc and not self.negated(a, side)) else 0
                dies = b in ezoc and not self.negated(b, side)
                if b not in out or cost < out[b][1]:
                    out[b] = ([from_hex, a, b], cost, dies)
        return out

    def _retreat_step(self, uid, a, b):
        typ = self.U[uid]["type"]
        if typ == "armored_train" and not self.M.rail_link(a, b):
            return False
        if typ == "river_flotilla" and not self.M.river_link(a, b):
            return False
        if self.move_cost(uid, a, b) is None:
            return False
        return self.may_enter(uid, b)

    def air_ok(self, air, units):
        """20.1: an available aircraft with a supplied, non-partisan, non-raiding Red, AFSR,
        Northwest, Polish or AIF unit in the combat."""
        if not air or self.loc.get(air) != "avail" or air in self.used:
            return False
        side = self.U[air]["side"]
        return any(self.side(u) == side and self.faction(u) in ("Red", "AFSR", "Northwest", "Polish", "AIF")
                   and not self.is_type(u, "partisan") and u not in self.raiding and self.in_supply(u) for u in units)

    def naval_ok(self, flotilla, target, units):
        """20.7: a White flotilla of the target's sea, a White unit in the combat, not on the
        White or Baltic Sea in winter."""
        if not flotilla or self.loc.get(flotilla) != "avail" or flotilla in self.used:
            return False
        sea = self.U[flotilla]["name"].split()[0]
        if self.winter() and sea in ("White", "Baltic"):
            return False
        if sea not in self.M.hexes[target]["coast"]:
            return False
        return any(self.side(u) == "White" for u in units)

    def ignores_retreat(self, uid, plan):
        """11.7, 20.11: Red units with Red Verdun stay unless tanks attack; aircraft ignore
        retreats (20.1)."""
        if self.is_type(uid, "aircraft"):
            return True
        h = self.loc[uid]
        if h == RED_VERDUN and self.red_verdun and self.side(uid) == "Red" and not self.is_type(uid, "garrison"):
            return not any(self.is_type(a, "tank") for a in plan["attackers"])
        return False

    def advance_ok(self, uid, target, supplied=None):
        """11.8: an attacker may advance into the emptied hex (trains along rail, flotillas
        along river; an in-supply unit not out of supply)."""
        h = self.loc[uid]
        if self.at.get(target):
            if any(self.side(o) != self.side(uid) for o in self.at[target]):
                return False
        if self.is_type(uid, "armored_train") and not self.M.rail_link(h, target):
            return False
        if self.is_type(uid, "river_flotilla") and not self.M.river_link(h, target):
            return False
        if not self.may_enter(uid, target):
            return False
        if supplied is None:
            supplied = self.in_supply(uid)
        return not supplied or self.supplied_after(uid, [h, target])      # as the movement step began (12.3)


Game._dist_cache = {}
Game._oob = None
Game._makhno_cities = None
Game._cities = None
