# AVA standalone CPU engine

Double-click **Play games.bat** for a fresh nine-turn game followed by a
1,200-game batch. **Run AVA.bat** runs the embedded verification suite and
a single independent game with seed 131. AVA.exe can be copied alone.
It imports KERNEL32.dll and msvcrt.dll. The standalone game requires no
Python, DLL from the lab, external map, trained weights or game recording.

## Commands in PowerShell

- `.\AVA.exe --play 131` plays an independent game with cumulative turn totals.
- `.\AVA.exe --games 1 1200 12` plays seeds 1 through 1200 on 12 CPU threads.
- `.\AVA.exe --trace 131` emits decisions and board checkpoints for audit.py.
- `.\AVA.exe --verify` checks 619 checkpoints in six recorded reference games.
- `.\AVA.exe --demo 2026` runs only the turn scheduler on fixed starting positions.
- `.\AVA.exe --bench 120000 12` and Benchmark.bat measure recorded replay speed.
- `.\Build.bat` rebuilds with MinGW g++ C++20 and checks the replay suite.
  Keep the parent engine headers and the generated .inc files for rebuilds.

## Independent games

The executable starts from the embedded Leningrad setup from revision 3d436d2.
Both players use basic hand-written policies. They choose chits, normal and
road moves, combats, first-hex advances and reinforcement placements. C++
resolves the opening segment, interrupts, step losses, retreats, supply,
fortress and marker changes, city control, victory points and game end.
Players sometimes decline legal options, including second-hex advances.
The independent modes never read the replay action streams. Seed initialization
uses standard MT19937, so the same Python seed does not imply the same game.

On this PC, 1,200 independent games measured 5,955 games/min on one thread,
17,175 on six and 32,078 on twelve. These are individual timings. See games-*.txt.
All three runs returned the same checksum, 13387041705302326568. The Soviet
player won all 1,200 games with mean Axis VP 19.2042 against a target of 54.
This is a weak baseline. The AI has no trained weights, GPU or learning loop.
Throughput is not comparable to the original trained policy or a lookahead search.

## Reference checks

For development only, run `python -B audit.py 131 24` and
`python -B audit.py 2001 32` with PYTHONHASHSEED=0 from this directory.
The checker imports the adjacent project's Python rules. It tests destinations
against normal and strategic reachability, checks activations and placements,
re-resolves combat and supply, compares board snapshots and checks turn scores.
The two sets passed 56 games, 15,093 moves, 2,926 combats and 504 scores.
This is sampled coverage. It does not independently validate every scheduler
decision, optional rule, setup choice or rare edge case.

The development exporters require the adjacent reference project, Python
environment and lab DLLs. Run export_reference.py and export_rules.py from
this folder with PYTHONHASHSEED=0 and OPENBLAS_NUM_THREADS=1 only to refresh
the embedded data, then rebuild. Review changes to reference fixtures before
accepting a rules update.
