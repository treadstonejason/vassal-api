@echo off
setlocal
cd /d "%~dp0"
call build.bat
if errorlevel 1 exit /b 1
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
for %%F in (session_test.py turn_test.py sequence_test.py replay.py) do (
    python -B -u %%F
    if errorlevel 1 exit /b 1
)
pause
