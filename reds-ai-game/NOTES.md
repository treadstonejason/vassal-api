# Reds! module - what is in it

Read from `Reds_v4.31.vmod` (module name "Reds!", version 2.1, made for VASSAL 3.7.12,
GMT Games 2nd edition). The module file itself is not in the repo yet. The rules are in
`rules/` and, as the engine will implement them, in `RULES_SPEC.md`.

## What the module has

* **Main Map**: 5888 x 3810 px, one hex grid. Hexes are flat-topped in vertical columns;
  printed hex number = CCRR (Moscow 2313, Petrograd 1611). Columns 10, 12, 14 ... (odd
  when counted from 0) sit half a hex higher.
  `tools/read_vmod.py` has `hex_at(x, y)` and `hex_center("2313")`; checked against the
  setup hexes printed on the counters and in the rulebook (1 Army 2913, 8 Army 2617,
  11 Army 3224, Red Train 2813, Red Verdun 3119).
* **Boxes on the Main Map** (zones): Red / White Special Units Holding Box, Tsar Status,
  AFSR Command, the Red Army High Command boxes (Field Staff, North, West, Southwest,
  South, East, Central Asia), the four sea control boxes, Turn Track, Resource Track.
* **Other windows**: Activation Chits (draw piles Available, Pool, Played), Red
  Reinf/Rebuild, WSU (White reinforcements/rebuild), Countersheet (optional units,
  event markers, leaders).
* **Scenario Setup** (`Setup.vsav`): 133 pieces on the Main Map, 36 in the White box,
  7 in the Red box, 17 activation chits. Also in the module: `Setup 2.vsav`,
  `Setup 3.vsav`, `Countersheet 2.vsav`, `campaign`.
* **Charts** (images only): Combat Results, Terrain Effects, Rally, Replacements, Red
  City summary, Red and White Random Events, Strategic Movement, Supply sources.
* Sides in the roster: Whites, Reds, Solo. Global properties RedRC / WhiteRC (0-15).
  Dice buttons 1d6 and 2d6. One toolbar button: "Remove all DONE markers".
* **No automation**: the module does nothing by itself (no supply, no control, no
  combat). Unit strengths are only printed on the counter pictures, not stored as
  properties, so they have to be read off the counters.

## The game, as far as the charts show

* 24 turns (Aug 1918 - Mar-Apr 1921) plus lettered special turns A-G; winter turns
  marked on the track.
* Chit-pull activation: Red fronts (Field Staff, North, West, Southwest, South, East,
  Central Asia, each with a leader slot), White armies (AFSR, Siberian, AIF, North &
  Islamic, Northwest, Polish), Logistics.
* Counters: manpower (steps), two combat modifiers, movement; garrisons with a
  defence modifier.
* Combat: the table crosses **odds** (1-3 .. 4-1) with a **combat differential**
  (-7 .. +13). Results a/d/A/D step losses, R retreat 2 hexes.
* Terrain: clear, swamp/forest (2 MP), mountain (2 MP, 1L), desert (prohibited),
  rivers and the Volga, lake hexsides, cities and resource cities (1L), Red cities,
  supply sources, Makhno district, rail lines, krugs. Winter changes lakes.
* Also: rally, replacements from resources, random events (2d6, one table per side),
  leaders, armoured trains, river flotillas, aircraft, tanks, partisans, sea control,
  Red Terror, Poles neutral/at war, Allied withdrawal, Tsar status.

## Still needed

* Map data: done and checked by the user (three hexsides fixed in the checker).
* Unit data: done (`data/reds_units.csv`), checked by the user (2026-12-18). Open questions are
  listed in `data/README.md` (backs of the counters are not in the module).
* Rules engine: done (`python/reds_game.py`, `python/reds_turn.py`); the rulings it makes
  where the rulebook leaves room are at the end of `RULES_SPEC.md`, confirmed by the user (2026-12-18).
