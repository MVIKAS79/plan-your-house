@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

if not exist "logs" mkdir "logs"
if not exist ".run" mkdir ".run"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo [ERROR] Virtual environment not found at %CD%\.venv
    echo Please create it with: py -3.12 -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
    exit /b 1
)

set "PORT=5000"
if exist ".env" (
    for /f "usebackq tokens=1,2 delims==" %%A in (".env") do (
        if /I "%%A"=="PORT" set "PORT=%%B"
    )
)

echo [%DATE% %TIME%] Starting Plan Your House Studio on port %PORT%... >> logs\startup.log

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "$root = (Get-Location).Path;" ^
  "$pidFile = Join-Path $root '.run\server.pid';" ^
  "$port = [int]'%PORT%';" ^
  "try { $h = Invoke-RestMethod -Uri \"http://127.0.0.1:$port/api/health\" -TimeoutSec 2; if ($h.status -eq 'ok') { Write-Host \"Plan Your House Studio is already running on http://127.0.0.1:$port\"; exit 0 } } catch {};" ^
  "$inUse = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue;" ^
  "if ($inUse) { Write-Error \"Port $port is already occupied by PID $($inUse[0].OwningProcess). Stop it or set PORT in .env.\"; exit 2 };" ^
  "$outLog = Join-Path $root 'logs\server_stdout.log';" ^
  "$errLog = Join-Path $root 'logs\server_stderr.log';" ^
  "$proc = Start-Process -FilePath (Join-Path $root '.venv\Scripts\python.exe') -ArgumentList 'app.py' -WorkingDirectory $root -RedirectStandardOutput $outLog -RedirectStandardError $errLog -WindowStyle Hidden -PassThru;" ^
  "Set-Content -Path $pidFile -Value $proc.Id -Encoding ASCII;" ^
  "$ready = $false;" ^
  "for ($i = 0; $i -lt 40; $i++) {" ^
  "  Start-Sleep -Milliseconds 500;" ^
  "  try { $h = Invoke-RestMethod -Uri \"http://127.0.0.1:$port/api/health\" -TimeoutSec 2; if ($h.status -eq 'ok') { $ready = $true; break } } catch {};" ^
  "  if ($proc.HasExited) { break }" ^
  "};" ^
  "if (-not $ready) { Write-Error 'Server failed to become healthy within 20s. Check logs\server_stderr.log.'; exit 3 };" ^
  "Write-Host \"Plan Your House Studio started cleanly (PID $($proc.Id)) at http://127.0.0.1:$port\""

if errorlevel 1 (
    echo [ERROR] Startup failed. Check logs\startup.log and logs\server_stderr.log.
    exit /b 1
)

if /I not "%NO_BROWSER%"=="1" (
    start "" "http://127.0.0.1:%PORT%/"
)
echo [OK] Application is ready at http://127.0.0.1:%PORT%/
exit /b 0
