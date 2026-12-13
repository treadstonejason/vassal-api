# Page-by-page visual audit — AVA rulebook (all 16 pages, read as images)

Method: every page rendered from the PDF at 100–150 dpi and read as an image, not from the
text layer. That was the point — the text extraction had already hidden two rules, and the
first visual pass found two more.

Legend: **✅ implemented** · **⚠️ partial/approximation** · **❌ not implemented** · **—** not applicable to the Leningrad scenario

---

## Page 1 — Cover
Title, subtitle, MMP logo, period photograph. **No rules.** —

## Page 2 — Title, Table of Contents, 1.0 Introduction
- 1.0: two-player simulation of Operation Barbarossa; originally three games (Fierce Fight!
  Leningrad/Smolensk/Kiev Blitzkrieg), linkable as a campaign. — no procedural rule
- TOC confirms the rule section layout used throughout this audit: 1.0–21.0. —
- **Nothing new.** The TOC did confirm section numbering so every later page maps cleanly.

## Page 3 — Scale, components, map, counters
- 1.1 Scale: ~10 miles per hex, 10 days per turn, division per unit. —
- 1.2 Calculation: **drop fractions at the end of the calculation.** ✅ `odds_column_exact()` keeps attack strength in exact halves and drops the fraction only at the final ratio (rulebook combat example `5 + 1.5 + 1.5 = 8`).
- 2.0 Components: 3 maps, 3 countersheets (840), 2 charts/tables cards, 2 scenario aid cards, 1 die, 1 rulebook, opaque cup. —
- 2.1 Map rules:
  - deployment hexes/areas show start positions → ✅ deployment CSV + `Deployment`
  - red supply symbols = Soviet supply sources; gray = German → ✅ `terrain.csv` `supply` column, 6 Soviet / 3 Axis
  - **any river hexside crossed by a road or railroad is a bridge; no other hexside is** → ✅ `_road`/`_rail` on the hexside; movement and combat both use it
  - thick black borders = scenario play area → ✅ `in_play` (1,408 hexes)
  - thick red line = start line; **Soviet units may not move, retreat or trace LOC across it** → ✅ `_start_line` in movement, retreat, LOC
  - Smolensk bonus breakthrough hexes → — (other map)
- 2.2 Counters:
  - deployment colour, unit ID, setup info, Map ID (L/S/K) → ⚠️ Map ID unused (every Leningrad counter prints L); deployment data comes from the deployment CSV instead
  - **combat strength: mechanized units divide it into attack and defense; non-mechanized have one strength used for both** → ✅ read from the counter art; foot units get attack = defence
  - movement allowance → ✅
  - two strength steps, front full / back reduced; blank back = single step → ✅ `has_reduced_side`, step-loss rule
  - alternate silhouette counters → — cosmetic
  - combat unit reference: Pz/M/MT/Tot/DR/Wik/LAH/J/R; C/M/T → ⚠️ used only when reading counters; mechanized detection came from a counter printing two vs three values, not the symbol
  - headquarters: Panzergruppe HQ has **two command chits (Manstein, Guderian) and can be activated twice per turn** → ✅ Leningrad has 4PzG plus the Manstein chit

