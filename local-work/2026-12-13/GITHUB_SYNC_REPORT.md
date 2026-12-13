# GitHub sync report — 2026-12-13

Repo: **treadstonejason/vassal-api** (private)
Synced to: branch `claude/nifty-clarke-uhhkt8`, commit **`7ff8078`** — *"AI attacks fortified cities;
live and simulator build fortresses the same way"*, pushed 18:40:33 UTC.
Synced at: 2026-12-13 20:03 UTC.

## Result

**60 project files copied and verified byte-identical to the GitHub working copy.**
Also verified: the 18 counter-artwork files, rulebook PDF, `rules_text.txt` and the original
(unmodified) module already existed here with identical bytes, just under different folder names.

Nothing on GitHub's tracked project is now missing or older in this folder.

## What was replaced (the important ones)

| File | Change from GitHub |
|---|---|
| `unpacked\bridge\AVA-AI-Bridge\python\ava_control.py` | rebuilt game director (+1757 / −1128 lines) |
| `...\python\ava_ai.py` | attack planning, target valuation (+352 / −15) |
| `...\python\autoplay.py` | old 232-line AutoPlayer removed; 25-line entry point |
| `...\python\ava_engine.py` | `marker_shows`, `fortress_choice` (+42 / −11) |
| `...\python\ava_leningrad.py`, `ava_actions.py`, `ava_sim.py`, `my_commander.py`, `playoff.py`, `steer.py`, `test_rules.py`, `audit_game.py` | smaller fixes |
| `README.md`, `RULES_IMPLEMENTATION.md` | new "How to play" and "Live play" rule tables |
| `bridge\src\*.java`, `bridge\add_ai_bridge.py` | bridge updates behind the rebuilt module |
| `unpacked\bridge\AVA-AI-Bridge\data\leningrad_{deployment,hexsides}.csv` | data corrections |
| `AVA-v1_31_3_-AI.vmod` | **rebuilt module** (new `AiButtons`, `AiClient`, `GameApi` classes) |
| `PAGE_AUDIT.md`, `.gitignore`, `launch\*.bat/.ps1`, `unpacked\tools\*` | copied for parity |

## Deliberately NOT overwritten

These are live runtime files, not source. Your session's copies are newer than the ones in the repo:

- `...\python\ava_ai_sidecar.log` — 3,633 lines locally vs 30 KB version in repo
- `...\python\my_game.log` — 1,387 lines local
- `ava_ai.log` (project root)
- `...\python\control_config.json` — identical in content anyway
- everything else gitignored (`__pycache__`, `.pyc`, training weights)

`__pycache__` folders were deleted so Python recompiles the new sources instead of loading
stale bytecode.

## Your local-only work is preserved on GitHub

Branch **`local-work-2026-12-13`** (commit `33f55b6`, 83 files, 22,564 lines) holds the exact
pre-sync desktop state under `local-work/2026-12-13/`, including:

- `python\ava_ai_strong.py` — the value-based commander that never reached GitHub
- `python\tune_ai.py`, `eval_ai.py`, `fix_verify.py`, `deploy_from_file.py`
- `python\training\` — `weights_best.json`, `history.json`, `summary.json`, plus the four
  `training_log*.txt` runs (these were deleted from the main branch on purpose)
- the older `ava_control.py` / `ava_ai.py` / `ava_engine.py` / Java sources that were on the
  desktop before this sync
- the desktop's logs and `steer_*` files

The main branch was **not** modified. Restore anything with a file copy from that branch.

Local backup (independent of GitHub):
`_github-sync-20261213-200132\backup-before-sync.zip` (38 MB) plus
`pre-sync-manifest.csv` holding the SHA-256 of every file as it was before the sync.

## Keeping it in sync from now on

The repo clone lives at `github\vassal-api` (safe to keep; it is your working copy of the repo).
To pull future GitHub changes into this deployed folder:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File sync-from-github.ps1
```

It fetches, copies the same 60 files, re-hashes each one, clears `__pycache__`, and exits non-zero
if anything fails to match. Logs and `control_config.json` are never touched.

## Notes and caveats

- **Your game was already closed** when this sync ran (no `javaw`, no `pythonw`, nothing on port
  8765/8770), so the module swap was clean. The old VASSAL process had no file handle on the `.vmod`.
- The next launch uses the **new** module build and the **reworked** director. The newer
  `ava_control.py` stores its state inside the game rather than in the old guard loop, so a save
  made by the old code may not resume exactly where it left off. Start a fresh game if the old
  save misbehaves; the old code is preserved on `local-work-2026-12-13` if you ever need it.
- The repo has **no `main` branch** — `claude/nifty-clarke-uhhkt8` is the default. Rename it on
  GitHub if that bothers you.
- `unpacked\vmod\` still holds the extraction of the **old** module (buildFile.xml + images). It is
  not used by the launchers; re-extract with `add_ai_bridge.py` only if you rebuild the bridge.
- The repo tracks `logs\`; this folder keeps its own live logs under `...\python\`. That is the one
  place where folder and repo intentionally differ.
- Two archive zips and `AVA-v1_31(3).vmod` at the project root are untouched local extras; they are
  not part of the repo (the original module is, byte-identical, as `module/AVA-v1_31_3_.vmod`).
