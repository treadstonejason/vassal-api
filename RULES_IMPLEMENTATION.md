# Rules implementation audit — every numbered point in the AVA rulebook

Legend: **✅** implemented · **⚠️** partial / approximation · **❌** not implemented · **—** not applicable to the Leningrad scenario

Files: `ava_leningrad.py` (library/data), `ava_engine.py` (rules engine), `ava_sim.py` (game loop),
`ava_ai.py` (policy), bridge plugin (Java, unchanged).


## Live play (ava_control.py) - what the game director now does

Checked against all 16 rulebook pages, the Charts & Tables card (CRT) and the Leningrad Display
(turn track), which the code's tables match exactly.

| Rule | Live play now |
|---|---|
| 4.0(2) | Soviet deploys first; AI side solved and placed; the human side is placed legally, may be rearranged, and is validated before play goes on |
| 5.0 / 7.1 | Selection, random draw from the cup (the deck top was not random), resolution, used box, End Phase; never skips or repeats a chit |
| 5.0(5) / 18.1 | Axis units on the turn space entered go to Available; the three 3PzG units enter with the turn 7 Axis Reinforcements |
| 6.2 / 18.1 | Turn-track chit counts; Reinforcements chit mandatory; one more Soviet army chit (34A/3SA/52A/54A) on each of turns 4-7 |
| 6.3 / 7.3 | Manstein is held in hand (tracked in the game, not by box), offered as an interrupt after each Soviet draw, played before the End Phase if unused |
| 18.1 Zhukov | Declared when an Axis unit reaches a hex next to Leningrad; from the next turn the Soviet Reinforcements chit is held and may interrupt; Manstein cannot cancel it |
| 8.1-8.2 / 9.x | Human moves are checked against the activated units, movement allowance (TEC, ZOC, rivers, strategic movement) and stacking; movement ends at the first attack |
| 10.x | Combat with the module's die; the human picks attacker step losses, advances and mechanized second hexes by right-click |
| 11.0 / 15.1 / 14.1 / 16.2 | Supply check Soviet first, Axis exempt on turns 1-3, supply eliminations to the Eliminated box; one fortress step per check from turn 4 (max 3 hexes); one Stand Fast removal per check from turn 6 |
| 3.4 / 16.x | City control follows the last unit in, so captured cities and breakthrough hexes score; the game ends after the turn 9 Supply Check with the 54 VP test |

Still automatic for the human (no dialog yet): chit selection (6.1), supply-check fortress and Stand Fast choices for a human Soviet, and the defender's step-loss choice when the AI attacks (10.5) - the rules engine picks.

---

## 1.0 Introduction

| Rule | Implementation | Status |
|---|---|---|
| 1.1 Scale (10-mile hex, 10-day turn, division) | Scale is baked into the map data and unit list; no code depends on it | — |
| 1.2 Calculation Method — drop fractions at the end | `ava_engine.odds_column_exact()` keeps attack strength in exact halves (rule 10.3 example `5 + 1.5 + 1.5 = 8`) and drops the fraction only at the ratio comparison | ✅ |

## 2.0 Game Components

| Rule | Implementation | Status |
|---|---|---|
| 2.1 Map: play area, supply sources, bridges, start line, deployment zones | `leningrad_terrain.csv` (`in_play`, `supply`), `leningrad_hexsides.csv` (`river`/`road`/`railroad`/`start_line`), `leningrad_deployment.csv`; loaded by `load_terrain/load_hexsides/load_deployment`; bridges = river hexside crossed by road or railroad (`_road`/`_rail` in `HexMap.side()`), used in `View.reachable()` | ✅ |
| 2.2 Counters: combat strength, movement allowance, mechanized vs foot, two steps, Map ID | Strengths are printed on the art, not stored in the module: all 102 units read off the images into `leningrad_units.csv` per rule 2.2 (mechanized = attack–defence–movement; foot/HQ = single strength + movement), cross-checked against the rulebook's own example counters. Loaded by `load_unit_stats()`; reduced side used by `Piece._stat()` when flipped. Map ID (`L`) not used by code | ⚠️ data had to be transcribed |

## 3.0 Game Concepts

