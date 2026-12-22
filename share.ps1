# Shares One-Stop SEO with other people.
#  - Same Wi-Fi: prints http://<this-pc-ip>:3000 (phones and laptops on your network).
#  - Any network: opens a free Cloudflare quick tunnel and prints a public https://....trycloudflare.com link.
# The link works while this PC is on and this window stays open. A new link is made each time you run it.
# Only the website (port 3000) is shared; the backend stays private on this PC (the site passes /api to it).
# Anyone with the link sees the login page and can create an account, so share it only with people you trust.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Test-Url($u) { try { (Invoke-WebRequest $u -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { $false } }

if (-not (Test-Url "http://127.0.0.1:8000/api/health")) {
  Write-Host "Starting the backend..."
  Start-Process "$root\backend\.venv\Scripts\python.exe" -ArgumentList '-m','uvicorn','app.main:app','--port','8000' -WorkingDirectory "$root\backend" -WindowStyle Minimized
}
if (-not (Test-Url "http://127.0.0.1:3000/login")) {
  if (-not (Test-Path "$root\frontend\.next\BUILD_ID")) {
    Write-Host "Building the website (first time only, about 2 minutes)..."
    Push-Location "$root\frontend"; npx next build; Pop-Location
  }
  Write-Host "Starting the website..."
  Start-Process cmd.exe -ArgumentList '/c','npx','next','start','-p','3000' -WorkingDirectory "$root\frontend" -WindowStyle Minimized
}
foreach ($i in 1..40) { if (Test-Url "http://127.0.0.1:3000/login") { break }; Start-Sleep 2 }

$ip = (Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
  Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254*" -and $_.PrefixOrigin -ne "WellKnown" } |
  Select-Object -First 1).IPAddress
Write-Host ""
Write-Host "Same Wi-Fi:   http://${ip}:3000" -ForegroundColor Green

$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { $cf = "$env:LOCALAPPDATA\Programs\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cf)) {
  Write-Host ""
  Write-Host "For a link that works on any network, install Cloudflare's free tunnel tool once:" -ForegroundColor Yellow
  Write-Host "  winget install --id Cloudflare.cloudflared -e"
  Write-Host "then run this script again."
  exit
}

$log = Join-Path $env:TEMP "onestop-tunnel.log"
Remove-Item $log -ErrorAction SilentlyContinue
$tunnel = Start-Process $cf -ArgumentList 'tunnel','--no-autoupdate','--url','http://127.0.0.1:3000' -RedirectStandardError $log -WindowStyle Hidden -PassThru
$url = $null
foreach ($i in 1..30) {
  Start-Sleep 2
  if (Test-Path $log) { $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1; if ($m) { $url = $m.Matches[0].Value; break } }
}
if (-not $url) { Write-Host "The tunnel did not start. Details: $log" -ForegroundColor Red; Stop-Process -Id $tunnel.Id -ErrorAction SilentlyContinue; exit 1 }
Write-Host "Any network:  $url" -ForegroundColor Green
Write-Host ""
Write-Host "Share the link above. Keep this window open; press Enter to stop sharing."
Set-Clipboard $url
[void](Read-Host)
Stop-Process -Id $tunnel.Id -ErrorAction SilentlyContinue
Write-Host "Sharing stopped."
