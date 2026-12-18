# Setting up Reds! against the AI on a Windows PC

Reds comes with the AVA AI: the same three programs, the same download, its own folder.

1. Follow `SETUP.md` at the top of the repo (VASSAL 3.8.4 in its default folder, Python 3.12 or
   newer on PATH, Git; then the four PowerShell lines that make the `ava ai` folder).
2. `ava ai\sync-from-github.ps1` (run by those lines, and again for every update) mirrors this whole
   `reds-ai-game` folder into **`ava ai\Reds`**.
3. Double-click **`ava ai\Reds\Reds AI.bat`**. VASSAL opens with `module\Reds_v4.31-AI.vmod` and the AI
   starts invisibly. `HOW TO PLAY.txt` in the same folder tells the rest.

Checked on the user's Windows PC on 2026-12-18 (desktop session): the tests pass, the cloud-built
`reds_general.dll` played 6 whole games without a crash, and VASSAL plus the AI came up from
`Reds AI.bat` and played a 1918-19 game in Watch AI, with AVA's VASSAL open at the same time.

## Notes
* The AI is the C++ general in `python\general\reds_general.dll` (Windows 64-bit, any CPU from about
  2010 on), with its trained plans (`red.txt`, `white.txt`) and its judge (`judge.bin`).
* The module `module\Reds_v4.31-AI.vmod` is the Reds! module (v4.31) with the AI bridge added. It keeps
  the original name and version, so it can still play online against the original module.
* The game in VASSAL is a seed and the record of every decision, kept inside the game itself (a
  hidden module property), so a saved game goes on exactly where it was.
* Ports: 8775 (the plugin inside VASSAL) and 8780 (the AI program); AVA uses 8765 and 8770.
* No VASSAL at hand? The same general plays in a browser on the game page
  https://claude.ai/artifact/5Vv6b9nbkvXg6KzNNCMN8p (private to you until you share it).
* Something wrong? `ava ai\Reds\reds_ai.log` and `ava ai\Reds\python\reds_ai_sidecar.log`. The usual
  causes: VASSAL is not in its default folder (change `$VASSAL` in `launch_reds_vassal.ps1`), or
  Python is not on PATH.
