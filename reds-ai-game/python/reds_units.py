"""
reds_units.py - the Reds! counters.

    from reds_units import Units
    u = Units()                        # reads ../data/reds_units.csv
    u["R1A"]["attack"]                 # 3
    u.at_start()                       # units on the map at the start: {id: hex}
    u.reinforcements("B")              # units that arrive on strategic turn B
    u.values("R1A", disordered=True)   # (manpower, attack, defense) of the back side

Columns are explained in data/README.md. Only the Python standard library is used.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
COMBAT_TYPES = ("infantry", "cavalry", "partisan")
SPECIAL_TYPES = ("armored_train", "river_flotilla", "naval_flotilla", "aircraft", "tank")
TURN_LETTERS = "ABCDEFG"


def _int(v):
    """'' -> None, '3' / '-2' -> int, 'U' / '*' (unlimited / not used) stay text."""
    if v in ("", None):
        return None
    return int(v) if v.lstrip("+-").isdigit() else v


class Units:
    def __init__(self, data_dir=DATA, optional=False):
        self.units = {}
        with open(os.path.join(data_dir, "reds_units.csv"), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["optional"] == "Y" and not optional:
                    continue
                for k in ("manpower", "attack", "defense", "move", "manpower_d", "attack_d", "defense_d",
                          "steps", "leader_stacking"):
                    r[k] = _int(r[k])
                for k in ("no_replace", "ignores_zoc", "optional"):
                    r[k] = r[k] == "Y"
                r["disordered_at_start"] = r["start"] == "disordered"
                self.units[r["id"]] = r

    def __getitem__(self, uid):
        return self.units[uid]

    def __iter__(self):
        return iter(self.units.values())

    def __len__(self):
        return len(self.units)

    def values(self, uid, disordered=False):
        """(manpower, attack, defense) of the face that is up."""
        u = self.units[uid]
        if disordered and u["steps"] == 2:
            return u["manpower_d"], u["attack_d"], u["defense_d"]
        return u["manpower"], u["attack"], u["defense"]

    def at_start(self):
        """{id: hex} for every unit set up on the map at the start (4-digit set-up code)."""
        return {u["id"]: u["setup"] for u in self if u["setup"].isdigit()}

    def reinforcements(self, turn):
        """Units arriving on strategic turn `turn` ('A'..'G'): {id: hex or ''}."""
        out = {}
        for u in self:
            s = u["setup"]
            if s and s[0] == turn and (len(s) == 1 or s[1:].isdigit()):
                out[u["id"]] = s[1:]
        return out

    def holding_box(self, side):
        """Special units, garrisons and partisans that start in the side's holding box."""
        return [u["id"] for u in self if u["side"] == side and u["setup"] == "box"]

    def of(self, **kw):
        """Units whose columns equal the given values, e.g. of(side='Red', type='infantry')."""
        return [u["id"] for u in self if all(u[k] == v for k, v in kw.items())]