## Page 4 — Headquarters units, markers, 3.0 concepts
- HQ counter diagram: Map ID, HQ ID, command range, deployment colour, combat strength, movement allowance → ✅ all present in `leningrad_units.csv`
- **HQs are treated as foot units for combat and movement** → ✅ `mechanized = N` for all 11 HQs
- HQ command range of 4 hexes → ✅ path-based command range
- HQ combat strength and movement allowance work like combat units → ✅
- Command chit types: HQ command, Reserve/OKH (optional), Reinforcements (one per side), Supply Check (both), Master (multiplayer) → ✅ Leningrad uses HQ, Reinforcement, Supply Check; Master is —
- Markers: Turn, Fortress (+1 side), Stand Fast, Control (prints "LENINGRAD 3602"), **Out of Command Axis/Soviet** → ⚠️ Out of Command markers are cosmetic; no rule depends on them, so they are not modelled. Control markers exist but ship inactive (`_Level = -1`).
- 3.1 Stacking: max two units including HQ; full and reduced both count as one; **Axis and Soviet never in the same hex**; limit applies at the conclusion of placing reinforcements, movement, retreat, advance after combat; **stacking limits do not apply during movement** → ✅ all of it
- 3.2 ZOC: six adjacent hexes; **no ZOC into all-sea hexes or across prohibited hexsides; ZOC does extend across major river hexsides**; no cumulative effect; ZOC affects LOC, movement, retreat, **placement of reinforcements** → ✅ (`enemy_zoc`, water excluded, rivers included, reinforcement hexes filter EZOC)
- 3.3 LOC (start): path of contiguous hexes from a supply source; cannot enter an enemy-occupied hex; **cannot pass through a hex in an enemy ZOC unless a friendly unit occupies it; may not enter lake/sea; may not cross a mountain hex except by road; may cross a major river hexside** → ✅ except mountains (—, Kiev only)
- **The sentence that the visual pass caught:** *"An LOC may enter a hex in an enemy ZOC."* → ❌ at the time: our trace treated any EZOC hex as impassable, so **a major city standing in an enemy ZOC was wrongly scored out of communication (5 VP instead of 10).** Fixed: `Supply.terminal` now allows the LOC to *end* in an EZOC hex while still forbidding passage through it. ✅ + test

