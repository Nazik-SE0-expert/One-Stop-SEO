# Starts the One-Stop SEO database (PostgreSQL, when installed), backend (port 8000) and frontend (port 3000).
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$usesPg = Select-String -Path "$root\backend\.env" -Pattern '^DATABASE_URL=postgresql' -Quiet -ErrorAction SilentlyContinue
if ($usesPg) {
    # starts PostgreSQL if needed and waits until it accepts connections (after a Windows restart it may need a
    # minute to recover); the backend also waits for the database itself and says clearly if it cannot reach it
    & "$root\deploy\windows\start-postgres.ps1"
    if ($LASTEXITCODE -ne 0) { Write-Host "PostgreSQL is not ready - the backend will keep waiting for it for 90 s." }
}
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"
Start-Sleep -Seconds 6
Start-Process "http://localhost:3000"
