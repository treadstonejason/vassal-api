# Handover - read this first

Written for the next Claude session working on this project (in the cloud on this repo, or in
the desktop app on the user's PC in the `ava ai` folder), and for the user. Last updated
2026-12-14, branch `claude/nifty-clarke-uhhkt8`.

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
| AI | `python/ava_ai.py` (policy), `python/ava_search.py` (look-ahead), `python/ava_value.py` (end-of-game VP model) | Trained weights in `python/weights_trained.json`, VP model in `python/value_model.json` |
| Tests | `python/test_rules.py` (122), `python/selftest.py` (46), `python/audit_game.py` | Run all three after any rules change |
| Data | `data/*.csv` | Terrain, hexsides (rivers/roads/rail/start line), units, deployment - read off the map by hand |
| Rules | `rules/` (PDF + text) | The rulebook |
| Web version | `web/`, `.devcontainer/` | VASSAL + AI in a browser tab via Docker/noVNC; GitHub Codespaces link in `web/README.md` |
| Windows launchers | `launch/` | `AVA AI.bat` starts VASSAL + the sidecar; `sync-from-github.ps1` updates the desktop folder |

## 3. What has been done (newest first)

* **Desktop folder synced** (2026-12-14, desktop session): `sync-from-github.ps1` run twice,
  `verified byte-identical: 88 / 88`, exit 0; the script now also sits in the `ava ai` root.
  Game started from `AVA AI.bat`: the sidecar reports `trained weights, with look-ahead`; the
  Fight, Next, Clear ATK, Manstein, Zhukov, End turn, Update and Quit AI buttons are on the
  toolbar. Not checked live: movement circles, red crosses. Found: the sidecar's ready line
  does not appear on a fresh start (section 7, item 2).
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
python test_rules.py          # 122 rules tests
python selftest.py            # 46 engine tests
python audit_game.py --games 8   # plays games, checks every action against the rules
python bench_search.py --games 20   # how much the look-ahead adds (slow: ~1 h on 4 cores)
python train.py --minutes 100       # retrain the weights (writes weights_trained.json)
python ava_value.py --games 400     # refit the VP model (after retraining)
```

Rebuild the module after any Java change (needs VASSAL's `lib/Vengine.jar`):

```
cd bridge
javac --release 11 -cp <VASSAL>/lib/Vengine.jar -d . src/*.java
python add_ai_bridge.py ../module/AVA-v1_31_3_.vmod ../module/AVA-v1_31_3_-AI.vmod
```

**The weights fingerprint.** `weights_trained.json` is only used while its `fingerprint`
matches `code_fingerprint()` (a hash of `ava_engine.py`, `ava_sim.py`, `ava_ai.py`,
`ava_leningrad.py` and `data/*.csv`). Any edit there makes the AI fall back to hand-set
weights - the sidecar's `AI sidecar ready (...)` chat line says which it uses (see section 5
for when that line appears). After such an edit either retrain,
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

**Last synced 2026-12-14** by the desktop session, at the commit that wrote this line.

**To update it:**

1. Close VASSAL (the module file cannot be replaced while it is open).
2. In the `ava ai` folder run `powershell -NoProfile -ExecutionPolicy Bypass -File
   sync-from-github.ps1`. It pulls the clone itself and must end with
   `verified byte-identical: N / N` and exit 0. (The script syncs into the folder it sits in,
   so run the copy in `ava ai`, not the one in `github\vassal-api\launch`.)
3. Start `AVA AI.bat` and start a new Leningrad game. On a fresh start the sidecar starts
   before any game is open, so its `AI sidecar ready (...)` line does **not** appear (section 7,
   item 2). To see it, run `AVA AI.bat` again while the game is open: VASSAL is already
   answering, so only the sidecar restarts (safe - the game state is stored in the game), and
   the chat then says `AI sidecar ready (trained weights, with look-ahead). You play ...`.

For a session driving this from a tool: start `AVA AI.bat` by its full path
(`Start-Process -FilePath "...\AVA AI.bat"`) without `-Wait` - `-Wait` also waits for VASSAL
and never returns; `cmd /c "AVA AI.bat"` from PowerShell splits the name at the space. The
bridge's POST calls need the header `X-AIBridge: 1`; `POST /api/button` with an unknown name
lists every toolbar button without clicking one.

`AVA AI.bat` looks for `pythonw.exe` in a few places and `launch_vassal.ps1` expects VASSAL in
`C:\Program Files\VASSAL-3.8.4` - adjust there if the PC differs.

## 6. Decisions the user made (do not undo)

* **10.2**: attacks are made one at a time, seeing each result (house rule; the rulebook has
  all attacks declared first). Recorded in `RULES_AUDIT.md`.
* ATK is only the player's marker; the AI never sets it; it comes off after the attack.
* Red crosses last for the activation (10.1 is per combat segment), not the whole turn.
* No standalone web remake of the game - the web version is VASSAL itself in a browser.

## 7. Open items, most useful first

1. **Retrain** the weights under the fixed rules (`train.py --minutes 100`), then refit the
   VP model (`ava_value.py --games 400`) and re-run `bench_search.py`. The current weights and
   model predate the rules audit (they still work, but were tuned on slightly wrong rules).
2. **Sidecar ready line missing on a fresh start.** `main()` in `python/ava_control.py` posts
   `AI sidecar ready (<weights>, <look-ahead>) ...` only if a game is already open when the
   sidecar starts. `AVA AI.bat` (and the web version) start it before the user goes through
   VASSAL's wizard, so the user never sees which weights the AI uses. Fix: post that line once
   when the sidecar first sees a started game (e.g. where `_sync_state` picks up a new game),
   then check it on a fresh `AVA AI.bat` start.
3. The user's **Codespace** predates the self-update feature: it needs one rebuild (in its
   terminal: `git pull`, `mkdir -p /workspaces/.ava-data && cp -r /data/home /workspaces/.ava-data/`,
   then F1 > "Codespaces: Rebuild Container"). After that it updates itself.
4. The user's dad wants to play: add him as a collaborator on the repo (Settings >
   Collaborators), then he opens the Codespaces link from `web/README.md` with his own account.
5. Known limit: a city a unit only passes through (without stopping) is not credited (VASSAL
   reports only start and end of a drag). Retreat paths are credited.
6. Optional: rename the branch to `main` - then update the links in `README.md`,
   `web/README.md`, `.devcontainer`, `launch/sync-from-github.ps1` and this file.
