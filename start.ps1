# Launch Carbon Media Engine (FastAPI :8000) and Pure-Black Frontend (Next.js :3000)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting Carbon Media Engine on http://127.0.0.1:8000 ..." -ForegroundColor White
$engineProc = Start-Process -FilePath "$root\engine\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory "$root\engine" `
    -PassThru

Write-Host "Starting Next.js Black UI on http://localhost:3000 ..." -ForegroundColor White
$frontendProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory "$root\frontend" `
    -PassThru

Write-Host "Both services started (Engine PID: $($engineProc.Id), Frontend PID: $($frontendProc.Id))." -ForegroundColor Gray
Write-Host "Open http://localhost:3000 in your browser. Press Enter to stop both." -ForegroundColor Gray
Read-Host | Out-Null

Stop-Process -Id $engineProc.Id -ErrorAction SilentlyContinue
Stop-Process -Id $frontendProc.Id -ErrorAction SilentlyContinue
