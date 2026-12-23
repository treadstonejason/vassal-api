# Reds! AI - handover, read this first

Written for the next Claude session on this project (in the cloud on this repo, or on the user's PC
in the `reds ai` folder), and for the user. Last updated 2026-12-23, branch
`claude/nifty-clarke-uhhkt8` (the repo's one branch: Reds was merged into it on 2026-12-18; the cloud
branch `claude/wonderful-curie-1y28g9` carries the same commits). On the PC this folder is `ava ai\Reds`.

## 0. Keep this file current

The repo is the only thing sessions share. Before you stop, and whenever the user says they are
switching chats or running out of usage: commit and push everything, and update sections 3 and 7.
When you start: pull the branch, read this file, `NOTES.md` and `git log --oneline -20`.

## 1. The user and the rules of this project

* `reds-ai-game/` is a **separate project** inside the AVA repo. **Do not change the AVA files** (the
  rest of the repo) unless the user asks; read and copy from them when useful (the bridge sources
  were copied). On 2026-12-18 the user asked for one AVA fix: the drag bug in AVA's plugin (section 3).
* Build it the way the AVA AI is built: the **C++ general** (`general/`) is the AI; the Python parts
  are the reference copy of the rules the C++ was checked against, and the link to VASSAL.
* In reports, talk about the general, the C++ engine, the AI. Keep "Python" to a minimum.
* Always read the rulebook (`rules/`, PDF and text with the pictures) before any claim about a rule.
  Red does not need every city: 4.2 lets Red win with every resource city plus Poland conquered.
* The user plays on Windows, wants plain words and short answers, and wants things tested before
  they are reported. Work goes on `claude/nifty-clarke-uhhkt8`, as AVA's HANDOVER asks (the user
  said yes to the merge on 2026-12-18).
* Target set by the user: trained Red v trained White should win about 3 games in 4 for Red.

## 2. How it fits together

```
VASSAL + Reds_v4.31-AI.vmod                      (module/; bridge/ builds it from the user's module)
  aibridge plugin, HTTP on 127.0.0.1:8775        (bridge/src: GameApi, Router, AiButtons, AiPoints,
                                                  AiReach, AiCross, AiAsk ...)
        ^  pieces, moves, menu commands, chat, dialogs, global properties, toolbar command queue
        |
python/reds_control.py, HTTP on 127.0.0.1:8780   the sidecar: /status for the toolbar label, /reach
        |                                         for the click circles, /state
        v
python/reds_general.py -> python/general/reds_general.dll (.so on Linux)
        the C++ general (general/src/web.cpp's reds_step): a game is a seed plus a record, one line
        per decision; each step replays the record with the same dice, lets the general decide for
        its side and stops at the person's next decision ("pause N": also before the general's next
        activation, so VASSAL can show them one at a time)
```

* The whole game lives in the module's hidden global property `RedsAiState` (seed, scenario, human
  side, record, log lines posted), so File > Save keeps it and a load goes on exactly.
* After every step the sidecar puts the VASSAL board in line with the general's (units and their
  disordered side; Control markers on controlled cities the controller does not occupy; Resource
  Control levels 1 neutral / 2 Red / 3 White; Done markers; turn and initiative; resource markers;
  seas; the gold; Denikin/Wrangel; Red Terror), posts the new log lines in the chat (unit codes turned
  into names, events described) and sets `AiAttackedHexes` for the attack crosses.
* The person's moves: the sidecar polls piece positions during the person's activation or strategic
  movement; each changed unit is a drag, turned into a record line and checked by the general; a
  refused one is put back with the reason. A change across many hexes at once is not a drag (VASSAL's
  own undo, say): the board is put back quietly.
* Data that ties the two together: `data/reds_vassal.json` (made by `tools/vassal_map.py`): every
  engine unit's piece id in the module, the boxes, the turn and resource tracks, the markers.

## 2b. Reds against AVA's bar, side by side

From AVA's own docs (`../general/README.md`, `../HANDOVER.md`, `../launch/HOW TO PLAY.txt`) and Reds'
logs. The two games differ, so win rates compare only as gains on the same dice.