| Rule | Implementation | Status |
|---|---|---|
| 3.1 Stacking: max 2 incl. HQ; never both sides; applies at end of reinforcements/movement/retreat/advance; not during movement | `STACK_LIMIT`; `View.stack_room()`; `View.reachable()` filters only final hexes; `Leningrad.move()` refuses an over-full or enemy-held hex; `SimGame.validate()` re-checks every turn end | ✅ |
| 3.2 ZOC: six adjacent hexes; not into all-sea; across major rivers yes; no cumulative effect | `View.enemy_zoc()` — set of neighbours of enemy units, water excluded, major rivers included, naturally non-cumulative | ✅ |
| 3.3 Line of Communications: no enemy-occupied hex, no EZOC unless friendly-occupied, no lake/sea, Soviet any length but never across start line, Axis rail then six hexes | `ava_engine.Supply` — `_soviet_reach()` and `_axis_rail_set()` + `_axis_reach()` (`AXIS_LOC_FROM_RAIL = 6`) | ✅ |
| 3.4 Control of city hexes: east of start line Soviet at start, otherwise last unit in | `initial_control()` (cuts the land map along the start-line hexsides), `control_side()` (module marker, when set), `SimGame.set_control()` on every entry | ✅ |

## 4.0 Preparing for Play

| Rule | Implementation | Status |
|---|---|---|
| (1) choose sides | Bridge seats (`mySide`); sim seats both | ✅ |
| (2) deployment zones: area = every hex ≥1 unit; range = within the zone, need not fill; hex = 1–2 units; max 2 per hex; HQ on its HQ hex | `Deployment.violations()`, `Deployment.solve()`, `Deployment.apply()` | ✅ |
| (3) units without a deployment colour go to Available | `SimGame._setup()` — non-hex starts land in the Available box | ✅ |
| (4) HQ with a setup code set up on that hex | `deployment.csv` `hq` rows; enforced in `violations()` | ✅ |
| (5) all units full strength | `flipped=False` at start | ✅ |
| (6) command chits available at start | `selection()` pools; `AXIS_CHITS`/`SOVIET_CHITS` | ✅ |
| (7) +1 fortress marker in Brest (0927) | — | ❌ |
| (8) Stand Fast marker in the appropriate Soviet major cities | The three Leningrad markers are created in `SimGame._setup()`; campaign-wide placement not modelled | ⚠️ |
| (9) control marker in every major city | `initial_control()` | ✅ |
| (10) turn marker on the first space | `SimGame.turn = 1` | ✅ |

## 5.0 Sequence of Play

| Rule | Implementation | Status |
|---|---|---|
| (1) Selection Phase — secret selection of chits | `selection()` — counts are right, but the choice is deterministic and there is no secrecy | ⚠️ |
| (2) Command Phase — draw one chit, owner active | `begin_turn()` (shuffle), `resolve_chit()` | ✅ |
| (3) Activation Phase | `E.activated_units()` inside `SimGame.resolve_chit()` | ✅ |
| (4) Operations Phase — Movement then Combat Segment | `Policy.activate()`: all moves, then `Policy.attacks()` | ✅ |
| (5) End Phase — advance turn; Axis units on that space to Available | `turn += 1`; the 3PzG group is moved to Available when turn 7 starts | ⚠️ |

## 6.0 Command Selection

| Rule | Implementation | Status |
|---|---|---|
| 6.1 General — select the number shown, rest stay face down | No hidden chits; both policies see the whole board | ⚠️ |
| 6.2 Selection — Soviet = SU, Axis = GER (RUM none here), Supply Check always, Reinforcement once available | `selection()`; the printed GER values equal the number of available Axis chits, so truncating to GER is exactly the "Axis may select all available chits" note. **The Soviet never selects the optional army chits** (18.1 "1 of choice") because the SU limit is always full first | ⚠️ |
| 6.3 Interrupt chits — Manstein/Guderian held in hand | **Not implemented as an interrupt**; Manstein is treated as a normal 4PzG activation chit | ❌ |

## 7.0 Resolving Commands

