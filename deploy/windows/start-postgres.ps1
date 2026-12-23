# Starts the local PostgreSQL used by One-Stop SEO if it is not running, then waits until it accepts connections.
# Safe to run any number of times. Used by start.ps1 and (optionally) at Windows sign-in, see install-autostart.ps1.
# PostgreSQL here is a per-user install (no Windows service, no administrator rights needed).
param([int]$WaitSeconds = 180)
$pg = if ($env:ONESTOP_PGSQL) { $env:ONESTOP_PGSQL } else { Join-Path $env:USERPROFILE "pgsql" }
$pgdata = if ($env:ONESTOP_PGDATA) { $env:ONESTOP_PGDATA } else { Join-Path $env:USERPROFILE "pgdata" }
$log = Join-Path $pgdata "autostart.log"
function Write-Log($m) { $line = "$(Get-Date -Format s) $m"; Write-Host $line; Add-Content -Path $log -Value $line -ErrorAction SilentlyContinue }

if (-not (Test-Path "$pg\bin\pg_ctl.exe")) { Write-Log "PostgreSQL not found at $pg - nothing to start."; exit 1 }
if (-not (Test-Path "$pgdata\PG_VERSION")) { Write-Log "No PostgreSQL data folder at $pgdata - nothing to start."; exit 1 }

& "$pg\bin\pg_ctl.exe" -D "$pgdata" status *> $null
if ($LASTEXITCODE -eq 0) { Write-Log "PostgreSQL is already running." }
else {
    Write-Log "Starting PostgreSQL ($pgdata) ..."
    # pg_ctl must not inherit this console's output handles, or the window would wait for the server to stop.
    Start-Process "$pg\bin\pg_ctl.exe" -ArgumentList '-D', "`"$pgdata`"", '-l', "`"$pgdata\server.log`"", 'start' -WindowStyle Hidden
}
# After an unclean shutdown (e.g. Windows restarted) PostgreSQL replays its log first: this can take a minute.
$deadline = (Get-Date).AddSeconds($WaitSeconds)
while ((Get-Date) -lt $deadline) {
    & "$pg\bin\pg_isready.exe" -h localhost -q
    if ($LASTEXITCODE -eq 0) { Write-Log "PostgreSQL is accepting connections."; exit 0 }
    Start-Sleep -Seconds 2
}
Write-Log "PostgreSQL did not become ready within $WaitSeconds s. See $pgdata\server.log"
exit 2
