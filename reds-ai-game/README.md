# Reds AI Game

An AI opponent for GMT's *Reds! The Russian Civil War 1918-1921* (2nd edition) in
VASSAL, built the same way as the A Victory Awaits AI in the rest of this repo. It is a
separate project: it does not change or import the AVA code (that code may be read and
copied from).

## How to play (start here)

On the PC this folder is `ava ai\Reds` (the sync script `ava ai\sync-from-github.ps1` keeps it up to date;
new PCs: see `SETUP.md` at the top of the repo).

1. Double-click **`Reds AI.bat`**. VASSAL opens with `module\Reds_v4.31-AI.vmod` and the AI starts invisibly.
   It runs beside AVA without trouble (Reds uses ports 8775/8780, AVA 8765/8770).
2. A dialog asks the scenario (1918-19 or 1918-21) and your side: the Reds, the Whites, or neither
   (watch the AI play both sides).
3. Press **Next** on the toolbar. In your activations drag your units (illegal moves are undone, with
   the reason in the chat), use **Fight** for attacks, and Next when done. Every other choice comes as
   a dialog with the AI's own choice already ticked.
4. **Watch AI** lets the AI play both sides; **I=Red** / **I=White** take a side over at any time;
   **Undo** takes back your last step; **Quit AI** (or `Stop Reds AI.bat`) stops the AI.
5. File > Save keeps the game; loading the save goes on exactly where it was.
   Something wrong? See `reds_ai.log` here and `python\reds_ai_sidecar.log`.

```
SETUP.md            how it gets onto your Windows PC (as ava ai\Reds); HOW TO PLAY.txt: how to play
HANDOVER.md         read first: where everything stands, for the next session and for you
NOTES.md            what the Reds! VASSAL module contains (maps, grid, boxes, setup)
RULES_SPEC.md       the rules as the engine implements them, with the rulebook's worked
                    examples as test cases, and the 11 rulings at the end (confirmed by you)
rules/              the rulebook (PDF) and its text, page by page
data/               the map: every hex and hexside (data/README.md explains the columns);
                    reds_units.csv the counters; reds_vassal.json engine units <-> module pieces
general/            the C++ general, built like AVA's: the rules and the AI in C++, the trainer
                    (tune), playoffs (match), the look-ahead (think.hpp), the learned judge
                    (judge.hpp, learn), the game page's engine and the VASSAL library (web.cpp);
                    general/README.md explains it
python/general/     the general as a library (reds_general.dll for Windows), its trained plans
                    red.txt / white.txt and its judge judge.bin; reds_general_1.dll is the library
                    as it was before the rule fixes of 2026-12-23, for games begun with it (with
                    judge_1.bin, red_1.txt and white_1.txt)
python/reds_control.py  the VASSAL side: runs the game through the general and keeps the VASSAL
                    board in line (the sidecar, as in AVA); reds_general.py loads the library
python/test_control.py  whole games through the sidecar against a stand-in for VASSAL
bridge/             the AI bridge plugin for VASSAL (sources started as a copy of AVA's) and
                    add_ai_bridge.py, which builds the AI module; BUILD.txt
module/             Reds_v4.31-AI.vmod: the Reds! module with the AI bridge in it
Reds AI.bat, launch_reds_vassal.ps1, Stop Reds AI.bat   start and stop it on your PC
web/                the game page (play in a browser from a link): the general in WebAssembly
python/reds_game.py, reds_turn.py, reds_ai.py ...  the original rules engine and AI the C++
                    general was checked against move for move, with their tests (test_*.py)
map-checker/        reds_map_checker.html / reds_unit_checker.html: the map data and every
                    counter drawn on the real module, to check and correct by hand
tools/              how the map and counter data were read off the module (a record)
```

## Plan

1. **Map data** (done, checked by you): terrain of every hex; rivers (which river runs through each hex), the
   Volga, lake and all-sea hexsides; rail lines; cities, resource cities, Red cities,
   ports, krugs, supply sources; front borders, the Occupation Line, Poland, the Baltic
   Republics, the Transcaucasus and the Makhno District.
2. **Unit data** (done, checked by you) from the counters: manpower, attack/defence modifiers, movement,
   set-up hex or arrival turn, non-replaceable dot, Z symbol, faction.
3. **Rules engine** (done; the rulings at the end of RULES_SPEC.md confirmed by you) with tests (the rulebook's examples first).
4. **The AI** for both sides and the **C++ general** as in AVA (done): the rules and the AI in C++,
   trained by self-play (Reds win about 3 games in 4 between the trained sides, as the game should),
   a look-ahead that tries ~200 ideas before each activation and a learned judge of positions.
5. **VASSAL side** (done, tested in VASSAL 3.8.4): the AI bridge plugin, the AI module, the sidecar,
   launchers and guides, as for AVA. Also a game page to play in a browser from a link.
