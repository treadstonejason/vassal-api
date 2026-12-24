# Handover - read this first

Written for the next Claude session working on this project (in the cloud on this repo, or in
the desktop app on the user's PC in the `ava ai` folder), and for the user. Last updated
2026-12-18 by a cloud session (branch `claude/optimistic-bell-bod6cr`, merged into `claude/nifty-clarke-uhhkt8` the
same day at the user's word; see the first entry of section 3).

## 0. Keep this file current

Several chats work on this project in turn (cloud sessions and the desktop app). The repo is
the only thing they share. **Before you stop, and whenever the user says they are switching
chats or running out of usage:** commit and push everything to `claude/nifty-clarke-uhhkt8`,
and update sections 3 (what was done) and 7 (open items) here so the next chat can carry on.
**When you start:** pull that branch, read this file and `git log --oneline -20`.

## 1. Working with this user

* They want it to **work**, not explanations. Test before you report: play the thing, look at
  it, then say plainly what changed and what is still not done.
* They care that the **rules are exact** (they found an activation bug themselves and asked
  that bugs be found before they hit them). `RULES_AUDIT.md` is the rule-by-rule record - keep
  it true when you change rules code.
* Plain language, short answers, no jargon. They are on Windows.
* Never ask for their passwords or GitHub login. It is never needed.
* **One branch only**: `claude/nifty-clarke-uhhkt8` (the repo's default). The user has asked
  for every session to commit and push there - do not leave work on another branch. If your
  session was started on its own `claude/...` branch, merge your work into
  `claude/nifty-clarke-uhhkt8`, push, and delete your branch.
* **Done 2026-12-14 (desktop session):** the extra branch `local-work-2026-12-13` (the desktop
  folder as it was on 2026-12-13, old code and the old wrong-rules training weights) is now the
  tag `archive/local-work-2026-12-13` and the branch is deleted on GitHub. `git ls-remote origin`
  lists one branch, `claude/nifty-clarke-uhhkt8`, plus that tag. The desktop clone still has a
  local branch of that name (same commit as the tag); `git branch -D local-work-2026-12-13`
  removes it if wanted.

## 2. What the project is

An AI opponent for MMP's *A Victory Awaits*, Leningrad scenario, played in **VASSAL 3.8.4**.

| Part | Where | What it does |
|---|---|---|
| Plugin (Java) | `bridge/src/*.java`, built into `module/AVA-v1_31_3_-AI.vmod` by `bridge/add_ai_bridge.py` | HTTP API on 127.0.0.1:8765 (read the board, move, menu commands, dialogs); toolbar buttons (Next, Fight, Clear ATK, Manstein, Zhukov, End turn, Update, ...); the right-click menu items; movement circles (`AiReach`); red crosses on attacked hexes (`AiCross`); dialogs (`AiAsk`) |
| Sidecar | `python/ava_control.py` (port 8770) | Runs the game in VASSAL: sequence of play, chit draws, the AI's turns, checks your drags (undoes illegal moves), asks your decisions in dialogs, scores |
| Rules engine | `python/ava_engine.py`, `python/ava_leningrad.py` | Every rule: movement, ZOC, supply, combat, retreats, advance, reinforcements, fortresses, VP. Shared by everything below |
| Simulator | `python/ava_sim.py` | Fast copy of the game for training and look-ahead (`clone`, `from_live`) |
| German AI | `python/ava_general.py`, `python/general/`; C++ sources in `general/` | Leads the Germans; needs Windows and AVX2, otherwise the AI below plays them |
| AI | `python/ava_ai.py` (policy), `python/ava_search.py` (look-ahead), `python/ava_value.py` (end-of-game VP model), `python/ava_setup.py` (the German setup fitted to yours) | Trained weights in `python/weights_trained.json`, VP model in `python/value_model.json`; `bench_raid.py` measures supply-line defence, `optimize_deployment.py` makes the AI's setup |
| Tests | `python/test_rules.py` (227), `python/selftest.py` (46), `python/audit_game.py` | Run all three after any rules change |
| Data | `data/*.csv` | Terrain, hexsides (rivers/roads/rail/start line), units, deployment - read off the map by hand |
| Rules | `rules/` (PDF + text) | The rulebook |
| Web version | `web/`, `.devcontainer/` | VASSAL + AI in a browser tab via Docker/noVNC; GitHub Codespaces link in `web/README.md` |
| Windows launchers | `launch/` | `AVA AI.bat` starts VASSAL + the sidecar; `sync-from-github.ps1` updates the desktop folder |

## 3. What has been done (newest first)

* **2026-12-24, desktop - the Germans move single units with thought, and expect the worst. INSTALLED.** Exam with both sides thinking
  about **everything** the real game thinks about (`FULL=1`, new: chits, armies, interrupts, arrivals, forts, withdrawals; the exams
  before let the Germans think about more than the Soviets and flattered them), 320 tries, 33 whole games on the same seeds
  (790000...): the Germans of 23 December 5 of 33 (15%), 42.8 points, **the new ones 19 of 33 (58%), 54.4 points**. Confirmed on new seeds
  (791000...): 11 of 22 (50%), 55.9 points. **Together 30 of 55 (55%)**: about the goal of 50%, not far above it. By cities (first 33): Tallinn
  and part of Leningrad 8 won of 10, only Leningrad 5 of 6, only Tallinn 6 of 9, neither 0 of 8.
  - **Units** (`polish` in `think.hpp`): once the plan is chosen, every unit is tried in up to four other places, one at a time and
    always with the same dice; the best change is kept, and again from there, six rounds. The same dice leave so little noise
    (0.06 a game) that a few tries tell. Worth +0.045 an activation, choosing the plan itself is worth +0.015 (`look.cpp`, 48 positions); the
    old second look (`refine`, many units at random at once) is worth +0.019. Most on turns 7-9.
  - **The worst answers** (`findDanger`): before an activation 56 ways to play for the Soviets are tried against the usual German one; half
    of the imagined games are then played against the four that hurt most. From 44 positions of turn 8: 15 wins without both, 20
    with units, 24 with both.
  - More ideas for the look-ahead (`prizes`): panzers to one prize while the infantry takes or holds the other, storms at any price, dashes; a second
    plan (`axis2.txt` = `a14w`: `a14` with `Oweak` 8). No random variations any more (`wanted` 0). "Leningrad" ideas no longer wait
    until the city is quite empty (`Oweak`): one HQ of strength 2 used to keep everybody away.
  - Time: a German activation 5.2 s on average (7 at most) on the user's PC instead of 3; the Soviets as before.
  - Why the Germans lost: the Soviets cut the railway behind the front in the last turn before the Supply Check (up to 30 units, 9 of them
    mech). Tallinn: K+R+home 30, Tallinn 10, nine whole panzers 9, five dead Soviet mech 5 = exactly 54, no slack; with fortress +2 (there by
    turn 6) one storm takes it 0% of the time at strength 26, 17% at 32, 50% at 40.
  - **No help, measured:** choosing better among the plans (the old way already gets 0.044 of the 0.047 that perfect choosing would; priors and
    correlations between ideas add nothing); judging every option by its worst answers only (`stand`: 0 of 9); Soviets without fear of being out of supply as imagined enemies;
    training the plan from positions of turns 5-6.
  - Tools: `deep.exe` with `START=file.pos FROM=turn` goes on from recorded positions (`NOTES=file` writes them), `look.exe` says in minutes what
    a way of moving units is worth. Everything else: desktop `general-work/2026-12-23 Germans`.
* **2026-12-23, desktop - the Germans look ahead differently. INSTALLED.** (a) Three turns instead of two, and the judge is asked at
  the start of every turn on the way (`along`). (b) Ideas that lead to the same moves go on as one (`merge`; of 48 about 26
  differ). (c) Every idea is also tried as a course that is kept up, not for one activation only (`hold`): before, a push over
  several turns never showed its worth. (d) Every second imagined enemy raids (`raids`). (e) A new German `judge.bin`, which
  also sees the cup, units cut off, the score after a Supply Check now, garrisons and distances. The Soviets think as before.
  - Exams, 80 tries, same settings otherwise. Against Soviets that do **not** think: old 19 of 46 (41%), a+b+c+e **66 of 100**, all
    five 33 of 60 (55%; installed, because without the raids it won only 7 of 22 against thinking Soviets).
  - **Against Soviets that think: no better.** Old 41 of 108 (38%), all five 18 of 44 (41%). **The goal of 50% with look-ahead on
    both sides is not reached.** Thinking Soviets hold Tallinn (with all five it falls in 1 game of 10, against 1 of 2).
  - What decides: without Leningrad or Tallinn the Germans won 0 of 103 games. Cities lost behind the front were a symptom.
  - No help: imagined Soviets who pick the best of several replies (by the judge, 4 of 8 but slow; by the score after a Supply
    Check, 3 of 12); a softer yardstick for the judge (0 of 8); thinking one step (`steps`); judging moves between two chits.
  - Whole games at the real settings: 5 minutes each with both sides thinking, 1,700 or more games ahead per plan, no failures.
  - Sources of the experiments, the judge's teacher (`teach.cpp`) and all results: desktop `general-work/2026-12-23 look-ahead`.
* **2026-12-22 evening, desktop - the AVA general's engine is faster, with the same results.** A plain game takes 43 ms instead
  of 66 (one thread, old and new measured one after the other). `soldiers.hpp`: supply is worked out from the sources and the last board of each side is
  remembered; the railway cuts are found on a tree of the railway. `general.hpp`: `worst()` and the front-line planner stop early.
  `think.hpp`: an imagined game that has the same board and the same dice as one already played is not played again.
  Checked with the new `bench.cpp` (a fingerprint over whole games): equal to the old engine for the installed plans and five
  other pairs of plans; whole thinking games give the same scores. 236/236 and 46/46 with the DLL built on the PC.
* **2026-12-22, desktop - everything on one branch again.** `claude/optimistic-bell-bod6cr` merged in full (plans a13/a14 and
  their exams, not installed; exam tools). No game file changed. `reds-ai-game/HOW TO PLAY.txt` had become an empty file when
  it was moved (37e0ea5); its text is back. On the PC: AVA 236/236 and 46/46, Reds 91/91, the rebuilt AVA module opens in VASSAL.
  - The user's games since the rear in depth was installed: two as the Soviets, both 44 VP for the Germans. German units
    lost for good to supply: 1 and 0, against 28 in game 9.
  - As the Axis the user was cut off by the Soviet AI on turn 4 in both games (10 units lost on 18 Dec; the other was
    stopped on turn 5).

* **2026-12-18 night, cloud - a fix in the AI bridge (asked for by the user):** after the program moved a
  piece (`GameApi.move`), VASSAL left it selected, so the player's next drag of any such piece carried every
  piece the program had moved along with it (found while testing the Reds plugin, which has the same code).
  `bridge/src/GameApi.java` now clears VASSAL's selection after each move; `module/AVA-v1_31_3_-AI.vmod`
  rebuilt with `bridge/add_ai_bridge.py` - only `aibridge/GameApi.class` differs from the module before;
  it loads in VASSAL 3.8.4 with its buttons and right-click menus. Nothing else in AVA changed. Same day:
  the rest of the Reds work merged (3,000-game same-results check, look-ahead on 48 games a side, the
  VASSAL-side test `reds-ai-game/python/test_control.py`); see `reds-ai-game/HANDOVER.md`.

* **2026-12-18 evening, desktop - Reds! merged into the main branch** (`reds-ai-game/`, from the cloud branch
  `claude/wonderful-curie-1y28g9`). On the PC it lives in its own folder, `ava ai\Reds`: the sync script mirrors the
  whole `reds-ai-game` folder there. Launch files: `Reds AI.bat`, `launch_reds_vassal.ps1`, `Stop Reds AI.bat`
  (ports 8775 bridge / 8780 sidecar, next to AVA's 8765/8770). Checked on Windows:
  - the Python tests all pass;
  - the cloud-built `reds_general.dll` played 6 whole games without a crash;
  - VASSAL plus the sidecar came up from the bat and played a 1918-19 game in Watch AI to turn 9 with AVA's VASSAL open at the same time.
  Still open for Reds: the user's check of the unit data, and the 11 rulings at the end of `RULES_SPEC.md`.

* **2026-12-18 11:40, desktop - the cloud-built `general.dll` crashed on Windows; replaced.** On the PC, `test_rules.py`
  died in `general()` with *Windows fatal exception 0xc0000374* (heap corruption) at the first `_ask`, exit 127,
  no output. The same source built on the PC (`CPU=x86-64-v3 bash general/build.sh general.dll`, MSYS2 mingw-w64)
  passes `test_rules.py` 236/236 and `selftest.py` 46/46. In quick games a12 v s6 gives 41.2 VP (a11 without rear depth: 40.8),
  as the cloud measured. That DLL is now installed. **Rule from now on: build `general.dll` only on Windows**; a
  cross-built one must not be shipped untested (the user's desktop had not synced the bad one).

* **2026-12-18, cloud session (branch `claude/optimistic-bell-bod6cr`, merged) - REAR IN DEPTH FINISHED AND INSTALLED.**
  The user asked this session to continue the open work and to write down everything for the desktop AI.
  **Summary first** (details below, in the order they were done):
  - Installed on `claude/optimistic-bell-bod6cr`: both patches applied to `general/src` (`rear_depth.patch`, then
    `rear_depth_2.patch`; the patch files stay in `general/lab/rear_depth/` as the record), `python/general/axis.txt` =
    `general/lab/plans/a12.txt` (= a11 + `Gcut` 1.5 + the new dials), `open_axis.txt` with `Gcut` 1.5, a new
    `python/general/general.dll`. Merged into `claude/nifty-clarke-uhhkt8` on 2026-12-18 (the user said "merge into
    main branch"). The branch `claude/optimistic-bell-bod6cr` was merged in full on 2026-12-18 evening (raider included, off by default) and deleted: one AVA branch again.
  - Why installed, all measured with the same seeds (`general/lab/exam_2026-12-18_rear.txt`):
    look-ahead exam v the thinking Soviet s6, 24 games: old 43.5 VP / 20.8% wins / Kaunas 67%, new **45.0 / 29.2% / 83%**;
    quick games +0.4 to +0.5 VP; game-9-like weak rail guards (rearstat) 2-3 times rarer from turn 6.
  - **(Superseded: the cross-built DLL crashed on Windows; the desktop rebuilt it there, see above.)**
    **The DLL was cross-built in the cloud** (Ubuntu MinGW gcc 13 posix, `-march=x86-64-v3 -static`) and could NOT be
    run on Windows there (Wine crashes in the container). Checked: it imports only KERNEL32 and msvcrt and exports the
    same 12 functions as the old one; the very same source built as `general.so` passes `test_rules.py` (236/236, the
    general's tests included) and `selftest.py` (46/46) and plays whole games. **First thing on the PC: run
    `python test_rules.py` (the general's tests must not say "skipped") and start a game; if the DLL fails, rebuild it there
    with `bash general/build.sh general.dll` (`CPU=x86-64-v3`) - the source is the installed one.** The old DLL is in git
    history (commit 0744cf3 and before).
  - Speed: the new general plays ~30% slower per game, so in the game (fixed thinking time) it tries fewer ideas; the
    exam with a fixed number of tries does not show that cost. "Twice the thinking time" was worth +0.2% a decision
    (`gain.cpp`), so this should be small next to the gain.
  - Still open (section 7): turn 5 improves least; the AI Soviets do not play the user's knock-off-and-rail trick, so the
    look-ahead does not value rear guards as much as the user's games say it should (game-9 replay).

  **After the merge (same day, same branch, merged again):**
  - **The raider (Soviet `J` dials, in `general/src/general.hpp`, `sovietOrders`)**: from turn `Jturn` the `Jmany` nearest
    units (mobile ones counted `Jmech` hexes nearer, recruited up to `Jrange`) wait next to the German stack whose fall
    opens most of the rail rear (`unlock`, divided by its defence); `Cunlock` makes the attack, `Crail`/`Ctown` the trains.
    `Jmany` 0 = off, so every plan so far plays exactly as before (the installed DLL is the same play). First trials v the
    old German rear, 1000 games: s6 40.73 VP; + Jmany 3: 40.60; + Jmany 4, Cunlock 2: 40.63; + Jmany 6, Jmech 6: 40.57.
    Small. Not trained yet.
  - **Disasters are common in AI games**: `rearstat` now also counts games in which, at the start of some turn from 5
    on, 8+ / 15+ German units are cut off at once. v s6, 1000 games: old German 29.2% / 14.4%, new 27.9% / 13.2%; with
    the raider (Jmany 4, Cunlock 2) 29.2% / 15.6% and 28.1% / 13.7%. So German units cut off in numbers happen in a
    seventh of the games, and mostly not by the rail trick: worth finding out how (front pockets? the end?).
  - **The user asked: "do the Germans win half the time? if not, train so that they do"** (2026-12-18). Answer: no -
    with look-ahead v the thinking s6 29% (new) / 21% (old). Training started: `tune 1`, all German weights and dials,
    start `a12`, foes s6 s6 s6 s3b s5 s7r, 120 min on 4 cores (start: 10.2% wins, 43.49 VP without look-ahead).
    Cut off at round 60 by a session break (31.6% wins, 48.76 VP; kept as `general/lab/plans/a13.txt`), resumed from it
    for 60 min: **`a14`** (`general/lab/plans/a14.txt`; log `general/lab/tune_2026-12-18_a14.txt`), 32.9% / 49.33 v the mix.
    Quick games, 3000 each, same seeds, a12 -> a14 (wins / VP / steps lost to supply):
    v s6 3.7% / 41.37 / 10.1 -> **33.5% / 49.40 / 4.8**; v s3b 34.3% / 50.43 -> 37.3% / 50.78; v s5 16.8% / 46.06 ->
    19.9% / 46.93; v s7r 3.2% / 41.21 -> 33.3% / 49.30. a14 withdraws ~5.7 units a game (11.2; they return at full
    strength, the user's ruling) instead of 0.5, holds Riga less (94% -> 69% v s6) and never Tallinn, and loses far fewer
    units to supply. **But with look-ahead (exam v the thinking s6, the same 24 seeds) a14 was no better:** 44.1 VP, 3 wins
    in 20 games (cut off at 20 by a break), against a12's 45.0 VP / 7 of 24. Suspect: the judge (j11) was taught on games
    of the old German style and misreads a14's positions (withdrawn units, Riga given up). `learn.cpp` now builds on
    Linux (`#ifdef _WIN32` round the graphics-card foe, as `tune.cpp`); a judge for a14 was taught here:
    `learn j14.bin 9 1.2 a14.txt s6 s6 s3b s5 s7r -` (4 threads; 42,871 games, 208,799 positions; right winner 75.4%,
    explains 27% overall, 58% on turn 9 - like j11). `exam_game.sh` takes `JUDGEFILE=` now. The user then set the goal:
    **"get to 50 by improving both"** - 50% German wins as in the game (look-ahead on both sides), the German and the
    Soviet both made stronger.
    - a14 + its own judge j14, same exam: 42.95 VP, 3 wins in 20 (stopped at 20). So a14 is not better with look-ahead
      even with a judge of its own: it learned to beat the plain s6's habits, which a thinking s6 does not have. Do not
      install a14. Lesson: **quick-game gains against one plain plan need not survive look-ahead; judge every candidate
      with the look-ahead exam.**
    - `deep.cpp` now ends with "by seed from N: v v v ...", so two exams on the same seeds can be compared game by game.
    - The German look-ahead expects s5, s2, s1u and "-" (python/general/foe1-3.txt), not s6 (the game's Soviet) nor s3b
      (like the user); the Soviet one expects a11 and a5, not a12. Testing "expect the real enemy" next (`FOES=` in
      `exam_game.sh`).
    - **The installed version (a12, today's source with the J dials = the DLL in the game), 72 games v the thinking s6,
      80 tries:** seeds 700000-23: 52.3 VP / 11 wins; 700024-47: 47.5 / 5; 700048-71: 52.1 / 9 -> **25 of 72 = 35%
      (+-6%), 50.6 VP**. (Yesterday's 29% was the build before the J dials: adding dials changes the random variations of
      the look-ahead's 48 ideas, `prepare()` in `think.hpp`, so the same seeds give other games. 24 games are +-10%.)
    - Expecting the real Soviets (FOES = s6 s3b s5 -), seeds 700000-23: 49.2 VP / 8 wins v 52.3 / 11: no help. Dropped.
    - **The exam thinks much worse than the game:** with 80 tries `best()` gives every idea at least 4 rollouts a round
      (48 ideas: 48, 24, 12, 6, 3 alive -> ~372 rollouts, the final pick among 3 on 4 rollouts each), while the game
      (3 s on ~10 threads, ~2,000 rollouts a decision) ends with ~130 each. So exam results at 80 tries mostly measure a
      noisy pick among random variations; that may be why a14's better plan vanished there. Next: exams at 400 tries
      (last round ~26 each, ~1.4x the cost).
    - Soviet side ("improving both"): `tune 2`, all Soviet dials, start s6, foes a12 a12 a14 a11 a10, 75 min -> `s8`.

  **Details:**
  - **The C++ tools now build on Linux too** (no Windows, no graphics card needed): `bash general/build.sh match why deep
    tune` works in a cloud container (g++ 13). `tune.cpp` has `#ifdef _WIN32` round the graphics-card foe (`net:`),
    so on Linux that one foe is refused and everything else works. `general/*.exe` is in `.gitignore`.
    `general.cpp` (the DLL) still needs Windows headers. (A DLL cross-built here with Ubuntu's MinGW crashed on the PC -
    see the desktop entry above: build `general.dll` only on Windows.)
  - **New: `ONLY=` for the tuner.** `ONLY=Gmany,Gfrail,... tune.exe 1 ...` tunes just those dials and keeps the rest
    of the plan as it is (a few dials settle in far fewer rounds than all 160).
  - **The patch still applies** (`cd general/src && patch -p3 < ../lab/rear_depth/rear_depth.patch`) and the quick
    games repeat the desktop numbers (Linux build, 3000 games, same seeds): a11 v s6 41.00 -> 41.22 VP (wins 2.5% ->
    3.3%), a11 v s5 45.80 -> 46.03 (14.9% -> 16.6%, steps lost to supply 5.0 -> 4.5). The patch costs ~20% more time a
    game (41 -> 47 ms).
  - **`general.so`: the C++ general on Linux.** `general.cpp` has `#ifdef _WIN32` round its Windows parts
    (thread priority, dllexport); `bash general/build.sh general.so`, copy it to `python/general/`, and
    `ava_general.library()` loads it on Linux (on Windows it still loads only `general.dll`, nothing changed there).
    Not in the repo (`.gitignore`): build it on the machine that uses it. With it the general's tests in
    `test_rules.py` run in the cloud too: `general()` + `river_advance()` 25 passed, 0 failed (they used to be skipped).
  - **Item 3 done as a first version: a minimum cut** (`general/lab/rear_depth/min_cut.patch`, apply after
    `rear_depth.patch`). Counted in 300 quick games (a11 v s6): the guard loop of `rear()` ran 2084 times and gave up
    504 times (24%) because *no single guard* cut the danger by 20% - two or more routes, or a second harmful place
    on another branch. New: `railCut()` (max flow on the Soviet rail graph, every railway hex split in two with
    capacity 1; the cut nearest the harmful hexes, i.e. deep in the rear) and a `group` step in `rear()`: when no
    single guard helps, it covers every cut hex at once (greedy: the hex that covers most cut hexes, the nearest
    free unit), if there are guards enough (`Gmany`). New dial `Gcut` (Axis, 1 = on; 1.5 and up = also accept a
    group when one of its guards is "frail", judged by the plain danger instead of `robust()`).
    Why 1.5: the cut is right (after placing it the plain danger is always below the threshold, 588 of 588 checked),
    but in 588 of 644 cases one of the new guards was frail and the N-1 check of `Gdepth` threw the group out.
    Quick games, 3000 each, same seeds, a11 v s6 (VP / wins / steps lost to supply):
    base 41.00 / 2.5% / 10.4; rear in depth 41.22 / 3.3% / 10.3; + cut (Gcut 1) 41.27 / 3.4% / 10.2;
    + cut (Gcut 1.5) 41.37 / 3.7% / 10.1. Small, all the same way.
  - **Game 9 replayed with the generals** (`general/lab/replay/rear9.py <general folder> <tries> <18A|16A|AxisR>`, runs
    from any folder; it reuses `cut9.py` / `turn4.py` and maps their `C:/Users/YOU` paths to the repo). Turn 5, the
    position as the log has it, the 2226 stack (16A12 + 4Pz269) still standing:
    - Old (installed) and new general alike: at the 18A, 16A and Axis Reinforcement chits **nobody goes south and both
      reinforcements go to the front** (1618, 1620, 1518, 1320, 1221 ...), 4 tries each.
    - The new general *sees* it: `what=9` says the rear is shut now (0) but worth 27 if 2226 falls (U 2226:27), and it
      wants reinforcements at 1025, 1026, 1124, 1125, 1126, 1225, 1226 (Siauliai - Radviliskis, the user's route).
    - Why it does not act: (1) 2226 is not "frail": the Soviet strike in reach was about 15 against 6, and `Gfrail` 3
      needs 3 to 1 (the user won it at 2 to 1 with a 6). With `Gfrail` 2 the same. (2) For a reinforcement the general
      tries only the best 8 places by the plain score (`chooseArrival` in `think.hpp`): the junction scores -16 to -21
      (far from the goals) + 5 for the rear, the front +1; it was 21st-35th and never tried.
      Fix: `general/lab/rear_depth/shortlist.patch` (after the other two) always puts the best rear-guard place among
      the 8. Then it is tried, but the look-ahead still rates it lowest or near (e.g. 0.53 v 0.80, 0.59 v 0.79; few
      games each on 4 busy cores). (3) So the real reason: **the Soviets it imagines in its look-ahead (the AI Soviets)
      do not punish an open rear within two turns**, so a guard there looks like a wasted unit. The way on is the
      handover's step 2: Soviets that knock off a weak rail guard and send trains through (`Cunlock` ...), then use
      them as expected foes (`foe*.txt`) and retune the Germans against them.
  - **One follow-up patch now:** `general/lab/rear_depth/rear_depth_2.patch` (apply after `rear_depth.patch`; it replaces
    the `min_cut.patch` and `shortlist.patch` of earlier commits). It holds: the minimum cut (`railCut`, `group`, dial
    `Gcut`), the shortlist for reinforcements (`think.hpp`), `Gmany` may be tuned up to 10 (was 6), and three speed-ups
    that change no decision (same games to the last VP): `opens()` skips the "what if this guard fell" search when the
    guard touches no open Soviet route (rail search calls 515k -> 292k in 60 games), `rear()` reuses the supply lines
    `harmOf` just worked out, and a candidate guard whose plain danger is already too high skips `robust()`.
  - **Speed:** the new general plays ~30% slower than the installed one (37 ms -> 48-50 ms a quick game, one thread). In
    the game the general thinks for a fixed time, so it would try fewer ideas; keep that in mind before installing.
  - **Tuning the G dials with Gdepth/Gcut on** (`ONLY=Gturn,Gmany,Gpull,Gleast,Gtown,Gmech,Garrive,Gkaunas,Gkturn,Gfrail,
    Gdepth,Gcut`, 50 min on 4 cores, foes s6 s6 s5 s3b foe2): no gain at all (start 45.42 VP, round 10 45.36,
    round 20 45.38, round 30 45.05, end 45.31; it kept the start). The a11 values are already where tuning against
    the AI Soviets can take them, and the new dials stay at their defaults (Gdepth 1, Gfrail 3, Gcut 1).
  - **No Windows test here:** the MinGW compiler works (it builds `match.exe`, `general.dll`), but Wine 9.0 crashes in
    the cloud container even on a hello-world program ("free(): invalid pointer"). A DLL built in the cloud has to be
    tried on the user's PC (`python test_rules.py` runs the general's tests on Windows) before anyone relies on it.
  - **The AI Soviets do not punish an open rear:** `S:Cunlock` 0 / 1.5 / 4 against a11 changes nothing (2000 games:
    41.04 / 41.00 / 40.82 VP with the old rear, units cut off late 2.3-2.4 in all). So neither tuning nor quick games
    can show what rear in depth is for, and the look-ahead does not see it either (see the game-9 replay above).
  - **A Soviet trained to raid the rail rear** (`tune 2`, `ONLY=Crail,Ctown,Crturn,Cdeep,Cdpull,Cdturn,Cunlock`, 30 min,
    start s6, foe a11 with the old rear = `a11` + `Gdepth=0 Gcut=0 Cunlock=0`): 40.83 -> 40.65 VP, i.e. hardly better.
    Kept as `general/lab/plans/s7r.txt` (Crail 2.80, Ctown 12.11, Crturn 4.0 ...) for tests.
  - **The measure that shows it: `general/lab/rear_depth/rearstat.cpp`** (C++, needs the two patches; copy it into
    `general/src`). At the start of turns 4-8 it asks, for every German stack, what its fall would open to Soviet trains
    (`findUnlock`) and whether the Soviets can hit it at 2 to 1 or better - the game-9 situation (2226: 27, at 2 to 1).
    2000 games each, same seeds, "a weak stack whose fall opens 20+ / 10+", turns 5 6 7 8:

    | | v s6 (in the game) | v s7r (raider) |
    |---|---|---|
    | old rear (a11 as installed) | 20+: 2.0 2.4 2.4 2.5% / 10+: 5.3 3.6 4.1 5.2% - 40.99 VP | 20+: 1.9 2.4 2.5 2.4% / 10+: 5.0 3.5 4.5 5.3% - 40.69 VP |
    | new, Gcut 1 | 20+: 1.3 1.1 1.1 0.8% / 10+: 4.2 2.2 2.5 2.6% - 41.36 VP | 20+: 1.3 1.2 1.1 0.7% / 10+: 4.2 2.1 2.2 2.6% - 41.21 VP |
    | new, Gcut 1.5 | 20+: 1.3 1.1 0.9 0.7% / 10+: 4.2 2.2 2.2 2.6% - 41.45 VP | 20+: 1.3 1.2 1.0 0.6% / 10+: 4.2 2.2 2.2 2.5% - 41.23 VP |

    So from turn 6 on the new general leaves such a weak point 2-3 times less often, and gets +0.4 to +0.5 VP. Turn 5
    (when game 9 broke) improves least: worth a look next (the army is still moving up then).
  - Running / results: see the next lines (kept up to date as the work goes on).

* **2026-12-17 evening - rear in depth (installed 2026-12-18, see above).** Game 9 was lost because the
  Germans held the Soviet rail route into Lithuania with one stack (2226, later 2026). Soviet 11A beat it
  back, a supply check weakened it, and 27A destroyed it. Soviet reinforcements then came by rail to 0628/0832
  and cut both German railroads (23 units lost on turn 8). The user wants the German AI to *understand*
  rail security (hold the junctions so a breach cannot happen), not to have posts written in.
  Done so far, as `general/lab/rear_depth/rear_depth.patch` (apply to general/src; on the user's PC
  it is already in `general-work/src`):
  - New dials at the end: `Gdepth` (1 = on), `Gfrail` (3), Axis; `Cunlock` (.5), Soviet. Old plans load with these defaults.
  - `rear()` is now N-1 robust. A guard is *frail* if it is out of supply, or if the Soviet attack
    strength that can reach it is at least Gfrail x its defence x (1+.5 x terrain shift). The danger
    counted is the worst over losing any one frail guard. Fixes: add a unit to the frail stack, or put a
    guard further back along the route. A guard may leave only if the rear is no worse without it.
    In arrival mode (reinforcements), places that cut the danger get partial credit.
  - Soviet `findUnlock()`: for each Axis stack, how much its loss opens the rail rear. It is used in
    `extraWorth` (attack choice) and in the new `moreRaid()` hook (gathering next to such guards).
  - `general.cpp` what==9 diagnostic prints the danger, the route, where the Axis wants guards (G) and the
    Soviet unlock values (U). Replay scripts: general/lab/replay.
  - Results so far:
    - On game 9 the new AI does send units south of the Daugava on turns 4-6 (2225, 1323, 1123, 1924,
      2023) and wants reinforcements around 1025-1226. U shows 2226 worth 27-29 to the Soviets, as it should.
    - Quick games: a11 with Gdepth 1 vs s6: 41.1 VP (was 40.8); vs s5: 46.1 (45.8); vs s3b: 50.4 (50.0).
      Small but steady gains. Cunlock 0/.5/1.5 makes no difference to the Soviets yet.
  - **Next:**
    1. Retune the G dials with Gdepth on (tune side 1).
    2. Tune Cunlock with the Soviets.
    3. Consider a min-cut instead of the greedy one-guard-at-a-time search: parallel routes defeat the greedy.
    4. Exam with look-ahead (exam.sh/sexam.sh). Install only if better.

* **The user's 9th game** (2026-12-17, as the Soviets against `a11`): the Germans got 17 VP. Their whole army went north
  (HQs at 2014, 2113, 2409 on turn 6) and left Lithuania and Daugavpils empty, so a Soviet railroad ran 55 hexes from
  Leningrad by Pskov, Daugavpils, Panevezys and Siauliai to the border: two reinforcements put at 0628 and 0832 (legal, 12.1)
  cut both German railroads out of East Prussia (0528, 0731). No German HQ was within reach, so nobody attacked them;
  turn 7 Supply Check: step losses, turn 8: 23 units out of the game for good, all three HQs with them.
  The German general's weak point against this player: its rear. (`general/lab/replay/cut9.py`, `place9.py`)
* **Lakes** (2026-12-17, from the user's game): a lake can be neither entered nor crossed (TEC). 22 lake shores
  between land hexes were marked in the map data but ignored, so units crossed them (27A181, 2612 -> 2712); and command
  ranges ran across open water outside the play area. Both fixed in Python and in the C++ generals (`HexMap.lake_sides`,
  `command_range_hexes`, `general/update_map.py` now also writes the neighbour table, `inPlay` in `rules.hpp`).
  See RULES_AUDIT. Trained weights restamped (60 games, 42.0 -> 41.1 Axis VP, within the noise); the generals' quick
  games are unchanged (a11 v s5 45.7 -> 45.8 VP, a11 v s6 40.4 -> 40.8). test_rules 236, selftest 46.
* **The Soviet orders trained against the new Germans** (2026-12-17, afternoon): `s6` (35 min of `tune.exe 2`
  against `a11` twice, `a10`, `a8w`, `a5`; in `general/lab/plans`) replaces `s5` as `soviet/soviet.txt`. With look-ahead
  on both sides against `a11` (`general/lab/scripts/sexam.sh`, 24 games each, 80 tries, same seeds): the Germans got
  50.7 VP and 37.5% wins against `s5`, 43.8 VP and 20.8% against `s6` (difference 6.9 +-2.9 VP, game by game).
  Before that, the user's 8th game: `a11` beat them as the Axis, 59 VP, by driving the 16A HQ and a panzer division
  by road (9.3) into an empty Leningrad on turn 8 (`general/lab/games`).
* **The Germans play the opening and the last turns differently** (2026-12-17, night). `general/src/why.cpp` follows
  thousands of games turn by turn: against the new Soviets the Germans took Riga on turn 5 or 6, stood 12 hexes from
  Tallinn on turn 6, while one Soviet unit held it until then, and took it in 2% of games. New dials `X..` (up to turn
  `Xend`) and `Z..` (from turn `Zfrom`) multiply 22 weights of the units in those turns (`phase` in `general.hpp`).
  Trained 25 + 55 min (`a10`, `a11`, judge `j11`; plans in `general/lab/plans`). Without look-ahead, 2000-3000 games:

  | Soviets | before (`a8w`) | now (`a11`) |
  |---|---|---|
  | `s5` (in the game) | 1.9% wins, 42.6 VP | 17.9%, 45.7 VP |
  | `s3b` (most like the user) | 16.3%, 46.0 | 30.2%, 50.2 |
  | `s2` (never trained against) | 5.8%, 43.6 | 37.5%, 48.5 |
  | `s3` (never trained against) | 41.5%, 51.7 | 48.1%, 55.2 |

  With look-ahead on both sides (`general/lab/scripts/night.sh`, 24 games each, 80 tries): v `s5` 29% wins, 48.2 VP before, **50%, 53.1 VP** now (Tallinn 25% -> 62%); v `s3b` 21%, 46.3 VP before, **29%, 47.5 VP** now (Tallinn 4% -> 21%). In the game since then.
* **What is worth trying, measured** (`gain.cpp`, 600 games a decision): knowing exactly how the enemy plays +0.33% a
  decision (+-0.14), twice the thinking time +0.20% (+-0.17). Neither is where the points are.
* **Watch AI** (2026-12-17): a toolbar button, both sides by the AI (`toggle_watch`, `watch_step` in `ava_control.py`; the
  button loop plays a chit at a time, so buttons are heard in between). Tried in VASSAL: start, pause, taking a side and giving
  it back in the middle of an activation, a whole game. The side in `control_config.json` stays what the player chose.
* **The workshop is in the repo** (`general/lab/`): plans, test scripts, the user's game logs.
* **What a way of deciding is worth, in minutes** (2026-12-17, `general/src/gain.cpp`): positions from games, the old
  and the new way decide, both are played to the end many times with the same dice. Take 600 games or more per
  decision; with 120 the noise (0.3%) hides everything. Change of the chance to win, per decision:

  | Idea | Result |
  |---|---|
  | Second look at single units, Germans in the game | -0.06% +-0.19: off |
  | The same for the Soviets | -0.24% +-0.23: off |
  | Games that stop at the next turn instead of the one after | -0.59% +-0.29: no |
  | Soviet HQ chits tried out (6.2) | **+0.22% +-0.06, 0.14 VP: in the game** |
  | Soviet fortress sites tried out (14.1) | **+0.08% +-0.04: in the game** |
  | Which new Soviet army (18.1) tried out | -0.01% +-0.06: no |

* **Another round of training for the Germans** (`a9`, `j9` in general-work) did not help: v the new Soviets 4 wins of 12
  instead of 7, v Soviets like the user 1 instead of 3. Not used.
* **The new Soviets hold**: 11 whole games each on the Python rules, 150 tries a decision: the Germans win 7 against the
  old look-ahead Soviets (53.8 VP), 1 against the general (42.0 VP). The user lost two games to it, 28 and 33 VP.
* **10.3 in the chat**: when a unit that has just retreated into the hex adds nothing to its defence, the chat says so.
* **The Soviets have a C++ general too** (2026-12-17, files in `python/general/soviet/`). The old Soviet AI sent
  22 of 37 units to Leningrad once Riga fell. New Soviet orders in `general.hpp` (`K..`): garrisons with a limit,
  a closed line, "Leningrad has enough, the rest go to the front", reinforcements by the same rule.
* **Withdrawals by the German AI** (11.2, `B..`, `toWithdraw`, `chooseWithdrawals`): worn units and units far
  behind the front leave after a Supply Check and come back by rail at full strength.
* **Manstein and Zhukov may put the Supply Check back** (7.3, 18.1; `lastChance`): on turn 9 it ends the game. The
  AI never thought of that and lost 52 to 54 with Manstein in hand.
* **Point counter on the toolbar** (`bridge/src/AiPoints.java`, `GET /vp`; it also says in red, and the chat
  says, when a city has changed hands: the user played three turns without seeing that Leningrad was German), clearer words for units that never
  return, and the module is swapped in at the next start if VASSAL was open during the sync (`.vmod.new`).
* After any change to `ava_engine/ava_sim/ava_ai/ava_leningrad.py` the trained weights are ignored until their
  fingerprint is stamped again (only if the play is the same; a test watches this now).
* **Better plain orders for the general, and no more lone HQs** (2026-12-16, after the user won 36 VP to 54:
  the 4PzG HQ had run to Leningrad alone on turn 6 and died; German HQs never return, 10.8). New in
  `general/src/general.hpp`: HQs need units beside them (`Hescort`, `Hrisk`) until the last turns; a line
  that keeps the ways to the cities and the railroad shut before anybody attacks (`L..`); a reserve for
  intruders, so that the army does not turn round (`V..`); pockets (`P..`, only an idea of the look-ahead);
  panzers for an open Leningrad (`O..`); from turn 8 a dash for cities nobody holds (`Hlate`, `Epull`,
  `Emech`). The model was HoI3 after Semper Fi (stances, reserves, pockets). Without look-ahead, v Soviets
  who leave Leningrad and come back for it: 31 VP before (HQs kept safe), 44 after training.
  Earlier test wins with Leningrad came mostly from that lone HQ, against Soviets who never came back;
  treat them with care. New exam: the Soviet thinks ahead as well (`RIVAL` in `deep.cpp`) and returns to
  lost cities (`open_foe1.txt`); 12 games, 80 tries: before 42.8 VP, 4 wins; now 52.8 VP, 5 wins.
* **Withdrawing in the last Supply Check** (11.2) is still offered, as the rules allow, but the question
  now says that nothing can return and marks the units that cost a point (the user lost 53 to 54 that way).
* **The general notices an open Leningrad** (2026-12-16). In both of the user's games of that day
  Leningrad stood empty from turn 4 on and everything fought behind the German front. Practice Soviets
  trained against the version before found the same (`general/src/signs.cpp` shows what tells the kinds
  apart) and beat it 11 of 12. When `leningradOpen` (`think.hpp`) sees it, a second set of plans, expected
  enemies and judge takes over (`python/general/open_*`): Leningrad instead of Tallinn. Otherwise it plays
  as before. New too: garrisons that stay in Kaunas, Riga and Tallinn while Soviets are near on foot, and
  more than one plan of its own (`axis2.txt` ...). Same dice, 12 games, 150 tries a decision:

  | Soviets | before | now |
  |---|---|---|
  | who leave Leningrad (`open_foe1.txt`) | 1 of 12, 36.8 VP | 9 of 12, 64.4 VP |
  | who only use the rail trick (`foe2.txt`) | the same play | 9 of 12, 54.8 VP |

  The learned Soviet (`learner/`) beat the version before 12 of 12 (32.8 VP for the Axis); not measured since.
* **The general guards its rear** (2026-12-16, after the user had won 18 and 41 VP to 54 by sending
  reinforcements by rail to empty towns behind the Germans): `general/src/general.hpp`, "railways behind
  the front". It works out what a Soviet arrival by rail (12.1) would cut off, and posts as few units as it
  can to stop that; a garrison for Kaunas. The practice Soviets do the trick themselves (`Crail`, `Ctown`,
  `Cdeep`), `foe1.txt` and `foe2.txt` make the look-ahead expect it, and the judge sees how open the
  railways are. Same dice, 250 tries a decision, v Soviets with the user's trick (`foe2.txt`): the version
  before 42.9 VP, 1 win of 12; this one **56.5 VP, 12 of 12** (it expects this kind of Soviet).
  On the Python rules v the ordinary AI without look-ahead: 5 of 6, 54.8 VP with 0.6 s a move.
* **Four missing railroad hexsides** (2026-12-16, found in the user's game: no reinforcements for
  Tallinn): 1905-2006, and 4212-4312-4413-4513 south of Lake Ilmen. Tallinn's railroad was not
  connected to the rest. Every railroad hexside was then compared with the printed map; the other 321
  are right. Roads and rivers were not compared this way. After a change in `data/leningrad_hexsides.csv`
  run `python general/update_map.py` and build `general.dll` again: the C++ programs carry a copy, and
  `test_rules.py` fails if it differs. Balance unchanged over 6,000 games.
* **House rule for 10.7** (2026-12-16): no second advance hex across an unbridged major river. In
  `ava_engine.second_advance_hexes`, the C++ general and the learner; `audit_game.py` checks it on its
  own. Weights re-stamped, not retrained: over 6,000 games the result is the same with and without it.
* **A C++ general leads the Germans** (2026-12-16, desktop session; `general/README.md`):
  - `python/ava_general.py` + `python/general/` (`general.dll`, `axis.txt`, `judge.bin`): before each
    activation, attack, Manstein and reinforcement it tries up to 48 ideas on copies of the board and
    plays them on for two turns. About 4 seconds per activation, 10 at most. The ready line ends with
    "the Germans led by the C++ general"; the environment variable `AVA_GENERAL=0` switches it off.
  - Against the ordinary Soviet AI without look-ahead it won 12 of 12 whole games (56.2 VP; the AI
    before it wins about 4-6%). Against the learned Soviet (`learner/`) an earlier build won 0 of 12
    (28.2 VP): one or two Soviet units go behind it on turns 4-5, retake Kaunas and cut its supply.
    That is the next thing to improve (section 7).
* **Every dragged unit is checked** (2026-12-16, found in the user's game): a drag just before another
  request to the sidecar (a click, a button, the AI's turn) was never looked at, so a reinforcement
  could stand on a railroad cut by the Germans. And a refused reinforcement now says why (12.1), e.g.
  "the railroad from 2626 to your supply source is cut in 2425, an enemy zone of control".
* `sync-from-github.ps1` leaves equal files alone, so it also runs while VASSAL is open as long as the
  module itself has not changed.
* **Two fixes and a faster look-ahead** (2026-12-16, desktop session):
  - A Manstein held until the cup is empty (7.3) opens a combat segment of its own, so units that
    fought in the last activation may attack again (10.1). The live game already did this; the
    practice games and the look-ahead (`ava_sim.activate_hq`) did not.
  - `train_league.py` stamps its result for the code it was trained on. Started from an older file
    it kept the old stamp, and the AI ignored the result and played with the hand-set weights.
  - The look-ahead plays out only one of several plans that come to the same board: the same
    decisions in 12 of 12 whole games, 1.6x faster as the Axis and 2.5x as the Soviet.
  - Tried and left out: battle plans (the whole army on one target, garrisons, falling back, cutting
    the railroad). In 110 games the Axis got +0.5 VP (+- 0.8) and the Soviet nothing, for 35% more time.
* **The learner: an AI that teaches itself from the rules alone** (2026-12-16, desktop session; the
  user: "it needs to be able to see all the things that it can do and be able to do them, then
  through many training it will learn"). In `learner/`, with its own README. An experiment: it is
  not connected to the game, and nothing in `python/` uses it.
  - C++ self-play on the engine made by the user's side project (`Desktop/AVA GPU Lab`, read
    only), two small neural networks trained on the graphics card. About 9,300 games a minute.
  - `check_rules.py` compares every step with `python/`: 24 random and 40 trained games, all exact.
  - First test run, 8 minutes, against the current AI without look-ahead (24 games a side): mean
    Axis VP 29.8 as the Axis and 41.7 as the Soviet; the current AI itself gets 43.0, random
    moves 15.5 and 47.8. Longer runs are going on.
  - On the user's PC it lives in `ava ai/learner`, with the runs (`runs/`, not on GitHub).
* **`gpu-lab/` is a copy of the user's side project** `Desktop/AVA GPU Lab`, made with another AI
  (2026-12-16, at the user's request, as a backup). The folder on the Desktop is the original and
  stays read only for us; do not edit the copy, only replace it with a newer one when asked. Its
  programs expect to sit next to `ava ai` on the Desktop, so they do not run from here.

* **The AI understands the major river; both sides retrained** (2026-12-16, desktop session; the
  user: "you cannot cross over major river if its ZOC enemy you need bridge, thus i can park my
  units 1 tile after river and put everything on 3 bridgeheads ... germans would learn to race to
  take at least 1 bridgehead").
  - What it sees (`ava_ai.py`, `river_map`): the two banks, the three bridges (they lead to 1419
    Riga, 1921 and 2324) and which crossings enemy units or their ZOC close (9.2). Units at 1719,
    2222, 2625 and 2725 close everything else. New weights: `river_hold`, `bridge_hold` (Soviet),
    `bridge_race`, `bridge_race_foot`, `oos_early` (Axis).
  - Look-ahead plans: "race for a bridge" (Axis), "hold the river" / "leave the river" (Soviet).
  - `opponents.RiverLinePolicy` is the user's trick as a scripted TEST opponent.
  - Training: the new `train_league.py` (one regression over paired games per step, each step
    confirmed on fresh games, opponents = ordinary Soviet, river line, supply-cutter). 2.7 hours.
  - Result on 150 fresh seeds each, no look-ahead, Axis wins (mean VP) [Axis units lost for good]:

    | | old Soviet | trained Soviet | river-line script | supply-cutter |
    |---|---|---|---|---|
    | old Axis | 100 (52.3) [0.8] | 4 (38.3) [10.7] | 12 (40.7) [8.2] | 118 (54.2) [1.2] |
    | trained Axis | 105 (52.6) [0.1] | 10 (42.5) [3.2] | 29 (44.3) [3.9] | 120 (54.3) [0.5] |

    The Soviet gained 10-14 VP, the Axis 4 against a held river and nothing lost elsewhere. The
    river line is still far better for the Soviet than the Axis's answer to it: AI v AI the
    Soviet now wins about 14 games in 15.
  - The VP model has three new features (`across`, `bridges`, `river_shut`) and was refitted on 600
    games. It says little before turn 2 (R2 0.03 on turn 1, 0.24 on turn 2).
* **The German setup answers yours** (2026-12-16; asked for by the user). `ava_setup.adapt()`: the
  Soviet sets up first (4.0 #2), so when you are the Soviet the AI tries about 100 legal changes to
  its own setup against yours (about 40 s, 90 s at most) and uses one only if it wins twice on
  fresh dice; else the usual setup. The chat says which. **It adds no measurable strength**:
  against 18 random Soviet setups (10 mild, 8 wild) it changed
  something in 3, and those changes were worth -0.1 +- 0.35 VP over 600 pairs of full games.
  `AVA_LOOKAHEAD=0` turns it off.
* **Setups re-tuned: nothing better found** (2026-12-16). `optimize_deployment.py` found a Soviet
  setup the VP model liked by 1.9 VP; in 300 full games it was worth -0.3 +- 0.5, so it was not
  used. **Judge setups on full games, not with the VP model after two turns.**
* **Look-ahead with the new weights**: 44 paired games: Axis +2.1 +- 1.1 VP, Soviet -2.9 +- 1.0 VP.
  The Soviet chose its normal plan 80% of the time: most plans differ only in how eager they are to
  attack, and it hardly attacks, so they play out the same.

* **Second rules review: six fixes** (2026-12-15/16, desktop session; the user brought a review
  of ten points and said "fix all"). The verdict on every point is in `RULES_AUDIT.md`,
  "Second review". What changed:
  - 6.1: `SimGame.hide_from(side, drawn)` replaces the enemy chits the searching side has not
    seen with a legal guess in every look-ahead copy. Public knowledge is kept in the state as
    `seen` and `returned`. Never hand a search the real cup without it.
  - 18.1: Zhukov's Command is declared as the Axis unit arrives (`_on_move`, `_check_zhukov`;
    `SimGame.move`), and a human Soviet is asked each turn whether to hold the chit.
  - 3.4: `ava_engine.cities_passed()` - cities on the way, live and sim, both sides. During your
    movement segment control is worked out afresh from `act["control0"]` at every step, so a
    move taken back gives the city back; it is final once you attack or press Next.
  - 10.6: `retreat_plan()["options"]` lists every equally good end hex; `_choose_retreat` asks.
  - 6.2: `ava_engine.chit_pool()` is the one list of selectable chits, live and sim.
  - Checked: 23 new tests; seven games played to the end by the real controller on a stand-in
    for VASSAL (random legal and illegal drags, take-backs, random answers), no errors. AI
    strength unchanged (60 games, 52.3 -> 52.5 VP). Weights restamped, same values.

* **Four AI mistakes from the user's won game fixed** (2026-12-15, desktop session; he beat the
  Axis AI 38 VP to the 54 it needed). All in `ava_ai.py`, one test each (they fail on the old AI):
  - `_swap_plan` / `_make_room` (`swap_in`): weaker units parked beside a target move out so that
    stronger ones can attack. Six infantry beside Riga had kept the panzers away, and the AI
    made five 1-1 attacks on it. From a copy of that board: Riga taken in 21 of 60 tries (0 before).
  - `_loose` (`advance_loose`): no advance after combat out of every HQ's range, except into a
    major city. `_on_leash` (`attack_leash`): no unit goes further than 6 hexes from every HQ to
    make an attack, unless on a major city. Both lost panzers had been sent out alone.
  - `dist_field` ran through land outside the play area (847 hexes), so with Riga taken the
    north-west coast looked 14 hexes from Tallinn (24 in fact) and ten infantry units went there.
  - Measured on the same seeds, ordinary policies (no look-ahead), against the unchanged Soviet:

    | 120 games each | before: VP / wins / supply losses | after |
    |---|---|---|
    | ordinary Soviet | 48.4 / 45 / 1.63 | 52.0 / 73 / 2.28 |
    | supply-cutter | 51.7 / 67 / 3.60 | 53.4 / 84 / 6.06 |

    The army now goes further forward, so a Soviet who cuts the railroad costs it more steps
    than before (6 a game, not 3.6) although it wins more. Something for the next training.
    Units idle on the north-west coast at the end: 3.9 -> 0; Tallinn taken 49% -> 75%.

* **HQ range shown automatically** (2026-12-15, desktop session; asked for by the user). When a
  chit activates an HQ - the player's, the AI's or Manstein's - the module's own "Command
  Radius" shading is switched on for it, and off again when that activation ends
  (`Controller._show_range` / `_hide_range`; the HQ is remembered in the saved state, so a
  sidecar restart still switches it off). Shading the player switched on by hand is left alone.
  It is a plain 4-hex circle that moves with the HQ: the units activated are still the ones in
  the chat line, fixed when the chit was drawn (8.2). 3 new checks (142).

* **Full strength from the Available box, and free re-moves** (2026-12-15, desktop session;
  both asked for by the user, see section 6).
  - A unit broken in combat went to the Available box on its reduced side and came back as a
    reinforcement at half strength, in the live game and in the simulator (the user's turn 5
    game had 14 such Soviet units waiting). Now every unit in the box is turned to its
    full-strength side: when it gets there (combat, 11.2 withdrawal), again when a
    Reinforcements chit is drawn (so games begun on older code are put right), and units you
    drag in are checked at Next. `Leningrad.restore_available`, `Controller._restore_available`,
    `SimGame.remove` / `from_live`.
  - The "X's move finished when Y began moving" block is gone: any of your units can be moved
    again, in any order, until you attack or press Next. Each is still checked from the hex it
    started the activation in, so it never gets more than one legal move.
  - 11 new `test_rules.py` checks (139), which run the live controller against a small
    stand-in bridge; the 8 strength checks fail on the old code. selftest 46/46, 20 audited
    games without violations. Weights restamped (same values). `bench_raid.py --games 96
    --file`: Axis 48.5 -> 48.6 VP (ordinary Soviet), 51.0 -> 51.1 (supply-cutter) - no change.

* **Guard-count fix** (2026-12-15, desktop session; found while explaining the AI to the
  user). In `Policy.activate`, after a unit moved, `f["guards"]` (how many units already
  guard each railroad danger hex) was updated from `cur.hex` - which `SimGame.move` had already
  set to the destination, so in the simulator the count never changed and every later unit
  saw the danger hexes as unguarded. The live game was never affected (a live move goes
  through VASSAL and leaves the policy's piece object where it was), so training, benchmarks
  and the look-ahead's trial games were playing a slightly different AI from the one the user
  meets. Now the source hex is remembered before the move, and only units (not HQs) count.
  New `test_rules.py` check (128; it fails on the old code). `bench_raid.py --games 96
  --file`, same seeds:

  | | vs ordinary Soviet: VP / wins / supply losses / exposure | vs supply-cutter: VP / wins / supply losses / exposure |
  |---|---|---|
  | before the fix | 49.4 / 41 / 2.08 / 3.2 | 51.2 / 52 / 4.02 / 4.7 |
  | fixed | 48.5 / 36 / 1.74 / 2.4 | 51.0 / 47 / 4.17 / 4.8 |
  | fixed, `rail_guard` 0 (no guarding) | 49.3 / 42 / 2.02 / 4.4 | 50.8 / 54 / 5.38 / 8.2 |

  So guarding (as the live game plays it) cuts the supply-cutter's toll from 5.4 to 4.2 units
  a game and the units one Soviet unit could cut off from 8.2 to 4.8; the VP differences are
  within the noise of 96 games. Weights restamped (same values). selftest 46/46,
  `audit_game.py` 20 games without violations (Axis VP mean 49.5).

* **Simulator 1.5-1.8x faster, no game changed** (2026-12-15, desktop session; the user asked
  for faster training). Profiled a game: most time went to finding the pieces in a hex (a scan
  of every piece, 260,000 times a game), and to movement and LOC searches looking up water,
  play area and terrain costs through method calls. Now: an index of pieces by hex (rebuilt
  only after a piece's hex changes - `Piece.__setattr__` counts those), and per-map tables
  built once (`HexMap.open_land`, `tec_mp`, `land_nb`). 24 ordinary and 4 look-ahead games
  played on old and new code: identical final VP and byte-identical move logs in all 28.
  Normal game 13.9 -> 9.4 s, look-ahead game 409 -> 265 s (both runs sharing the CPU).
  Weights restamped (same values). A C++/Rust rewrite was considered and not done: it would
  double the rules code to keep in step, and the retrain failed for lack of the right
  opponent, not for lack of speed. Further speed-ups need caching LOC results between moves.
* **3602 (Leningrad) is a Soviet supply source again** (2026-12-15; the user confirmed it -
  the CSV export of the rechecked map had dropped it, the map editor still has it). Soviet
  supply sources: 3602, 4401, 5504, 5509, 5513, 5518. `test_rules.py` 127/127 (a check for
  3602 added), selftest 46/46, map check clean (every unit starts in supply, the optimised
  setup is still legal), `audit_game.py` 30 games without violations - Axis VP mean 50.0
  (40-58), up from 44.5 without it: 3602 counts for 16.3 as well as for the city. The weights
  were restamped again (same values - the retrain made both sides weaker in cross-play, so
  they stay). Benchmarks in the entries below were measured without 3602.

* **Retrain tried and rejected; weights and VP model unchanged** (2026-12-15, desktop
  session, code 213fa57 - the map without 3602 as a supply source). Tests first: 126 / 46 /
  `audit_game.py` 8 games clean. `train.py --minutes 100 --resume` started from the interim
  weights: 34 generations; held-out 40 games vs hand-set: Axis +1.8 VP, Soviet -0.6 VP. But
  against the interim weights both new sides were **weaker**, so `weights_trained.json` keeps
  the interim values:
  - Paired playoff, 200 seeds, no look-ahead (`compare_weights.py`): new Axis minus old Axis
    -0.7 VP (+/- 0.6) vs the old Soviet, -0.7 vs the new Soviet, -1.1 vs the hand-set Soviet
    (wins vs the old Soviet 78 -> 65 of 200). The new Soviet gives the Axis +1.4 VP (+/- 0.6)
    vs the old Axis, +1.4 vs the new Axis, +1.1 vs the hand-set Axis.
  - Supply line, `bench_raid.py --games 96`, each side from its own file (`--axis-file`,
    `--soviet-file`; old = interim). Losses = Axis units lost to supply cuts per game;
    exposure = most Axis units one Soviet move could cut off (turns 4-9):

    | Axis vs Soviet | vs ordinary Soviet: VP, wins, losses | vs supply-cutter: VP, wins, losses, exposure |
    |---|---|---|
    | old vs old | 49.5, 42/96, 1.61 (repeat: 49.3, 49, 1.51) | 51.0, 51/96, 5.80, 4.4 (repeat: 50.8, 48, 4.14, 4.5) |
    | **new** vs old | 47.1, 29/96, 7.62 | 50.3, 42/96, 14.82, 7.3 |
    | old vs **new** | 50.0, 42/96, 1.30 | 53.1, 67/96, 2.11, 4.9 |
    | new vs new | 49.4, 27/96, 4.28 | 50.5, 39/96, 11.95, 7.9 |
    | new vs new, Axis `rail_guard` 1.0 | 48.0, 29/96, 4.03 | 50.4, 36/96, 13.80, 6.1 |

    The new Axis loses 2.5-5 times as many units to supply cuts against the same Soviet and
    scores fewer VP; the new Soviet does worse for the Soviet against the same Axis (and cuts
    less as the supply-cutter, 1.3 tries a game vs 1.8). Putting the Axis `rail_guard` back
    to 1.0 (training took it to 0.17) does not fix it: other weights drifted too. The old-vs-old
    numbers differ from the 49.1 / 51.6 VP in the supply-line entry below because the
    optimised setup came in after that measurement.
  - Why: from already-tuned weights, 8-game trials are mostly noise (a candidate that is no
    better still passes the fresh-games check about half the time), so accepted mutations
    drift; and the Soviet in training seldom cuts the railroad (`raid` 0.15), so guarding it
    looks like wasted moves there.
  - VP model: refitted on 400 games (interim weights) and checked against the old model on
    120 fresh games: average prediction error 5.37 VP (refit) vs 5.34 (old); the old one is
    slightly better in turns 1-7, the turns the look-ahead uses it for (from turn 8 its trials
    play to the real end). The old `value_model.json` stays. `bench_search.py` was not
    re-run: stopped once the decision no longer depended on it.
  - **Repeatability:** the same pairing run twice gave different numbers (the "repeat"
    values above) - Python's string hashing differs per process and changes a game now and
    then (seed 9001: 54 vs 53 VP). With `PYTHONHASHSEED=0` (worker processes inherit it)
    `bench_raid.py` repeats exactly.
  - New: `compare_weights.py` (the paired playoff), `bench_raid.py --axis-file / --soviet-file`.

* **Map data rechecked by hand** (2026-12-15; the user rechecked `leningrad_terrain.csv` and
  `leningrad_hexsides.csv` against the printed map). Play area 1,408 -> 1,148 hexes (mostly
  sea outside the border; 26 land hexes in the north-west are now outside it). 0225 is no
  longer a city; 15 terrain and about 85 river/road/railroad
  corrections; the border hexsides are complete (`border` column, for reference only).
  Checked: every start hex, setup-zone hex, supply source and city is land in the play area,
  the AI's setup is legal and all units start in supply. `test_rules.py` 126/126 (map counts
  updated), selftest 46/46, `audit_game.py` 30 games without violations - Axis VP mean 44.5,
  down from about 46-48 on the old map. `audit_game.py` also stopped flagging a legal held
  Soviet Reinforcements chit under Zhukov's Command (18.1). The weights and the VP model were
  made on the old map; the retrain (section 7) covers that.
* **Supply lines stay on the map** (2026-12-14, desktop sessions): an LOC could be traced
  through hexes outside the scenario's thick black border, which 2.1 calls "off the map" (at
  the start 27 such hexes in the Axis trace, 508 in the Soviet), so a line could go round
  the outside of a block. `Supply.passable()` now keeps to the play area, and with it the
  10.6 #6 retreat distances. Test in `test_rules.py`; `RULES_AUDIT.md` row "2.1 + 3.3".
* **The AI guards its supply line** (2026-12-14, desktop session; the user, playing the
  Soviet, slipped units behind the German front and cut the Axis supply while the AI kept
  attacking). Rules re-read: 3.3 (Axis LOC along unbroken railroad, then at most 6 hexes; not
  through a hex in a Soviet ZOC unless an Axis unit is in it), 11.1, 15.1 (no Axis supply
  checks on turns 1-3). The engine already had them right. What was missing was the AI's
  sense of them: in simulated games one Soviet unit next to the empty railroad near the
  1125/1126 junction could cut off 19-35 of ~36 Axis units from turn 5 on, with no Axis unit
  within 8 hexes. New: `E.loc_cut_values()` (where one enemy unit would cut the line, and how
  many units it would cut off; matches an exact recount on all 781 hexes of 24 positions,
  ~25 ms), `E.loc_openers()` (enemy units cutting it now, and how many units each would
  reconnect). New weights: `rail_guard` (Axis units and reinforcements stand on or next to
  those hexes - full weight where a Soviet unit can reach the hex with its next move, normal
  or strategic, little elsewhere), `loc_cut` (an attack that reopens the line is worth every
  unit it reconnects) and `raid` (the Soviet AI goes for those hexes itself, so training
  meets the threat). A 9th look-ahead plan is "guard the railroad", and the Axis look-ahead's
  trials expect the Soviet to go for the railroad (`ava_search.ROLLOUT_RAID`, raid 0.6;
  `AVA_ROLLOUT_RAID=0` turns it off). `bench_raid.py` plays the Axis against an ordinary
  Soviet and against a test opponent (the "supply-cutter", benchmark only) that sends units
  round to cut the railroad. On the rechecked map, 96 paired games each, trained weights,
  Axis without look-ahead - old AI -> new AI:
  vs the supply-cutter 50.5 -> 51.6 VP, wins 47 -> 58 of 96, Axis supply losses 6.41 ->
  5.07 a game, units one Soviet move could cut off (turns 4-9) 8.1 -> 4.1;
  vs the ordinary Soviet 48.3 -> 49.1 VP, wins 35 -> 46, supply losses 1.80 -> 1.95.
  With the look-ahead, as in the live game (24 paired games vs the supply-cutter): supply
  losses 11.54 -> 6.00 a game, units one Soviet move could cut off 9.5 -> 6.2, VP 51.5 ->
  51.9, wins 13 -> 14.
  The first version aimed the guard by distance; it did not reduce losses (6.74 a game) and
  a stronger guard then held back too many units. Aiming it at hexes really in reach did,
  and `rail_guard` 1.0 costs no VP. The retrain (section 7) tunes all three weights.
* **Optimised AI setup** (2026-12-14, desktop session; the user asked for it): the AI used to
  place its units with a legal fill-in (first fit, alphabetical). `optimize_deployment.py` now
  tries swapping units within each formation's zone and moving them to other hexes of the
  zone. It plays every candidate through the surprise attack and two turns on the same dice
  and keeps what the VP model rates better for that side. The result is
  `data/leningrad_ai_deployment.csv`, which `Deployment.solve()` uses (live and in the
  simulator) when it covers the units and `violations()` finds it legal. The chat's setup
  line says "the optimised setup" or "a standard legal setup". Result on the rechecked map:
  Soviet 3 swaps, +0.51 VP for the Soviet on 96 fresh seeds; Axis 1 swap (4Pz3M/4Pz8Pz),
  +0.39 VP for the Axis. Small gains: the legal fill-in was already close. Re-run it after
  the retrain (then the weights are stale again - so only together with the next retrain).
* **Retreat across the black border** (2026-12-14, desktop session; the user saw it in a
  game): the game ran on code from before the rules audit, whose retreat check had no
  play-area test - the audit (`d3d6928`) already fixed it. Checked again: the `in_play` marks
  match the printed thick black border hex for hex, and every path that places a unit checks
  the play area. Two new `test_rules.py` checks (now 124) that fail on the old code: no retreat
  from any of the 104 border hexes leaves the play area, and a unit at 0533 whose only open
  neighbours lie beyond the border is destroyed (10.6(3)/(7)). All suites pass (124 / 46 /
  audit 8 games, 0 violations). Recorded in `RULES_AUDIT.md` ("Reported from play"). No engine
  or data change, so the weights fingerprint is unchanged. Found on the way: supply lines are
  traced outside the play area (fixed, see above).
* **HQs cannot be dragged during setup** (2026-12-14, desktop session; the user found it):
  in 4.0 setup the move guard let every drag through ("checked at Next"), so HQs could be
  moved. Now `_drag_allowed()` undoes at once an HQ dragged off its formation's HQ hex
  (`_hq_setup_hex()`, from `E.formation_of` + the deployment zones; chat: "an HQ sets up on its
  own HQ hex, 0332, and stays there (4.0 #4)"), and a reinforcement HQ (34A, 3SA, 52A, 54A)
  dragged out of the Available box. Combat units still move freely within their zones and are
  checked at Next, as before. AI-side pieces were already undone during setup (the AI-side
  check comes first). Next already refused an HQ off its hex (`E.Deployment.violations`,
  4.0 #4) - confirmed. Tested against a stand-in bridge and board: every HQ in
  `leningrad_units.csv` maps to its HQ hex; HQ drags undone before and during review, also
  in Solo; units, AI side and post-setup behaviour unchanged; the guard moves the HQ back and
  says why. Not yet tried in the live game.
* **Ready line on every game** (2026-12-14, desktop session): `AI sidecar ready (<weights>,
  <look-ahead>). You play X; the AI plays Y.` used to be posted only if a game was already open
  when the sidecar started, so on a normal `AVA AI.bat` start it never appeared. Now
  `_sync_state()` posts it (`_announce_ready()`) the first time each game is seen open: after
  VASSAL's wizard, after a load, at sidecar start with a game open, and for a new game that
  replaces an old one (its stored `AiState` is empty). It is not repeated on guard ticks,
  Next or undo. The wording comes from `ai_notes()`, read when the policies are built
  (`Controller.notes`), so it names the weights the AI really loaded. Tested against a
  stand-in bridge (new game, 10 ticks, state changes, undo, close + reopen, replace, start-up
  with a game open: one line each time, right sides). Not yet seen on a live fresh start.
* **Desktop folder synced** (2026-12-14, desktop session): `sync-from-github.ps1` run twice,
  `verified byte-identical: 88 / 88`, exit 0; the script now also sits in the `ava ai` root.
  Game started from `AVA AI.bat`: the sidecar reports `trained weights, with look-ahead`; the
  Fight, Next, Clear ATK, Manstein, Zhukov, End turn, Update and Quit AI buttons are on the
  toolbar. Not checked live: movement circles, red crosses. Found: the sidecar's ready line
  did not appear on a fresh start (fixed, see above).
* Old branch `local-work-2026-12-13` archived as the tag `archive/local-work-2026-12-13`.
* **Rules audit** of the whole rulebook against engine, live game and simulator: 13 fixes
  (Soviet attacks across the start line, reinforcement rail lines through enemy lines,
  retreats, supply-check order, fortress countermix, Manstein on any chit, 11.2 withdrawal,
  9.1 one unit at a time, ...). Details in `RULES_AUDIT.md`.
* Units stay activated for the whole activation even if the HQ moves away (8.1).
* Codespaces update themselves (pull on start, a 10-minute check, **Update** button).
* ATK badge = the player's own marker of who attacks next (AI never sets it); **Clear ATK**
  button; faint red cross on hexes already attacked this activation that still hold defenders.
* Movement circles: left-click an activated unit - blue = normal move, light blue = strategic
  move only, dashed ring = start hex.
* Web version (Docker / Codespaces) tested in a real browser.
* Trained weights were silently ignored on other Python versions; the code fingerprint now
  hashes source text (`ava_ai.code_fingerprint`) - same on every Python and OS.
* AI **look-ahead** (`ava_search.py`): tries 8 plans per activation and the Manstein/Zhukov
  timing on simulator copies, to the end of the turn (to the real end from turn 8), scored by
  the VP model. Benchmark, 30 paired games: Axis +4.7 VP, Soviet -2.7 VP vs the plain policy.
* UI from two full live games played through VASSAL: the map scrolls to the action, dialogs
  open top right, a road-move checker bug, one menu (VASSAL's own) for attacks.

## 4. How to run and test

```
cd python
python test_rules.py          # 227 rules tests
python selftest.py            # 46 engine tests
python audit_game.py --games 8   # plays games, checks every action against the rules
python bench_search.py --games 20   # how much the look-ahead adds (slow: ~1 h on 4 cores)
python train_league.py --side Axis --start w.json --soviet-file s.json --minutes 60 --out w2.json   # the better trainer
python train.py --minutes 100       # the old trainer (writes weights_trained.json)
python ava_value.py --games 400     # refit the VP model (after retraining)
python compare_weights.py OLD.json NEW.json --games 200   # retrained weights vs the ones in use, per side
python bench_raid.py --games 96 --axis-file A.json --soviet-file B.json   # supply line, each side from its own file
```

Run benchmarks with `PYTHONHASHSEED=0` (e.g. `$env:PYTHONHASHSEED=0` in PowerShell first):
otherwise the same command gives slightly different numbers each run.

Rebuild the module after any Java change (needs VASSAL's `lib/Vengine.jar`):

```
cd bridge
javac --release 11 -cp <VASSAL>/lib/Vengine.jar -d . src/*.java
python add_ai_bridge.py ../module/AVA-v1_31_3_.vmod ../module/AVA-v1_31_3_-AI.vmod
```

**The weights fingerprint.** `weights_trained.json` is only used while its `fingerprint`
matches `code_fingerprint()` (a hash of `ava_engine.py`, `ava_sim.py`, `ava_ai.py`,
`ava_leningrad.py` and `data/*.csv`). Any edit there makes the AI fall back to hand-set
weights - the sidecar's `AI sidecar ready (...)` chat line, posted when each game opens, says
which it uses. After such an edit either retrain,
or, if play is unchanged, check that and re-stamp:

```
PYTHONHASHSEED=0 python -c "import sys,json; sys.path.insert(0,'.'); import ava_sim as S; from ava_ai import Policy; w=json.load(open('weights_trained.json')); print([S.SimGame(seed=s).play(Policy(w['Axis']),Policy(w['Soviet']))['total'] for s in range(3)])"
```

(same numbers before and after the edit = play unchanged), then set `fingerprint` in
`weights_trained.json` to `ava_ai.code_fingerprint()` and add a line to its `restamped` list.
The look-ahead lives in `ava_search.py` on purpose: it is outside the fingerprint.

## 5. The desktop folder on the user's PC (`ava ai` on the Desktop)

It is **not** a git checkout. It holds the deployed game (`AVA AI.bat`, the module, and
`unpacked\bridge\AVA-AI-Bridge\...`), a `web version` folder, and the repo clone in
`github\vassal-api`. `sync-from-github.ps1` copies the repo over the deployed layout.

**Last synced 2026-12-16** by the desktop session: every file in `python/` and the four docs, up to
the commit "House rule for advances over rivers; four missing railroad hexsides". The module file is unchanged since 2026-12-14.

**To update it:**

1. Close VASSAL if the module file has changed (it cannot be replaced while VASSAL is open).
2. In the `ava ai` folder run `powershell -NoProfile -ExecutionPolicy Bypass -File
   sync-from-github.ps1`. It pulls the clone itself and must end with
   `verified byte-identical: N / N` and exit 0. (The script syncs into the folder it sits in,
   so run the copy in `ava ai`, not the one in `github\vassal-api\launch`.)
3. Start `AVA AI.bat` and start a new Leningrad game. Within a second of the game opening the
   chat says `AI sidecar ready (trained weights, with look-ahead). You play ...`.

Running `AVA AI.bat` again while a game is open is safe: VASSAL is already answering, so only
the sidecar restarts (the game state is stored in the game) - the way to load a new
`ava_control.py` or new weights without closing the game.

For a session driving this from a tool: start `AVA AI.bat` by its full path
(`Start-Process -FilePath "...\AVA AI.bat"`) without `-Wait` - `-Wait` also waits for VASSAL
and never returns; `cmd /c "AVA AI.bat"` from PowerShell splits the name at the space. The
bridge's POST calls need the header `X-AIBridge: 1`; `POST /api/button` with an unknown name
lists every toolbar button without clicking one.

`AVA AI.bat` looks for `pythonw.exe` in a few places and `launch_vassal.ps1` expects VASSAL in
`C:\Program Files\VASSAL-3.8.4` - adjust there if the PC differs.

## 6. Decisions the user made (do not undo)

The five on the rules (10.2, 9.1, full strength, 4PzG twice, 10.7 rivers) are **final** (2026-12-16): see "Final
rulings" in `RULES_AUDIT.md`. Do not raise them again.

* **10.2**: attacks are made one at a time, seeing each result (house rule; the rulebook has
  all attacks declared first). Recorded in `RULES_AUDIT.md`.
* **10.7**: the second hex of an advance after combat does not cross a major river without a bridge,
  for both sides (house rule, 2026-12-16). Entering the hex just won across a river stays allowed.
* **12.0**: every unit entering from the Available box enters at **full strength**, whatever
  state it left the map in (2026-12-15). The rulebook does not say it in so many words: 12.3
  and 11.2 only call them "normal reinforcements".
* **9.1**: the player may re-move any activated unit, in any order, until attacking or pressing
  Next (2026-12-15). Do not bring back the "only the last unit moved" check.
* **8.1**: 4PzG activates twice a turn (its own chit and Manstein), and the same units may act
  both times (2026-12-16). Do not add a "different HQ" check for it.
* ATK is only the player's marker; the AI never sets it; it comes off after the attack.
* Red crosses last for the activation (10.1 is per combat segment), not the whole turn.
* No standalone web remake of the game - the web version is VASSAL itself in a browser.

## 7. Open items, most useful first

* **The same for the Soviets:** `UNIT_LOOK` and `EXPECT_WORST` in `python/ava_general.py` are off for them. They would play better too, and the balance would move
  back their way: exam first (`deep.cpp` has it for the side it tests only).
* **Rear in depth, what is left** (section 3, 2026-12-18): (a) turn 5: weak rail guards there are only 20% rarer (2.0% ->
  1.3% worth 20+), later turns 2-3 times; (b) a Soviet that plays the user's knock-off-and-rail trick for the look-ahead to
  expect (`foe*.txt`): `Cunlock` and tuning the rail dials did not make one (s7r is only a little better); maybe a scripted
  one, like `opponents.RiverLinePolicy` in Python; (c) `Gfrail` 2 (count 2 to 1 as weak, as the user won game 9) is
  untested with rearstat and the exam.

0. **The general goes on learning.** The training of both sides in turns was cut short (one round of
   30 steps for the Germans); in the user's position of turn 4 (2026-12-16, second game) Panevezys still
   stays open to Soviet trains. Tools and logs: the desktop folder `general-work` (`duel/`).
1. **The top 3 improvements** (asked for by the user, given to them 2026-12-16):
   - Battle plans for the look-ahead: done, tested, and no better (section 3). The learner is the
     way to a stronger AI instead: it already beats this one as the Soviet.
   - **C++ and all cores for the thinking.** Done for the Germans (the general, section 3). The user's side project `Desktop/AVA GPU Lab` (made
     with another AI; read only) moved the hot loops to C++: about 3x faster, games identical
     to the Python. The live look-ahead also runs on one core. It has to follow the river
     changes in `ava_ai.py` first, fall back to Python, and be checked against it on 100+ games.
   - **Learn from the user's own games.** The best fixes all came from games the user played
     (supply raid, river line). Record every live game move by move, so each can be replayed,
     its mistakes found, and its ideas turned into training opponents.
   Also: the VP model says almost nothing on turns 1-2; a model that sees the whole board could.
2. On the next fresh `AVA AI.bat` start, confirm the ready line appears as soon as the game
   opens (section 5, step 3) - the fix was tested only against a stand-in bridge.
3. Next live game as the Soviet: try cutting the Axis railroad behind the front again. The
   AI should keep units on or next to its railroad where Soviet units are near, and attack a
   unit that has cut it. At setup the chat should say "... the optimised setup".
4. The user's **Codespace** predates the self-update feature: it needs one rebuild (in its
   terminal: `git pull`, `mkdir -p /workspaces/.ava-data && cp -r /data/home /workspaces/.ava-data/`,
   then F1 > "Codespaces: Rebuild Container"). After that it updates itself. Until then it
   runs code from before the rules audit (retreats could leave the play area there).
5. The user's dad wants to play: add him as a collaborator on the repo (Settings >
   Collaborators), then he opens the Codespaces link from `web/README.md` with his own account.
6. (Done 2026-12-16: cities a unit only passes through are credited, 3.4.)
7. Optional: rename the branch to `main` - then update the links in `README.md`,
   `web/README.md`, `.devcontainer`, `launch/sync-from-github.ps1` and this file.
