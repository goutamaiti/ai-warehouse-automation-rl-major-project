# Publishes the FloorCheck website to Cloudflare (static assets, see wrangler.jsonc),
# and optionally opens the
# local API to it through a Cloudflare quick tunnel.
#
#   .\scripts\publish_cloudflare.ps1              site + live backend from this laptop
#   .\scripts\publish_cloudflare.ps1 -StaticOnly  site only: replays and results
#
# The site itself stays up on Cloudflare permanently. The live backend (Live floor,
# PPO runs, the team-trained robots) works only while this window stays open: a
# quick tunnel ends when this script ends, and gets a new address on every start,
# which is why the script re-uploads api-config.json each time.
#
# First run only: `npx wrangler login`. The site's address is set by the Worker
# name in wrangler.jsonc and the account's workers.dev subdomain.

param(
    [string]$Site = "https://floorcheck.ai-warehouse-automation-rl-major-project.workers.dev",
    [switch]$StaticOnly
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root
$dist = Join-Path $root "frontend\dist"
$siteOrigin = $Site.TrimEnd("/")
$cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$logDir = Join-Path $env:TEMP "floorcheck-publish"
New-Item -ItemType Directory -Force $logDir | Out-Null

Write-Host "Building the website..." -ForegroundColor Cyan
npm run build --prefix frontend -- --mode cloudflare | Out-Null
if ($LASTEXITCODE -ne 0) { throw "frontend build failed" }

$api = $null
$tunnel = $null
# On any error, stop what this script started rather than leave it running.
trap { foreach ($p in @($tunnel, $api)) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force } }; break }
$configFile = Join-Path $dist "api-config.json"
if (Test-Path $configFile) { Remove-Item $configFile }

if (-not $StaticOnly) {
    Write-Host "Starting the API, accepting requests from $siteOrigin ..." -ForegroundColor Cyan
    $env:ALLOWED_ORIGINS = "$siteOrigin,http://localhost:5173,http://127.0.0.1:5173"
    $api = Start-Process python -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000" `
        -NoNewWindow -PassThru -RedirectStandardOutput "$logDir\api.out" -RedirectStandardError "$logDir\api.err"

    Write-Host "Opening a Cloudflare quick tunnel..." -ForegroundColor Cyan
    $tunnelLog = "$logDir\tunnel.log"
    if (Test-Path $tunnelLog) { Remove-Item $tunnelLog }
    $tunnel = Start-Process $cloudflared -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:8000", "--logfile", $tunnelLog `
        -NoNewWindow -PassThru -RedirectStandardOutput "$logDir\tunnel.out" -RedirectStandardError "$logDir\tunnel.err"

    $tunnelUrl = $null
    for ($i = 0; $i -lt 60 -and -not $tunnelUrl; $i++) {
        Start-Sleep -Seconds 1
        $text = (Get-Content "$logDir\tunnel.err", $tunnelLog -Raw -ErrorAction SilentlyContinue) -join "`n"
        if ($text -match "https://[a-z0-9-]+\.trycloudflare\.com") { $tunnelUrl = $Matches[0] }
    }
    if (-not $tunnelUrl) { throw "the tunnel did not report an address within 60 s; see $logDir" }

    for ($i = 0; $i -lt 30; $i++) {
        try { Invoke-RestMethod "http://127.0.0.1:8000/api/health" -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep -Seconds 1 }
    }
    Set-Content -Path $configFile -Value ("{`"apiBase`": `"$tunnelUrl`"}") -Encoding ascii -NoNewline
    Write-Host "Tunnel: $tunnelUrl" -ForegroundColor Green
}

Write-Host "Uploading to Cloudflare..." -ForegroundColor Cyan
npx --yes wrangler deploy
if ($LASTEXITCODE -ne 0) { throw "upload failed" }

Write-Host ""
Write-Host "Website: $siteOrigin" -ForegroundColor Green
if ($StaticOnly) { return }

Write-Host "Live backend is on while this window stays open. Press Ctrl+C to stop it." -ForegroundColor Yellow
Write-Host "(The site keeps working without it, with replays and results only.)"
try {
    while (-not $api.HasExited -and -not $tunnel.HasExited) { Start-Sleep -Seconds 5 }
    Write-Host "The API or the tunnel stopped; see $logDir" -ForegroundColor Red
} finally {
    foreach ($p in @($tunnel, $api)) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force } }
    # The site checks the tunnel before using it, so visitors now get the static site.
    Write-Host "Live backend stopped. The website stays up with replays and results." -ForegroundColor Cyan
}
