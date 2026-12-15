# Rules audit - every rule of the Leningrad scenario against the code

Done by reading the rulebook (`rules/rules_text.txt`, checked against the page images) rule by
rule and finding each rule's code in the three places that apply rules:

* **engine** - `python/ava_engine.py` (the rules themselves), `python/ava_leningrad.py` (map, movement)
* **live** - `python/ava_control.py` (runs the game in VASSAL, checks your moves and attacks)
* **sim** - `python/ava_sim.py` (the simulator the AI trains in and looks ahead with)

Status: ✅ correct · 🔧 was wrong, fixed in this audit · ➖ does not arise in the Leningrad
scenario · ⚠️ known limit / your decision.

Tests: `python test_rules.py` (148), `python selftest.py` (46), `python audit_game.py --games 8`
(plays simulated games and checks every move, attack, retreat, advance, reinforcement and
score against the rules: 0 violations).

## Fixed in this audit

| Rule | What was wrong | Fixed in |
|---|---|---|
| 8.1 / 8.2 | Units activated when the chit was drawn lost their activation (could not attack) once the HQ moved out of range. Activation is fixed at the draw. | live |
| 10.1 + 9.1 | Soviet units could attack across the red start line (a hexside they may never move across, so prohibited for attacks). 30 such pairs exist at setup - the Soviet AI did it on turn 1. | engine, live, AI, sim |
| 12.1 | Reinforcements could arrive behind enemy lines: their railroad line was not stopped by enemy units or enemy ZOCs (12.1: not even ZOCs with friends in them), and Soviet lines could cross the start line. | engine (live, sim, AI all use it) |
| 10.6 | Retreats: could leave the scenario's play area (= off the map); the extra hexes to avoid overstacking skipped the start line, river, play-area and ZOC-step-loss checks; and the choice put "towards supply" before "avoid step losses", the reverse of 10.6(6) and its worked example. Now every legal path is compared: avoid elimination, then step losses, then overstacking, then nearest to supply. | engine |
| 3.4 | Cities a unit passed through while retreating did not change hands. | live, sim |
| 11.1 | "Soviet units check supply first": the Soviet losses were not taken before the Axis check, so a Soviet unit eliminated for supply could not reopen an Axis line. | engine, live, sim |
| 2.1 + 3.3 | (2026-12-14) An LOC could be traced through hexes outside the scenario's black border, which 2.1 calls "off the map": at the start the Axis trace reached 27 such hexes and the Soviet 508, so a line could go round the outside of a block (and the 10.6 #6 "towards supply" distances used them too). `Supply.passable()` now keeps to the play area. In 49 positions from simulated games no unit was in supply only that way, but a few Axis cut hexes near the western edge were hidden by it. Found by the desktop session checking the user's retreat-across-the-border report. | engine (live, sim, AI all use it) |
| 14.3 | The simulator made new fortress markers from nothing; the countermix has three and an eliminated one never returns. | engine, sim |
| 7.3 | You could play Manstein only after a Soviet chit. He may replace any drawn chit: the Supply Check now asks too, and for your own chit press Manstein at the start of the activation, before moving. | live |
| 7.3 / 18.1 | The engine forbade Manstein to cancel a drawn Soviet Reinforcements chit under Zhukov's Command; 18.1 says the reverse (Zhukov cannot cancel Manstein), which holds by itself. | engine, tests |
| 10.7 | The second advance hex: the live game wrongly barred unbridged major rivers (only prohibited hexsides are barred) and neither the live game nor the AI barred the start line for Soviet units. One shared rule now. | engine, live, AI |
| 14.2 | A fortress is "treated as a combat unit": its owner chooses which takes each step. You are now asked (fortress suggested first) when the AI attacks your fortified hex. | live |
| 11.2 | Not implemented. At each Supply Check you (as the Axis) may withdraw units that can trace an LOC to the Available box - one dialog, "No withdrawals" ticked. | live |
| 9.1 | Units move one at a time: a unit's move is over once the next unit starts. The audit first enforced this (only the last unit moved could be corrected); the user had it removed on 2026-12-15 - see the 9.1 row below. | (not enforced) |

