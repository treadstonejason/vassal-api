@echo off
setlocal
cd /d "%~dp0"
python -B -u benchmark.py
set "result=%errorlevel%"
pause
exit /b %result%
