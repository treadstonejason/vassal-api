# Reds! - rules as the engine will implement them

Written from the Reds! 2nd edition rulebook (GMT, 2012; `rules/REDS-RULES-2012.pdf`,
text in `rules/rules_text.txt`), the module's charts and the map, as the spec for the
rules engine. Section numbers are the rulebook's. When this file and the rulebook
disagree, the rulebook wins: fix this file. Look at the PDF pages too, not only the text:
the worked examples are pictures.

## Turns

Order on the track (W = winter, letters = strategic turns):
1 Aug 1918, **A**, 2 Sep, 3 Oct, 4 Nov-Dec (W), **B**, 5 Jan-Feb 1919 (W), 6 Mar-Apr, 7 May,
**C**, 8 Jun, 9 Jul, 10 Aug, **D**, 11 Sep, 12 Oct, 13 Nov-Dec (W), **E**, 14 Jan-Feb 1920 (W),
15 Mar-Apr, 16 May, **F**, 17 Jun, 18 Jul, 19 Aug, **G**, 20 Sep, 21 Oct, 22 Nov-Dec (W),
23 Jan-Feb 1921 (W), 24 Mar-Apr.

Scenarios (same setup): *Red vs White 1918-19* ends at strategic turn E; *Russian Civil
War 1918-21* ends after turn 24.

**Operational turn (number)**
1. Initiative: each side rolls 1d6, Red +1 if a leader is in the Field Staff box; high
   roll wins, re-roll ties. Turn 1: White has it.
2. Random events: non-initiative side rolls 2d6 on its table, then the initiative side.
   In Mar-Apr, river flotillas held over winter come back here (20.12).
3. Makhno allegiance (from turn B on, 16.1).
4. Strategic movement (not on turn 1): non-initiative side, initiative side, then the
   Red Train step.
5. Action phase:
   * Command step: work out each side's chits (7.4-7.7).
   * Chit pool step: the initiative side picks one of its chits to go first; its other
     chits, all the other side's chits and the Logistics chit go in the cup.
   * Initiative activation, then draw chits one at a time until the cup is empty. A
     front/faction chit = operational movement (may create garrisons) then combat. The
     Logistics chit = White supply, White rally (may remove garrisons), Red supply, Red
     rally (may remove garrisons).
   * Remove Done markers.

**Strategic turn (letter)**: victory check; Allied withdrawal check (from C); White
reinforcements, Red reinforcements, White replacements, Red replacements.

## Set-up (3)

* Units with a 4-digit code start in that hex. Letter codes (e.g. B2522) arrive on that
  strategic turn (in that hex if one is given).
* Special units (air, armoured trains, garrisons, partisans, river flotillas, tanks)
  start in the holding boxes and enter by events. White has the White Sea naval
  flotilla available; the other three arrive on turn B.
