@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHASHSEED=0"
set "OPENBLAS_NUM_THREADS=1"
python -B -u lab_train.py --cpu --workers 11 --generations 1 --population 2 --games 4 --holdout 8
set "result=%errorlevel%"
pause
exit /b %result%
