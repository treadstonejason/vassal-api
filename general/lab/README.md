# The workshop of the generals

What the generals were made with. The game needs none of it.

* `plans/` - plan files for `tune.exe`, `match.exe`, `deep.exe`, `gain.exe` (line 1: 42 weights, line 2: the dials in the order of
  `general/src/general.hpp`; missing ones have their usual value). In the game: `a12` (Germans: `a11` with the rear in depth, `Gcut` 1.5; judge `j11`), `s6` (Soviets). Before: `a11`, `a8w` (judge `j7`).
  `a14w` (`a14` with `Oweak` 8) is the Germans' second plan, `axis2.txt`, since 2026-12-24.
  `s7r`: a Soviet tuned to raid the rail rear (tests only).
  `a9` and `j9` were a round of training that was no better.
* `scripts/` - exams and comparisons (`exam.sh`, `round.sh`, `ideas.sh`), whole games on the Python rules (`whole.py`), and replays of a
  saved chat log (`turn4.py`, `drive.py`, `cut.py`: where was the railroad cut?). Paths start with `C:/Users/YOU/Desktop/ava ai`:
  put your own there.
* `rear_depth/` - the rear in depth as two patches (installed 2026-12-18; kept as the record of what changed) and `rearstat.cpp`.
* `games/` - chat logs of the user's games since 16 Dec 2026. German points, 54 needed: as the Soviets 18, 41, 36, 52, then
  against the German orders `a11`: 59 (they took an empty Leningrad on turn 8) and 17 (two Soviet reinforcements put by rail
  next to the East Prussian border on turn 6 cut both German railroads; 23 German units died of no supply on turn 8);
  as the Germans 53 (old Soviet AI), 28, 33 (Soviet general).
* `replay/` - rebuild a position of a saved game from its chat log (`turn4.py`: `position(line, seed)`), find where the
  German railroad was cut at each Supply Check (`cut.py`, `cut9.py`), test a move (`lenin8b.py`) or a reinforcement
  placement (`place9.py`). Paths point to `C:/Users/YOU/...`; change them to your folders.
