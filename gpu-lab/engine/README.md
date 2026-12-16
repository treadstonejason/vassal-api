# Native board module

Run "Run checks.bat" with MinGW g++ and the same Python environment as the
lab. It builds board.dll and runs replay.py against the sibling project.
The original project and weights are read only. Results go to results.json.

On revision 3d436d2, seeds 131 through 136 supplied 3,109 independent
move and removal examples. Ten constructed checks also exercise deployment,
double removal, a pre-resolved intermediate city, water and invalid stacks.
Invalid positions must match Python's validation result. The kernel applies
the action first, then returns a validity flag. It does not reject the action
or decide whether a path is legal. The caller must discard invalid branches.

Each 664-byte board uses uint16 words for a scenario flag, 108 ordered
location/box/flip triples and seven city owners. Scenario metadata is shared.
The C ABI expects trusted contiguous input from replay.py and disjoint outputs.
The test checks every output word, validation flag and unchanged input.
Python supplies a fresh pre-action snapshot and any passed cities per row.
No native game loop, ordered pools, hidden draws, RNG, path generation,
scoring or policy are included in this module yet.

Timing compares a Python list and dictionary implementation and C++ with
preallocated output on the same packed batch. Median of nine samples, 50
batches per native sample. Input packing, Python simulator replay, strategy
and GPU transfers are excluded. This measures CPU board operations only.

## Continuous native replay

Run checks.bat rebuilds both entry points and runs sequence_test.py and
replay.py. The sequence entry point in sequence.cpp uses board.hpp and a
1,314-byte snapshot. This includes the compact board, last turn started
(zero before the first Begin), and three padded queues of piece IDs for
eliminated pieces and both available pools. The arrival schedule is shared.

One call takes one root and a pre-resolved event list. Trace mode writes
every successor. Final mode writes only the last. Rejected events return
their one-based index. Discard all outputs on failure. The caller supplies
trusted buffers and valid game decisions. This is not a legal move generator.

On 3d436d2, six games (131 through 136) yielded 3,879 events. The test
checks every recorded state, the final-only result, and the same stream
run one event per call. Direct flips are reconstructed in piece order
within a loss group and checked against Python at the group boundary.
Each game also tests rejection of a skipped turn, wrong queue head and
invalid ordering. The independent branch test above remains separate.

See sequence_results.json for per-game medians. Mean of those medians
was 17.33 microseconds in final mode versus 3,652.60 microseconds for
individual calls. Separate calls also repeat setup, queue unpacking and
serialization. Timings exclude preparing input, deciding actions, random
draws and scoring. Python still selects the events and scores the game.
This is a CPU replay benchmark only.

## Native turn scheduler

Run checks.bat builds the DLL and runs turn_test.py, sequence_test.py and
replay.py. Run turn speed.bat measures full games separately after the build.

turns.cpp receives the policy selections and handles held chits, shuffling,
drawing, standard interrupt thresholds, reinsertion, end-of-turn actions
and the final supply check. The scheduler uses Python-compatible MT19937
state at shuffles and reinsertions. It runs on CPU. turns.py exposes
play(game, policies) for fresh Leningrad games with ordinary ava_ai.Policy
instances. It calls the Python simulator for board effects, policy selection,
turn arrivals, history and scoring. This is separate from sequence.cpp.
Search clones, custom policies, mid-turn resume and training still use
the existing driver. The live project is unchanged.

On 3d436d2, turn_results.json records 240 synthetic schedule pairs and
six full game pairs with 619 checkpoints. Full game runs share the same
existing native calculation kernels. The checks compare cup, held and used
chits, returned and seen sets, board, city control, available pools and RNG
state. Complete game logs and scores must also match.

turn_speed.json records six warmed workers running four batches of six
games per mode in alternating order, seeds 131 through 154. All paired
digests matched. Throughput was 171.6 games/min with the Python scheduler
and 177.1 with C++. Batch variability exceeds the difference. This does
not establish a reliable speed improvement. The next integration step is
to connect the board state to the scheduler and reduce per-event calls.

## Live native session

Run checks.bat now includes session_test.py. Run session speed.bat compares
the new session with the previous native scheduler. Use python -B -u
session_speed.py --repeat with PYTHONHASHSEED=0 and OPENBLAS_NUM_THREADS=1
for seeds 155 through 178 and the reverse starting order.

session.cpp keeps the board, ordered pools, turn schedule and random state
alive until the game ends. Each tick accepts a batch of resolved actions
and produces the next event. At turn start the scheduler reads the native
board flag to decide whether to hold the Soviet reinforcement chit. The
session applies arrivals from its own schedule. The adapter owns the
scenario arrays until close_session. Discard the session on any error.

Python still selects chits and actions, resolves board effects, maintains a
second board for policy queries and scores the game. The two random generators
exchange counts of consumed MT19937 words. Only verification mode requests
full snapshots from C++ at each tick. Training and search are unchanged.

On 3d436d2 the live tests compared 619 session snapshots including the board,
ordered pools, turn and random state. The reference game also matched at
619 checkpoints. Both modes matched all six reference logs and scores.
Session ticks include 54 turn starts and 3,825 other board commands.
These are CPU tests. No GPU or training speedup is implied.

## Scheduled arrivals and reinforcement queues

Use session.play(seed, native_queues=True) after the usual scenario setup
to run the experimental queue path. The default live session still uses
the Python queue policy. The original training project is unchanged.

Before chit selection C++ flushes pending actions, applies scheduled arrivals
and returns the arrival IDs and both ordered queues. On a reinforcement
event the native planner uses the base allowance from the scenario table,
current arrivals still waiting, the first eligible HQ, full-strength stats
and lexical piece ID order. Returned pieces enter the waiting list at full
strength in this scenario. The Python policy still chooses destinations
and updates its board after each placement. The native board applies those
placements on the next tick, checking them against the front of its queue.

session_test.py explicitly enables native queues. On 3d436d2 seeds 131-136
matched at 619 session checkpoints with 18 arrivals, 64 queue plans and
252 placements. Verification compares the returned order and count with
the original Python policy before any placements.

Run queue speed.bat compares the previous live session (false) and the
native queue path (true) with six warmed workers, alternating batch order.
The 24 paired games in queue_speed.json ran at 97.15 and 85.12 games/min.
The 24 fresh pairs in queue_repeat.json ran at 155.28 and 132.31 games/min.
All game digests matched. Both comparisons favored the previous path.
Timing varied widely across batches, so these differences cannot be
attributed to sorting alone.

queue_profile.py records call count, own milliseconds and cumulative
milliseconds in queue_profile.json. On seeds 131 and 132, destination
selection took about 91 percent of reinforcement processing time in the
native queue path. These are profiled single-worker times and should not
be used to estimate full-game throughput.
