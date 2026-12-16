@echo off
setlocal
cd /d "%~dp0"
AVA.exe --play %RANDOM%
if errorlevel 1 exit /b 1
echo.
AVA.exe --games 1 1200 12
pause