## Reported from play after the audit

| Rule | Report | Finding | Status |
|---|---|---|---|
| 2.1 + 10.6(3)/(7) | "A unit retreated across the black game border" (user, 2026-12-14). | 2.1: "The thick black borders indicate the play area ... Any hexes outside of the play area are 'off the map'"; 10.6(3): units that have no choice but to retreat off the map are destroyed. The game was played on code from before this audit: its retreat check was only "on the grid and not water" (desktop folder at `7ff8078` until the evening of 2026-12-14; the user's Codespace until it is rebuilt). Fixed in this audit (10.6 above). Checked again: the `in_play` marks in `data/leningrad_terrain.csv` match the printed thick black border hex for hex (no in-play hex beyond it), and every path that places a unit checks the play area - movement, strategic movement, retreat (also the extra overstacking hexes), advance after combat, reinforcements. | ✅ new tests: a retreat from each of the 104 border hexes stays inside; a unit at 0533 whose only open neighbours lie beyond the border is destroyed. Both fail on the old retreat check. |
| 2.1 + 3.3 | (found while checking the above) | Supply lines (`Supply.passable`) are traced through hexes outside the play area: at the start the Axis reach includes 27 such hexes, the Soviet 508 - an LOC can go round the outside of the border. 3.3 names no map edge, but an LOC is "a path of contiguous hexes" and those hexes are off the map (2.1). | 🔧 fixed in `ccf47bf` - see the 2.1 + 3.3 row in "Fixed in this audit" |

## Rule by rule

| Rule | Status | Where / notes |
|---|---|---|
| 3.1 Stacking (2, both sides never mixed, at the end of placement, movement, retreat, advance; not during movement) | ✅ | `View.stack_room`; move checker per unit, movement passes through full hexes; retreat goes on (10.6 #5); advance checks room |
| 3.2 ZOC (six hexes, not into sea, across major rivers) | ✅ | `View.enemy_zoc`; fortress hexes free of enemy ZOC (14.2) |
| 3.3 LOC (no enemy hex, EZOC only with a friend in it, may end in EZOC, no lake/sea, Soviet not across start line, Axis rail + 6) | ✅ | `Supply`; mountains ➖ (none on the Leningrad map). Re-read against the rulebook 2026-12-14; an LOC stays inside the play area (2.1, fixed that day). The AI's `loc_cut_values` / `loc_openers` only look ahead with these rules; they change no rule |
| 3.4 City control (start line split, then last to enter) | ✅ 🔧 | retreat paths fixed; ⚠️ ordinary moves: VASSAL only tells where a unit started and stopped, so a city you pass through without stopping is not credited - stop in it |
| 4.0 Setup (zones, area/range/hex, HQ hex, Soviet first, full strength) | ✅ | `Deployment`; tests. The AI's optimised setup (`data/leningrad_ai_deployment.csv`) is used only if `violations()` finds it legal |
| 5.0 Sequence, End Phase (turn track units to Available) | ✅ | live `_turn_track_arrivals`, sim `begin_turn` |
| 6.1-6.3 Selection (SU/GER numbers, Supply Check always, Reinforcements must be picked, Manstein held and counted) | ✅ | tests |
| 7.1-7.3 Drawing, resolution, Manstein (any chit; before the End Phase if unused) | ✅ 🔧 | see fixes |
| 8.1 Activation (all in range, any formation, once per activation, HQs never activate HQs) | ✅ 🔧 | |
| 8.2 Command range 4, fixed at activation, not across impassable/sea | ✅ | `HexMap.command_range` |
| 8.3 Nationality | ➖ | all Axis units in this scenario are German |
| 9.1 One unit at a time, normal or strategic, Soviets never across the start line | ⚠️ | house rule, by choice: you may move your units in any order and correct any of them until you attack or press Next; each is always checked from where it started the activation |
| 9.2 TEC, minor river +1, road 1 MP, EZOC +2 in / +2 out, major river (start adjacent, all MP, no EZOC either side, bridge exempt) | ✅ | `View.reachable`; TEC checked against the printed chart |
| 9.2 Mountains | ➖ | none on the map |
| 9.3 Strategic movement (½ MP, start on road, stay on it, no EZOC, no railroads) | ✅ | `reachable_strategic` |
| 10.0/10.1 Combat basics (adjacent, empty hexes not attackable, unit once, hex once, stacks together, prohibited hexsides) | ✅ 🔧 | `may_attack` |
| 10.2 Declare all attacks, then resolve in any order | ⚠️ | kept as a house rule, by choice: your attacks are made one at a time and you see each result before the next (the rule has all attacks declared before any is rolled) |
| 10.3 Strength (river halving bridge or not, retreated units add no defence, supply no effect), ratio rounding, 10:1 cap before shifts, below 1:1 cancelled | ✅ | `plan_combat`, `odds_column_exact`; CRT checked cell by cell |
| 10.4 Results | ✅ | |
| 10.5 Step losses, owner chooses | ✅ | dialogs for you; ⚠️ a retreat's ZOC loss and supply losses hit one known unit (no choice to make) |
| 10.6 Retreats | ✅ 🔧 | ⚠️ the path is chosen for you by 10.6 #6 (which almost always leaves one best path) |
| 10.7 Advance (vacated hex first, foot 1, mech 2 unless the first hex caps it, EZOC ignored, stacking) | ✅ 🔧 | `max_advance`, `second_advance_hexes` |
| 10.8 Eliminated units (Soviet foot/HQ to Available, the rest to Eliminated) | ✅ | `broken_unit_goes_to` |
| 11.1 Supply (step loss, Eliminated box, Soviet first, Axis from turn 4) | ✅ 🔧 | |
| 11.2 Axis withdrawal to Available | 🔧 | new dialog; they return at full strength (same ruling as 12.3) |
| 11.3 / 14.1 Fortress (friendly major city with LOC, not next to an enemy, +1 then +2, two steps a hex; 18.1: one step a check, three hexes) | ✅ | `can_build_fortress` |
| 12.1 Reinforcement hexes | ✅ 🔧 | |
| 12.2 Number, excess lost; 18.1 3PzG on top on turn 7 | ✅ | |
| 12.3 Soviet foot/HQ return, mech and supply losses never | ✅ 🔧 | they return at full strength (user's ruling 2026-12-15; the rulebook only says "normal reinforcements") - before, they came back on their reduced side |
| 13.0 HQs (ZOC, combat, no activation off the map, Soviet HQ to Available, supply loss final) | ✅ | |
| 14.2 Fortress effects (1 per step, no EZOC, no stacking, combat losses only, R/RR to steps) | ✅ 🔧 | owner's choice added |
| 14.3 Restrictions, countermix | ✅ 🔧 | |
| 15.1 Surprise attack (Panzergruppe formation only, no movement, rivers ignored; Axis no supply checks turns 1-3) | ✅ | |
| 15.3 19th Army, 15.4 Strategic Reserve, 17.x optional rules | ➖ | not in this scenario / optional (off) |
| 16.1 VP (10/5 per city with/without LOC to the map edge, German mech on board, Soviet mech eliminated) | ✅ | `vp_score`; the auditor recounts every game |
| 16.2 Stand Fast (bonus 5/2; removal from turn 6, one per check, Soviet city with LOC) | ✅ | |
| 16.3 Breakthrough (10/5 for at least one Soviet supply source, not per hex) | ✅ | |
| 18.1 Leningrad (chits by turn, fortresses, Zhukov's Command from the turn after it is declared, game ends after the turn 9 Supply Check, 54 VP) | ✅ | |
