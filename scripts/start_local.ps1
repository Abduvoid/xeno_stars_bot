# STARLY on a laptop: starts the HTTPS tunnel, backend, local worker, Mini App and bot, each in its own window.
# Usage (from the project root):  powershell -ExecutionPolicy Bypass -File scripts\start_local.ps1
# Close the windows to stop. The tunnel URL changes on every start; this script writes it into .env.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
$cf = Join-Path $root "tools\cloudflared.exe"
foreach ($f in @($py, $cf, (Join-Path $root ".env"))) { if (-not (Test-Path $f)) { throw "Missing: $f" } }

# 1) tunnel -> read its public URL from the log
$log = Join-Path $env:TEMP "starly-tunnel.log"
if (Test-Path $log) { Remove-Item $log -Force -Confirm:$false }
Start-Process -FilePath $cf -ArgumentList "tunnel","--no-autoupdate","--url","http://localhost:3000","--logfile",$log -WindowStyle Minimized
$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
  Start-Sleep -Seconds 1
  if (Test-Path $log) { $m = Select-String -Path $log -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1; if ($m) { $url = $m.Matches[0].Value } }
}
if (-not $url) { throw "Tunnel did not start (see $log)" }
Write-Host "Web App URL: $url"

# 2) store it in .env (backend CORS/CSRF + bot menu button read it)
$envPath = Join-Path $root ".env"
$lines = Get-Content $envPath -Encoding UTF8 | ForEach-Object { if ($_ -match "^WEBAPP_URL=") { "WEBAPP_URL=$url" } else { $_ } }
[System.IO.File]::WriteAllLines($envPath, $lines, (New-Object System.Text.UTF8Encoding $false))

# 3) services
Start-Process -FilePath $py -ArgumentList "manage.py","migrate" -WorkingDirectory (Join-Path $root "backend") -Wait -NoNewWindow
Start-Process -FilePath $py -ArgumentList "manage.py","runserver","127.0.0.1:8000","--noreload" -WorkingDirectory (Join-Path $root "backend")
Start-Process -FilePath $py -ArgumentList "manage.py","run_local_worker" -WorkingDirectory (Join-Path $root "backend")
Start-Process -FilePath "node" -ArgumentList "node_modules\next\dist\bin\next","start","-p","3000" -WorkingDirectory (Join-Path $root "frontend")
Start-Sleep -Seconds 5
Start-Process -FilePath $py -ArgumentList "-m","bot.main" -WorkingDirectory $root
$sms = (Get-Content $envPath -Encoding UTF8 | Where-Object { $_ -match "^SMS_WEBHOOK_SECRET=" }) -replace "^SMS_WEBHOOK_SECRET=", ""
if ($sms) { Write-Host "SMS forwarder URL (put it in the phone app): $url/api/payments/sms/$sms/" }
Write-Host "XENO STARS BOT is running. Keep this laptop on. Open Telegram -> @xeno_stars_bot -> /start"
