@echo off
setlocal
cd /d "%~dp0"
g++ -std=c++20 -O3 -static -Wall -Wextra -Werror -shared board.cpp sequence.cpp turns.cpp session.cpp -o board.dll
exit /b %errorlevel%
