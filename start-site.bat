@echo off
title Praja Prathinidhi - keep this window open
cd /d "%~dp0"
echo Starting the site. Your browser will open in a few seconds.
echo Keep this window open while you use the site. Close it to stop the site.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 60; $i++) { try { Invoke-WebRequest http://localhost:5000/ -UseBasicParsing -TimeoutSec 5 | Out-Null; Start-Process http://localhost:5000/; break } catch { Start-Sleep 1 } }"
python run.py
pause
