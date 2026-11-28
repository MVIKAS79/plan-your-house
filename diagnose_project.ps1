$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    Write-Error "Virtual environment python not found at $py"
    exit 1
}
& $py (Join-Path $root 'diagnose_project.py')
exit $LASTEXITCODE
