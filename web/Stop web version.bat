@echo off
rem Stops the web version (saved games are kept).
cd /d "%~dp0.."
docker compose -f web\docker-compose.yml down
pause
