@echo off
setlocal
cd /d "%~dp0"
g++ -std=c++20 -O3 -ffp-contract=off -Wall -Wextra -Werror -static -pthread main.cpp -o AVA.exe
if errorlevel 1 exit /b 1
AVA.exe --verify
exit /b %errorlevel%