* Markers: Red Train 2813, Red Verdun 3119 (Tsaritsyn), People's Gold on its hex; AFSR
  commander Denikin; Turn on 1, White initiative; Red resources 5 (Moscow, Tula,
  Petrograd, Tsaritsyn, People's Gold), White resources 2 (Izhevsk, Simbirsk); all four
  seas White.
* White control: Kandalaksha 1403, Kem 1605, Ekaterinodar 2924, Samara 3212, Ufa 3408,
  Samarkand 5315, Merv 5320, hex 5421. Red control: every other unoccupied non-Red city
  in Russia east of the Occupation Line.
* Tsar: 1d6, 1 = Nicholas II alive (helps White rally), 2-6 = dead.
* Counter mix is a hard limit (except Control and Done markers).

## Neutral areas (3.4)

Transcaucasus, Poland, the Baltic Republics and everything west of the Occupation Line
are out of bounds for movement, supply and ZOC until turn B. After B they may be
entered, but Poland stays neutral until it enters the war (15).

On turn B: Red gains unoccupied Red cities west of the line; White gains Reval 1312,
Batum 3326, Sevastopol 2525; NW Army and Polish chits added; Polish entry, Makhno,
Freikorps and Tanks events start; the line stops blocking ZOC.

## Victory (4)

* Red automatic: controls every city outside Poland and the Baltics, **or** every
  resource city and has conquered Poland. (Gold not needed.)
* White automatic: Red does not control Moscow plus at least two other resource cities
  (Gold does not count).
* Checked each strategic turn.
* 1918-19: if no automatic win, Red wins if it forced the Major Allied Withdrawal;
  otherwise White. If the Major Withdrawal happens in this scenario, Red wins on the
  spot unless White's automatic condition holds (18.5).
* 1918-21: after turn 24, Red wins if either Red automatic condition holds, otherwise
  White.
* After conquering Poland, Red loses at a victory check with fewer than 4 manpower of
  Red units in Poland (15.4).

## Activation (7)

* Red fronts: Central Asia, East, North, South, Southwest, West, set by the front
  border hexsides on the map (they mean nothing to White). Plus the Field Staff chit.
* Red chits each turn: Field Staff always; every front with a leader in its box; plus
  any two other fronts of Red's choice (shown to White).
* Field Staff drawn: Red activates any front not yet activated this turn; if that
  front's chit is still in the cup it is set aside when drawn.
* White chits: AFSR, AIF, Siberian, North & Islamic at start; Northwest and Polish from
  turn B. AIF chit removed at Major Withdrawal; Polish chit removed if Poland is
  conquered or makes peace.
* An activated front/faction: its units move, then attack. Units marked Done can do
  neither.
* Done (10.9): a Red unit that moves, advances or retreats from a front already
  activated into one not yet activated is marked Done.

## ZOC (8)

* Infantry and cavalry have ZOC into the six adjacent hexes. Not across unfrozen lake
  hexsides, all-sea hexsides, the border of neutral Poland, or the Occupation Line
  before turn B. Estonian Army ZOC stops at the Baltic border.
* No ZOC: garrisons, partisans, raiding cavalry, special units.
* Ignore enemy ZOC: Red 1st Konarmiia, raiding cavalry, Makhno inside the Makhno
  District (marked Z).
* Friendly units negate enemy ZOC for strategic movement, retreat and supply, **not**
  for operational movement.
* Operational move: stop on entering enemy ZOC; never ZOC to ZOC directly.
* Strategic move: may start and end in enemy ZOC, may not pass through un-negated ZOC.

## Stacking (9)

* 6 manpower per hex. A Red leader in a front box allows 9 in as many hexes of that front
  as the number on the leader. If the leader leaves, over-stacked hexes must be fixed by
  the end of that front's next movement step or the excess dies (White picks).
* Checked at the end of each strategic move step, operational move step, combat step and
  the reinforcement/replacement phase.
* Don't count, one of each type per hex: aircraft, armoured train, garrison, naval
  flotilla, river flotilla, tank, Gold, Red Train.
* Partisans never stack with anything.
* Different White factions never stack (AIF may stack with any).
* Nobody stacks with or enters neutral Poles or Nationalist garrisons (White may stack
  with / pass through the Ukrainian garrison).

## Movement (10)

**Strategic** (infantry, cavalry and the Gold only; never on turn 1; not out of supply):
* Starts and ends in a friendly-controlled (not neutral) city.
* Rail/river: any distance along connected rail **or** river hexes (infantry/cavalry may
  not mix the two in one turn; the Gold may). Not into enemy-controlled cities or enemy
  hexes, not into neutral-occupied hexes (White through the Ukrainian garrison is ok;
  empty neutral cities ok), not into a Makhno District city unless a friendly unit is
  there (Red: or a Red Terror marker). No river movement in winter.
* Limits per phase: White 2 manpower AFSR + 2 manpower Siberian + the Imperial Gold;
  Red 9 manpower + the People's Gold.
* Sea: port to port of one friendly-controlled sea, 4 manpower per sea per side. Not
  White/Baltic seas in winter. Von der Goltz never. A unit can't do both rail/river and
  sea in one turn.

**Operational**: pay terrain cost per hex up to the movement allowance; no saving or
skipping; finish one unit/stack before the next.
* Armoured trains: unlimited along connected rail; river flotillas: unlimited along
  connected river. Neither may enter an enemy city unless moving with infantry/cavalry,
  and each must end stacked with infantry/cavalry or die.
* Garrisons never move. Air and naval flotillas are only placed in combat.
* A unit in supply may not end its move out of supply (supply state taken at the start
  of the movement step).
* Poland: Red may not enter while neutral; non-Polish Whites never; neutral Poles stay
  within one hex of Poland.
* Baltics: AIF never; von der Goltz stays inside until the Freikorps event; Estonian
  Army never moves or attacks outside; NW Army units that leave may not come back.
* Cossacks stay within 8 hexes of their home krug (not across all-sea hexsides) and may
  not attack beyond it; raiding Cossacks too.
* Makhno stays within 2 hexes of the Makhno District.
* Before turn B: nothing enters the Transcaucasus or west of the Occupation Line.

## Terrain (chart)

| Terrain | Move cost | Combat | Other |
|---|---|---|---|
| Clear | 1 | - | |
| Swamp / forest | 2 | - | |
| Mountain | 2 | 1L | |
| Desert | prohibited | prohibited | |
| River (in hex) | - | 1L* | supply may run along it |
| Volga | must stop** | 1L* | supply may run along it |
| Lake hexside | prohibited (clear in winter) | prohibited (clear in winter) | supply may cross |
| City / resource city | 1 | 1L | |
| Red city / Red resource city | 1 | 1L for Reds only | White must occupy to control; no White partisans |
| White/Red supply source | 1 | - | no partisans |
| Makhno District | 1 | - | must occupy a city to control it |
| Rail line | 1 | - (may add armoured train) | supply may run along it |
| Krug | - | - | no partisans |

\* Only if no attacker is in a hex on the same river (11.4). Two rivers in one hex: the
shift applies if the attackers are on neither, or along only one of the three lines.
\** A unit entering a Volga hex must stop unless it began its move on a Volga hex or
leaves across a rail hexside.

## Combat (11)

* Active units (supplied or not) may attack adjacent enemies. Voluntary; one defending
  hex per combat; all defenders in it take part; each unit attacks at most once, each hex
  is attacked at most once per combat step. Attacks are resolved one at a time, in any
  order.
* Garrisons never attack, and are ignored in defence if other units are there.
* Partisans attack alone, and (except Makhno) only lone garrisons or partisans. Raiding
  cavalry only lone garrisons or partisans. AIF attack only on a turn White rolled event
  6.
* Order: name the attack; attacker commits air/naval; defender commits air/naval; odds;
  modifiers; strengths; differential; result; apply.
* **Odds** = attacking manpower : defending manpower, rounded in the defender's favour
  (7:4 -> 1-1, 2:3 -> 1-2). Terrain shifts are cumulative; after shifts anything below
  1-3 is 1-3 and anything above 4-1 is 4-1 (6-1 in a city -> 5-1 -> 4-1 column).
* **Strength** for each side = (1d6 x number of its units) + sum of their modifiers
  (attack modifiers for the attacker, defence for the defender), never less than the
  number of units.
* **Differential** = attacker strength - defender strength.

Combat Results Table (rows: differential; columns: odds):

| diff | 1-3 | 1-2 | 1-1 | 2-1 | 3-1 | 4-1 |
|---|---|---|---|---|---|---|
| -7 or less | AR | AR | AR | AR | AR | a |
| -6 to -4 | AR | AR | AR | AR | a | ad |
| -3 to -1 | AR | AR | AR | a | ad | adR |
| 0 | AR | AR | a | ad | adR | dR |
| +1 to +3 | AR | a | ad | adR | dR | aDR |
| +4 to +6 | a | ad | adR | dR | aDR | DR |
| +7 to +9 | ad | adR | dR | aDR | DR | DR |
| +10 to +12 | adR | dR | aDR | DR | DR | DR |
| +13 or more | dR | aDR | DR | DR | DR | DR |

* a / d: the side's largest-manpower non-garrison unit is disordered (owner picks among
  equals). A / D: every non-garrison unit on that side is disordered. R: that side's
  non-garrison units retreat 2 hexes and its garrisons die.
