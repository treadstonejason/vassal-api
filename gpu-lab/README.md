# AVA GPU Lab
Standalone Windows OpenCL movement prototype, 15 December 2026.

Double-click Run benchmark.bat to run one game. For the recorded four-game test,
open PowerShell here and run:

    python -B benchmark.py --games 4 --seed 101

Requires 64-bit Python, NumPy, and the AMD OpenCL driver. No PyTorch or SDK
required. Reads the sibling "ava ai/github/vassal-api" simulator and CSVs.
Use --repo with a different local clone if needed. No live VASSAL connection,
training, model writes or edits to that checkout. The comparison uses the
current Python rules as the reference, not an independent rulebook audit.

## What runs where
- benchmark.py generates CPU self-play games and samples setup, turn boundaries
  and final boards. It packs each side's occupancy, full stacks and enemy
  zones on the CPU. It queries every on-map unit and HQ for both movement modes.
- movement.cl runs one workgroup per query, with 64 lanes sharing a local
  distance array. Each tick relaxes eligible neighbouring hexes in parallel.
  Full stacks are excluded only at destination. Results are half movement
  points with 255 meaning unreachable. Static edges are uploaded once.
- opencl_backend.py uses the installed OpenCL runtime through ctypes. It
  accepts gfx1030 or RX 6800 XT and has no CPU fallback.

## Results on Ryzen 5 5500 and AMD gfx1030, driver 3652.0 (PAL,LC)
Reference commit 9978ea9. Seeds 101 through 104 produced 40 boards, 5,010
queries, 1,133 hexes per query, 5,676,330 checked cells and 218,980
reachable cells including starts. Every GPU result matched, including the
reconstructed Python dictionaries. A separate seed 42 run matched another
1,206 queries before the dictionary conversion benchmark was added.

| Warm batch measurement | Time |
|---|---:|
| Original Python movement, one process | 1591.64 ms |
| GPU path including input packing, transfers and Python dictionaries | 155.25 ms |
| Input packing alone | 56.60 ms |
| GPU dispatch with transfers, inputs already packed | 12.00 ms |
| Repeated resident dispatch, amortized, host clock | 0.44 ms |

The complete batch ratio was 10.25x vs one Python process. These are separate
median timings, not additive. The resident timing uses 10 queued dispatches
per sample, not device timestamps. Excludes creating the games, compiling
the kernel, building static tables and initial allocations. No comparison to
the full multiprocessing trainer yet. No claim about individual move latency,
GPU utilization percentage, games per second or improvement in playing strength.

## Next experiment
Measure actual query batch sizes in training, compare with a multicore CPU
baseline, and keep output on the device for a second operation such as
destination scoring. Compare complete games per second on matched seeds.
Validate edge cases and full game traces before considering integration.
Keep this lab separate from the playable project.

## Supply benchmark (second milestone)
Run "Run supply benchmark.bat" or use PowerShell in the lab:

    $env:PYTHONHASHSEED='0'
    python -B -u supply_benchmark.py --games 4 --seed 101

Use --games 0 for just three synthetic cases. The launcher pins the Python
hash seed because game seeds alone produced different state sets across
processes. Compare the printed input fingerprint when comparing timings.

supply.cl computes both sides in sequence per board. It derives zones from
occupancy, respects fortress suppression, and matches the reference engine's
separate reach and terminal sets. It applies the Soviet occupancy changes
before checking Axis rail connectivity and six additional hexes. Axis losses
are suppressed before turn 4. The benchmark compares loss hexes, not individual
counter identities. Synthetic fixtures check reopening supply after losses,
a stack location remaining occupied by a surviving unit, and the turn 3 exemption.
This does not update persistent units, place fortresses, remove Stand Fast
markers, implement optional rules, or replace the live supply phase.

Two separate processes on seeds 101-104 produced fingerprint 4464a3476b8bb0ef.
Each matched 36 real simulated supply checks plus 3 synthetic boards, 88,374
side/hex classifications. Real loss hex counts summed across checks were
11 Soviet and 22 Axis. These are comparisons to the existing engine only.

