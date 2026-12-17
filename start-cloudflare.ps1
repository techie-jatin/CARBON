# Expose local CARBON FastAPI Engine (:8000) online via Cloudflare Tunnel
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

$portBusy = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $portBusy) {
    Write-Host "Starting Carbon Media Engine on http://127.0.0.1:8000 ..." -ForegroundColor White
    Start-Process -FilePath "$root\engine\.venv\Scripts\python.exe" `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory "$root\engine" `
        -WindowStyle Minimized
    Start-Sleep -Seconds 2
} else {
    Write-Host "Carbon Media Engine already listening on http://127.0.0.1:8000" -ForegroundColor Gray
}

$cf = Get-Command cloudflared -ErrorAction SilentlyContinue
if (-not $cf) {
    $cf = Get-Item "C:\Program Files (x86)\cloudflared\cloudflared.exe", "C:\Program Files\cloudflared\cloudflared.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
}

if (-not $cf) {
    Write-Error "cloudflared not found. Install via: winget install Cloudflare.cloudflared"
    exit 1
}

Write-Host "Starting Cloudflare Tunnel -> http://127.0.0.1:8000 ..." -ForegroundColor White
Write-Host "Copy the https://*.trycloudflare.com URL below and paste it into CARBON -> Engine & Cookies -> Engine API Endpoint" -ForegroundColor Gray
& $cf.FullName tunnel --protocol http2 --edge-ip-version 4 --url http://127.0.0.1:8000
