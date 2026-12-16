@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
python -B -u native_search.py --seed 121
if %errorlevel% equ 0 python -B -u fresh_outcomes.py
set "result=%errorlevel%"
pause
exit /b %result%
