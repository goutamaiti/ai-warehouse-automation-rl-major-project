# Starts the simulator and the site, then opens the site.
#
#   .\start.ps1            start both
#   .\start.ps1 -Verify    check the live floor and the published results first (a few minutes)

param([switch]$Verify)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$apiPort = 8000
$sitePort = 5190

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

& $python -c "import torch, stable_baselines3, fastapi, gymnasium"
if ($LASTEXITCODE -ne 0) { throw "Python packages are missing. Run: pip install -r requirements.txt" }
if (-not (Test-Path "$root\frontend\node_modules\three")) {
    throw "Site packages are missing. Run: npm install --prefix frontend"
}

# An old process on these ports would answer with old code.
foreach ($port in @($apiPort, $sitePort)) {
    $busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($busy) { throw "Port $port is in use by process $($busy.OwningProcess). Stop it, then run this again." }
}

if ($Verify) {
    foreach ($check in @("verify_live_floor.py", "verify_results.py")) {
        & $python "scripts\$check"
        if ($LASTEXITCODE -ne 0) { throw "$check failed" }
    }
}

$api = Start-Process $python -PassThru -WindowStyle Minimized -ArgumentList "-m", "uvicorn", "backend.main:app", "--port", $apiPort
$site = Start-Process powershell -PassThru -WindowStyle Minimized -ArgumentList "-NoProfile", "-Command",
    "npm run dev --prefix frontend -- --port $sitePort --strictPort"

$ready = $false
for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
    Start-Sleep -Milliseconds 500
    try { $ready = (Invoke-RestMethod "http://127.0.0.1:$sitePort/api/health" -TimeoutSec 2).status -eq "ok" } catch { }
}
if (-not $ready) { Write-Host "The simulator or the site did not start. See the two minimized windows." -ForegroundColor Red }

Start-Process "http://localhost:$sitePort"
Write-Host "Site: http://localhost:$sitePort"
Write-Host "To stop: close the two minimized windows (processes $($api.Id) and $($site.Id))."
