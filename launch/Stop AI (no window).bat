@echo off
powershell -NoProfile -Command "$c=Get-NetTCPConnection -State Listen -LocalPort 8770 -ErrorAction SilentlyContinue; if($c){ Stop-Process -Id $c.OwningProcess -Force }"
echo AI sidecar stopped.
timeout /t 2 >nul
exit /b 0