## Page 5 — LOC (rest), 3.4 control, 4.0 setup, 5.0 sequence, 6.x selection, 7.1
- 3.3: Soviet LOC any length, never across the start line → ✅; Axis LOC along uninterrupted railroad then up to six further hexes; **seven or more hexes from an eligible railroad hex = no LOC** → ✅ (`AXIS_LOC_FROM_RAIL = 6`)
- 3.4 Control: at start, major cities/towns **east of the red start line are Soviet, west are Axis**; after play begins, controlled by the player whose unit last entered → ✅ `initial_control()` cuts the land map along the start-line hexsides; `set_control` on every entry
- 4.0 Preparing for play:
  - (1) sides → ✅ seats
  - (2) units set up in deployment zones, max two per hex, HQ on its HQ hex, 2PzG extra combat unit (— other map), **the Soviet player sets up their units first** → ✅ two-phase ordered deployment
  - (a) area: block of hexes, **every hex in the area must contain at least one unit** → ✅
  - (b) range: within N hexes, not every hex need be occupied → ✅ (the CSV's `range` rows are the printed dotted hexes themselves)
  - (c) deployment hex: at least one and up to two units → ✅
  - (d) exception: the eleven 19A units on Turn 3 → — (Smolensk/campaign)
  - (3) units without a deployment colour go to the Available box → ✅
  - (4) HQ setup codes; remaining HQs to Available → ✅
  - (5) all units set up full strength → ✅
  - (6) command chits available at the start (campaign list) → ✅ Leningrad uses the 18.1 list
  - (7) +1 Soviet fortress marker in Brest (0927) → — not on the Leningrad map; campaign setup item
  - (8) Stand Fast markers in the appropriate Soviet major cities → ✅ the three Leningrad hexes
  - (9) control marker in every major city → ✅ rules-derived, module markers ship inactive
  - (10) turn marker in the first space → ✅ turn starts at 1
- 5.0 Sequence of play: Selection → Command → Activation → Operations (Movement, Combat) → loop until the cup is empty → End Phase (advance turn marker; Axis units in that space to Available) → nine turns → ✅ all five phases, loop, end phase and turn-track arrivals
- 6.1: secretly select the number shown on the turn track; unselected chits stay face down; players may not inspect the cup → ⚠️ the selection is a real choice now, but AI-vs-AI has no hidden information, so secrecy has no mechanical effect
- 6.2: Soviet = SU number; Axis = GER (+RUM, none here) **with the note that in AVA the Axis may select all available Axis chits**; Supply Check always in the cup; **each side's Reinforcement chit must be selected once available** → ✅ (the printed GER values equal the number of available Axis chits, so truncating to GER is exactly "select all")
- 6.3: Manstein/Guderian are held in hand rather than placed in the cup; they count against the German total; played as an interrupt (7.3) → ✅ (Guderian — other map)
- 7.1: draw one chit at a time, owner becomes active, resolve, place face up, **cannot be used again until next turn's Selection Phase** → ✅ `used` records them; the cup is rebuilt each turn

## Page 6 — 7.2 resolution, 7.3 interrupts, 8.x activation
- 7.2: HQ chit activates the HQ; Reinforcements deploy; Reserve/OKH optional (—); **Supply Check applies to both players** → ✅
- 7.3: Manstein immediately activates 4PzG; Guderian 2PzG (—); **if all chits have been drawn and Manstein has not been played, it is played immediately before the End Phase** → ✅ both the interrupt and the end-of-cup forced play
- 8.0/8.1: all units within command range are activated **regardless of formation, unit type or symbol**; a unit may be activated several times per turn by different HQs; each activation moves and fights once; **HQs never activate other HQs** → ✅
- 8.2: command range 4 (no more than three intervening hexes); **determined at the moment the HQ is activated**; only units in range activate; afterwards they may move/attack/retreat/advance outside range; supply, enemy units, terrain and ZOC do not affect range; **cannot cross impassable terrain or all-sea hexsides** → ✅ path-based `command_range`; the audit earlier proved a radius answer is wrong by up to 60 hexes at 0904
- Activation example map (27A at Riga): confirms 4-hex range and that HQs do not activate HQs → ✅

## Page 7 — Movement example, 8.3, 9.0–9.2
- Movement example annotations that double as rule confirmations:
  - road into light woods = **1 MP** (the road overrides the terrain cost) → ✅ `reachable` uses cost 1 on a road
  - crossing a major river over a bridge then entering a town = 1 MP → ✅ (bridged river adds nothing)
  - crossing a minor river into an EZOC = **4 MP** (1 base + 1 river + 2 EZOC) → ✅
  - **exiting an enemy ZOC costs +2** (3 MP for a clear hex) → ✅
  - moving onto a town/clear = 1 MP; heavy woods = 2 MP → ✅ TEC
- 8.3 Nationality: an Axis HQ may only activate units matching its nationality → ✅ `unit_nationality` + `hq_can_activate` (no Rumanians on this map, so it never bites here)
- 9.0/9.1: activated units may move; **one unit at a time, no unit begins until the previous finishes**; adjacent hexes in any direction; **activated units are not required to move**; each unit chooses normal or strategic movement for the whole segment; **Soviet units may never move across the red start line** → ✅ all
- 9.2: MA applies for the whole segment; MP cost from the TEC; +1 MP minor river; road entry = 1 MP; **+2 to enter and +2 to leave an enemy ZOC, cumulative (EZOC to EZOC = 4 extra)**; insufficient MA = cannot enter; major river: must begin in a hex along the river, end adjacent across, **neither beginning nor ending hex may be in an EZOC**; **neither restriction applies if the hexside is bridged**; movement into mountain hexes prohibited except along a road, or a mountain division spending its whole allowance with neither end in an EZOC (Kiev only) → ✅ (mountains —)

## Page 8 — 9.3 strategic, 10.0–10.3
- 9.3: ½ MP per hex along roads; must begin on the road and stay on it; **beginning hex and every entered hex cannot be in an enemy ZOC**; **railroads cannot be used**; otherwise normal movement rules → ✅ `reachable_strategic`
- 10.0: activated units attack adjacent enemies; **empty hexes cannot be attacked**; active player = attacker, enemy = defender → ✅
- 10.1: combat optional; **each activated unit may attack only one adjacent hex per segment**; stacked units may each attack different hexes; **unactivated units cannot attack**; **a hex may be attacked only once per segment**; a hex may be attacked from several hexes **simultaneously**; combined attack strength resolved as one combat; defending stack combines defence; **a stack containing a unit that retreated this segment is an exception (10.3)**; **an attack cannot be made across a hexside, or into a hex, prohibited to normal movement** → ✅ (prohibited hexsides are water on this map)
- 10.2: (1) declare attackers and hexes, **the attacker chooses the resolution order**; (2) total strengths, ratio, shifts; (3) roll and apply → ✅
- 10.3(1): total attack strength **including any participating HQ units**; defenders' defence; **units attacking across a river hexside are halved, bridged or not, and only the units that are crossing are halved**; **units that retreated this segment do not contribute defence but still suffer results**; supply has no effect on strength → ✅ all four
- 10.3(2): ratio = attack ÷ defence, nearest ratio **rounding down in the defender's favour**; above 10:1 use 10:1; worked examples 15:5=3:1, 26:9=2:1, 12:7=1.5:1, 18:13=1:1, 25:2=10:1 → ✅ all five examples in the test suite
- 10.3(3): terrain shifts the column left, one step per shift; **above 10:1 start at 10:1 then shift** → ✅ (12:1 shifted twice = 8:1, tested)
- 10.3(4): **below 1:1 the attack is cancelled**; above 10:1 resolved on 10:1 → ✅
- Combat ratio example (36th Mot + two infantry across a river vs a 2-defence unit, HQ optional): confirms halving, combined HQ attack value, and heavy-woods shifts → ✅

## Page 9 — Attack example, 10.4–10.7
- Attack/retreat example maps: 4:1 roll of 4 = RR → defender retreats two hexes → ✅ CRT row 4, column 4-1 = "RR"
- 10.4: Ax = attacker loses x steps; − = no effect; R = all defending units retreat one hex; RR = two hexes; xRR = x steps and retreat two → ✅ `_decode_result`, `attacker_losses`
- 10.5: the owning player decides; **each loss resolved by flipping a full unit, or eliminating a reduced unit, or eliminating a full unit with no reduced side**; example: two full units taking two losses may both flip or one may be eliminated → ✅ `step_loss_plan`, `apply_losses` (plus `has_reduced_side`)
- 10.6: retreats are the indicated number of hexes; **Soviet may never retreat across the start line**; (1) **retreating is not movement and costs no MP**; (2) stacked units may retreat to separate hexes; (3) destroyed if forced off map, into all-sea, across prohibited hexsides, **or across an unbridged major river on the second hex**; (4) **entering an EZOC during retreat costs one step loss**; (5) over-stacking at the end forces a further retreat, repeated; (6) **retreat towards the nearest hex that can trace the shortest LOC, subject to avoiding elimination, step loss and overstacking**; (7) unable to retreat = eliminated → ✅ (direction is a scored approximation of (6): safety first, then LOC distance)
- 10.7: **if the defending hex is vacated**, attackers may advance; **foot one hex; mechanized up to two, but only one if the first hex entered is a major city, city, mountain, light/heavy woods, marsh, or across a minor/major river**; **optional, any part of the stack, no MP cost, EZOC ignored**; units may advance into different hexes; **the first hex must be the vacated defending hex**; the following hexes may not be entered: across prohibited hexsides, all-sea, off map, **any hex that would violate the stacking limit at the end of the advance** → ✅ (`max_advance`, `_advance`, second-hex advance added)

## Page 10 — Advance example, 10.8–14.1
- Advance example map confirms the first hex must be the attacked hex and the mechanized cap → ✅
- 10.8: **Soviet foot and HQ eliminated by combat → Soviet Available box; all German units and Soviet mechanized units, and anything lost to a supply check → Eliminated box; eliminated Soviet mechanized count for VP at the end** → ✅ `broken_unit_goes_to`, `remove(supply=True)`
- 11.0/11.1: on the Supply Check chit both players check; **units that cannot trace an LOC take a step loss, and eliminated units go to the Eliminated box**; **Soviet units check first**; supply has no effect on combat strength or movement → ✅
- 11.2: the Axis may remove units from the map to its Available box if the unit can trace an LOC to an Axis supply source; they may return as reinforcements → ✅ capability `can_voluntarily_remove` (the policy currently declines to use it)
- 11.3 Fortification construction: **"any hex that can trace a line of communications to a friendly supply source"** → ⚠️ ambiguity with 14.1(1), which restricts construction to a **friendly major city**. Implemented per the more specific 14.1, flagged here.
- 12.0/12.1: from Turn 4, reinforcements enter when the chit is drawn; **deploy on a railroad hex not in an enemy ZOC with a LOC solely along contiguous railroad back to a supply source**; **the deployment hex need not be within command range of a HQ**; **the LOC may not enter or cross an enemy ZOC even if occupied by friendly units** → ✅ all, including the stricter EZOC rule for reinforcements
- 12.2: number from the Turn Track (GER/RUM/SU); excess lost if the Available box is short → ✅
- 12.3: Soviet foot/HQ eliminated by combat or by failure to retreat return to the Available box and may re-enter as normal reinforcements → ✅
- 13.0 Headquarters: exert ZOC, have a combat strength and MA, may advance or retreat; **never activated by another HQ**; **a chit for an HQ not on the map produces no activation**; a Soviet HQ removed by combat goes to its Available box; an HQ in the Available box may return as a reinforcement; **an HQ lost to a supply check never returns** → ✅ all six
- 14.0: **beginning on Turn 4 the Soviet may construct fortresses in up to six hexes** (general rule) → ✅ per-scenario table; Leningrad overrides to three
- 14.1: construction procedure — **friendly major city hex with an LOC; not adjacent to an enemy unit; two steps per Supply Check (general); +1 marker, or flip a +1 to +2; maximum two steps in a hex** → ✅ (Leningrad: one step per check per 18.1, three hexes)

## Page 11 — Fortress effects/restrictions, 15.0, 16.x, 17.1–17.3
- 14.1(7): a fortress reduced to +1 may be rebuilt to +2; an eliminated fortress may be rebuilt in that hex if eligible → ✅ (a step taken on a +2 marker flips it back to +1; a new step may be built again while legal)
- 14.2:
  - **each step of a fortress has a defence strength of 1** → ✅ `fortress_defense` added to the defence total
  - **enemy zones of control have no effect on a hex with a fortress marker** → ❌ at the time, **found by this visual pass**; now ✅ `enemy_zoc` removes hexes holding a friendly fortress
  - **fortress markers do not count for stacking** → ✅ (not units)
  - **fortresses take step losses only from combat results, never from supply checks** → ✅
  - **an attack against a fortress hex converts R to one step loss and RR to two (1RR becomes three step losses), no retreat** → ✅ `_fortress_steps`
  - otherwise treated as combat units → ✅
- 14.3: cannot move, attack, retreat or advance; **cannot be removed voluntarily**; limited to the countermix and the map; **an eliminated fortress never returns** → ✅
- 15.1 Surprise Attack: **before the first turn the Axis activates all Panzergruppe HQs and conducts a single combat segment; no movement segment; only units whose formation matches the activated HQ are activated; rivers are ignored; on Turns 1–3 Axis units do not check supply** → ✅ all five, and the log proves it runs before turn 1
- 15.2: at the start only the chits listed in the setup may be chosen; more become available as the game progresses → ✅
- 15.3 19A entry → — (campaign/Smolensk)
- 15.4 Strategic Reserve from Turn 6 → — (18.1 says not used in Leningrad)
- 16.1 VP: **only the Axis earns VP; 10 VP per major city controlled with a valid LOC to their friendly map edge (5 if out of communication); 1 VP per full-strength German mechanized unit on board at game end; 1 VP per Soviet mechanized unit in the Eliminated box** → ✅ (edge-LOC implemented via supply sources / `traced_to_edge`)
- 16.2 Stand Fast: **5 VP if in communication, 2 if not, for a major city with a marker**; list of hexes, Leningrad = 3602/3603/3702; **from Turn 6, during each turn's Supply Check, the Soviet may remove one marker per map from a major city under Soviet control that can trace an LOC** → ✅
- 16.3 Breakthrough: **10 VP for controlling at least one Soviet supply source hex with a valid LOC, 5 without; an additional 10 (total 20) for at least one "From Moscow" hex** → ✅ for the Soviet source (single award); Moscow hexes — (other map)
- 16.4: game ends after the Turn 9 Supply Check; **191 VP wins the campaign** → ✅ per-scenario table
- 17.1 VP bidding → ✅ win line overridable (optional)
- 17.2 Reserve/OKH: 1–4 = 3 units, 5 = 4, 6 = 5; restrictions when outside command range; **HQs activated this way do not activate other units** → ❌ optional, not implemented
- 17.3 HQ Transfer → ❌ optional

## Page 12 — 17.4–18.2
- 17.4 Soviet supply limitation (optional): LOC by road **or** railroad, up to 12 hexes to a road/rail hex then back to a supply source → ❌ optional
- 17.5 Axis Armor Activation Limit: **a German HQ may activate at most 10 mechanized units per activation** → ✅ `MAX_MECH_ACTIVATION`, spare units returned
- 17.6 Panzergruppe HQ Limitations (optional): second activation requires an LOC not using the same railroad another Panzergruppe used → ❌ optional (Leningrad has one Panzergruppe plus Manstein)
- 18.1 Leningrad (read verbatim and audited sentence by sentence):
  - **start chits**: Supply Check; Axis 4PzG, 16A, 18A, Manstein; Soviet 8A, 11A → ✅
  - **later**: Axis Turn 4 Reinforcement; Soviet Turn 2 27A, Turn 3 23A, Turn 4 Soviet Reinforcement → ✅
  - **from Turn 4, one Soviet Army chit of the Soviet player's choice each turn** → ✅ (found broken by this pass: the pool builder filtered those chits out because their HQs are off-map; **18.1 overrides 8.1/12.1 here** — fixed, tested)
  - **from Turn 4 the Soviet may build one fortress step per Supply Check; the maximum number of hexes with a fortress is three** → ✅ (general rule is two steps/six hexes; Leningrad overrides)
  - **Strategic Reserve not used; OKH not available** → ✅ absent
  - **3PzG transfer**: three marked units on Turn 7 of the track; on Turn 7 the Axis enters them with normal reinforcements → ✅ tested
  - **Zhukov's Command**: declared when an Axis unit enters a hex adjacent to Leningrad; each turn after, the Soviet may hold its Reinforcements chit; after a chit is drawn the Soviet may return it to the cup and play the held chit instead; **Manstein cannot cancel it** → ✅ all four clauses tested
  - **Soviet Reserves (optional 17.2)**: reduced to 1/2/3 units by die; such units cannot enter or leave an enemy ZOC; **they cannot attack** → ❌ optional
  - **victory**: ends after the Turn 9 Supply Check; **Axis wins on 54 VP or more** → ✅
- 18.2 Smolensk: chits; **Soviet may not construct fortresses**; **on Turn 6 withdrawal of mechanized units totalling at least 18 attack strength; withdrawn units do not count for VP**; short game 60 VP after Turn 6, full game 85 VP after Turn 9; breakthrough hexes 4230/4730 at 10/5 → ✅ scenario table has 60/6 and 85/9 and zero fortresses; withdrawal and 4230/4730 — (other map)

## Page 13 — 18.3, 19.0–19.3
- 18.3 Kiev: chits; **from Turn 4 one fortress step per Supply Check, maximum three hexes**; Strategic Reserve not used, OKH unavailable; **52 VP wins** → ✅ table has 52/9 and Kieve fortress 1 step / 3 hexes; chits and other-map content —
- 19.0/19.1 campaign components: all units except the three black-circle 3PzG; one of each chit; **Leningrad map laid first, Smolensk over it, Kiev over Smolensk** → — multiplayer/campaign
- 19.2 player roles (4–8 players) → —
- 19.3 Game Controller → —

## Page 14 — 19.4, 19.5, 20.0, 21.0
- 19.4 Controller flow (draw, queue, reveal, execution order) → — multiplayer
- 19.5 Interrupt commands in multiplayer: **the cancelled chit and all chits queued after it return to the cup; commands already executing are unaffected** → — multiplayer
- 20.0 Multiplayer variant: Master Control chits (Axis/Soviet Master ×8, Reinforcements, Supply, OKH, Reserve), cup composition by turn and player count, chit-draw procedure, dummy HQ chits, concurrent surprise attack → —
- 21.0 Credits and playtesters → —

## Page 15 — Map overview
Leningrad map = Army Group North; Smolensk = Center; Kiev = South, with the stacking order for the campaign. Confirms that the Leningrad scenario uses one map and one map's units → ✅ `SimGame` loads the Leningrad board and the 102 Leningrad units only

## Page 16 — Terrain Effects Chart and map symbols
- TEC verified entry by entry against `TEC`:
  - Plains 1 MP · no shift · advance 2 max → ✅
  - Light Woods 2 MP mech / 1 MP foot · 1 shift · 1 hex → ✅
  - Heavy Woods 3 / 2 · 2 shifts · 1 hex → ✅
  - Marsh 3 / 2 · 1 shift · 1 hex → ✅
  - Lake no entry or crossing · no effect · no effect → ✅
  - City other terrain in hex · other terrain +1 shift · 1 hex → ✅
  - Major City 1 MP · 2 shifts · 1 hex → ✅
  - Minor River +1 MP · **attack strength halved** → ✅ (halving applies to any river hexside)
  - Major River all MP (no crossing if starting or ending in an enemy ZOC) · attack halved → ✅
  - Road 1 MP normal, ½ MP strategic · no effect · no effect → ✅
  - Railroad other terrain · no effect · no effect → ✅
- Map symbols: German supply, Soviet supply, scenario border, start line, HQ deployment hex, deployment area, deployment range, breakthrough hex (Smolensk only) → ✅ all present in the map data or handled as N/A

---

# What reading the pages as images caught that the text extraction did not

1. **14.2 — enemy ZOC has no effect on a fortress hex** (page 11). Entirely missing; the ZOC still bit fortress hexes. Fixed and tested.
2. **3.3 — an LOC may *enter* an enemy ZOC hex, only not pass through one** (page 4). Our trace treated every EZOC hex as impassable, which scored major cities in an EZOC as out of communication → 5 VP instead of 10. Fixed: the trace may terminate in an EZOC, not traverse it.
3. **Per-scenario fortress limits** (pages 10, 12, 13): the general rule is two steps per Supply Check and six hexes; Leningrad and Kiev both reduce it to one step and three hexes; Smolensk forbids fortresses entirely. The table now records all five scenarios instead of two.
4. **18.1's army chits are selectable before their HQs arrive** (page 12). The 8.1/12.1 rule about off-map HQ chits had silently removed them; the scenario rule overrides it.
5. **Page 4's marker list** — the Out of Command markers exist as physical counters but carry no rule, so they are deliberately not modelled (the only "not modelled" item that isn't optional).
6. **11.3 vs 14.1** — 11.3 says a fortress may be built in *any* hex with an LOC; 14.1(1) restricts it to a friendly major city. The specific rule wins; recorded as an interpretation, not a silent choice.

