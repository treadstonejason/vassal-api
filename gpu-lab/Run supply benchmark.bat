@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
python -B -u supply_benchmark.py --games 4 --seed 101
set "result=%errorlevel%"
pause
exit /b %result%
