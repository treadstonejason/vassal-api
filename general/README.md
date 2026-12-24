# The German general (C++)

This is the AI that leads the Germans in the game. The game itself uses only the finished file
`python/general/general.dll` and the two files next to it; everything here is its source and the
tools that made them. `python/ava_general.py` carries its orders out. Where the file cannot run (not
Windows, no AVX2), the ordinary AI (`ava_search.py`) plays.

How it decides:

1. `src/soldiers.hpp` - the ordinary AI's way of moving and attacking, rewritten in C++ (the same
   results over 3,000 games, about 250 times as fast).
2. `src/general.hpp` - plans above that: which units form the group for Tallinn, when it leaves, how
   close it stays to Riga and the railroad, how careful the panzers are. For the Soviets:
   counter-attacks on exposed panzers and a garrison. The settings are in plan files.
3. `src/think.hpp` - before each activation, attack, Manstein and reinforcement it tries up to 48
   ideas on copies of the board, plays each on for two turns with other dice, and drops the weaker
   half again and again. It sees only what a player sees: enemy chits and the order of the cup are
   guessed anew for every copy (tested in `test_rules.py`).
   The Germans have their own weights for the opening and the last turns (`X..`, `Z..` dials, `phase`). The Soviet general also tries out which HQ chits to pick (6.2) and where to build (14.1). A second look at single
   units (`refine`: in every copy a few units go somewhere else than the plan says) is built but off
   (`SECOND_LOOK` in `ava_general.py`): it wins nothing.
   What does win (2026-12-24, Germans only): `findDanger` first looks for the Soviet ways to play that would hurt most now, and
   half of the imagined games are played against those; and once the plan is chosen, `polish` tries every unit in other
   places, one at a time with the same dice, and keeps the best change, six times over (`EXPECT_WORST`, `UNIT_LOOK`).
   The rail rear (`rear()` in `general.hpp`, "rear in depth", 2026-12-18): guards that keep Soviet trains (12.1) from cutting
   the German railroad. A guard the Soviets could knock off (out of supply, or open to `Gfrail` to 1) does not count for sure
   (`Gdepth`); where one guard alone changes nothing because there are two or more routes, it shuts them all at once with a
   minimum cut (`railCut`, `Gcut`); the best rear-guard place is always among the reinforcement places the look-ahead tries.
   The Soviets know what knocking off each German stack would open (`findUnlock`, `Cunlock`).
4. `src/judge.hpp` - says how good the position at the end of such a copy is. A small network taught
   in a few minutes from about 80,000 finished games.

Files in `python/general/`: `axis.txt` how it plays (`axis2.txt` ...: other plans it tries), `open_*` the same files for
when the Soviets have left Leningrad empty, `foe*.txt` the kinds of enemy it expects besides
the ordinary AI (optional), `judge.bin` the judge.

After a change in the map data run `python general/update_map.py` first: these programs carry a copy of it.

Build (g++ with C++20): `bash build.sh general.dll tune learn deep`, with `CPU=x86-64-v3` for a file
that runs on every PC since about 2015. On Linux (a cloud session): `bash build.sh match why deep tune general.so`
(no graphics card: `tune` refuses only the `net:` foe; copy `general.so` into `python/general/` and the Python side
uses it, tests included). **Build `general.dll` only on Windows** (MSYS2 mingw-w64, `CPU=x86-64-v3 bash build.sh
general.dll`): a cross-built one from Linux (Ubuntu MinGW) crashed on the PC with heap corruption at the first move
(2026-12-18), although it looked right from outside.
* `rearstat.exe <games> <axis plan> <soviet plan>`: how often the German rail rear hangs on one stack the Soviets can
  knock off at 2 to 1 (the user's 9th game), turn by turn.

* `tune.exe <1 Axis|2 Soviet> <minutes> <out> <start|-> <foes...>`: finds better settings by playing.
  `net:brain.bin` as a foe is the learned Soviet player (see `learner/`) on the graphics card.
* `learn.exe <out> <minutes of games> <minutes of lessons> <axis plan> <foes...>`: teaches a judge.
* `deep.exe <side> <games> <tries> <own plan> [foe plan]`: games with the thinking on
  (`JUDGE=judge.bin`, `EXPECT="foe.txt -"`).
* `gain.exe <side> <look|chits|army|fort|near|think> <positions> <tries> <games> <own plan> <judge> <foes...>`: what a way of
  deciding is worth. It takes positions from games, decides the old and the new way, and plays both to the end with
  the same dice: an answer in minutes, where whole games need hours.
* `look.exe <folder> <second plan> <positions per turn> <tries> <file.pos ...>`: what moving single units is worth, on positions that
  `deep.exe` wrote down (`NOTES=file`); with `START=file.pos FROM=turn` `deep.exe` goes on from such positions, and with `FULL=1` both
  sides think about everything the real game thinks about. **Use `FULL=1` for every exam.**
* `climb.exe`, `loss.exe`: another way to tune plans (many small steps, both sides in turns); where points are lost, by turn.
* `why.exe <side> <games> <tries> <own plan> <foe plan>`: the games turn by turn (cities, distance to Tallinn, Soviet units
  waiting and lost for good); with 0 tries it plays thousands in seconds. `general/lab/scripts/ev.sh` uses it.
* Programs that use the graphics card (`net:`, `spartest`, `watch ... net`) take `brain.bin` from the folder they are
  started in.
* `watch.exe <axis plan> <games> <net|-|soviet plan>`: how such games go, turn by turn.
