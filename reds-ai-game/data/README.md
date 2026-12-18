# Reds! map data

Read off the module's map, checked part by part, and tested against the rulebook
(`python/test_map.py`). Load it with `python/reds_map.py`. Check or correct it with
`map-checker/reds_map_checker.html` (open the page, choose the Reds! .vmod).

Hex numbers are the printed ones (CCRR). `x`, `y` are the hex centre in pixels on the
module's map picture (5888 x 3810).

## reds_hexes.csv (one row per hex on the map, 1017)

| column | values |
|---|---|
| terrain | clear, forest, swamp, mountain, desert, sea, lake |
| front | North, West, Southwest, South, East, Central Asia (land hexes; for Red activation, 7.2) |
| region | Russia, Poland, Baltic, Transcaucasus |
| west_of_line | Y = west of the Central Powers' Occupation Line (out of bounds before turn B, 3.4) |
| city | city, resource, red (Red city), red_resource |
| name | city name as printed |
| port | the sea the city is a port on: White, Baltic, Black, Caspian |
| krug | Cossack home krug letter: S Siberian, O Orenburg, U Ural, D Don, T Terek, K Kuban |
| supply | supply source of: Red, AFSR, Siberian, North, Northwest, Polish, Islamic (12.8) |
| makhno | Y = Makhno District |
| coast | the seas the hex touches |
| checked, note | for your own checking in the map checker |

## reds_hexsides.csv (only hexsides with something on them, 632)

| column | values |
|---|---|
| rail | Y = a rail line runs from one hex into the other |
| river | river / volga / vistula = a river runs from one hex into the other |
| water | sea / lake = the whole hexside is water (no movement or ZOC across; lakes freeze in winter) |
| front | Y = front border (red dashes) |
| national | Y = national border (Poland, Baltic Republics, Transcaucasus) |
| occupation | Y = the Occupation Line |

## Calls made where the map leaves room

* **Terrain**: a hex is forest, swamp, mountain or desert when that covers more than 45% of
  its land.
* **Volga**: the double-line river from Nizhnii Novgorod (2612) to Astrakhan (3620/3621).
  Above Nizhnii (Rzhev, Tver, Yaroslavl) it is drawn like any other river, so it is a
  plain river there.
* **Ports**: every city whose hex touches a sea, including Petrograd and Riga. Rostov
  touches only the Don, so it is not a port. Murmansk counts as on the White Sea.
* **Aral Sea**: drawn in sea blue, so its hexsides are sea, not lake. It is not one of the
  four seas: no ports, no control.
* **Crimea** joins the mainland only across 2424|2524 (Perekop); 2424|2425 and 2523|2524 are
  sea.
* **Occupation Line**: from the Gulf of Finland down the east shore of Lake Peipus, past
  Pskov, Vitebsk, Gomel, Kharkov and Lugansk, around Rostov and Taganrog, then through the
  Sea of Azov to the Kerch Strait (Crimea west of it, the Kuban east).
* **Fronts**: the West / Southwest border runs along the Polish border for one hexside,
  1519|1620.
* **Rail junctions**: where two rail lines cross in a hex with no city, they connect there.
* Hexes under the title banner, the map tables and the sea-control boxes are off the map
  or sea.

## reds_units.csv (one row per counter, 141; 13 of them module extras)

Front values from the 2012 countersheet picture in the module (it matches the rulebook's
own pictures); back (disordered) values from the module's counter pictures, which show
both sides. Checked by the user on 2026-12-18 with `map-checker/reds_unit_checker.html` (all correct).

| column | values |
|---|---|
| side | Red, White, Neutral (Nationalist garrisons, Makhno, the module's Ukrainian armies) |
| faction | Red; White: AFSR, Siberian, Islamic, North, Northwest, Estonia, Freikorps (von der Goltz), Polish, AIF; Nationalist; Makhno. Blank for White special units (they act with the unit they are with) |
| type | infantry, cavalry, partisan, garrison, armored_train, river_flotilla, naval_flotilla, aircraft, tank, leader |
| manpower, attack, defense, move | front face; move U = unlimited (trains, flotillas), * = placed in combat only; garrisons have no attack |
| manpower_d, attack_d, defense_d | back (disordered) face; blank for one-step units |
| steps | 2 = flips to its back first, 1 = eliminated by one disorder |
| no_replace | Y = non-replaceable dot |
| ignores_zoc | Y = Z symbol |
| krug | Cossack home krug letter (move in a yellow box: stay within 8 hexes, 10.12) |
| leader_stacking | Red leaders: hexes with 9-manpower stacking |
| setup | hex = on the map at the start; letter = arrives on that strategic turn (letter + hex: in that hex); box = special units holding box; pool = Red leader pool; start = White Sea flotilla, available off map |
| start | disordered = sets up on its back side |
| optional | Y = extra unit made by the module's author, not in the rulebook |

Calls made, and where the information came from:

* **2012 counter values used where the module's pictures differ**: North Army +2 +0 (module
  +1 +2), Kappel +2 +0 (module +1 +0; the rulebook's stacking example also shows +2 +0),
  Estonia 1 manpower (module 2), no non-replaceable dot on the Siberian and Basmachi
  partisans. Their back faces come from the module's pictures and may be outdated too.
* **Set-up printed on the back**: units with no code on the front set up on their back
  (disordered) side, with the hex printed there. The module does not include the backs, so
  their hex and side up come from the module's Scenario Setup: 3, 5, 6, 7, 9 Armies and
  Turkestan; Drozdovsky, Kornilov, Markov (3024); Kuban Cossacks (2825); AIF Archangel,
  Murmansk, Onega, Trans-Caspian. Rule 21.1 (the three AFSR divisions "set up Rallied")
  agrees that they normally start disordered.
* **Arrival turns from the module's reinforcement boards**: Red 13-16 Armies on A, 1st
  Konarmiia on D, 2nd Konarmiia on E; White: AFSR Army on A, every other White
  reinforcement on B (North Army, the three Northwest divisions, the Poles and the White
  units marked B). The North Army and the Northwest divisions have no arrival hex printed
  on the front: they enter as 14.1 says for their army (North Army near Murmansk /
  Archangel); the Northwest divisions' hex is not known.
* **Makhno** is one unit with two counters (Red and White); only one row.
* Markers (Red Train, Red Verdun, Gold, Red Terror, control, events) are not units and are
  left out.