| Median batch time | Run 1 | Run 2 |
|---|---:|---:|
| Single Python reference | 74.080 ms | 68.581 ms |
| GPU with packing and Python sets | 12.026 ms | 11.698 ms |
| GPU incl transfers only | 2.293 ms | 3.436 ms |
| Resident dispatch amortized | 0.404 ms | 0.252 ms |
| Full batch ratio | 6.16x | 5.86x |

CPU timing excludes snapshot cloning. Both timings exclude the self-play
used to generate inputs and one-off setup. No full-training speedup measured.
The shared OpenCL adapter now queues both input writes before waiting on
readback. The movement regression on seed 42 also matched all 1,206 queries
(1,366,398 costs) after this change.

## Position evaluation (third milestone)
Double-click Run evaluation benchmark.bat or run in PowerShell:

    $env:PYTHONHASHSEED='0'
    python -B -u evaluate_benchmark.py --games 4 --seed 101

The evaluator requires OpenCL double precision. evaluate.cl is compiled with
supply.cl. Both sides trace the same board, with no loss application. Supply
stays in local GPU memory for the city, unit and scoring calculations.
Each returned row has the 14 ava_value features and the predicted final VP
(or actual VP at game end). The CPU packs counters, control, and eliminated
mechanized counts. No move generation or search is timed. Movement is a
separate benchmark because this model uses hex distances, not movement costs.

On seeds 101-104, 344 snapshots from self-play plus four extra test cases
matched 5,220 individual reference values within 1e-8. Maximum absolute
prediction difference vs Python was 2.13e-14 VP. This checks numerical parity,
not whether the existing model predicts real game outcomes accurately.
The 348-board input fingerprint was a711b42a20bc2180 across two runs.

| Batch | Python single process | GPU incl packing and readback | CPU / GPU |
|---|---:|---:|---:|
| 1 | 2.470 ms | 9.993 ms | 0.25x |
| 18 | 50.120 ms | 4.378 ms | 11.45x |
| 348 | 1239.595 ms | 61.335 ms | 20.21x |

Warm medians, excluding replay generation, static map preprocessing,
compilation and allocation. Small batches are sensitive to driver latency.
The first full-batch run was 19.23x. There is no isolated measurement of
the gain from fusing supply alone. The 18-board case approximates search
batch size with sampled positions, not one real activation. The trainer
plays ordinary policies and does not call this evaluator. Next benchmark
should time a whole search decision including the CPU rollouts and confirm
that the winning plan is unchanged. Regression runs passed for 27,192
supply statuses and 1,436,644 movement costs.

## Parallel activation search (fourth milestone)
Run "Run search benchmark.bat" for one pass. For several passes:

    $env:PYTHONHASHSEED='0'
    $env:OPENBLAS_NUM_THREADS='1'
    python -B -u search_benchmark.py --seed 101 --workers 6 --repeat 3

search_benchmark.py captures the largest activation seen for each side on
turns 2, 5 and 8 of a standard policy game. Each decision is replayed as a
fresh SearchPolicy activation with its default initial seed. This is a sample
of six positions, not an entire live game. Timings include 9 plans x 2
trials, completing the turn (or the game on turn 8), ranking with the
standard 0.5 VP margin and applying the chosen plan in the simulator.
Serial uses the original activation. Parallel uses a persistent CPU pool
with one trial per job. Hybrid packs boards in those workers and evaluates
the 18 results together on the GPU. Both include process communication.
The CPU still runs the simulations, including finish()'s own VP computation.
The hybrid path offloads final scoring only.

Recorded one pass then a separate two-pass run with rotated order. All
324 trial scores per method matched within 1e-8 VP. All 18 choices and
resulting piece positions, flip states, boxes, control, attack tracking
and RNG state matched. Raw timings are in search_results.csv.

