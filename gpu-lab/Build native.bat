@echo off
setlocal
cd /d "%~dp0"
g++ -std=c++20 -O3 -ffp-contract=off -static -Wall -Wextra -shared ava_native.cpp -o ava_native.dll
exit /b %errorlevel%