Test suite after this pass: **101 conformance checks passing**. Coverage gate: **PASS**.

---

# Part 2 — the player aid cards (the components I had NOT read)

The rulebook is only half the rules. The components list also includes the scenario and
campaign player aid cards, and those were never read. Every card has now been read as an image
out of the module (`vmod/images/`).

## Leningrad Scenario Turn Track (`Leningrad-display.jpg`) — read, verified

| Turn | Date | Chits | Reinforcements | New chits |
|---|---|---|---|---|
| 1 | 22 Jun '41 · Surprise Attack (15.1) | GER 4 / SU 2 | — | GER 4Pz, 16A, 18A, Manstein; SU 8A, 11A; Supply Check |
| 2 | 30 Jun '41 | GER 4 / SU 3 | — | SU 27A |
| 3 | 10 Jul '41 | GER 4 / SU 4 | — | SU 23A |
| 4 | 20 Jul '41 · Axis supply check begins · Soviet Fortresses available | GER 5 / SU 5 | GER 2 / SU 6 | Axis Reinforcements; Soviet Reinforcements; Soviet Army x1 |
| 5 | 30 Jul '41 | GER 5 / SU 5 | GER 2 / SU 6 | Soviet Army x1 |
| 6 | 10 Aug '41 | GER 5 / SU 5 | GER 2 / SU 6 | Soviet Army x1 |
| 7 | 20 Aug '41 | GER 5 / SU 5 | GER 2 (+3Pz x3) / SU 6 | Soviet Army x1 |
| 8 | 30 Aug '41 | GER 5 / SU 6 | GER 2 / SU 6 | — |
| 9 | 10 Sep '41 | GER 5 / SU 6 | GER 2 / SU 6 | — |

