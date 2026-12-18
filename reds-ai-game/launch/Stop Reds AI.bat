@echo off
powershell -NoProfile -Command "$c=Get-NetTCPConnection -State Listen -LocalPort 8780 -ErrorAction SilentlyContinue; if($c){ Stop-Process -Id $c.OwningProcess -Force }"
echo Reds AI stopped.
timeout /t 2 >nul
exit /b 0
