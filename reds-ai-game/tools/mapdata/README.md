# How the map data was made

These scripts drafted `data/reds_hexes.csv` and `data/reds_hexsides.csv` from the map
picture inside the module (`images/Map 200p.jpg`). They need numpy, Pillow and
OpenCV, and `REDS_MAP_IMAGE` pointing at the picture. Some steps were run by hand
between them, so they are a record of the method, not a one-click rebuild.

**The CSV files in `data/` are the master copy now.** Correct them with the map checker
(`map-checker/reds_map_checker.html`), not by re-running these.

What each step did:

1. `classify.py`, `decide.py`: every pixel gets the nearest map colour (clear, forest,
   swamp, mountain, desert, sea, lake, off-map); a hex is forest / swamp / mountain /
   desert when that covers more than 45% of its land, sea or lake when it has almost no
   land.
2. `sides.py`: along every hexside, the colours of the front-border dashes (red), the
   national borders (pink band) and water. The Occupation Line (grey barbed wire) was
   found the same way, then traced by hand where it runs under the national border and
   through the Pripyet marsh and the Sea of Azov.
3. `regions.py`: fronts, Poland, the Baltic Republics, the Transcaucasus and the area west
   of the Occupation Line are flood-filled between those borders.
4. `cross.py`: rail and river links are where a rail line (the large connected black
   lines) or a river (thin blue lines, seas and lakes removed) crosses a hexside.
5. `cities.py`: city symbols by colour and shape (grey/red/purple/blue, square = city,
   circle = resource city), krug triangles; names, ports and supply sources were added by
   hand (supply sources from rulebook 12.8).
6. `model.py` + `overrides.json`: the hand corrections made while checking every part of
   the map tile by tile (`tiles.py` draws the tiles, `checks.py` finds dead-end rail
   lines and rivers). `export.py` writes the CSV files.
