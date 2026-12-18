# Reds! in a web page

Play Reds! against the C++ general in a browser, from a link: nothing to install. The page is
a claude.ai artifact ("Reds! against the general"); these are its files.

```
index.html     the page: the map, the counters, the questions, new game, save and load
worker.js      runs the engine in the background, so the page never freezes
engine.js      the engine: general/src/web.cpp (the rules and the general) compiled to
               WebAssembly with emscripten: bash general/build.sh web
plans/         the general's weights for each side (copies of python/general/red.txt, white.txt)
               and its judge, judge.txt (general/lab/judge.bin, made by learn, in base64:
               base64 -w 0 general/lab/judge.bin > web/plans/judge.txt)
```

How it works: the page keeps a game as its seed and a record, one line for every decision of
either side ("R act move R1A 2914", "W loss WAFSR"). Each time you decide, the engine plays the
record again from the start with the same dice (so it is the same game), lets the general decide
for its side, and stops at your next decision; it answers with the board, the log and the
question, with the general's suggestion (ringed in gold). A whole game takes about a third of a
second in the page. The game is saved in the browser by itself; Save / load copies it as text.
The engine plays exactly as the native C++ build (checked: the same games byte for byte).

The map is drawn from the game's map data. "Real map..." shows the module's own map picture
under the hexes: choose your Reds .vmod (it is read in the browser, not uploaded).

Options in New game: your side, the scenario, and whether the general plays at once or thinks
ahead (the look-ahead of general/src/think.hpp: 192 tries a decision, each played two turns on
and then judged by the judge; about a second or two a decision in the page).
