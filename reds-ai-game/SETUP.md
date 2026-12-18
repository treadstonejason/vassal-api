# Set up Reds! against the AI on your own Windows PC

You need three free programs (the same as for the AVA AI) and about 10 minutes. No accounts.

## 1. Install
1. **VASSAL 3.8.4** from https://vassalengine.org/download.html. Keep the default folder
   `C:\Program Files\VASSAL-3.8.4`. (A different version or folder: change the `$VASSAL` line in
   `launch_vassal.ps1` after step 2.)
2. **Python 3.12 or newer** from https://www.python.org/downloads/. In the installer tick
   **"Add python.exe to PATH"**. Nothing else needs installing: the AI uses only Python's own library
   to talk to VASSAL; the AI itself is the C++ general in `reds_general.dll`.
3. **Git** from https://git-scm.com/download/win (defaults are fine).

If you already play the AVA AI, all three are there.

## 2. Get the game and the AI
Open PowerShell and run these four lines. They make a folder `reds ai` in Documents, separate from
`ava ai`; any folder works.
```powershell
$R = "$HOME\Documents\reds ai"; New-Item -ItemType Directory -Force "$R\github" | Out-Null
git clone -b claude/wonderful-curie-1y28g9 https://github.com/treadstonejason/vassal-api.git "$R\github\vassal-api"
Copy-Item "$R\github\vassal-api\reds-ai-game\launch\sync-from-github.ps1" $R
powershell -NoProfile -ExecutionPolicy Bypass -File "$R\sync-from-github.ps1"
```
The last line ends with `verified byte-identical`. It puts `Reds AI.bat`, the module
`Reds_v4.31-AI.vmod`, the AI (`python\`, with the general in `python\general\`) and the map data
(`data\`) into the `reds ai` folder.

## 3. Play
Double-click **`Reds AI.bat`** in the `reds ai` folder. VASSAL opens with the module and the AI starts
invisibly. Choose **Start new game offline**, **Scenario Setup**, your side, and press **Finish**; the AI
asks for the scenario. Then press **Next**. The rest is in `HOW TO PLAY.txt`.
**Watch AI** on the toolbar lets the AI play itself.

## 4. Updates
Run `sync-from-github.ps1` in the `reds ai` folder again whenever you like. It fetches the newest
version and copies it in. It is safe while a game is open; the new AI takes over at the next start.

## Notes
* The AI is a ready-built C++ library (`reds_general.dll`, Windows 64-bit; any CPU from about 2010 on).
  Its trained plans (`red.txt`, `white.txt`) and its judge (`judge.bin`) sit next to it.
* The module `Reds_v4.31-AI.vmod` is the Reds! module (v4.31) with the AI bridge added. It keeps
  the original name and version, so it can still play online against the original module.
* The game in VASSAL is a seed and the record of every decision, kept inside the game itself (a
  hidden module property), so a saved game goes on exactly where it was.
* The AI uses ports 8775 (inside VASSAL) and 8780 (the AI program); the AVA AI uses 8765 and 8770,
  so both can be installed side by side (play one at a time).
* No VASSAL at hand? The same general plays in a browser on the game page
  https://claude.ai/artifact/5Vv6b9nbkvXg6KzNNCMN8p (private to you until you share it).
* Something wrong? Look in `reds ai\reds_ai.log` and `reds ai\python\reds_ai_sidecar.log`. The usual
  causes: VASSAL is not in the default folder (step 1), or Python is not on PATH (rerun its installer
  and tick the box).
