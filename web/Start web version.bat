@echo off
rem Starts VASSAL with the AI in a container and opens it in your browser.
cd /d "%~dp0.."
docker compose -f web\docker-compose.yml up -d --build
if errorlevel 1 (
  echo.
  echo Docker did not start the game. Is Docker Desktop installed and running?
  pause
  exit /b 1
)
echo Waiting for VASSAL to start...
timeout /t 25 /nobreak >nul
start "" http://localhost:6080
