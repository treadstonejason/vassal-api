@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
python -B -u search_benchmark.py --workers 6 --seed 101
set "result=%errorlevel%"
pause
exit /b %result%