* Disordered = flip a two-step unit; a disordered or one-step unit is eliminated. If all
  defenders are eliminated, garrisons in the hex go too. A lone garrison dies only to R.
* **Retreat**: end exactly 2 hexes from the defending hex and at least 2 from every
  enemy unit in the combat, or die. End in supply if possible (not raiders/partisans).
  Units may split. Excess over stacking dies. Passing through un-negated enemy ZOC costs
  one extra disorder for the stack per ZOC hex; ending in one kills. Only into hexes the
  unit may enter (trains along rail, flotillas along rivers). Units that retreat into a
  hex attacked later in the same step add nothing and die if the defender gets any result.
* Red Verdun (3119): Red units there ignore retreats unless tanks attack; a lone garrison
  there still dies to R. Removed for good once White occupies 3119.
* **Advance**: attackers may enter the hex if all defenders are gone; ZOC doesn't matter;
  trains only along rail, flotillas only along rivers; a supplied unit may not advance
  out of supply.

## Supply and rally (12)

* Checked in the Logistics segment (White then Red). Out of supply then = one disorder.
* A unit is in supply if it is within 1 hex of its supply source, or within 1 hex of a
  rail or river hex connected to the source, or on the coast of a friendly sea.
* Connected = a path of at most two segments, one all-rail and one all-river, meeting in
  a common hex. A port-to-port hop across a friendly sea can be part of the river
  segment. Rivers still work for supply in winter.