| | AVA (Leningrad) | Reds! |
|---|---|---|
| C++ general = the original AI | same results over 3,000 games | 3,000 of 3,000 identical, die for die (`general/lab/check3000`) |
| Speed of the C++ copy | about 250x | about 90x (0.04 s v 4.1 s a game, one core) |
| Trained by self-play | CMA-ES plans, measured on 2,000-3,000 games | CMA-ES plans, both sides in turn, measured on 3,000 games a round |
| Look-ahead | up to 48 ideas, two turns on, about 3 s an activation | 192 ideas, two turns on and judged, 0.5 s a decision |
| Judge | small network from about 80,000 games | small network from 74,554 games (right winner 86.7%); one from 95,184 games was taught and measured too (87.0%, but it played no better on the same 48 games a side: Red +15.6 v +23.5, White 52.1% v 54.2%); since 2026-12-23 one from 102,345 games by the corrected rules (88.0%) |
| Look-ahead measured | 24 games each, 80 tries: v `s5` 29% -> 50% wins, v `s3b` 21% -> 29% | 48 games a side, 192 tries: Red 77.1% -> 91.7%, White 22.9% -> 54.2% |
| Look-ahead on both sides | 24 games each, 80 tries (`night.sh`): v `s5` 50% wins, v `s3b` 29% | 96 games, 192 tries, both sides with the judge (`BOTH=1 deep`): Red wins 75.0% of 1918-21 (48 of 64; 67.2% without look-ahead on the same dice), 53.1% of 1918-19 (17 of 32; 81.2% without) |
| Balance | - | by the corrected rules, both sides thinking: Red wins 73.8% of 1918-21 (118 of 160; target 3 in 4) |
| VASSAL | plugin, AI module, sidecar, launchers, sync script, guides | the same, tested in VASSAL 3.8.4 (whole games, mouse drags, save/load) |
| Automatic tests | `test_rules.py` (236), `selftest.py` (46) | 131 tests in `test_map/units/engine/turn/review/ai.py` and `test_control.py` (VASSAL side; several play whole games), plus `general/check.py` (the 3,000 games) |
| Play in a browser | Docker + noVNC web version | the game page (WebAssembly), a link |
| On the user's Windows PC | in use | runs there (`ava ai\Reds`): tests, 6 whole games through the .dll, VASSAL + AI from `Reds AI.bat` |

Not ported: AVA's `learner/` and `gpu-lab/` (a GPU-trained player, an experiment that is not
the AI in the game).

## 3. What was done (newest last)

* Map data, unit data (from the counters), the rules engine with the rulebook's worked examples as
  tests, the first AI - see NOTES.md and README.md.
* The C++ general: the same rules and AI, move for move the same games as the original engine;
  `tune` (CMA-ES self-play), `match`; balance training of both sides (Red 73-75% in 1918-21).
* The look-ahead (`think.hpp`) and the learned judge (`judge.hpp`, `learn`): with 192 ideas and the
  judge, 0.5 s a decision. On 48 new games a side: Red with it wins 91.7% against the trained White
  (77.1% without), White with it 54.2% against the trained Red (22.9% without).
* The C++ general against the original engine: 3,000 of 3,000 games identical, die for die and
  move for move (`general/lab/check3000`) - the bar AVA's general was held to.
* The game page (`web/`, a claude.ai artifact): the general in WebAssembly, play from a link.
* 2026-12-18: the VASSAL side. Plugin (ports 8775/8780, Reds buttons, status label, circles and
  crosses on "Main Map", create/delete for Control and Done markers, no AVA right-click menus), the AI
  module, the sidecar, launchers and guides (`SETUP.md`).
  Tested in VASSAL 3.8.4 (Linux, virtual screen with openbox): whole games as Red and as White with
  the look-ahead, Watch AI and pause, real mouse clicks (circles) and drags (legal kept, illegal put
  back with the reason), Fight with the odds dialog, Undo, the decision dialogs, save and load (the
  game picked up at the same decision).
  Bug found and fixed in the Reds plugin: VASSAL left every piece the program moved selected, so the
  person's next drag of one of them carried all of them along. `GameApi.move` and `create` now clear
  VASSAL's selection. **AVA's bridge has the same code** (`bridge/src/GameApi.java`, `move`); it was
  not changed (AVA is off limits) - tell the user, and fix it there only if they ask.
