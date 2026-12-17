# Reds AI Game

An AI opponent for GMT's *Reds! The Russian Civil War 1918-1921* (2nd edition) in
VASSAL, built the same way as the A Victory Awaits AI in the rest of this repo. It is a
separate project: it does not change or import the AVA code (that code may be read and
copied from).

```
NOTES.md            what the Reds! VASSAL module contains (maps, grid, boxes, setup)
RULES_SPEC.md       the rules as the engine will implement them, with the rulebook's
                    worked examples as test cases
rules/              the rulebook (PDF) and its text, page by page
tools/read_vmod.py  lists where every piece starts in the module's setup; hex <-> pixel
```

## Plan

1. **Map data**: terrain of every hex; rivers (which river runs through each hex), the
   Volga, lake and all-sea hexsides; rail lines; cities, resource cities, Red cities,
   ports, krugs, supply sources; front borders, the Occupation Line, Poland, the Baltic
   Republics, the Transcaucasus and the Makhno District.
2. **Unit data** from the counters: manpower, attack/defence modifiers, movement,
   set-up hex or arrival turn, non-replaceable dot, Z symbol, faction.
3. **Rules engine** with tests (the rulebook's examples first).
4. **Fast simulator** and the **AI** for both sides.
5. **VASSAL side**: the AI bridge plugin and a sidecar that runs the game, as for AVA.
