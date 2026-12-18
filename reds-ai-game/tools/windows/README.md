# Testing the Windows files without Windows

How `reds_general.dll`, the AI program and the update script were tested in the cloud (Linux):

* **Wine** (`apt-get install wine64`) crashes at start in the cloud container ("free(): invalid pointer")
  because of its long environment; run it with a clean one:
  `env -i HOME=/root PATH=/usr/bin:/bin WINEPREFIX=<dir> WINEDEBUG=-all /usr/lib/wine/wine64 prog.exe`
* **The library**: `x86_64-w64-mingw32-g++ -O2 -static -o dlltest.exe dlltest.cpp`, then
  `dlltest.exe reds_general.dll judge.bin request.txt` under Wine. Requests are written with
  `reds_general.General.request(...)`; the answers must be byte-identical to the Linux library's
  (they were, for full games without and with the look-ahead and the judge).
* **The AI program**: the official Windows "embeddable" Python 3.12 zip, unpacked anywhere;
  `python.exe Z:\...\python\test_control.py` under Wine (passes as on Linux), and
  `python.exe Z:\...\python\reds_control.py --port 8790` in the foreground (it starts, loads the
  library and answers /status). In the background Wine cannot give Python its standard streams.
* **The update script**: PowerShell 7 for Linux (GitHub release tarball). The scripts parse with
  `[System.Management.Automation.Language.Parser]::ParseFile`; `sync-from-github.ps1` ran on a test
  folder with a fresh clone after its backslash paths were turned into slashes in a copy.
* **Reds AI.bat** runs in Wine's `cmd` up to its first PowerShell call (port checks need Windows).