| Sum of per-position medians in seconds | Original | CPU pool | Hybrid |
|---|---:|---:|---:|
| Six activations | 40.609 | 11.038 | 10.776 |
| Speed vs original | 1.00x | 3.68x | 3.77x |

Each position has three observations per method. Raw elapsed sums across
all 18 decisions were 119.8, 39.7 and 35.2 seconds. A few large outliers
in run 1 affected those sums. On runs 2 and 3 together CPU took 22.600 s
and hybrid 23.066 s. No consistent incremental GPU advantage established.
GPU startup (1.4-1.7 s) and worker startup (1.0-1.3 s) are separate.
Timings exclude capture, model loading, verification and VASSAL. There is
no integration with live AVA or training. Keep the pool open across turns.
Next profile the CPU trial loop before porting more stages.

## GPU graph calculations inside search (16 December 2026)
Double-click Run graph search.bat for three rotated passes. For profiling
and separate parity checks, run from this folder in PowerShell:

    $env:PYTHONHASHSEED='0'
    $env:OPENBLAS_NUM_THREADS='1'
    python -B profile_trials.py
    python -B graph_benchmark.py
    python -B graph_search.py --workers 6 --repeat 3

profile.txt is cProfile output for 12 simulations, two plans per position.
Of 12.032 profiled seconds, loc_cut_values took 2.567 cumulative seconds,
normal movement reachability 1.862, move_score 1.681 and dist_field 1.121.
Cumulative times overlap. Profiling overhead is excluded from benchmarks.

graph.cl computes a 1,133 by 1,133 land distance table once per worker.
gpu_graph.py uses NumPy minima and a bounded cache for multi-source distances.
The dynamic kernel processes the changing connectivity queries in parallel.
Substitutions are scoped to the lab Python processes. The existing checkout
and the standard lab launchers are unchanged. Final evaluation stays on
CPU for this comparison to isolate the graph work.

On 12 seed-101 trials shadow checks matched 546 fields and 59 graph queries
covering 6,809 candidates. Replaying those trials in one process matched
the CPU logs, piece states, scores and random state. Times in seconds:

| Pass | CPU | Static only | Static + dynamic |
|---|---:|---:|---:|
| 1 | 8.719 | 7.735 | 6.135 |
| 2 | 5.977 | 5.432 | 4.323 |

Six-worker search, same six activations from seed 101 repeated three times.
One pass then two more with --offset 1 to balance test order. All 324 trial
scores per mode, 18 plan choices and resulting board signatures matched.
185,505 candidate checks ran on GPU across the three passes. See graph_results.csv.

| Seconds | CPU | Static only | Static + dynamic |
|---|---:|---:|---:|
| Raw total | 46.93 | 37.94 | 34.20 |
| Sum of six per-position medians | 17.262 | 9.976 | 8.925 |

Median paired elapsed time fell 22.3 percent. GPU won 15 of 18 paired
decisions but lost the first pass overall (13.44 vs 10.30 seconds).
Slow individual calls affected both totals and per-position medians.
Worker startup including GPU setup took 3.1-3.3 s separately. This small
test is not a training throughput measurement. Broader seed coverage and
profiling move generation are worthwhile before integration.

## Full self-play and GPU movement (16 December 2026)

Double-click Run full games.bat or run in the lab:

    $env:PYTHONHASHSEED='0'
    $env:OPENBLAS_NUM_THREADS='1'
    python -B -u game_rate.py --verify
    python -B -u measure_moves.py

game_rate.py compares ordinary self-play with the existing weights and
the same six workers in all three modes. It does not train, save games,
run live search, or write anything in the original project. The GPU modes
use the lab graph calculations. Combined additionally runs move_eval.cl
through move_eval.py. Each mode plays all 18 seeds once, with mode order
rotated between batches. Pool and GPU startup (5.4 seconds) and a separate
six-game verification pass are excluded. Raw batch times in game_rate_results.csv.

