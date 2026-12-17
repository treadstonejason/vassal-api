# The workshop of the generals

What the generals were made with. The game needs none of it.

* `plans/` - plan files for `tune.exe`, `match.exe`, `deep.exe`, `gain.exe` (line 1: 42 weights, line 2: the dials in the order of
  `general/src/general.hpp`; missing ones have their usual value). In the game: `a11` (Germans, judge `j11`), `s5` and `s3b` (Soviets). Before: `a8w`, judge `j7`.
  `a9` and `j9` were a round of training that was no better.
* `scripts/` - exams and comparisons (`exam.sh`, `round.sh`, `ideas.sh`), whole games on the Python rules (`whole.py`), and replays of a
  saved chat log (`turn4.py`, `drive.py`, `cut.py`: where was the railroad cut?). Paths start with `C:/Users/YOU/Desktop/ava ai`:
  put your own there.
* `games/` - chat logs of the user's games since 16 Dec 2026. German points, 54 needed: as the Soviets 18, 41, 36, 52; as the Germans
  53 (old Soviet AI), 28, 33 (Soviet general).
