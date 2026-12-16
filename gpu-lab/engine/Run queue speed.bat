@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
python -B -u queue_speed.py
if errorlevel 1 exit /b 1
python -B -u queue_speed.py --repeat
if errorlevel 1 exit /b 1
pause
