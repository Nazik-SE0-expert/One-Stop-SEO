# Starts the One-Stop SEO database (PostgreSQL, when installed), backend (port 8000) and frontend (port 3000).
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pg = if ($env:ONESTOP_PGSQL) { $env:ONESTOP_PGSQL } else { Join-Path $env:USERPROFILE "pgsql" }
$pgdata = if ($env:ONESTOP_PGDATA) { $env:ONESTOP_PGDATA } else { Join-Path $env:USERPROFILE "pgdata" }
$usesPg = Select-String -Path "$root\backend\.env" -Pattern '^DATABASE_URL=postgresql' -Quiet -ErrorAction SilentlyContinue
if ($usesPg -and (Test-Path "$pg\bin\pg_ctl.exe")) {
    & "$pg\bin\pg_ctl.exe" -D $pgdata status *> $null
    if ($LASTEXITCODE -ne 0) {
        # pg_ctl must not inherit this console's output handles, or the window would wait for the server to stop.
        Start-Process "$pg\bin\pg_ctl.exe" -ArgumentList '-D', "`"$pgdata`"", '-l', "`"$pgdata\server.log`"", 'start' -WindowStyle Hidden
        Start-Sleep -Seconds 4
    }
}
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"
Start-Sleep -Seconds 6
Start-Process "http://localhost:3000"