| Final version | Seconds for 18 games | Games/min |
|---|---:|---:|
| CPU | 32.160 | 33.58 |
| GPU graph | 23.380 | 46.19 |
| GPU graph and movement including HQ | 19.796 | 54.56 |

The initial version left HQ choices on CPU. That version achieved 40.32
games/min versus 51.38 for graph alone in a noisy run. Two matched games
showed 0.95 of 1.79 seconds inside choose_move spent in CPU fallback,
including HQ and tie handling. The current kernel includes HQ scoring.
These figures measure self-play throughput, not a full training generation
or a comparison with the trainer's default 11-worker setting.

After the planning step, batch remaining normal and strategic routes and
precompute two scores per destination for empty and occupied hexes.
Python applies current stacking, dynamic adjustments and movement order.
Near-ties use the original choice method to preserve discovery order.
Other movement queries, including those in the planning step, remain on CPU.
The lab only substitutes methods inside the worker context.

The final shadow pass compared routes and 295,851 destination scores over
4,557 move decisions (93 tie fallbacks). All 18 timed seeds matched the CPU
on the simulation log, final counter positions and status, control, RNG state
and VP. This validates agreement with the existing simulator on sampled games.

## Isolated experimental training and worker sweep (16 December 2026)
Use Train in lab - CPU.bat (11 processes) or Train in lab - Radeon.bat
(6 CPU processes plus GPU). Each launches one small generation with two
mutations per side, four seeds per matchup, and eight held-out seeds.
These are experimental settings, too small to establish playing strength.
Every run creates a fresh experiments subfolder with checkpoint.json,
candidate.json and report.json. No promotion, live integration or auto-resume.
The candidate contains the retained weights even when no change wins.
The source weight hash is checked again before writing results.

lab_train.py imports the original mutation and episode functions and groups
independent games into a common queue. Each side plays the current and
hand-set opponents on paired seeds. A challenger must improve mean signed VP
and then win a fresh comparison. Held-out results compare the retained sides
with the original pair. Identical pairings are evaluated only once. CPU mode
uses the same experimental scheduling. Radeon mode accelerates the game
simulator, not neural training. Run these commands from the lab in PowerShell:

    $env:PYTHONHASHSEED='0'
    python -B -u worker_sweep.py
    python -B -u cpu_repeat.py
    python -B -u lab_train.py --workers 6 --population 1 --games 3 --holdout 6
    python -B -u lab_train.py --cpu --population 1 --games 3 --holdout 6

On 24 identical training games, the CPU with 11 workers and groups of 8
delivered 41.01 and 50.65 games/min. One queue of 24 gave 86.48 and 119.31
games/min. CPU test order was reversed on the repeat. Radeon with 6 and 8
workers gave 71.33 and 71.00 games/min respectively. All completed conditions
matched the same scores. The 11-worker GPU trial was stopped after several
minutes and has been removed from the sweep. Startup is excluded. These are
short runs on a busy PC. The CPU batch-of-eight case reproduces the original
queue size using the lab executor, not a timing of the entire original trainer.
See worker_results.json and cpu_repeat.json.

Matched 30-game lab pilots including setup:
- experiments/20261216-001738-241953 Radeon 6 workers: 30.807 s.
- experiments/20261216-001858-058341 CPU 11 workers: 27.376 s.

Both rejected the same two mutations and gave identical holdout scores.
No improvement in playing strength demonstrated. For longer experiments,
use more seeds and independent validation before drawing conclusions.

## C++ prototype (16 December 2026)

All files here are lab-only. Build native.bat compiles ava_native.cpp to
ava_native.dll with MinGW g++ 16, C++20 and strict multiply/add ordering.
native_core.py passes contiguous arrays to the library. Python still runs
the turn sequence, policies and combat. C++ handles static distances, up
to 64 connectivity alternatives at once, supply reach, pathfinding, and
batched move scoring. Python handles dynamic adjustments and tie breaks.
Native CPU workers do not require a working Radeon device.

