# The Reds! general (C++)

The AI for Reds! in C++, built the way AVA's general is (`general/` at the top of this repo):
the rules and the AI rewritten in C++, a trainer that improves the AI's weights by playing
itself, and plan files that hold the result. The Python engine in `../python` stays the
reference: the C++ copy is checked against it move by move - **3,000 of 3,000 games identical**
(lab/check3000: 1,500 general v general, 750 random v random, 750 general v random, both scenarios;
every die, every move and every log line), the bar AVA's general was held to.

How it is made:

1. `src/game.hpp`, `src/turn.hpp`: the rules engine and the sequence of play,
   `reds_game.py` and `reds_turn.py` function for function, with the same orders of
   iteration and dice that roll exactly as Python's (`src/pyrandom.hpp`). So a game played
   here is the same game as in Python, die for die and move for move.
2. `src/soldiers.hpp`: the AI (`reds_ai.py`) in C++, for both sides, the same arithmetic in
   the same order (Python's way of adding floats included), so it makes the same choices.
3. `src/plans.hpp`: plan files (one way of playing for one side: the AI's weights), the
   score a game is trained for, and playing one game between two plans.
4. The general's own settings above the AI (as AVA's general has its plans and dials), all
   trainable and off at 0, where it plays exactly as the AI in `reds_ai.py`: Red's road to the
   resource victory (4.2: every resource city and Poland conquered): when to try for peace
   (`peace_ratio`, 15.5 closes that road), holding the Makhno District cities (`makhno_hold`,
   13.1), the last resource cities (`resource_drive`), Warsaw (`warsaw`), Poland after the
   conquest (`poland_hold`; and a firm rule: Red's last 4 manpower there never leave, 15.4), a
   guard for Moscow (`moscow_min`); for White, denying the resource cities (`resource_deny`) and the
   markers of random event 5: what a cut Red supply line is worth to a raider (`raid_cut`), how much a
   landing is (`landing`), and what either must bring before the marker is spent (`marker_wait`).
5. `tune` finds better weights by playing: AVA's method (a separable CMA-ES): every round 32
   variations of the weights play the same games against a league of the other side's plans;
   the best ones move the weights; every 10 rounds the result plays 2000 fixed games and is
   kept if it is the best yet.
6. `src/think.hpp`: the look-ahead (AVA's method): before every activation 16 or more ideas (the
   usual plan, named changes such as careful, bold, no attacks, hold the cities, and small
   random changes) are tried on copies of the game played to the end with other dice, the
   weaker half dropped again and again; the chits still in the cup are shuffled anew in every
   copy (which chits are in it both players know, 7.7). `deep` measures it.

Measured (deep, 16 games a side, same seeds with and without, 64 tries a decision, copies played to
the end): Red with the look-ahead wins 94% against the trained White (69% without); White with it
wins 56% against the trained Red (31% without). In about two decisions of three it keeps its usual plan.
With the judge (192 tries, two turns ahead, 0.5 s a decision), 48 new games a side (twice the 24 AVA's
look-ahead was measured on; lab/deep_red_judge_48.txt, deep_white_judge_48.txt): Red wins 91.7%
(77.1% without, +23.5 +- 7.4 points game by game), White wins 54.2% (22.9% without, +45.4 +- 12.7).
A second judge, taught from 95,184 games (lab/judge2.bin, lab/learn_judge2.txt; exam: right winner
87.0%, explains 33.1%), played no better on the same games (Red 91.7%, +15.6 +- 8.1; White 52.1%,
+36.7 +- 10.7; lab/deep_*_judge2_48.txt), so lab/judge.bin stays the one in the game.
Both sides thinking (`BOTH=1 deep red 96 192 ...`, lab/deep_both_judge_96.txt, the way AVA's night.sh
measures): Red wins 75.0% of 1918-21 games (48 of 64; 67.2% with neither thinking, on the same dice) -
the user's 3 in 4 - and 53.1% of 1918-19 (17 of 32; 81.2% with neither thinking).

Balance (lab/balance.sh): both sides trained in turn; the newest Red against the newest White
wins 73-75% of 1918-21 games and 85% of 1918-19 (the user: Reds should win about 3 in 4).

The game page (../web/): web.cpp, compiled to WebAssembly (bash build.sh web), plays the game
in a browser; see ../web/README.md.

7. `src/judge.hpp`: the judge (AVA's kind): a small network (two layers, 96 and 48) over plain
   facts about the board at the start of a turn (the turn; who holds each city; Red and White
   strength around each resource city and whether Red supply reaches it; strength on each front;
   Poland, the withdrawal, the Gold, Makhno, the Tsar, the seas; units out of supply and lost; how
   far Red is on its better road to victory). It gives the Reds' chance to win and the final
   score. `learn` teaches it from many quick games in which both sides change their way of
   playing up to a random turn, then play as usual; a tenth of the games is its exam. With a
   judge the look-ahead plays its copies two turns on and asks it, instead of playing to the end.

The numbers above are from the rules as they were until 2026-12-23. By the corrected rules, with both
plans, the ideas and the judge renewed (lab/climb_*.txt, learn_judge3.txt, arena_2026-12-23.txt), both
sides thinking: Red wins 73.8% of 1918-21 and 70% of 1918-19 (240 games). The judge in the game is
../python/general/judge.bin; lab/judge.bin and judge2.bin are the earlier ones (fewer facts: they no longer load).

## Files

```
update_data.py   writes src/data.inc (the map and counters) from ../data through the Python
                 loaders; run it after any change in ../data, then build again
build.sh         builds the programs: bash build.sh check match tune
check.py         plays the same games in Python and C++ and compares them line by line
src/data.inc     the map and the counters (made by update_data.py: do not edit)
src/board.hpp    hexes, hexsides and counters, and the questions the rules ask of them
src/pyrandom.hpp Python's random.Random and sum() of floats, bit for bit
src/game.hpp     the rules engine
src/turn.hpp     the sequence of play; Player: every decision the rules leave open
src/random_player.hpp  the random test player (as playoff.RandomPlayer)
src/soldiers.hpp the AI
src/plans.hpp    plan files, the training score, one game between two plans
src/check.cpp    check: one game, printed as its full record, for check.py
src/match.cpp    match: many games between two plans on every core
src/tune.cpp     tune: the first trainer, one side at a time
src/climb.cpp    climb: the trainer for both sides at once
src/think.hpp    the look-ahead
src/deep.cpp     deep: games with the look-ahead on one side, compared with the same games without
src/arena.cpp    arena: whole games with the look-ahead on both sides, each with its own plan and judge
src/judge.hpp    the judge
src/learn.cpp    learn: teaches the judge (lab/judge.bin)
lab/train.sh     trains both sides in turn and measures the result; logs in lab/
lab/balance.sh   trains both sides round after round and checks the balance after each round
lab/plans/       plans made by training (r1, w1 ... red and white)
```

The plans the game uses are `../python/general/red.txt` and `white.txt` (the Python AI reads
them too).

## Programs

Build with g++ (C++20): `bash build.sh check match tune`. Windows programs: `WIN=1 bash
build.sh check match tune` makes check.exe, match.exe and tune.exe (from Linux with MinGW-w64,
or on Windows with MSYS2's g++); they run on every PC since about 2015.

* `check <1918-21|1918-19> <seed> <red> <white>`: one game as its full record (every die,
  every unit put somewhere, every log line). Players: `base`, `random:<seed>`, `ai`.
  `python check.py` compares many such games with Python (`--red ai --white ai` for the AI).
* `match <games> <red plan|-> <white plan|-> [first seed] [1918-21|1918-19|mix]`: games
  between two plans, all cores; `-` is the usual weights. Prints Red's wins, the average
  score, when games ended and the speed.
* `tune <red|white> <minutes> <out plan> [start plan|-] [foe plans...]`: trains one side
  against the other side's plans (in turn). `GAMES=n` games per try (160), `THREADS=n`.
* `climb <rounds> <red out> <white out> <red start> <white start>`: trains both sides at once. In every game
  both play a slightly changed plan; over a round of `GAMES` (12000, about 45 s) the scores tell for each weight
  which way it helps and how sure that is, and both plans take a small step. `STINT=n`: other games. Use this
  rather than `tune` for a plan that is already good: there, tune's tries of 160 games differ mostly by luck.
* `deep <red|white> <games> <budget> [own plan] [foe plan] [first seed] [ideas]`: the look-ahead
  on one side against the plain AI, and the same seeds without it, game by game. `JUDGE=file`
  (and `AHEAD=n`, 2): the copies play n turns and the judge says how they stand.
* `learn <out judge> <minutes of games> <minutes of lessons> <red plan> <white plan>`: teaches the
  judge and prints its exam: how much of the final score it explains, how often it names the
  winner. `PASSES=n` (8).

The score (`redScore` in plans.hpp) is the game from Red's side: a Red win 100 plus the turns
to spare; a White win by Moscow or the resources -60 minus the turns to spare; a game run to
the end without a Red win between -60 and +30 (until 2026-12-23 a win was 60 and a near miss up to 50) by the share of cities Red holds and the Allied
withdrawal. Two games in three are the 1918-21 scenario, one in three 1918-19.

## Checked

* 150 games of random legal play (both scenarios) and 124 games with the AI on one or both
  sides: identical in C++ and Python, line for line (dice, moves, log).
* Speed: about 26 AI-against-AI games a second on one core (Python: one game in 4-5 seconds),
  about 100 a second on four.
