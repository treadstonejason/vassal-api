# A Victory Awaits (Leningrad) - play against the AI in VASSAL

> **New here? [SETUP.md](SETUP.md) sets it up on your own Windows PC in about 10 minutes.**
>
> Continuing this project in another chat or on another PC? Read `HANDOVER.md` first.

## How to play (start here)

1. Double-click **`AVA AI.bat`** (in the `launch` folder of this repo; put it next to
   `AVA-v1_31_3_-AI.vmod` and the `unpacked` folder as before). It opens VASSAL with the AI
   module and starts the AI sidecar in the background.
2. In VASSAL's wizard choose **Start new game offline**, then pick **your side** (Axis or
   Soviet) and the **Leningrad** board. The side you sit down as is the side you play; the AI
   takes the other. (The `I=Axis` / `I=Soviet` buttons switch sides later.)
3. Press **Next** on the toolbar. From then on the game runs by itself and only stops when
   *you* have something to decide. What it is waiting for is always written in the chat:
   * **Setup** - your units are placed legally for you; drag any you want to change, press Next.
   * **Surprise attack** (Axis only) - right-click each Panzer unit you want in the attack and
     choose **Mark attacked**, then right-click the Soviet unit and choose **Attack with marked
     units** (the same menu lists every other legal attack on it), or press **Fight** to pick
     from a list. Press Next when done.
   * **Your activation** - drag the activated units (illegal moves are undone with the reason
     in the chat), then attack the same way. Once you attack, movement is over. Press Next.
     **Left-click** an activated unit to see where it can go: **blue** circles for normal
     movement, **light blue** for hexes it reaches only by strategic movement along roads,
     a dashed ring on the hex it started from. Any circled hex is a legal end of its move.
   * **The red ATK badge** is your own marker of who is going to attack: **Mark attacked** /
     **Clear attacked** (Ctrl+Shift+A / Ctrl+Shift+Z) in a unit's right-click menu. The AI
     never sets it. When your attack is made the badges of the units that made it come off;
     the **Clear ATK** toolbar button takes every badge off at once.
   * **A faint red cross** lies over a hex that has been attacked and still holds its
     defenders: it cannot be attacked again in this activation (10.1). It goes when they
     retreat out of it, or when the next activation starts.
   * The AI's commands are part of VASSAL's normal right-click menu; no second menu opens.
   * **Dialogs** - whenever a decision is yours, a small window asks, with the AI's suggestion
     already ticked (OK takes it): your chits each turn, which unit takes a step loss (yours
     when the AI attacks you, and your own attack losses), who advances into an emptied hex and
     whether a panzer goes a second hex, and as the Soviet: the new army chit, where to build
     the fortress and whether to remove a Stand Fast marker.
   * **Your reinforcements** - drag them from the Available box to a listed railroad hex, or
     just press Next and they are placed for you.
   * **Manstein / Zhukov** - when you hold an interrupt chit and a chit is drawn, the chat asks;
     press the **Manstein** (or **Zhukov**) button to play it, or Next to let the draw stand.
4. Everything else - chit selection, random draws, the AI's turns, supply checks, fortresses,
   Stand Fast, the End Phase, city control and the victory points - happens automatically.
   **End turn** plays out the rest of the current turn. The game ends after the turn 9 Supply
   Check and the chat shows the score (the Axis needs 54 VP).

The app's state is stored inside the game, so **File > Save** and loading a save later picks
up exactly where you were. `Stop AI (no window).bat` stops the sidecar; `Quit AI` does too.

