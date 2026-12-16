@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
python -B -u graph_search.py --repeat 3 --workers 6
set "result=%errorlevel%"
pause
exit /b %result%
