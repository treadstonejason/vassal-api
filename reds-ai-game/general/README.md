# The Reds! general (C++)

The AI for Reds! in C++, built the way AVA's general is (`general/` at the top of this repo):
the rules and the AI rewritten in C++, a trainer that improves the AI's weights by playing
itself, and plan files that hold the result. The Python engine in `../python` stays the
reference: the C++ copy is checked against it move by move.

How it is made:

1. `src/game.hpp`, `src/turn.hpp`: the rules engine and the sequence of play,
   `reds_game.py` and `reds_turn.py` function for function, with the same orders of
   iteration and dice that roll exactly as Python's (`src/pyrandom.hpp`). So a game played
   here is the same game as in Python, die for die and move for move.
2. `src/soldiers.hpp`: the AI (`reds_ai.py`) in C++, for both sides, the same arithmetic in
   the same order (Python's way of adding floats included), so it makes the same choices.
3. `src/plans.hpp`: plan files (one way of playing for one side: the AI's weights), the
   score a game is trained for, and playing one game between two plans.
4. `tune` finds better weights by playing: AVA's method (a separable CMA-ES): every round 32
   variations of the weights play the same games against a league of the other side's plans;
   the best ones move the weights; every 10 rounds the result plays 2000 fixed games and is
   kept if it is the best yet.

Still to come, as in AVA's general: plans above the AI (`general.hpp` there), the look-ahead
(`think.hpp`: choices tried on copies of the board, played on with other dice) and a learned
judge of positions; then the library the VASSAL sidecar calls.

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
src/tune.cpp     tune: the trainer
lab/train.sh     trains both sides in turn and measures the result; logs in lab/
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

The score (`redScore` in plans.hpp) is the game from Red's side: a Red win 60 plus the turns
to spare; a White win by Moscow or the resources -60 minus the turns to spare; a game run to
the end without a Red win between -40 and +50 by the share of cities Red holds and the Allied
withdrawal. Two games in three are the 1918-21 scenario, one in three 1918-19.

## Checked

* 150 games of random legal play (both scenarios) and 124 games with the AI on one or both
  sides: identical in C++ and Python, line for line (dice, moves, log).
* Speed: about 26 AI-against-AI games a second on one core (Python: one game in 4-5 seconds),
  about 100 a second on four.
