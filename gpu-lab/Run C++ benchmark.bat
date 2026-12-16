@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
python -B -u native_rate.py --seed 131
set "result=%errorlevel%"
pause
exit /b %result%
