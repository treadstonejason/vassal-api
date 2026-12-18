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
NOTES.md            what the Reds! VASSAL module contains (maps, grid, boxes, setup)
RULES_SPEC.md       the rules as the engine will implement them, with the rulebook's
                    worked examples as test cases
rules/              the rulebook (PDF) and its text, page by page
data/               the map: every hex and hexside (data/README.md explains the columns)
python/reds_map.py  loads the map and answers the rules' questions about it
python/test_map.py  checks the map against the rulebook (python test_map.py)
python/reds_units.py  loads the counters (data/reds_units.csv)
python/test_units.py  checks the counters against the rulebook and the map
python/reds_game.py   the rules engine: game state, set-up, control, stacking, ZOC,
                      supply, movement, combat
python/reds_turn.py   the sequence of play: initiative, events, chits and activations,
                      logistics, strategic turns, Poland, winter; players make the choices
python/test_engine.py, test_turn.py  the engine against the rulebook's examples, and
                      whole games of random legal moves checked after every turn
python/reds_ai.py     the AI, for either side (weights in W; trained ones in python/general/)
python/playoff.py     plays games between ai / random / passive players, all cores:
                      python playoff.py --red ai --white ai --games 8
python/test_ai.py     the AI's arithmetic against the engine, wins against random play
general/            the C++ general, built like AVA's: the rules and the AI in C++, checked
                    move for move against the Python engine, ~50x faster; tune (the
                    trainer) and match; general/README.md explains it
map-checker/        reds_map_checker.html: the map data drawn on the real map;
                    reds_unit_checker.html: every counter beside its picture; both to
                    check and correct by hand (open, choose the Reds .vmod, export)
tools/read_vmod.py  lists where every piece starts in the module's setup; hex <-> pixel
tools/mapdata/      how the map data was read off the map picture (a record)
tools/unitdata/     the counter values as read, and the script that writes reds_units.csv
```

## Plan

1. **Map data** (done, checked by you): terrain of every hex; rivers (which river runs through each hex), the
   Volga, lake and all-sea hexsides; rail lines; cities, resource cities, Red cities,
   ports, krugs, supply sources; front borders, the Occupation Line, Poland, the Baltic
   Republics, the Transcaucasus and the Makhno District.
2. **Unit data** (done, waiting for your check) from the counters: manpower, attack/defence modifiers, movement,
   set-up hex or arrival turn, non-replaceable dot, Z symbol, faction.
3. **Rules engine** (done; rulings to confirm at the end of RULES_SPEC.md) with tests (the rulebook's examples first).
4. **The AI** for both sides (done) and the **C++ general** as in AVA (started: the rules and the AI
   in C++, the same games as Python move for move; the trainer `tune`; next: look-ahead, a learned
   judge of positions, and the library the sidecar calls).
5. **VASSAL side**: the AI bridge plugin and a sidecar that runs the game, as for AVA.
