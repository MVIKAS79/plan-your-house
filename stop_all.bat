@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set "PIDFILE=.run\server.pid"
if not exist "%PIDFILE%" (
    echo [INFO] No tracked server PID file found in .run\server.pid. Nothing to stop.
    exit /b 0
)

set /p TARGET_PID=<"%PIDFILE%"
set "TARGET_PID=%TARGET_PID: =%"

if "%TARGET_PID%"=="" (
    del /q "%PIDFILE%" 2>nul
    echo [INFO] Empty PID file removed.
    exit /b 0
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$pidVal = [int]'%TARGET_PID%';" ^
  "$p = Get-Process -Id $pidVal -ErrorAction SilentlyContinue;" ^
  "if (-not $p) { Write-Host \"Process PID $pidVal already exited.\"; exit 0 };" ^
  "if ($p.ProcessName -notlike '*python*') { Write-Warning \"Tracked PID $pidVal ($($p.ProcessName)) is not Python; refusing to kill unrelated process.\"; exit 1 };" ^
  "Stop-Process -Id $pidVal -Force;" ^
  "Write-Host \"Stopped tracked Plan Your House server PID $pidVal cleanly.\""

del /q "%PIDFILE%" 2>nul
echo [%DATE% %TIME%] Stopped tracked server PID %TARGET_PID%. >> logs\startup.log
exit /b 0
