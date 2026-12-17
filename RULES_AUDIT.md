# Rules audit - every rule of the Leningrad scenario against the code

Done by reading the rulebook (`rules/rules_text.txt`, checked against the page images) rule by
rule and finding each rule's code in the three places that apply rules:

* **engine** - `python/ava_engine.py` (the rules themselves), `python/ava_leningrad.py` (map, movement)
* **live** - `python/ava_control.py` (runs the game in VASSAL, checks your moves and attacks)
* **sim** - `python/ava_sim.py` (the simulator the AI trains in and looks ahead with)

Status: ✅ correct · 🔧 was wrong, fixed in this audit · ➖ does not arise in the Leningrad
scenario · ⚠️ known limit / your decision.

Tests: `python test_rules.py` (227), `python selftest.py` (46), `python audit_game.py --games 8`
(plays simulated games and checks every move, attack, retreat, advance, reinforcement and
score against the rules: 0 violations).

## Final rulings by the user (settled 2026-12-16)

These are decided. A reviewer may note them, but they are not findings: do not change them, and do
not ask about them again, unless the user brings them up. Each has a test that fails if it is undone.

| Rule | Ruling | Against the rulebook? |
|---|---|---|
| 10.2 | Attacks are made one at a time; you see each result before choosing the next. Both sides. | Yes, a house rule (all attacks are declared first) |
| 9.1 | Any activated unit may be moved again, in any order, until you attack or press Next - never further than one legal move from where it started. | Yes, a house rule (one unit finishes before the next starts) |
| 11.2, 12.3 | Units return from the Available box at full strength. Both sides. | No, the rulebook does not say |
| 10.7 | The second hex of an advance after combat does not cross a major river without a bridge. Both sides. The first hex, the one just won, may still be entered across the river (the rulebook says so). | Yes, a house rule (the rulebook bars it only for retreats) |
| p. 4, 7.3, 8.1 | 4PzG activates twice a turn, by its own chit and by Manstein, with the same units both times. | No, the rulebook contradicts itself here |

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
| 12.1, 9.3 | (2026-12-16) Four railroad hexsides of the printed map were missing in the data (1905-2006, 4212-4312, 4312-4413, 4413-4513), so Tallinn could get no reinforcements by rail. All railroads have since been compared with the map. | data (all use it) |
| TEC, 3.2, 8.2, 9.2, 10.1, 10.6, 10.7 | (2026-12-17, from the user's game) A lake can be neither entered nor crossed, and the map draws the lakes along hexsides: 22 lake shores run between two land hexes of the play area (Lake Peipus and Pskov, Vortsjarv, Ilmen, Seliger, the Memel strait, Neva Bay - compared with the printed map). The map editor had marked them (`border` in `leningrad_hexsides.csv`) but no code read the mark, so units moved, attacked, retreated and exerted ZOC across them (27A181 went 2612 -> 2712). Now the two hexes are not neighbours (`HexMap.lake_sides`), in the C++ generals too (`general/update_map.py`). Command range (8.2) also crossed water: the hexes outside the play area are the open sea, the Gulf of Riga and the open lakes, and the path went through them (1016 -> 1418 across the gulf, 2612 -> 2711 across Lake Peipus; 120 of 1133 ranges were wrong). It now stays on land inside the play area. | data, engine, live, sim, generals |
| 14.3 | The simulator made new fortress markers from nothing; the countermix has three and an eliminated one never returns. | engine, sim |
| 7.3 | You could play Manstein only after a Soviet chit. He may replace any drawn chit: the Supply Check now asks too, and for your own chit press Manstein at the start of the activation, before moving. | live |
| 7.3 / 18.1 | The engine forbade Manstein to cancel a drawn Soviet Reinforcements chit under Zhukov's Command; 18.1 says the reverse (Zhukov cannot cancel Manstein), which holds by itself. | engine, tests |
| 10.7 | The second advance hex: the live game wrongly barred unbridged major rivers (only prohibited hexsides are barred) and neither the live game nor the AI barred the start line for Soviet units. One shared rule now. (Since 2026-12-16 unbridged major rivers are barred again, as a house rule: see Final rulings.) | engine, live, AI |
| 14.2 | A fortress is "treated as a combat unit": its owner chooses which takes each step. You are now asked (fortress suggested first) when the AI attacks your fortified hex. | live |
| 11.2 | Not implemented. At each Supply Check you (as the Axis) may withdraw units that can trace an LOC to the Available box - one dialog, "No withdrawals" ticked. | live |
| 9.1 | Units move one at a time: a unit's move is over once the next unit starts. The audit first enforced this (only the last unit moved could be corrected); the user had it removed on 2026-12-15 - see the 9.1 row below. | (not enforced) |

## Reported from play after the audit

| Rule | Report | Finding | Status |
|---|---|---|---|
| 2.1 + 10.6(3)/(7) | "A unit retreated across the black game border" (user, 2026-12-14). | 2.1: "The thick black borders indicate the play area ... Any hexes outside of the play area are 'off the map'"; 10.6(3): units that have no choice but to retreat off the map are destroyed. The game was played on code from before this audit: its retreat check was only "on the grid and not water" (desktop folder at `7ff8078` until the evening of 2026-12-14; the user's Codespace until it is rebuilt). Fixed in this audit (10.6 above). Checked again: the `in_play` marks in `data/leningrad_terrain.csv` match the printed thick black border hex for hex (no in-play hex beyond it), and every path that places a unit checks the play area - movement, strategic movement, retreat (also the extra overstacking hexes), advance after combat, reinforcements. | ✅ new tests: a retreat from each of the 104 border hexes stays inside; a unit at 0533 whose only open neighbours lie beyond the border is destroyed. Both fail on the old retreat check. |
| 2.1 + 3.3 | (found while checking the above) | Supply lines (`Supply.passable`) are traced through hexes outside the play area: at the start the Axis reach includes 27 such hexes, the Soviet 508 - an LOC can go round the outside of the border. 3.3 names no map edge, but an LOC is "a path of contiguous hexes" and those hexes are off the map (2.1). | 🔧 fixed in `ccf47bf` - see the 2.1 + 3.3 row in "Fixed in this audit" |

## Second review (2026-12-15)

The user brought a review of ten points (`AVA_RULES_REVIEW.md` in the desktop folder). Each was
checked against the rulebook text and the code:

| # | Point | Finding |
|---|---|---|
| 1 | 4PzG activating the same unit twice (8.1: "each time by a different headquarters") | Kept: "Panzergruppe HQ have two command chits ... and so can be activated twice each turn" (p. 4), and 17.6 (optional) only adds a supply condition for "its second activation of the turn". The text is in tension and no official ruling was found; the user confirmed on 2026-12-16 that twice a turn, with the same units, is how it is meant. |
| 2 | 6.1: the AI's look-ahead knew which chits the enemy had put in the cup | 🔧 Was wrong. It matters from turn 4 on, for the Soviet only (the Axis always selects everything). In 16 test positions the forecasts changed with the secret in 9 and the plan chosen in 2. |
| 3 | 18.1: Zhukov's Command a turn late in the live game | 🔧 Was wrong: it was noticed only at the next selection. The choice to hold the chit was also made for you. |
| 4 | 10.2: attacks declared one at a time | House rule, kept. |
| 5 | 3.4: a city passed through was not taken | 🔧 Was a known limit; now credited. |
| 6 | 10.6 #5: at most six extra hexes, no backtracking | 🔧 Never mattered in 854 retreats (1 worse path on 1,500 crowded made-up boards); the search is now exact. |
| 7 | 10.6: equally good retreats chosen for you | 🔧 Was wrong; this file used to say it is rare, and it is not. |
| 8 | 9.1: changing earlier moves | House rule, kept. |
| 9 | 6.2: the simulator left out the chits of absent HQs | 🔧 Was wrong. |
| 10 | Full strength on return from the Available box | The user's ruling, kept. 4.0 #5 sets every unit up at full strength, 11.2 and 12.3 return them as "normal reinforcements"; nothing says reduced. |
| - | Found while checking: a city entered and then left again by taking the move back stayed captured; and a city an AI unit entered and left within one run of AI chits could be missed | 🔧 Both fixed (3.4). |

## Rule by rule

| Rule | Status | Where / notes |
|---|---|---|
| 3.1 Stacking (2, both sides never mixed, at the end of placement, movement, retreat, advance; not during movement) | ✅ | `View.stack_room`; move checker per unit, movement passes through full hexes; retreat goes on (10.6 #5); advance checks room |
| 3.2 ZOC (six hexes, not into sea, not across a lake shore, across major rivers) | ✅ | `View.enemy_zoc`; fortress hexes free of enemy ZOC (14.2) |
| 3.3 LOC (no enemy hex, EZOC only with a friend in it, may end in EZOC, no lake/sea, Soviet not across start line, Axis rail + 6) | ✅ | `Supply`; mountains ➖ (none on the Leningrad map). Re-read against the rulebook 2026-12-14; an LOC stays inside the play area (2.1, fixed that day). The AI's `loc_cut_values` / `loc_openers` only look ahead with these rules; they change no rule |
| 3.4 City control (start line split, then last to enter) | ✅ 🔧 | a city on the way counts too: VASSAL only tells where a unit started and stopped, so the unit is taken to use the legal route (9.2, 9.3) that enters the most cities - passing through costs it nothing. Taking a move back gives the city back. Not tracked on the way: plain towns, which nothing in this scenario depends on |
| 4.0 Setup (zones, area/range/hex, HQ hex, Soviet first, full strength) | ✅ | `Deployment`; tests. The AI's optimised setup (`data/leningrad_ai_deployment.csv`), and the German one fitted to yours (`ava_setup.py`), are used only if `violations()` finds them legal |
| 5.0 Sequence, End Phase (turn track units to Available) | ✅ | live `_turn_track_arrivals`, sim `begin_turn` |
| 6.1-6.3 Selection (secret; SU/GER numbers, Supply Check always, Reinforcements must be picked, Manstein held and counted) | ✅ 🔧 | the AI's look-ahead guesses the enemy chits it has not seen (`SimGame.hide_from`); a chit whose HQ is off the map may be selected (13.0), live and sim alike (`ava_engine.chit_pool`) |
| 7.1-7.3 Drawing, resolution, Manstein (any chit; before the End Phase if unused) | ✅ 🔧 | see fixes |
| 8.1 Activation (all in range, any formation, once per activation, HQs never activate HQs) | ✅ 🔧 | |
| 8.2 Command range 4, fixed at activation, not across impassable/sea (a path on land inside the play area, 2026-12-17) | ✅ | `HexMap.command_range` |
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
| 10.6 Retreats | ✅ 🔧 | several end hexes are often equally good by 10.6 #6 (39% of 854 retreats in 30 simulated games): you are asked which; the AI takes the first |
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
| 18.1 Leningrad (chits by turn, fortresses, Zhukov's Command, game ends after the turn 9 Supply Check, 54 VP) | ✅ 🔧 | Zhukov's Command is declared the moment an Axis unit gets next to Leningrad; from the next turn you choose each turn to hold the Reinforcements chit or put it in the cup. ⚠️ a unit that only drives past Leningrad and ends its move elsewhere does not trigger it |