Boxes printed on the card: **German Available Units**, **Soviet Available Units**,
**Eliminated Units**.

Against `TURN_TRACK` in `ava_leningrad.py`: **every date, GER/SU count, reinforcement count and
new-chit entry matches.** Previously these values were assumed; they are now verified against
the printed card. The Turn-4 note ("Axis supply check begins, Soviet Fortresses available")
matches `AXIS_SUPPLY_FROM_TURN = 4` and the turn-4 fortress rule.

## Activations card (`activation.jpg`) — read, verified
Zones: **Draw Pile**, **Current Chit**, **Used Axis Chits**, **Used Soviet Chits**,
**Axis Available**, **Soviet Available**. Matches `CUP`, `CURRENT_CHIT`, `USED_CHITS`,
`AVAILABLE_BOX` and the six zones the bridge reports from the live module.

## Charts card (`AVA-Charts.jpg`) — read earlier
CRT (66/66 cells matched `CRT`) and the Sequence of Play box (matches `SimGame.play`).

## TEC card (`AVA-TEC.jpg`) — read, verified
Identical to rulebook page 16: Plains 1 MP / no shift / advance 2; Light Woods 2 mech 1 foot /
1 shift; Heavy Woods 3/2 / 2 shifts; Marsh 3/2 / 1 shift; Lake none; City = other terrain +1
shift; Major City 1 MP / 2 shifts; Mountain (Kiev only) 2 shifts; Minor River +1 MP, attack
halved; Major River all MP (no crossing if starting or ending in an EZOC), attack halved;
Road 1 MP normal / ½ strategic; Railroad other terrain. All match `TEC`.
Map symbols: German Supply, Soviet Supply, Scenario Border, Start Line, HQ Deployment Hex,
Deployment Area, Deployment Range, Breakthrough Hex (Smolensk only) — all present in the map
data or handled as N/A.

