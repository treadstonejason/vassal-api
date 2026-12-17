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
