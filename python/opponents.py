"""
opponents.py - Soviet (and Axis) players with a plan of their own, for training and benchmarks.

They are TEST OPPONENTS, not units, rules or options of the game: each is the ordinary AI, moving
under the normal rules, except for one idea a human player has used against it. Training against
them is how the AI learns to expect that idea and answer it (train.py, bench_river.py).

  RiverLinePolicy     the Soviet closes the major river (9.2): the hexes the bridges lead to are
                      held in strength and single units stand one hex back from the bank, where
                      their ZOC forbids every other crossing and nobody can attack them
  SupplyCutterPolicy  (bench_raid.py) the Soviet slips units behind the front to cut the railroad
"""
import ava_engine as E
import ava_leningrad as A
from ava_ai import Policy, river_map


class RiverLinePolicy(Policy):
    """The ordinary policy, but units needed for the river line go to their posts first and stay."""

    def __init__(self, weights=None, bridge_stack=2, from_turn=1):
        super().__init__(weights)
        self.bridge_stack = bridge_stack
        self.from_turn = from_turn

    # ---- what the line still needs
    def _line(self, view, side):
        hm = view.game.hexmap
        rm = river_map(hm)
        bridges, sides = set(), []
        for mine, theirs, bridged in rm.banks(side):
            if bridged:
                bridges.add(mine)
            else:
                sides.append((mine, theirs))
        return hm, rm, bridges, sides

    @staticmethod
    def _closes(hm, hexname):
        """Hexes a unit standing at `hexname` denies to a crossing: its own and its ZOC."""
        return {hexname} | set(hm.land_nb[hexname])

    def activate(self, game, view, hq, units):
        side = hq.side
        view = game.view()
        if view.turn() < self.from_turn:
            return super().activate(game, view, hq, units)
        hm, rm, bridges, sides = self._line(view, side)
        enemy = {p.hex for p in view.units(E.enemy_of(side), "map") if p.hex}
        own = [p for p in view.units(side, "map", kinds=("unit",)) if p.hex]
        ids = {u.id for u in units}
        duty = set()                                  # units that stay where they are
        for b in bridges:
            for p in [p for p in own if p.hex == b][:self.bridge_stack]:
                duty.add(p.id)
        # crossings that stay closed by units not free to move now; then by the fewest of ours
        open_ = {s for s in sides if not (set(s) & enemy)}
        for p in own:
            if p.id in duty or p.id not in ids:
                open_ -= {s for s in open_ if set(s) & self._closes(hm, p.hex)}
        free = [p for p in own if p.id in ids and p.id not in duty]

        def near(s):
            return min((hm.distance(s[1], h) for h in enemy), default=99)
        while True:
            best = None
            for p in free:
                gain = sum(1 for s in open_ if set(s) & self._closes(hm, p.hex))
                if gain and (best is None or gain > best[0]):
                    best = (gain, p)
            if best is None:
                break
            free.remove(best[1])
            duty.add(best[1].id)
            open_ -= {s for s in open_ if set(s) & self._closes(hm, best[1].hex)}
        # now send the rest: bridges first, then one hex back from the crossings still open
        for _ in range(len(free)):
            view = game.view()
            want = []
            for b in bridges:
                n = sum(1 for p in view.at(b) if p.side == side)
                if view.occupant_side(b) != E.enemy_of(side) and n < self.bridge_stack:
                    want.append((10.0 - 4.0 * n - 0.3 * min((hm.distance(b, h) for h in enemy), default=20), b))
            best = None
            for p in free:
                cur = view.by_id.get(p.id)
                if cur is None or not cur.hex:
                    continue
                r = dict(A.View.reachable(view, cur))
                for h, mp in E.reachable_strategic(view, cur).items():
                    r.setdefault(h, mp)
                for v, b in want:
                    if b in r and (best is None or v > best[0]):
                        best = (v, cur, b)
                for h in r:
                    if rm.part.get(h) not in rm.home[side] or h in bridges:
                        continue
                    shut = [s for s in open_ if set(s) & self._closes(hm, h)]
                    if not shut:
                        continue
                    v = sum(2.0 if near(s) <= 4 else 1.0 if near(s) <= 8 else 0.3 for s in shut)
                    if any(n in enemy for n in hm._nb[h]) or any(s[0] == h for s in sides):
                        v *= 0.6                      # on the bank: it can be attacked there
                    if best is None or v > best[0]:
                        best = (v, cur, h)
            if best is None:
                break
            _, cur, h = best
            if h != cur.hex:
                try:
                    game.move(cur, h, "move")
                except Exception:
                    break
            free = [p for p in free if p.id != cur.id]
            duty.add(cur.id)
            open_ -= {s for s in open_ if set(s) & self._closes(hm, h)}
        rest = [u for u in units if u.id not in duty]
        super().activate(game, game.view(), hq, rest)

    def choose_reinforcement_hex(self, game, view, side, hexes, f=None):
        hm, rm, bridges, sides = self._line(view, side)
        short = [b for b in bridges if b in hexes
                 and 0 < self.bridge_stack - len(view.at(b)) and view.stack_room(b, side) > 0]
        if short:
            enemy = [p.hex for p in view.units(E.enemy_of(side), "map") if p.hex]
            return min(short, key=lambda b: (len(view.at(b)), min((hm.distance(b, h) for h in enemy), default=99), b))
        return super().choose_reinforcement_hex(game, view, side, hexes, f)