* AI, first version (`python/reds_ai.py`): exact odds for every possible attack, a value
  map for movement, exposure to enemy attacks, city defence (Moscow watched 6 hexes out),
  front rotation for Red chits, strategic moves, every other decision. It reads trained
  weights from `python/general/red.txt` and `white.txt` (plan files) when they are there.
* The C++ general (`general/`, see its README), built like AVA's: the rules and the AI in
  C++ with Python-exact dice, checked move for move against the Python engine: 3,000 of 3,000
  games identical (general/lab/check3000), as AVA's general was checked; ~26 AI games a second
  on one core. `tune` trains a side's
  weights (AVA's CMA-ES, against a league of the other side's plans), `match` measures.
  `lab/train.sh` trains both sides in turn; plans and logs in `general/lab/`.
* The game page (`web/`): Reds! against the general in a browser, from a link (a claude.ai
  artifact). The engine runs inside the page (WebAssembly); see web/README.md.
* Balance (lab/balance.sh): both sides trained in turn; trained Red v trained White, 1918-21:
  Red wins 73-75% (the user: Reds should win about 3 in 4); 1918-19: 85%.
* The look-ahead (general/src/think.hpp), measured with deep (16 games a side, the same seeds
  with and without it, trained plans, 64 tries a decision): Red with it wins 94% against the
  trained White (plain Red on the same games 69%); White with it wins 56% against the trained Red
  (plain White 31%). Logs: general/lab/deep_red_1513.txt, deep_white_1513.txt.
* The judge (general/src/judge.hpp, taught by learn from 74,554 quick games; lab/judge.bin, also
  python/general/judge.bin and, in base64, web/plans/judge.txt): on games it never saw it names
  the winner 86.7% of the time (always Red: 80.7%) and explains 32% of the final score (the rest
  is dice to come). With it the look-ahead plays its copies two turns on and asks the judge: on
  the same 16 games a side, Red with it wins 100% (plain 69%, copies played to the end 94%),
  White with it 69% (plain 31%, to the end 56%), with 192 tries in 0.5 s a decision (to the end:
  about 2.7 s). The game page's "thinks ahead" uses it. Measured again on 48 new games a side
  (lab/deep_*_judge_48.txt): Red 91.7% (77.1% without), White 54.2% (22.9% without). A judge from
  95,184 games was tried as well and played no better (lab/deep_*_judge2_48.txt); not installed.
  With the look-ahead on both sides (96 games, lab/deep_both_judge_96.txt): Red wins 75.0% of
  1918-21 (the user's 3 in 4) and 53.1% of 1918-19. (All by the rules as they were; renewed on
  2026-12-23, see HANDOVER.md, section 3.)
* The VASSAL side (done, tested in VASSAL 3.8.4 on a virtual screen): the bridge plugin
  (`bridge/`, Reds buttons Next / Fight / Undo / I=Red / I=White / Watch AI / Quit AI, the status
  label, reach circles, attack crosses), the AI module (`module/Reds_v4.31-AI.vmod`), the sidecar
  (`python/reds_control.py`) and the files for the user's PC (`Reds AI.bat` ..., `SETUP.md`). Tested: whole
  games as Red and as White, Watch AI, real mouse drags (legal kept, illegal put back with the
  reason), Fight with odds, Undo, every dialog kind that came up, save and load. See HANDOVER.md.
* Next: the user's first games in VASSAL and their feedback; more games for the look-ahead's
  numbers.

## What can come from the AVA project (read only, nothing changed there)

* The bridge plugin (`bridge/`): the core (HTTP API, read pieces, move, menu commands)
  works for any module; copied into `reds-ai-game/bridge/` and redone there for Reds.
* `python/vassal_bridge.py`: the Python client, works for any module.
* The layout: rules engine + fast simulator + AI policy + sidecar that runs the game in
  VASSAL, plus rules tests. The AVA rules code itself does not carry over.
