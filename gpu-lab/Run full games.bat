@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
python -B -u game_rate.py --verify
set "result=%errorlevel%"
pause
exit /b %result%
