# The learner: an AI that teaches itself A Victory Awaits

An experiment, separate from the AI that plays in VASSAL. It starts with random moves and knows
only the rules of the Leningrad scenario. It plays whole games against itself; choices that turn out
better than expected become more likely, the others less likely. No option's chance ever reaches zero.

The processor plays the games in C++, the graphics card trains the two neural networks (one per side).

## What it can choose

Every legal hex for every move (and the order, as a unit may wait for the others), every target and
every legal group of attackers, advances including the second hex, which reinforcements come and where,
Soviet chits and the extra army, when to use a held interrupt on any chit, fortress steps and Stand
Fast markers.

Fixed for now: which unit takes a step loss and which way a unit retreats (the same fixed rules as the
game's own AI), pulling Axis units off the map on purpose (11.2 is not offered), and the starting setup.

## Is it playing by the rules?

`check_rules.py` replays whole games on the project's Python rules. At every decision it asks whether
everything on offer is legal, and, for moves, targets, second hexes, reinforcements and fortresses,
whether everything legal is on offer. It compares the two boards after every combat and supply check,
the chits in the cup, and the score of every turn. The Python rules are the reference on purpose: two
separate versions have to agree. A mistake that is in both would not be found.

## Files

| File | What it is |
|---|---|
| `src/learner.hpp` | the player: choices, facts about the board, the network, the lesson after a game |
| `src/learner.cpp` | the functions Python calls |
| `src/core.hpp`, `src/rules.hpp` | game state, turn order, supply, movement, losses and retreats |
| `engine/` | board, chits and the scenario's tables |
| `train.py` | training |
| `exam.py` | games against the game's current AI, on the Python board the real game uses |
| `check_rules.py` | the rules check |

`src/core.hpp`, `src/rules.hpp` and `engine/` come from a separate C++ engine made for this project.
The tables in `engine/standalone/*.inc` and `src/extra.inc` were made from the rules, map and setup of
commit 3d436d2. If any of those change, they must be made again (`src/export_extra.py` makes the last).

## How to run it

Needs Windows, MinGW `g++` with C++20, and Python with NumPy. Training on an AMD, Intel or Nvidia card
needs Python 3.10 with `torch` and `torch-directml`; without a card use `--device cpu`.
In PowerShell, from this folder, with `$env:PYTHONHASHSEED = "0"`:

    .\build.bat
    python check_rules.py 1 24 4
    python train.py myrun --hours 1
    python exam.py runs/myrun/state.npz 60 6
    python exam.py random 60 6
    python exam.py ai 60 6

A run is kept in `runs/<name>`: `log.jsonl` has a line per batch, `old-*.npz` are earlier versions that
it also plays against, `state.npz` is where it left off. Training can be stopped with a file called
`stop` in that folder and started again with the same command. `runs/` is not on GitHub.

## A trap on AMD cards

With `torch-directml`, `scatter_add_` loses counts when two values go to the same place, without any
warning. `train.py` counts such values before they are sent to the card. After changing the network,
compare its chances and its gradients with the processor's.