**In a web browser:** `web/` runs this same VASSAL + AI in a container and shows it in a
browser tab - from GitHub with nothing installed (Codespaces:
https://codespaces.new/treadstonejason/vassal-api?quickstart=1), on your PC (Docker Desktop, then `web/Start web version.bat`, then
http://localhost:6080) or on a server to play from any device. See `web/README.md`.

**To watch the AI play itself:** start a Leningrad game and press **Watch AI** on the toolbar. Both sides play with short
pauses, and the map follows the active HQ. The same button pauses (after the chit in play) and goes on; while paused, Next
plays one chit. **I=Axis** or **I=Soviet** gives you that side at any point of the game. It counts for this game only: your
next game has your usual side again.

---

# VASSAL AI Bridge for A Victory Awaits (Leningrad scenario)

VASSAL has no API of its own. This package adds one: a small plugin inside the module opens a
local web API (`http://127.0.0.1:8765/api`) that lets any program read the game and make moves
in it, plus a Python toolkit and full map data for the Leningrad scenario.

```
module/AVA-v1_31_3_-AI.vmod   the module with the bridge built in (AVA-v1_31_3_.vmod: the original)
launch/                       AVA AI.bat (start everything), launch_vassal.ps1, Stop AI.bat
bridge/                       the plugin: Java source, add_ai_bridge.py (builds the -AI module)
python/ava_control.py         the AI sidecar: runs the game in VASSAL, the AI plays its side
python/ava_ai.py              the AI itself (one set of weights per side)
python/ava_engine.py          the rules engine: movement, combat, supply, victory ...
python/ava_leningrad.py       map, units, tables (TEC, CRT, turn track) and the live board
python/ava_sim.py             a fast simulator of the same rules, for testing and training
python/ava_actions.py         the legal options at each decision point (menus, tests)
python/vassal_bridge.py       Python client for the bridge API (any module)
python/ava_setup.py           fits the German setup to the Soviet one (4.0 #2)
python/train_league.py        trains one side against several kinds of opponent
python/train.py               the older self-play trainer -> weights_trained.json
python/opponents.py           scripted test opponents (the river line)
python/playoff.py             the AI plays itself in the simulator and prints the results
python/autoplay.py            the AI plays both sides in VASSAL (to watch)
python/test_rules.py          rulebook conformance tests (227)
python/selftest.py            engine checks against the rulebook's worked examples (46)
python/audit_game.py          plays whole games and flags any rule broken along the way
learner/                      an experiment: an AI that teaches itself the game (own README)
gpu-lab/                      a copy of the user's side project: C++ and graphics card experiments
data/                         terrain, hexsides, units and deployment for the Leningrad map
rules/                        the rulebook (PDF) and its text
map-editor/                   a viewer/editor for the map data
```

## 1. Set up

1. Open `AVA-v1_31_3_-AI.vmod` in VASSAL **3.8 or newer** (the plugin calls
   `Zone.getCenter()`, which 3.7.x does not have, so on 3.7 it fails at the first
   `/api/maps` call). The chat window shows
   `AI Bridge 1.0.0 listening on http://127.0.0.1:8765/api`.
2. Python 3.8+ with nothing to install. From the `python` folder:

```python
from ava_leningrad import Leningrad
g = Leningrad()                       # finds the running bridge
g.start("Soviet")                     # Leningrad scenario, seated as Soviet (or start it by hand)
v = g.view()
print(v.turn(), [u.label for u in v.units("Soviet")][:5])
```

The copy keeps the module's name and version, so it can still play online against the
original module. To add the bridge to another version of the module (or any other module):
`python bridge/add_ai_bridge.py "SomeModule.vmod"`.

## 2. Playing against the AI

See "How to play" at the top. The sidecar (`ava_control.py`, started by `AVA AI.bat`) sits in
VASSAL's Solo seat, so it can move the AI's pieces, and remembers which side is yours.

### How the AI decides (look-ahead)

On Windows the Germans are led by a general written in C++ (`python/general/`, explained in
`general/README.md`): up to 48 ideas per decision, each played on for two turns. The Soviets, and the
Germans wherever that file cannot run, plan every activation with a look-ahead
(`ava_search.SearchPolicy`):

1. The sidecar copies the live board into the simulator (`SimGame.from_live`): every unit,
   city control, the chits still in the cup (in an unknown order), held interrupts.
2. The AI tries 10 or 11 plans on copies of that board: its normal play, an all-out attack, a
   cautious one, a push for the cities, holding the line, one big attack, many attacks,
   maneuver only and guarding the railroad; for the Germans also a race for a bridge, for the
   Soviets holding the river or leaving it. Each is the trained policy with a few
   preferences turned up or down.
3. Each copy is played on to the end of the turn - the opponent's activations, the Supply
   Check and the rest of the cup included - twice, with different dice and draw orders; every
   plan gets the same dice, so they are compared fairly.
4. The position each copy ends in is scored by a model of "Axis VP at the end of the game"
   (`ava_value.py`, fitted on hundreds of self-play games: VP so far, strength, units out of
   supply, how close the Axis is to each city and how well it is defended, ...).
5. The plan with the best average is played for real (with the real dice). It must beat the
   normal plan by half a VP, so two rolls of the dice do not pull the AI off its usual play.

The chat says which plan it chose. Set `AVA_LOOKAHEAD=0` before starting the sidecar to play
without it (faster, weaker). `python bench_search.py` measures what it is worth.

### Supply lines (3.3)

The Axis LOC runs along the railroad and then at most 6 hexes; it may not pass through a hex
in a Soviet ZOC unless an Axis unit is in it. So one Soviet unit that slips behind the front
and stands on the railroad, or next to an empty stretch of it, cuts off everything beyond -
often most of the army, a step loss each at the next Supply Check (11.1). The AI knows this:

* `ava_engine.loc_cut_values()` lists the hexes where one enemy unit would cut the Axis line,
  with how many Axis units each would cut off.
* The **Axis** rewards units (and reinforcements, which arrive on the railroad) for standing on
  or next to such a hex when a Soviet unit can reach it with its next move (`rail_guard`),
  and an attack on a unit that has cut the line is worth every unit it reconnects
  (`loc_cut`, `ava_engine.loc_openers()`).
* The **Soviet** AI heads for those hexes itself (`raid`), so self-play training meets the
  threat; the Axis look-ahead's trials assume a Soviet player who goes for the railroad
  (`AVA_ROLLOUT_RAID`, default 0.6; 0 turns it off).
* `python bench_raid.py` plays the Axis against an ordinary Soviet and against a test
  opponent that sends its units round to cut the railroad (the "supply-cutter" - a benchmark
  opponent only, not part of the game), and reports Axis supply losses, wins, and how many
  Axis units one Soviet move could cut off.

### The major river (9.2)

A unit cannot cross a major river away from a bridge if either hex is in an enemy ZOC. So Soviet
units on the hexes behind the three bridges (1419 Riga, 1921, 2324), and a few more standing one hex
back from the rest, close the whole river. Both sides know this (`ava_ai.river_map`): the Soviet AI
holds the bridges and the hexes that shut the other crossings (`bridge_hold`, `river_hold`), the
German AI heads for the weakest bridge early (`bridge_race`) and values ground across the river
(`bridgehead`). Both were trained against each other and against a scripted opponent that holds
the line (`opponents.RiverLinePolicy`, a test opponent only).

### The setup (4.0)

Each side's units are placed by `ava_engine.Deployment.solve()`: the setup found best by
`python optimize_deployment.py` (stored in `data/leningrad_ai_deployment.csv`) when there is
one, else a legal fill-in. The optimiser tries swapping units within each formation's zone,
plays every candidate through the surprise attack and the first turns on the same dice, and
keeps what the VP model rates better for that side.

You set up first as the Soviet (4.0 #2). If your setup differs from the usual one, the German AI
tries about 100 legal changes to its own against it (`ava_setup.py`, about 40 seconds) and uses
one only if it does better twice, on fresh dice.

## 3. What the AI can see and do

Everything goes through VASSAL the way a mouse does: moves are snapped, stacked, reported in
the log and sent to the opponent (online or into a PBEM log). The bridge refuses what the
seat may not do (moving the other side's units, using their menus) and hides what the seat
may not see (masked chits show only as "Soviet Chit"/"Axis Chit", face-down cup).

| Endpoint | What it does |
|---|---|
| `GET /api/info` | module, side, players, game open, revision counter |
| `GET /api/maps` · `GET /api/grid?map=Maps&board=Leningrad` | boards, boxes (zones), every hex centre |
| `GET /api/pieces` · `GET /api/piece?id=` | all visible pieces: hex, box, stack, properties, menu commands |
| `GET /api/decks` | the chit cup (Draw Pile) |
| `GET /api/log?since=N` · `GET /api/wait?since=REV` | chat/move log; long-poll until something changes |
| `POST /api/move` | `{"piece": id, "location": "0725"}` (or a box name, or `map`, `x`,`y`) |
| `POST /api/command` | `{"piece": id, "command": "Flip"}` - any right-click menu item |
| `POST /api/chat` · `/api/button` · `/api/key` | chat; click a toolbar button (e.g. `1d6`); hotkeys |
| `POST /api/side` · `/api/game/new` · `/api/game/save` · `/api/game/load` · `/api/replay/step` | seats, games, PBEM log replay |

POST requests need the header `X-AIBridge: 1`; the server only listens on 127.0.0.1 and refuses
browser cross-site requests.

## 4. Rules built into `ava_leningrad.py`

Scenario 18.1 (chits, turn track, 54 VP, 9 turns, fortresses), stacking 2 (3.1), command range
4 and activation (8.1-8.3), ZOC (3.2), the Terrain Effects Chart (movement costs mech/foot,
column shifts, rivers, roads, major rivers), the CRT and odds/shift rules (10.3-10.4) with
`odds_column()` / `result_distribution()`, and `View.reachable(unit)` - a movement search
using terrain, hexsides, enemy ZOC, the start line and stacking.

`View.activated_by()` uses `HexMap.command_range()`, not hex distance: rule 8.2 makes command
range a path that impassable terrain and all-sea hexsides block. On this map that matters -
for a hex such as 0904 the radius answer includes 60 hexes the path answer does not.
`Leningrad.move()` re-reads the board first and refuses a destination that is enemy-held or
already at the stacking limit, because VASSAL itself does not enforce 3.1.

## 5. The rules engine: `python/ava_engine.py`

Rules as facts and plans, with no strategy in them - it says what is legal and what would
happen, never what to do.

| Rule | What it does |
|---|---|
| 4.0 | `Deployment`: checks the setup, solves a legal one, applies it (area hexes must each hold a unit, range hexes need not, a deployment hex takes 1-2, HQ on its hex) |
| 8.1-8.2 | `command_range_hexes()`, `activated_units()` (with the 17.5 ten-mechanized cap) |
| 9.3 | `reachable_strategic()` - half MP along roads only, never rail, never through an enemy ZOC |
| 3.3 / 11.0 | `Supply` and `supply_check()` - Axis rail then six hexes, Soviet unlimited but never across the start line |
| 10.2-10.5 | `plan_combat()`, `resolve_combat()`, `step_loss_plan()`, `broken_unit_goes_to()` |
| 10.6-10.7 | `retreat_plan()`, `max_advance()` |
| 12.0-12.2 | `reinforcement_hexes()`, `reinforcements_due()` |
| 15.1 | `surprise_attack()` |
| 16.1-16.3 | `vp_score()`, `initial_control()` (rule 3.4, by cutting the map along the start line) |
| 18.1 | `zhukov_available()`, `interrupt_cancellable()` |

Not implemented: executing combat results on the board (who takes a step loss, where a unit
retreats and whether it advances are the owning player's choices, so they come back as plans),
the Zhukov/Manstein interrupt plumbing beyond the predicate, and the campaign game.

`python/selftest.py` checks this engine against the rulebook's own worked examples and then,
with `--live`, against a running module: `python selftest.py --live`.

## 6. The map data

The module stores no terrain - only the printed map picture - so the data was read from the
map: the VASSAL grid was calibrated to the printed hexes (VASSAL's own grid is up to 9 px off),
each hex's terrain read from the art at its centre (woods spilling over a hexside doesn't count),
every land hex then checked by eye, and rivers, roads, railroads, the start line and the
scenario border traced from their line colours onto hexsides.

- Rechecked by hand against the printed map (2026-12-15): terrain, the play area, rivers,
  roads, railroads, the start line, the scenario border and the supply sources. 1,148 hexes
  are in the Leningrad play area (inside the thick black border); Axis supply sources 0129,
  0130, 0133; Soviet supply sources 3602 (Leningrad), 4401, 5504, 5509, 5513, 5518. The `border` column of
  `leningrad_hexsides.csv` marks the thick black border's hexsides (for reference - the rules
  use `in_play` in `leningrad_terrain.csv`).
- `data/leningrad_map_check.jpg` is a picture of the first, automatic trace - before the
  recheck - so it no longer matches the data.
- Unit strengths are printed on the counters, not stored in the module, so
  `data/leningrad_units.csv` has them read off the counter art (rule 2.2: mechanized
  counters print attack-defence-movement; foot and HQ counters print one combat strength,
  used for both attack and defence, then movement). `front_image`/`back_image` name each
  counter's picture in the module so every value can be checked against the art.
