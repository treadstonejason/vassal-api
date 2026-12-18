# Set it up on your own Windows PC

You need three free programs and about 10 minutes. No accounts or logins.

## 1. Install
1. **VASSAL 3.8.4** from https://vassalengine.org/download.html. Keep the default folder
   `C:\Program Files\VASSAL-3.8.4`. (A different version or folder: change the `$VASSAL` line in
   `launch_vassal.ps1` after step 3.)
2. **Python 3.12 or newer** from https://www.python.org/downloads/. In the installer tick
   **"Add python.exe to PATH"**. Nothing else needs installing: the AI uses only Python's own library.
3. **Git** from https://git-scm.com/download/win (defaults are fine).

## 2. Get the game and the AI
Open PowerShell and run these four lines. They make a folder `ava ai` in Documents; any folder works.
```powershell
$R = "$HOME\Documents\ava ai"; New-Item -ItemType Directory -Force "$R\github" | Out-Null
git clone -b claude/nifty-clarke-uhhkt8 https://github.com/treadstonejason/vassal-api.git "$R\github\vassal-api"
Copy-Item "$R\github\vassal-api\launch\sync-from-github.ps1" $R
powershell -NoProfile -ExecutionPolicy Bypass -File "$R\sync-from-github.ps1"
```
The last line ends with `verified byte-identical`. It puts `AVA AI.bat`, the module
`AVA-v1_31_3_-AI.vmod` and the AI (`unpacked\bridge\AVA-AI-Bridge\python`) into the `ava ai` folder.

## 3. Play
Double-click **`AVA AI.bat`** in the `ava ai` folder. VASSAL opens with the module and the AI starts
invisibly. Choose **Start new game offline**, your side, the **Leningrad** board, and press **Next**.
The rest is in [README.md](README.md) ("How to play"). **Watch AI** on the toolbar lets the AI play itself.

## Reds! too
The same download brings the AI for *Reds! The Russian Civil War* into its own folder, `ava ai\Reds`.
Double-click **`Reds AI.bat`** there. The rest is in `Reds\README.md` ("How to play").

## 4. Updates
Run `sync-from-github.ps1` in the `ava ai` folder again whenever you like. It fetches the newest
version and copies it in. It is safe while a game is open; the new AI takes over at the next start.

## Notes
* The strong AI is a ready-built C++ library (`general.dll`, Windows 64-bit, needs a CPU from 2015 or
  later with AVX2). If it cannot load, the game still runs with the slower Python AI, and the chat says so.
* The module `AVA-v1_31_3_-AI.vmod` is the public VASSAL module with the AI bridge added. It keeps the
  original name and version, so it can still play online against the original module.
* Games are random (dice and chit draws), so a game cannot be repeated move for move. Full logs of
  past games are in `general/lab/games/`, and `python/ava_control.py` writes each new one to `ava_ai.log`.
* Something wrong? Look in `ava ai\ava_ai.log`. The usual causes: VASSAL is not in the default folder
  (step 1), or Python is not on PATH (rerun its installer and tick the box).
