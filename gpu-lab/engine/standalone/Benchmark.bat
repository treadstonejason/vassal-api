@echo off
setlocal
cd /d "%~dp0"
for %%T in (1 6 12) do (
    AVA.exe --bench 120000 %%T
    if errorlevel 1 exit /b 1
)
pause