## Smolensk Scenario Turn Track (`Smolensk-display.jpg`) — read, verified
Turn 1 Surprise Attack; **Axis supply check begins Turn 4**; **Turn 6: GER 4, "Remove 18-x-x
mech"** (the 18.2 withdrawal rule); reinforcements **GER 4 / SU 6 / SR 6**; Strategic Reserve
enters from Turn 6. Matches rulebook 18.2 and the scenario table (`Smolensk` 85 VP / turn 9,
`Smolensk-short` 60 VP / turn 6, no fortresses).

## Kiev Scenario Turn Track (`Kiev-display.jpg`) — read, verified
Turn 1 Surprise Attack; RUM command chits from Turn 2 (**RUM 2**); Turn 4 "Axis supply check
begins, Soviet Fortresses available"; reinforcements **GER 4 / RUM 2 / SU 7**. Matches
rulebook 18.3 and the scenario table (`Kiev` 52 VP / turn 9, fortresses one step / three
hexes).

## Campaign Turn Track (`Campaign-display.jpg`) — read, not implemented by design
Campaign-only values (Axis 14/15/17 chits, Soviet 8/13/16/19, reinforcements GER 10/RUM 2,
SU 19 + SR 12, available-chit rows). This is the linked campaign game; the trainer and bot are
scoped to the Leningrad scenario, and the campaign is recorded as out of scope rather than
half-built.

## What is still not "read": the four map images
`AVA-North-3900.jpg`, `AVA-Center-3900.jpg`, `AVA-South-3900.jpg`, `AVA-FullCG-3900.jpg` are
the printed map art. They are not rules text; their content (terrain, rivers, roads, railroads,
start line, play area, supply sources, cities, deployment zones) is what was extracted into the
CSVs and calibrated against the module's own grid, then checked hex by hex against the module
(1,995 hexes, zero name or pixel mismatches).

## Result of reading the cards
**No new discrepancies.** Unlike the rulebook page pass — which caught the fortress ZOC immunity,
the LOC-may-enter-an-EZOC rule, the per-scenario fortress limits and the 18.1 army-chit pool —
the card pass confirmed the values already in the code. That is the point: those values were
previously taken on trust, and now they are checked against the printed component.