Launchers:
- Run C++ benchmark.bat compares Python, GPU-assisted Python and C++ on
  matched games, with the C++ calculations also checked during the first
  six games. To omit the Radeon use python -B native_rate.py --no-gpu.
- Compare search depth.bat runs two and four trials per plan and replays
  differing decisions through game end on 12 fresh seeds each.
- Train in lab - C++.bat starts one small generation. Never installs results.
  For the shell commands, set PYTHONHASHSEED=0 and OPENBLAS_NUM_THREADS=1
  before Python starts. Set the working directory to this lab.

Earlier benchmark files native_results_6_101.json and native_search_previous.json
are from cf19526. The project changed during the investigation. Current results
below use 3d436d2, with the river policy, retrained weights and 17 features.
The lab updated its move scoring and variable plan counts. The OpenCL value
test packs the three new features in Python and scores the 17 inputs on-device.

| 18 self-play games, seeds 131-148, 6 workers | Seconds | Games/min |
|---|---:|---:|
| Python | 10.882 | 99.24 |
| Radeon + Python | 7.863 | 137.35 |
| C++ + Python | 5.576 | 193.68 |

See native_results_6_131.json. All game logs, final positions, control, RNG
and VP matched. Six additional games matched on seeds 121-126. Uses ordinary
policies, no live VASSAL or search. Startup excluded. Rates fluctuate with load.

Search: six positions from seed 121, 6 workers. Total Python two trials
9.784s, native two 4.746s, native four 8.521s. All shared trial scores and
equal-budget decisions matched. Four trials changed two decisions. In
fresh_outcomes.json the Axis won 0/12 either way on turn 2 and the Soviet
won 11/12 either way on turn 5. Mean VP for the deciding side worsened with
four trials in both samples. No evidence to change the default search depth.

### Latest training comparison and independent check (3d436d2)
Six workers, identical lab training settings and 112 games per backend:
- C++ experiments/20261216-081136-962022, 66.640 seconds.
- Python experiments/20261216-081244-125619, 112.268 seconds.
Candidate file hashes matched. These are individual runs on a shared PC.
For the paired replay use test_candidate.py experiments/20261216-081136-962022
with --games 48 and either --side Axis or --side Soviet. Each test changes
one side against the unchanged opponent, using the same 48 new game seeds.
- Axis: 43.35 to 41.17 mean Axis VP, 3 to 2 wins. Do not promote.
- Soviet: 43.35 to 41.48 mean Axis VP, 45 wins both times. No proven win gain.
No lab candidate has been installed. Raw results are in the C++ experiment
folder, pairs_Axis_9124000.json and pairs_Soviet_9124000.json.

### Weighted route speed test on 3d436d2
Run "Run efficiency.bat" to regenerate efficiency_results.json. The old mode
uses Python for weighted routes only, with all earlier C++ optimizations on.
Native mode uses C++ for weighted routes and caches up to 128 fields per
worker. Treat cached fields as read-only. Both run on CPU.

Six warmed workers alternated order over four batches of six games each
(seeds 131-154). All 24 paired game traces matched. Six verification games
also checked 2,199 route fields against Python. Of 8,961 timed route calls,
8,219 reused a cached field. Combined throughput rose from 106.1 to 148.1
games/min. Individual native batches ranged from 115.6 to 204.3 games/min.
Use within-run comparisons because other workloads affect these timings.

Six positions from seed 121, repeated twice in reverse backend order with
two rollouts per variant, averaged 1.608 versus 0.864 seconds per decision.
Scores, choices and checked game states matched. Worker startup and position
capture are excluded. These timings do not establish a playing strength gain.

In experiments/phase-20261216-081839/phase_results.json the early_special
candidate won 3/48 held-out games versus 1/48 for the original. The mean
paired VP gain of 0.29 was smaller than its standard error of 1.09.
Keep the original weights. No candidate was installed.
