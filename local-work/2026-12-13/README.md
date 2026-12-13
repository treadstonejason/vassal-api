# Local working state, 2026-12-13 (preserved before GitHub sync)

This folder is a snapshot of the **desktop working copy** (C:\Users\Evgenii\Desktop\ava ai)
taken just before that folder was synchronised to this repository's claude/nifty-clarke-uhhkt8
branch at commit `7ff8078`.

It exists so nothing done on the desktop is lost. It is **not** part of the app and nothing
imports it.

What is in here:

- `python/` - the older desktop versions of `ava_control.py` (guard-loop director),
  `ava_ai.py`, `ava_engine.py`, `ava_leningrad.py`, `ava_sim.py`, `test_rules.py` etc,
  plus the local-only experiments that were never committed on the main line:
  `ava_ai_strong.py` (value-based commander), `tune_ai.py`, `eval_ai.py`, `fix_verify.py`,
  `deploy_from_file.py`, and `training/` (weights, history, summary) with the
  `training_log*.txt` runs.
- `bridge/` - the matching older Java sources and `add_ai_bridge.py`.
- `data/`, `map-editor/` - as they were on the desktop.
- `launch/` - the desktop launcher scripts.

Restore one file by copying it back over the newer version, e.g.

    copy local-work\2026-12-13\python\ava_ai_strong.py ..\..\python\

Caveat: `ava_ai_strong.py` / `tune_ai.py` / `eval_ai.py` were written against the older
`ava_control.py`. They import `Policy` and `dist_field` from `ava_ai`, which still exist on
the main line, so they should mostly still work, but they have not been retested against the
reworked director.

## archives/

- `AVA-AI-Bridge(1).zip` and `AVA-AI-Bridge-fixed.zip` - the old uploaded distribution packages that were sitting in the project root and existed nowhere else.
- `pre-sync-manifest.csv` - SHA-256 of every file in the desktop folder before the GitHub sync.

`GITHUB_SYNC_REPORT.md` and `sync-from-github.ps1` from the project root are also kept here; they were removed from the folder when it was cleaned down to repository content only.