* Blocked by: enemy or neutral units (the Ukrainian garrison stacked with White doesn't
  block White), un-negated enemy/neutral ZOC, enemy-controlled cities, unoccupied Makhno
  cities (Red Terror ones don't block Red), and before turn B the Occupation Line. Lake
  hexsides and non-Makhno neutral cities don't block.
* Sources: Red: Moscow 2313, Tashkent 5412. White: AFSR Odessa 2124, Sevastopol 2525,
  Novorossiysk 2825, Batum 3326; Siberian Omsk 4301; North Army Murmansk 1201,
  Archangel 1904; NW Army / Estonia / von der Goltz Reval 1312; Poles Warsaw 1221;
  Islamic Ashkabad 4922 and hex 5421; AIF any White source outside Poland and the
  Baltics. Port sources work whoever controls the sea.
* Out of supply: no strategic movement, no rally, disorder at Logistics, armoured
  trains/flotillas can't be placed with them, no Cavalry Raid marker.
* Never affected by supply: partisans, garrisons, raiding cavalry. Cossacks in their home
  krug are always supplied.
* **Rally** (Logistics, each supplied disordered unit, 1d6): Red 1-2 (automatic in or
  next to the Red Train); White 1-2 (1 after the Major Withdrawal); AIF 1-3; Poles
  neutral 1, at war 1-2, in or next to Warsaw with Reds in Poland 1-3. Modifiers:
  Wrangel -1 for AFSR; Semenov raid +1 for Siberians; White corruption +1 for AFSR,
  Siberian, North and NW infantry/cavalry. Tsar alive and no Major Withdrawal: one
  supplied AFSR or Siberian infantry rallies automatically. Partisans rally without
  supply.

## Control (13)

* A city (and hex 5421) belongs to the last side to enter it.
* Red cities and Red Terror cities go back to Red whenever no White unit is in them.
* Makhno District cities (Ekaterinoslav 2423, Gulai Pole 2522) are neutral unless a
  non-Makhno unit occupies them or Red Terror converts them.
* Cities held by Polish units are neutral, even at war.
* Seas: all White at start. From the Major Withdrawal on, Red takes the Baltic, Caspian
  and White seas on which it holds a port, for good. The Black Sea is always White.
* Resources: resource cities plus the Gold count for withdrawal and victory. Resources
  held by neutrals (Poles, Makhno, Nationalist garrisons, von der Goltz before the
  Freikorps event) count for nobody.

## Reinforcements and replacements (14)

* Reinforcements on their strategic turn: may go in enemy ZOC, not in enemy cities or
  hexes; stacking applies; if nowhere legal, they slip to the next strategic turn.
  - In the printed hex if there is one.
  - Red: a Red-controlled city that can trace supply to Moscow.
  - AFSR: a White-controlled non-Red, non-Red-Terror city in supply to a Black Sea source
    (or the source); Sevastopol only if nowhere else fits.
  - North Army: same, to Murmansk or Archangel. Siberians: same, to Omsk.
  - Cossacks: their home krug only. Poles: Warsaw or a Polish city in supply to it.
  - Naval flotillas: off map by their sea.
* Replacements: eliminated infantry/cavalry come back disordered, placed like
  reinforcements (ignore printed hexes). Unused ones are lost. Units with a
  non-replaceable dot never return.
  - White: 1 AFSR and 1 Siberian unit (until the Major Withdrawal), 1 Polish unit, and the
    Ukrainian garrison in Kiev 1920 if it was eliminated and Kiev is not Red.
  - Red: 1 for Moscow; 1 for Petrograd 1611 and 1 for Tula 2315 if in supply to Moscow; 1
    per full three other resources (Gold included) in supply to Moscow.
  - Makhno: once per game Red may replace it, disordered, in or next to the District.

## Poland (15)

* Neutral: Poles attack only hexes next to Poland and stay within 1 hex of it; Red may
  not enter Poland or attack Poles; non-Polish Whites never enter Poland; nobody stacks
  with Poles. Poles may use special units.
* Entry: after turn B, when the Polish chit is drawn and any of: 2+ non-partisan Red units
  in the Baltics; Red holds a Baltic city; fewer than 4 manpower of supplied Red units
  within 5 hexes of Poland; Major Withdrawal has happened and White has the initiative.
* At war: free movement; rally as above. Miracle of the Vistula once per game (Logistics,
  supplied Reds within 3 hexes of Warsaw): all Poles in/next to a Polish Warsaw rally;
  one eliminated Polish army returns full strength in Warsaw; one White tank and one
  armoured train may be placed in Poland.
* Conquered: Red holds Warsaw 1221 at the end of a Polish activation. All Poles and the
  chit go; Red must keep 4 manpower in Poland (15.4). Holding is being the last to enter
  (13.1): any Red unit that passes through an empty Warsaw does it, an armoured train too
  (it may enter neutral cities, only not enemy ones: 20.3).
* Peace: in a Logistics segment after Poland entered, if no Red units are in the Baltics
  and no supplied Poles are outside Poland/Baltics, Red may roll once per turn: 1-3 =
  permanent peace. Poles and chit go; Red may leave Poland but not enter or attack in it;
  Red permanently removes one infantry/cavalry army (West or Southwest front if possible);
  Riga stops counting as a resource.

## Makhno (16) and Nationalist garrisons (17)

* From turn B, each Makhno phase: Makhno joins the side opposite the closest unit (count
  hexes, ignore ZOC, not across all-sea hexsides; ties go to White being closer, so
  Makhno turns Red). Red Makhno activates with its front (South or Southwest), White
  Makhno with AFSR.
* Garrisons Azerbaijan 4124, Georgia 3625, Lithuania 1218, Latvia 1315, Ukraine 1920:
  neutral; nobody stacks with or enters them (Ukraine: White may); only Red may attack
  them (and von der Goltz in the Baltics after Freikorps). Latvia gets the Baltic
  flotilla against von der Goltz.

## Allied withdrawal (18)

* At each strategic turn's withdrawal phase White suffers a withdrawal if it holds fewer
  resources than: C 3, D 4, E 5, F 6, G 7 (none on A or B). First = Minor, second = Major.
* Minor: remove AIF Odessa and both Czech divisions for good.
* Major: remove all AIF, naval flotillas, AIF chit, White aircraft and tanks; Red takes
  seas as in 13; at the first Logistics after it, NW Army units still in the Baltics are
  removed; Batum stops being a source and Whites in the Transcaucasus are out of supply;
  the Tsar stops helping; White rally becomes 1; no more AFSR/Siberian replacements.

## Winter (19)

Nov-Dec and Jan-Feb. No sea movement, naval flotillas or amphibious landings on the
White/Baltic seas. Lakes count as clear; units on all-lake hexes die at the thaw. No
river strategic movement (rivers still carry supply). River flotillas go to the next
Mar-Apr box; the flotilla event does nothing.

## Special units and markers (20)

* **Aircraft**: from events; kept off map; one per side per combat, with a supplied,
  non-partisan, non-raiding Red, AFSR, NW, Polish or AIF unit; one combat per turn, then
  to next turn's box. Die to any disorder, ignore retreats. White aircraft never return.
* **Amphibious marker** (White, event): in an activation, up to 3 manpower of infantry or
  2 of cavalry (not mixed) go from a port to any empty coastal hex of a friendly sea (not
  Baltic/White in winter); no further move, may attack. One use.
* **Armoured trains**: from events; placed on a rail hex with a supplied infantry/cavalry
  unit of an allowed faction; move/attack/retreat only along rail; must end with
  infantry/cavalry. White ones activate with the faction of a unit they are with (once a
  turn) and never return when eliminated; Red ones activate with their front.
* **Cavalry Raid marker** (White, event): on one activated supplied cavalry unit; no ZOC,
  ignores ZOC, always supplied, no rally, attacks only garrisons/partisans; may be removed
  at a Logistics segment when the unit is in normal supply.
* **Garrisons**: never move or attack; an active infantry/cavalry unit (even disordered,
  out of supply or raiding) may leave one in each city it starts in or enters, if a
  garrison of its side/faction without a dot is free. May be removed at Logistics.
* **Gold**: belongs to the side that last stacked with it; moves only strategically;
  never retreats; worth one resource.
* **Naval flotillas** (White only): committed to a combat with a White unit in or
  attacking into a coastal hex of its sea; never hurt; one combat per turn.
* **Partisans**: from events; White ones need a same-faction infantry/cavalry unit on the
  map (Basmachi: an Islamic unit). White placement: empty hex 4+ from any White unit, not
  a Red city, supply source or Red ZOC; Siberian in East front, South Russia in South
  front, Basmachi in Central Asia. Red placement: empty White-controlled city, not a
  krug, source or White ZOC. Never stack; attack alone; only partisans/lone garrisons
  (Makhno anyone).
* **Red leaders**: from events; Field Staff box or a random front box; never move; leave
  only when replaced. Effects: free chit for their front, 9-manpower hexes, +1
  initiative from the Field Staff box.
* **Red Train**: starts 2813; each Red Train step goes to any rail hex free of enemy units
  and un-negated ZOC and rail-connected to Moscow the same way. All Red units in or next
  to it rally automatically (not within 6 hexes of a Polish Warsaw while at war). If an
  enemy enters its hex it comes back next turn.
* **River flotillas**: from events (not in winter); placed with a supplied non-raiding
  infantry/cavalry unit on a river (Red not on the Vistula), else lost; move/attack/
  retreat along rivers; must end with infantry/cavalry; activation like trains.
* **Tanks** (White): from events; not into swamp/forest; must end with infantry/cavalry;
  activate with the faction they are with, once a turn; cancel Red Verdun when attacking;
  all go at the Major Withdrawal.

## Random events (2d6, each side, 6.3)

| Roll | Red | White |
|---|---|---|
| 2 | Political intrigue: White initiative switches to Red | Freikorps (after turn B) |
| 3 | Red leader | Typhus: disorder one full-strength Red infantry/cavalry |
| 4 | Red partisan | Tank (after B, before Major Withdrawal) |
| 5 | White corruption (+1 to those White rallies this turn) | Amphibious invasion or cavalry raid marker |
| 6 | Semenov raid (+1 Siberian rally this turn) | AIF offensive (AIF may attack this turn) |
| 7 | Red armoured train | White armoured train |
| 8 | Red Terror marker in a non-Red city Red controls (not krug, White source, Baltic or Polish city) | White partisan |
| 9 | Red river flotilla (not winter) | White river flotilla (not winter) |
| 10 | Red leader | White aircraft (before Major Withdrawal) |
| 11 | Red aircraft | Political intrigue: remove a random Red leader; Red initiative switches to White |
| 12 | Red leader | Wrangel replaces Denikin (after turn C) |

Red leader: pick at random from those not in play; put him in the Field Staff box or
roll 1d6 for a front box (Field Staff box order on the map: North 1, West 2, Southwest 3,
South 4, East 5, Central Asia 6); a leader already in that box goes back to the pool.
An event that can't happen does nothing.

## Optional rules (21, official, all in play in every new game)

21.1-21.3 together (help White): the three AFSR infantry divisions set up rallied; White
gets the first two action phases on turn 1; no replacements on turn A.
21.4 (helps Red): any Red event that can't happen becomes a Red leader event.

As played here: 21.2 White chooses both chits (as the initiative lets him choose the first);
21.4 also covers Political Intrigue on turn 1 (the rule's own example: 6.1 gives White that
turn's initiative) and Political Intrigue when Red already has the initiative. The Red player
may decline the leader. A game saved before these rules were in goes on without them.

The module also has extra units by its author (black triangle: Steel, Cheka, Shkuro,
Shock, Finnish and Ukrainian armies, Bessarabia, Baku, Batum corps). They are house
rules, not in the rulebook; left out.

## The rule errors put right on 2026-12-23

The engine did not follow this file everywhere (list: `REVIEW-2026-12-22.md`, section 2). It does now; one test per
error in `python/test_review.py`. How the wording is played where it leaves room:

* **8.3** "for all purposes" (1st Konarmiia): its own supply line is not cut by enemy ZOC either.
* **9.1** Stacking counts when a step ends: a unit may move into a full hex that others can still leave. What is over the
  limit at the end of the step is eliminated, the owner choosing (after a retreat at once, 11.6).
* **9.7** After a lost leader the big stacks of his front stay until that front's next movement step ends; they may not grow
  meanwhile. White then picks what goes.
* **12.3** "End out of supply" is judged on the board as it is after the move: ZOC the unit held off, a city it leaves or takes.
* **14.3** The Ukrainian garrison also comes back to Kiev when White units stand there (only "not Red-controlled" is asked).
* **14.5** Makhno may come back once, whichever side he was on when he was eliminated.
* **20.2, 20.4** White holds at most one marker of each kind; event 5 gives the one that is free. The landing needs the port
  and the sea; a landed unit may attack but not move. The raid marker comes off in Logistics if White wants, when the raider is
  in normal supply.

## Worked examples from the rulebook (use as tests)

1. **Combat 1 (11.6)**: AFSR army (2 MP, attack +3) attacks the disordered Red 1 Army
   (4 MP, defence -1). Odds 2:4 = 1-2. Both roll 3: 3+3=6 vs 3-1=2, differential +4 ->
   `ad`. 1 Army (already disordered) is eliminated; AFSR is disordered and may advance if
   it stays in supply.
2. **Combat 2**: three AFSR units (5 MP, modifiers +2 +3 -1) attack 16 Army (4 MP, +2) in
   Moscow. 5:4 = 1-1, city shift -> 1-2. Both roll 6: 18+4=22 vs 6+2=8, +14 -> `aDR`. The
   retreat must pass an enemy ZOC, the extra disorder eliminates 16 Army; 1 Don Cossack
   advances into Moscow. (Had both rolled 1: 7 vs 3, +4.)
3. **Strength floor**: defence modifiers 0, -1, -3 with a roll of 2: (3x2)-4 = 2, raised
   to 3 (one per unit).
4. **ZOC movement (8.6)**: near Izhevsk/Ufa, the 1st Czech Division in enemy ZOC can't
   move even into the 2nd Czech's hex; the 2nd Czech can only step into two hexes first.
5. **Strategic movement (10.5)**: AFSR army by sea Odessa -> Novorossiisk (Black Sea is
   White); 1 Don Cossack by rail to Novorossiisk, not through Rostov (a Red city); Kappel
   Brigade negates the ZOC on the rail line.
6. **Supply (12.5)**: units A-E around Ekaterinoslav; the 16 Army's ZOC blocks the rail
   in 2422; unit C in Ekaterinoslav keeps the Makhno city from blocking; unit D traces
   port to port via Taganrog; unit E (Siberian) is supplied by the friendly coast only.
7. **Rivers (11.4)**: Red attacks on Kazan avoid the river shift only with units B and C,
   and get no city shift because Kazan is a Red city.
8. **Operational movement (10.9, 10.12)**: 15 Army has a Done marker after entering the
   East front; the 1st Siberian can't take Kazan because it can't move out of supply; the
   Siberian Cossacks are at 8 hexes from Omsk and can't go further west.

## Rulings: where the rulebook leaves room, and what the engine does

Confirmed by the user on 2026-12-18: all 11 as written. Each one is a single place in the code.

1. **Combat strength (11.3 F)**: "the number of his participating units" counts every unit
   in the combat, aircraft, naval flotillas, armored trains and tanks included.
2. **Attacker retreats (AR)**: 11.6 speaks of "the defending hex"; attackers retreat two
   hexes from the hex they attacked from, ending two or more hexes from every defender.
3. **Rivers (11.4)**: an attacker is "along the same river" when the river runs from its hex
   into the defender's hex. Where three river lines meet (Kazan, for example), attackers
   must come along two of them, as the Kazan example says.
4. **Cities passed through (13.1)**: a unit that moves through an empty city takes it (the
   last side to enter it). Strategic movement through cities changes nothing (10.3 lets
   units pass through neutral cities).
5. **The Volga (TEC)**: entering a Volga hex ends the move unless the unit began on a Volga
   hex; from there it may still go on across a rail hexside.
6. **Supply, the one-hex step (12.4)**: may cross a lake hexside (the TEC lets supply cross
   lakes), not an all-sea hexside.
7. **Reinforcements of armies without a line in 14.1** (Northwest Army, Estonia, Islamic,
   AIF): a White-controlled city that can trace supply to their own source (Reval for the
   Northwest Army). The Northwest divisions' arrival hex is not printed on the front.
8. **Peace with Poland (15.5)**: tried at most once per turn, in any Logistics segment while
   Poland is at war and the two conditions hold.
9. **The Red Train (20.10)**: when an enemy unit enters its hex it comes back in Moscow at
   the start of the next operational turn, and may then be moved in the Red Train step.
10. **Makhno**: never changes who controls a city (13.1 treats Makhno District cities as
   neutral unless occupied by other units); his Z works only inside the District (8.3).
11. **Combat example 2 (11.6)**: the rulebook's example has the 1st Don Cossacks attack
   Moscow, more than 8 hexes from their krug; 10.12 forbids that, so the engine does too.