| Rule | Implementation | Status |
|---|---|---|
| 7.1 Procedure — draw one by one, resolve, place face up in the used box | Draw and resolve ✅; the used-chit box is not modelled (chits simply leave the cup and return next turn) | ⚠️ |
| 7.2 Resolution — HQ / Reinforcements / Reserve-OKH / Supply Check | `resolve_chit()`, `do_supply()`, `do_reinforcements()`; Reserve/OKH not used (18.1) | ✅ |
| 7.3 Interrupt Commands — Manstein activates 4PzG, held chit; played before End Phase if unused | Manstein *does* activate 4PzG when drawn, but it cannot interrupt and is not held in hand | ⚠️ |

## 8.0 Activation

| Rule | Implementation | Status |
|---|---|---|
| 8.1 General — all units in range regardless of formation; any number of activations per turn by different HQs; units act once per activation; HQs never activate HQs | `activated_units()` (`kinds=("unit",)`), one activation per chit | ✅ |
| 8.2 Command Range — 4 hexes (3 intervening); a path, not a radius; judged at activation; activated units may then leave the range; terrain, ZOC, supply do not matter; impassable/all-sea blocks | `HexMap.command_range()` (BFS through non-water hexes) used by `activated_units()` and `View.activated_by()` | ✅ |
| 8.3 Nationality restrictions | No mixed nationalities on the Leningrad map (no Rumanians), so no filter is coded; would matter for the campaign | — |

## 9.0 Movement

| Rule | Implementation | Status |
|---|---|---|
| 9.1 General — one unit at a time, adjacent hexes, normal or strategic, not compulsory, Soviet never across start line | `View.reachable()` + `Policy.choose_move()`; start-line check `_start_line()` | ✅ |
| 9.2 Normal Movement — TEC costs, +1 minor river, road = 1 MP, +2 to enter and +2 to leave EZOC (cumulative), insufficient MA cannot enter, major river = whole allowance with start/end not in EZOC, bridges exempt | `View.reachable()` — all costs from `TEC`, `ZOC_MP = 2`, `MINOR_RIVER_MP = 1`, road override, major-river rule with EZOC restriction, bridge = road/railroad hexside | ✅ |
| 9.2 Mountain rules | No mountain terrain on the Leningrad map | — |
| 9.3 Strategic Movement — ½ MP along roads only, must start and stay on a road, never rail, no EZOC anywhere | `ava_engine.reachable_strategic()` | ✅ |

## 10.0 Combat

