@echo off
rem Reds AI.bat - start VASSAL with the Reds! AI module and the AI sidecar (lives in "ava ai\Reds").
setlocal EnableExtensions
set "ROOT=%~dp0"
set "LOG=%ROOT%reds_ai.log"
set "PV=%ROOT%python\reds_control.py"
set "MOD=%ROOT%module\Reds_v4.31-AI.vmod"
set "PYW=%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe"
if not exist "%PYW%" set "PYW=C:\Python314\pythonw.exe"
if not exist "%PYW%" set "PYW=pythonw"

echo ==== %DATE% %TIME% ==== > "%LOG%"
if not exist "%MOD%" (
  echo Module not found: "%MOD%"
  echo module missing >> "%LOG%"
  timeout /t 5 >nul
  exit /b 1
)

rem --- launch VASSAL (only if the Reds bridge is not already answering)
powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Get-NetTCPConnection -State Listen -LocalPort 8775 -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"
if errorlevel 1 (
  if exist "%MOD%.new" move /y "%MOD%.new" "%MOD%" >> "%LOG%" 2>&1
  powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%launch_reds_vassal.ps1" >> "%LOG%" 2>&1
)

rem --- wait for it
powershell -NoProfile -Command "$end=(Get-Date).AddSeconds(150); while((Get-Date) -lt $end){ if (Get-NetTCPConnection -State Listen -LocalPort 8775 -ErrorAction SilentlyContinue) { exit 0 }; Start-Sleep -Milliseconds 800 }; exit 1"
if errorlevel 1 (
  echo The module did not come up - see reds_ai.log
  echo bridge did not come up >> "%LOG%"
  timeout /t 5 >nul
  exit /b 1
)

rem --- one invisible sidecar, replacing any old one
powershell -NoProfile -Command "$c=Get-NetTCPConnection -State Listen -LocalPort 8780 -ErrorAction SilentlyContinue; if($c){ Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 600 }" >> "%LOG%" 2>&1
start "" "%PYW%" "%PV%" --port 8780
exit /b 0
