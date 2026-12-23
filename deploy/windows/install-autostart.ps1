# Makes the local PostgreSQL start when you sign in to Windows, for the current user only.
# It adds one small file to your Startup folder (no Windows service, no administrator rights, nothing else changed).
# Remove it again with:  .\install-autostart.ps1 -Remove
param([switch]$Remove)
$startup = [Environment]::GetFolderPath('Startup')
$file = Join-Path $startup "OneStopSEO-PostgreSQL.cmd"
if ($Remove) { Remove-Item $file -ErrorAction SilentlyContinue; Write-Host "Removed $file"; exit 0 }
$script = Join-Path $PSScriptRoot "start-postgres.ps1"
Set-Content -Path $file -Encoding ascii -Value @(
  "@echo off",
  "rem One-Stop SEO: start the local PostgreSQL at sign-in. Remove with deploy\windows\install-autostart.ps1 -Remove",
  "start `"`" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
)
Write-Host "PostgreSQL will start at sign-in: $file"
