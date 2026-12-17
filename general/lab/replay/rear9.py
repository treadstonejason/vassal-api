"""The user's 9th game, turn 5, the German 16A activation: the last German move before the Soviet 11A broke the lone
stack at 2226 (16A12 + 4Pz269), the guard of the railroad into Lithuania. What does a general do there?
   rear9.py <general folder> [tries] [18A|16A]       e.g. python rear9.py ../../../python/general 6 18A
18A: the first German activation of turn 5 (20 units, Manstein still in hand); 16A: the last one (its units are far away);
AxisR: the German reinforcements of turn 5 (in the game they went to 1718 and 1818, at the front).
The folder holds general.dll (Windows) or general.so (Linux, `bash general/build.sh general.so`) and the plans.
Paths are found from this file, so it runs from any folder (cloud session or the user's PC)."""
import builtins, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
GAMES = os.path.join(HERE, "..", "games")
GENERAL = os.path.abspath(sys.argv[1]); TRIES = int(sys.argv[2]) if len(sys.argv) > 2 else 4
CHIT = sys.argv[3] if len(sys.argv) > 3 else "18A"
# cut9.py and turn4.py were written for the desktop folder: send their file names to the repo's copies
_open = builtins.open
def _here(f, *a, **k):
    if isinstance(f, str) and f.startswith("C:/Users/YOU/Desktop/ava ai/general-work/results/"):
        f = os.path.join(GAMES, os.path.basename(f).replace("_user_SOVIET_axis17vp", "_user_soviet_wins_axis17vp"))
    elif f == "./turn4.py":
        f = os.path.join(HERE, "turn4.py")
    return _open(f, *a, **k)
builtins.open = _here
src = _open(os.path.join(HERE, "cut9.py"), encoding="utf8").read().split('name = "game 9"')[0]
src = src.replace("C:/Users/YOU/Desktop/ava ai/unpacked/bridge/AVA-AI-Bridge/python", os.path.join(REPO, "python").replace("\\", "/"))
exec(src)
builtins.open = _open
import ava_general as G

# turn 5 as the log has it: the chits used before this one, those still in the cup, Manstein in hand or played
CASE = {"18A": (["23A"], ["18A", "4PzG", "16A", "Axis Reinforcement", "Supply Check", "8A", "11A", "27A", "Soviet Reinforcement"],
                "Manstein", set()),
        "16A": (["23A", "18A", "4PzG", "Supply Check"], ["16A", "Axis Reinforcement", "8A", "11A", "27A", "Soviet Reinforcement"],
                None, {"11A"}),
        "AxisR": (["23A", "18A", "4PzG", "Supply Check", "16A"], ["Axis Reinforcement", "8A", "11A", "27A", "Soviet Reinforcement"],
                  None, {"11A"})}[CHIT]
NAME = "Axis Reinforcement" if CHIT == "AxisR" else CHIT
LINE = next(i + 1 for i, t in enumerate(LOG) if t.startswith(f"--- chit drawn: {NAME} chit (Axis)") and i > 784)
GUARD = "2226"
W = {s: A.side_weights(s) for s in ("Axis", "Soviet")}
gen = G.GeneralPolicy("Axis", W["Axis"], W["Soviet"], folder=GENERAL, threads=4, plan_time=3.0, fight_time=0.7, say=print)
assert gen.ready, "no general in " + GENERAL
other = A.Policy(W["Soviet"])


def south(v):
    """Axis stacks south-east of the Daugava near the rail into Lithuania (columns 17-24, rows 23-32)."""
    out = {}
    for u in v.units("Axis", "map"):
        c, r = int(u.hex[:2]), int(u.hex[2:])
        if 17 <= c <= 24 and 23 <= r <= 32:
            out.setdefault(u.hex, []).append(u.label)
    return dict(sorted(out.items()))


for k in range(TRIES):
    g, odd = position(LINE, 100 + k)
    g.turn = 5; g.armies = []
    g.used = list(CASE[0]); g.returned = set(CASE[3]); g.seen = set(g.used) | g.returned
    g.held = {"Axis": CASE[2], "Soviet": None}
    g.cup = list(CASE[1]); g.cup_total = 10
    g.attacked_hexes, g.attacked_unit_ids, g.just_retreated = set(), set(), set()
    v = g.view()
    if k == 0:
        print("not placed:", sorted(odd)[:8], "| problems:", g.validate()[:4])
        print(f"before the {CHIT} activation:", GUARD, [u.label for u in v.at(GUARD)], "| south of the Daugava:", south(v))
        print("  the general's view of the rear (what=9):", " | ".join(gen._ask(g, 9)[0])[:600])
    was = {u.id: u.hex for u in v.units("Axis", "map")}
    g.cup.remove(NAME); g.do_chit(NAME, {"Axis": gen, "Soviet": other})
    v = g.view()
    came = sorted(f"{u.label} {u.hex}" for u in v.units("Axis", "map") if u.id not in was)
    print(f"try {k + 1}: plan {(gen.last_plan or {}).get('plan')}; new on the map: {came}; {GUARD}: {[u.label for u in v.at(GUARD)]}; "
          f"south: {south(v)}")
    print("   rear after it (what=9):", " | ".join(gen._ask(g, 9)[0])[:400])
