@echo off
rem Builds the learner's C++ part for this processor.
setlocal
cd /d "%~dp0src"
g++ -std=c++20 -O3 -march=native -fno-math-errno -fno-trapping-math -Wall -Wextra -shared -static -pthread learner.cpp -o learner.dll
exit /b %errorlevel%