* `python/test_control.py`: whole games through the sidecar against a stand-in for the bridge (the
  module's snapping, Flip and Change Control): drags legal and illegal, Fight, Undo, dialogs, Watch
  AI, a game picked up from the property. 35 games ran clean. It found one bug at once: Makhno's
  units, once he joins the person's side, could not be dragged (fixed).
* **2026-12-22, desktop - optional rules, the Tsar, a faster engine; a review of the rules and the AI.** The user asked for the
  Tsar's roll and all optional rules. 21.1-21.4 are in play in every new game; a game saved before goes on without them. The
  Tsar's roll (3.3) is in the log and the status panel, and his marker is turned. A dragged stack with an armoured train is no
  longer half refused. The engine is faster with the same play: 120 of 120 plain games equal to the old engine without the
  optional rules, and one whole look-ahead game equal in every entry (200 s before, 29 s now). 99 of 99 tests.
  - `REVIEW-2026-12-22.md`: rule errors shown by a position (**none fixed yet**), weaknesses, what was tried for the look-ahead
    (no gain shown), and the rulings the user still has to make. Balance with the optional rules and both sides thinking:
    Red wins about 62%, below the 3 in 4 target.
  - The **web page** keeps the old engine and rules until `web/engine.js` is rebuilt (emscripten). Then `web/index.html` must also
    send `optional 1` for new games and `optional 0` for games saved before.

* **2026-12-23, desktop - the rule errors are fixed** (all 16 of `REVIEW-2026-12-22.md`, the four it had only read, and two found on
  the way: the Ukrainian garrison and Makhno could never come back). In the C++ general and in the reference engine; one test per
  error in `python/test_review.py` (26 of its 27 fail on the engine as it was; the other checks that seas do not change hands too
  early). How open wordings are played: `RULES_SPEC.md`, "The rule errors put right".
  - Checked: 82 of 82 games identical in both engines on the final build (random, AI and basic play); 129 of 129 tests; every legal
    move of a supplied unit in 100 games made for real (270,488): none ends out of supply, none is refused wrongly; 95 whole games
    replayed from their record. **Not** looked at in VASSAL itself: only with the stand-in for it.
  - **White uses event 5 now**: the general sends a raider or lands where it cuts supply lines or takes open cities (weights `raid_cut`,
    `landing`, `marker_wait` in `white.txt`; 0 = as before). In 600 plain games: 478 raids, 207 landings. For a person: the Fight list.
  - Both sides' AI: no retreat into a full hex when there is another way (it cost Red 8 points in plain play), over-full hexes are cleared
    before the movement ends, units that fell back into an empty hex are finished off.
  - **Balance moved towards White.** Both sides thinking, the same 120 games: Red wins 50.0% (56% of 1918-21, 38% of 1918-19; +-9), 60.8%
    with the old rules. Plain, 6,000 games: 57% against 71%. Nearly all of it comes from two rules: White moving and supplying the neutral
    Poles (15.1), and units no longer leaving the hex their own supply line needs (12.3). The plans and the judge were trained on the
    old rules (retrained the same evening, see below).
  - **Old games keep the old rules**: a new game's state has `"rules": 2`; one without it is played with
    `python/general/reds_general_1.dll` (the library of 2026-12-22, frozen, Windows only). At the next change of the rules or of the
    record: freeze the library of that day as `reds_general_2.dll` and raise `RULES` in `reds_general.py`.
  - The record has new lines: `act raid U`, `act land HEX U1+U2`, `act garrison U HEX`, `act stop` (the general's movement ends with a
    choice to make), `excess U`, `endraid U yes|no`.
  - The **web page** still has the old rules (its engine cannot be rebuilt on this PC).
* **2026-12-23 (evening), desktop - both sides retrained on the corrected rules; Red understands Poland.** The user asked for it, with
  Red at 3 wins in 4 as the aim.
  - **What cost Red its games was Poland, not its weights.** Poland came into the war at the first chance in 72% of games (15.2:
    fewer than 4 supplied Red manpower within five hexes), and the Poles were what took Moscow; and after conquering Poland, Red
    often had nobody there and lost at the next check (15.4). Now (`soldiers.hpp`, `watching`, `polandCalls`, `forPoland`): while
    Poland is neutral Red keeps an army near it and out of the Baltics; once Warsaw is Red, the nearest armies march in, by rail
    too, and their fronts get the chits. Units that must stay no longer march off to a planned attack. No fixed posts.
  - New weights (0 = as the Python AI, which does not have them): `poland_watch` (Red); `call_poland`, `warsaw_guard` (White: break
    that watch; do not empty Warsaw with a Red army near); `guard_pull` (cities in danger call units back); `check_near`.
  - **The score the training aims at was wrong**: a near miss was worth up to 50 against 60 for a win. Now 30 against 100.
  - **New trainer `climb`**: both sides at once. `tune` had nothing left to find that was larger than its noise.
  - New judge from 102,345 games, with facts on Poland, the markers and the next check: right winner 88.0% (`lab/learn_judge3.txt`).
  - **Both sides thinking, 192 tries** (`lab/arena_2026-12-23.txt`): Red wins 72.5% of 240 games: 73.8% of 1918-21 (118 of 160), 70% of
    1918-19 (56 of 80). On the 120 seeds measured before: 68.3%, 50.0% that afternoon. Plain, 6,000 games: 77.7% (climbed White), 55.6% before.
  - **White**: its climbed plan was better in plain play but worse with the look-ahead (Red 80.8% against it, 72.5% against the old one),
    so `white.txt` is the old plan with the three new ideas: Red -3.8 +- 2.1 points on 240 games. White's play has the most room now.
  - Look-ahead ideas that only multiplied a weight did nothing where training had brought it to 0: they have a floor now.
  - Old games also keep their judge and plans: `judge_1.bin`, `red_1.txt`, `white_1.txt` go with `reds_general_1.dll`.
  - Checked: 44 of 44 games identical in both engines; 131 of 131 tests (two new ones on Poland, `TestGeneral`).

## 4. Build and test

```bash
cd reds-ai-game/general && ./build.sh lib            # python/general/reds_general.so (Linux)
cd reds-ai-game/general && WIN=1 ./build.sh lib      # python/general/reds_general.dll (mingw)
cd reds-ai-game/general && ./build.sh web            # web/engine.js (emscripten)
cd reds-ai-game/python && python3 test_engine.py     # and test_map, test_units, test_turn, test_review, test_ai
cd reds-ai-game/python && python3 test_control.py    # the VASSAL side against a stand-in for VASSAL
cd reds-ai-game/bridge && javac --release 11 -cp <VASSAL>/lib/Vengine.jar -d . src/*.java
cd reds-ai-game/bridge && python3 add_ai_bridge.py <Reds_v4.31.vmod> ../module/Reds_v4.31-AI.vmod
```

End to end on Linux (how it was tested): Xvfb `:77` + `openbox`, VASSAL 3.8.4 from its Linux tarball
(`java -Duser.home=<scratch> -cp lib/Vengine.jar VASSAL.launch.Player --load -- module/Reds_v4.31-AI.vmod`),
then the wizard with `xdotool` (Start new game offline, Scenario Setup, side, Finish; answer the
logfile prompt), then `python3 reds_control.py` (`--think 0` for speed). Dialogs answer to the Enter
key once their window is activated. Toolbar presses can be sent as
`POST /api/ai/command {"command":"NEXT"}` with the header `X-AIBridge: 1`.
Do not start games with the bridge's `/api/game/load`: VASSAL exited after the side dialog that way
(cause not found); the wizard and File > Load work.

## 5. Decisions made on the way (the user may change them)

* The rulings where the rulebook leaves room: end of `RULES_SPEC.md` (confirmed by the user, 2026-12-18).
* Unit values: the 2012 countersheet where the module's pictures differ (listed in data/README.md);
  the unit data was checked by the user (2026-12-18, all correct).
* The module author's extra units (Steel, Cheka, Finnish and Ukrainian armies ...) are left out.
* Control markers only on controlled cities the controller does not occupy (as the module's set-up
  does); Done markers one per hex.
* An activation or strategic movement of the person's in which nothing can move or attack passes
  by itself, with a line in the chat.
* Look-ahead in VASSAL: 192 ideas a decision with the judge (`--think`).

## 6. Windows

On the user's PC (desktop session, 2026-12-18, folder `ava ai\Reds`, mirrored there by AVA's
`ava ai\sync-from-github.ps1`): the tests pass, the cloud-built `reds_general.dll` played 6 whole games
without a crash, and VASSAL plus the AI came up from `Reds AI.bat` (`launch_reds_vassal.ps1`) and played a
1918-19 game in Watch AI to turn 9, with AVA's VASSAL open at the same time.
Note: AVA's cross-built `general.dll` once crashed on the PC (heap corruption) and AVA now builds it
on Windows; Reds' cross-built library has not shown that. If it ever does, build it on the PC.

Also tested in the cloud (recipe in `tools/windows/README.md`): the .dll under Wine, byte-identical to
the Linux library over four games with and without the look-ahead; the AI program and
`test_control.py` on the official Windows Python under Wine.

## 7. Open items

* The user's games against the AI in VASSAL, and their feedback.
* White: a better answer to Red's new play (section 3, 2026-12-23 evening). Train with the look-ahead in mind: measure with `arena`.
* For the user to say: the open rulings in `REVIEW-2026-12-22.md`, section 9 (14.3 is played as the rule's words say now).
* (Done 2026-12-18: the unit data checked and the 11 rulings confirmed by the user; Reds merged onto
  `claude/nifty-clarke-uhhkt8`; the look-ahead measured on 48 games a side.)
