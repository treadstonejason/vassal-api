@echo off
rem Stops the Reds! AI sidecar (port 8780). VASSAL itself stays open.
powershell -NoProfile -Command "$c=Get-NetTCPConnection -State Listen -LocalPort 8780 -ErrorAction SilentlyContinue; if($c){ Stop-Process -Id $c.OwningProcess -Force }"