| Rule | Implementation | Status |
|---|---|---|
| 10.0 Combat — empty hexes cannot be attacked; active player attacks | `Policy.attacks()` requires an enemy occupant | ✅ |
| 10.1 General — one hex per unit, one attack per hex, unactivated cannot attack, combined strengths, defending stack combined, no attack across prohibited hexside | `Policy.attacks()` assigns each unit to a single hex and each hex once, only `_active` units; `plan_combat()` sums; prohibited-hexside case is largely moot (adjacency + terrain), no explicit check | ⚠️ |
| 10.2 Combat Procedure — declare, total, ratio + shifts, roll, apply | `plan_combat()` → `resolve_combat()` → `SimGame.resolve_attack()` | ✅ |
| 10.3(1) Strengths — river halves attack strength per unit (bridged or not); retreated units do not defend but still take results; supply irrelevant | `plan_combat()` halves per attacker by `_river(from,to)`; `excluded_from_defense=just_retreated`; supply never modifies strength | ✅ |
| 10.3(2) Strength Ratio — nearest ratio rounding down in the defender's favour; >10:1 on 10:1 | `odds_column_exact()` | ✅ |
| 10.3(3) Column Shifts — terrain shifts left; >10:1 starts at 10:1 then shifts | `defense_shifts()` subtracted from the capped column index | ✅ |
| 10.3(4) Limits — below 1:1 cancelled; above 10:1 on 10:1 | `odds_column_exact()` returns `None` / column 10 | ✅ |
| 10.4 Combat Results — one die on the CRT; Ax, -, R, RR, xRR | `CRT` dict (verified 66/66 against the module's printed chart); `_decode_result()`, `attacker_losses()` | ✅ |
| 10.5 Step Losses — owner chooses: flip full, eliminate reduced or no-reduced-side unit | `step_loss_plan()` default (flip first, then eliminate). `has_reduced_side` is not consulted — there are no no-reduced-side units in this scenario | ⚠️ |
| 10.6 Retreats — not movement; may split; destroyed off-map/all-sea/prohibited/2nd hex across unbridged major river; EZOC entry = 1 step; overstack retreats further; direction towards supply; unable = eliminated | `retreat_plan()` — all destruction cases, EZOC loss, extra retreat for overstack, elimination. Direction is a *scored approximation* of (6), not an exact LOC optimisation | ⚠️ |
| 10.7 Advance After Combat — foot 1 hex, mechanized up to 2; capped to 1 over city/woods/marsh and across rivers; optional; EZOC ignored; first hex = vacated hex; stacking applies | `max_advance()` and `Policy._advance()`. **The second hex of a mechanized advance is never taken** | ⚠️ |
| 10.8 Eliminated Units — Soviet foot/HQ to Available; everything else and supply losses to Eliminated; Soviet mechanized in the box score VPs | `broken_unit_goes_to()`, `SimGame.remove()`, `vp_score()` | ✅ |

## 11.0 Supply

| Rule | Implementation | Status |
|---|---|---|
| 11.1 Supply Status — on the chit, units that cannot trace an LOC take a step loss; Soviet first; no effect on strength or movement | `supply_check()` (Axis skipped before turn 4 per 15.1); `SimGame.do_supply()` | ✅ |
| 11.2 Moving to Available — Axis may voluntarily remove units with an LOC | — | ❌ |
| 11.3 Fortification construction during a Supply Check | — | ❌ |

## 12.0 Reinforcements

| Rule | Implementation | Status |
|---|---|---|
| 12.1 Deploy on a railroad hex, not in an enemy ZOC, LOC along contiguous railroad to a supply source, regardless of command range; the LOC may not enter/cross an EZOC *even if friendly-occupied* | `reinforcement_hexes()` — rail BFS + no EZOC + no enemy hex. The stricter "even if friendly-occupied" clause is not enforced (ordinary LOC passability is used) | ⚠️ |
| 12.2 Number of Reinforcements — from the turn track (GER/RUM/SU); excess is lost | `reinforcements_due()`; `min(available, due)` | ✅ |
| 12.3 Re-entering Soviet units | Available box → reinforcements | ✅ |

## 13.0 Headquarters

| Rule | Implementation | Status |
|---|---|---|
| HQ: ZOC, combat strength, MA, may advance/retreat; never activated by another HQ; chit with HQ off map = no activation; Soviet HQ to Available when removed; may return as a reinforcement; HQ lost to supply never returns | `kind == "hq"`; `activated_units(kinds=("unit",))`; `resolve_chit()` returns early if the HQ is off map; `broken_unit_goes_to()`; supply losses always go to Eliminated. HQs move with their own activation (`[hq] + active`) | ✅ |

## 14.0 Fortresses

| Rule | Implementation | Status |
|---|---|---|
| 14.1 Construction — from turn 4, two steps per Supply Check, max two per hex, LOC required, not adjacent to an enemy | — | ❌ |
| 14.2 Effects — defence 1/step, EZOC immune, no stacking, only combat losses, R→1 / RR→2 / 1RR→3 step losses | `resolve_combat()`'s fortress conversion is implemented and correct, but no fortress pieces exist, so it never fires | ⚠️ |
| 14.3 Restrictions — cannot move/attack/retreat/advance, never removed voluntarily, counter-limited | — | ❌ |

## 15.0 Special Rules

| Rule | Implementation | Status |
|---|---|---|
| 15.1 Surprise Attack — before turn 1, all Panzergruppe HQs activate, one combat segment, no movement, only matching formations, rivers ignored; no Axis supply checks turns 1–3 | `SimGame.run_surprise_attack()` + `ava_engine.surprise_attack()`; `supply_check()` skips Axis before turn 4. Verified: `combat 0527: 24 vs 2 on 10+ -> 3RR (rivers ignored)` | ✅ |
| 15.2 Command Chit Restrictions — only the setup list at the start, additions per the turn track | `selection()` pools | ✅ |
| 15.3 Soviet 19th Army entry | Smolensk/campaign only | — |
| 15.4 Red Army Strategic Reserve | 18.1 says it is not used | — |

## 16.0 Victory Conditions

| Rule | Implementation | Status |
|---|---|---|
| 16.1 Victory Points — 10 per major city with LOC to the friendly map edge (5 without), 1 per full-strength German mechanized unit on board, 1 per Soviet mechanized unit eliminated | `vp_score()`. "LOC to the map edge" is approximated by the LOC to an Axis supply source | ⚠️ |
| 16.2 Stand Fast — +5/+2 for a controlled major city with a marker; Leningrad starts with three; from turn 6 one may be removed per map | Marker VPs ✅; **removal from turn 6 not implemented** | ⚠️ |
| 16.3 Breakthrough — 10/5 for ≥1 Soviet supply source; +10/5 for a "From Moscow" hex | Implemented as "at least one" source hex; Moscow hexes are on another map | ✅ |
| 16.4 Determining Victory — after the turn-9 Supply Check; Axis ≥ 191 VP (campaign) | `LAST_TURN = 9`; Leningrad uses 54 VP (18.1) | ✅ |

## 17.0 Optional Rules

| Rule | Implementation | Status |
|---|---|---|
| 17.1 VP bidding | — | ❌ |
| 17.2 Reserve/OKH | — (18.1 makes OKH unavailable; the Reserve chit exists in the lists but is never selected) | ❌ |
| 17.3 HQ Transfer | — | ❌ |
| 17.4 Soviet Supply Limitations | — | ❌ |
| 17.5 Axis Armor Activation Limit — max 10 mechanized units per German HQ activation | `MAX_MECH_ACTIVATION`; `activated_units()` returns the spare mechanized units so the caller picks ten | ✅ |
| 17.6 Panzergruppe HQ Limitations — second activation needs an LOC, no shared railroad | — | ❌ |

## 18.0 Individual Scenarios

| Rule | Implementation | Status |
|---|---|---|
| 18.1 Chit availability (start and by turn) | `selection()` | ✅ |
| 18.1 From turn 4, one Soviet Army chit of the player's choice | Army chits are in the pool but the SU limit is filled by the named HQs first, so they are never chosen | ⚠️ |
| 18.1 Fortresses: one step per Supply Check from turn 4, max three hexes | — | ❌ |
| 18.1 Red Army Strategic Reserve not used; OKH not available | Not modelled (correctly absent) | ✅ |
| 18.1 3PzG transfer — three units arrive with the Axis Reinforcements on turn 7 | Turn-track group moved to Available when turn 7 begins | ✅ |
| 18.1 Zhukov's Command | `zhukov_available()` and `interrupt_cancellable()` exist as predicates, but the sim never declares it and Manstein is not an interrupt | ❌ |
| 18.1 Soviet Reserves (reduced Reserve activation) | Reserve chit unused | — |
| 18.1 Victory: Axis wins with 54 VP after the turn-9 Supply Check | `axis_wins()`, `AXIS_VP_TO_WIN_LENINGRAD` | ✅ |
| 18.2 / 18.3 Smolensk and Kiev | Other maps and unit sets | — |

## 19.0 / 20.0 / 21.0

Multiplayer campaign and variant, credits — not applicable to a two-player scenario trainer. —

## Charts

| Chart | Implementation | Status |
|---|---|---|
| Terrain Effects Chart (MP costs, shifts, advance) | `TEC` dict; compared value-by-value against the printed chart (plains 1/1 shift 0 advance 2; light woods 2 mech 1 foot shift 1; heavy woods 3/2 shift 2; marsh 3/2 shift 1; city = other terrain +1; major city 1 MP 2 shifts; major river all MP; road 1 MP; railroad other terrain) | ✅ |
| Combat Results Table | `CRT` dict — all 66 cells checked against `AVA-Charts.jpg` | ✅ |
| Sequence of Play card | Matches `SimGame.play()` | ✅ |
| Turn track (dates, GER/SU/RUM counts, reinforcements) | `TURN_TRACK`, used by `selection()` and `reinforcements_due()` | ✅ |

---

## Summary

* **✅ fully implemented:** 53 numbered points, including the entire turn cycle, movement, the combat chain, supply, reinforcements, HQs and the charts.
* **⚠️ partial / approximation:** 16 points — secrecy of selection (6.1/6.2), used-chit box (7.1), Manstein interrupt (7.3), "prohibited hexside" attack check (10.1), `has_reduced_side` (10.5), retreat direction optimality (10.6), mechanized two-hex advance (10.7), reinforcement LOC strictness (12.1), "LOC to map edge" (16.1), Stand Fast removal from turn 6 (16.2), fortress combat conversion without fortress pieces (14.2), standalone Stand Fast placement (4.0(8)), End-Phase arrivals (5.0(5)), strength transcription (2.2), Soviet army chit of choice (18.1).
* **❌ not implemented:** 14 points — fortresses (14.1, 14.3), voluntary Axis removal (11.2), fortress construction during supply (11.3), interrupt chits (6.3), optional rules 17.1–17.4, 17.6, Zhukov's Command (18.1), Brest fortress marker (4.0(7)).
* **— not applicable** to Leningrad: 1.1, 8.3, 9.2 mountains, 15.3, 15.4, 18.2, 18.3, 19.x, 20.x, 21.0, 16.3 Moscow hexes.

The three gaps most likely to distort a trained policy: **fortresses** (Soviet defence from turn 4 is weaker than it should be),
**Zhukov's Command** (the Soviet cannot hold its reinforcements as an interrupt), and the **Soviet army chit choice**
(the Soviet pool is artificially narrow from turn 4).

---

# Revision 2 — full implementation pass

Everything below was **not** implemented in the first audit and now is. Verified by
`python/test_rules.py` (57 conformance checks, all passing) and `python/selftest.py`
(46 rulebook-example checks, all passing), plus a full simulated game inspected event by event.

| Rule | Now | Where |
|---|---|---|
| 7.3 Manstein interrupt chit | ✅ held in hand (not in the cup), replaces any drawn chit which returns to the cup, activates 4PzG, and is played before the End Phase if unused | `SimGame.begin_turn / try_interrupt`, `E.interrupt_cancellable` |
| 18.1 Zhukov's Command | ✅ declared when an Axis unit is adjacent to Leningrad; the Soviet then holds its Reinforcements chit as an interrupt; Manstein cannot cancel it | `SimGame.declare_zhukov`, `E.zhukov_available`, `E.interrupt_cancellable` |
| 11.3 / 14.1 fortress construction | ✅ one step per Supply Check from turn 4, in a friendly major city with an LOC, not adjacent to an enemy, max 3 hexes, max 2 steps per hex, +1 then +2 | `SimGame.do_supply / build_fortress_step`, `E.fortress_build_options` |
| 14.2 fortress effects | ✅ defence 1 per step added to the defence total, retreat results converted to step losses, EZOC has no effect on a fortress hex, no stacking | `E.plan_combat`, `E.resolve_combat`, `E.fortress_defense`, `SimGame.fortress_absorb` |
| 14.3 fortress restrictions | ✅ cannot move/attack/retreat (not units), removed markers never return | `SimGame.fortress_absorb` |
| 16.2 Stand Fast removal | ✅ from turn 6, one marker per map per Supply Check from a Soviet-controlled major city with an LOC | `SimGame.do_supply / remove_stand_fast`, `E.can_remove_stand_fast` |
| 16.1 LOC to the map edge | ✅ `MapEdge` computed from the play-area boundary; Axis sources verified to lie on it | `E.map_edge_hexes`, `Supply.traced_to_edge` |
| 10.7 mechanized second-hex advance | ✅ taken when the terrain and stacking allow and the policy values the ground | `Policy._advance` |
| 10.5 no reduced side | ✅ a step loss eliminates such a unit instead of flipping it | `SimGame.apply_losses` |
| 12.1 reinforcement LOC | ✅ the LOC may not enter an EZOC even when a friendly unit occupies it | `Supply(..., reinforcement=True)` |
| 11.2 voluntary removal | ✅ capability: an Axis unit with an LOC can be pulled into the Available box | `E.can_voluntarily_remove` |
| 6.2 / 18.1 chit selection | ✅ the player picks which chits go in the cup; the Reinforcement chit is mandatory; from turn 4 the Soviet includes one army chit of its choice | `Policy.choose_chits`, `SimGame.selection` |
| 7.1 used chits | ✅ recorded face-up in `SimGame.used` and returned to the pool next turn | `SimGame.do_chit` |
| 8.3 nationality | ✅ nationality derived per unit and checked before an Axis HQ activates it (no Rumanians on this map, so it never bites here) | `E.unit_nationality`, `E.hq_can_activate` |
| 17.1 VP bidding | ✅ the win line can be overridden per scenario/adjudication | `E.vp_target`, `E.axis_wins(target=...)` |
| 4.0(7) Brest fortress marker | — Brest (0927) is not on the Leningrad map | — |

## Still deliberately not implemented

* **17.2 Reserve/OKH** — optional; 18.1 explicitly makes OKH unavailable for Leningrad. The Reserve chit is not selected.
* **17.3 HQ Transfer** — optional.
* **17.4 Soviet Supply Limitations** — optional.
* **17.6 Panzergruppe HQ Limitations** — optional, and 18.1 gives 4PzG one chit plus Manstein, so the second-activation rail restriction never bites.
* **6.1 secrecy** — the selection is a real choice now, but both AI policies see the whole board, so hiding chits has no effect in AI-vs-AI play. It would matter for a human opponent.

## Observed in one complete game (seed 11)

```
surprise attack segment (15.1) : 1  (6 combats inside, rivers ignored)
fortress steps built (14.1)    : 3  (all three upgraded to +2)
Stand Fast removals (16.2)     : 3
Manstein interrupts (7.3)      : 9
advances (10.7)                : 12   retreats (10.6): 25
reinforcements (12.0)          : 40   supply losses (11.0): 64
combats (10.4)                 : 26
stacking/placement violations  : 0
```

## Bug found by this pass

`interrupt_cancellable()` compared the chit name against `"Sov Reinforcement"` while the
simulator calls it `"Soviet Reinforcement"`, so Manstein could cancel the chit Zhukov's Command
is supposed to protect. Both spellings are now accepted.

---

# Revision 3 — the audit method was wrong, and two more gaps fell out

The first two audits were done **by topic**. I would find code that enforced a rule's *subject*
and mark the whole numbered point ✅. That is how 4.0(2) passed: I checked the deployment-zone
constraints and never asked whether the sentence "The Soviet player sets up their units **first**"
was enforced. It wasn't.

## The method now

Every sentence in the rulebook is extracted mechanically from the PDF text layer and sorted into
two lists:

1. **Imperative sentences** — anything containing *must, may not, cannot, never, only, first,
   before, after, no more than, at least, in addition*. **129 found.** Each is mapped to the code
   that enforces it.
2. **Ordering-sensitive sentences** — the subset containing *first, before, after, then,
   immediately, next, lastly, simultaneous, in addition*. **82 found.** These are the ones a
   topic-based audit hides, because topic-mapping answers "is there code about deployment?" and
   never "is the *order* enforced?".

A sentence that maps to code only by topic is now treated as unverified, not as done.

## What this found (beyond the setup order)

| Rule | Gap | Fix |
|---|---|---|
| 4.0 #2 | The setup phase had no order: every formation was placed in one alphabetical pass. | `SimGame._setup` now resolves **Soviet first, then Axis**, logs both phases, and re-validates the result against zones, stacking and HQ hexes. |
| 8.1 / 12.1 | A command chit whose HQ is not on the map was still selectable (and an HQ arriving as a reinforcement brought its chit with it). | `SimGame.selection` filters the pool to headquarters actually on the map. |

## Ordering sentences verified one by one

* **4.0(2)** Soviet sets up first — two ordered phases
* **11.1(2)** Soviet units check supply first — `do_supply` iterates Soviet then Axis
* **7.1** chits drawn one at a time; each is placed face up in the used area and cannot be reused
  until next turn's Selection Phase — `SimGame.used`, cup rebuilt each turn
* **7.3** Manstein replaces a drawn chit (which returns to the cup) and activates 4PzG immediately;
  if still unplayed when the cup is empty it is played before the End Phase
* **10.2** the attacking player chooses the order in which attacks resolve — `Policy.attacks` sorts
* **10.3(3)** above 10:1 the ratio is capped first, then shifted left
* **10.7** the first hex of an advance must be the vacated defending hex, then a second for
  mechanized units only where terrain and stacking allow
* **5.0** draw-and-resolve repeats until the cup is empty, then the End Phase advances the turn
  marker and units on that turn space go to the Available box

Ordering sentences that remain unimplemented are all optional or other scenarios: **17.3** HQ
Transfer, **17.4** Soviet supply limitation, **18.2/18.3**, **19.x/20.x** multiplayer.

Conformance suite: **61 checks**, all passing.
