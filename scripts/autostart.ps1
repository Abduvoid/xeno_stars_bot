# RMR STARS on a laptop, unattended: started at Windows logon by the "XenoStars" scheduled task
# (scripts\install_autostart.ps1). Starts the tunnel, backend, worker, Mini App and bot with no windows, then
# watches them: anything that stops is started again. A new tunnel URL is written to .env, the backend and bot
# are restarted to pick it up, and the admin gets the new Mini App and SMS-forwarder addresses in Telegram.
# Logs: starly\logs\.  Stop everything: scripts\stop_local.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$py = Join-Path $root ".venv\Scripts\python.exe"
$cf = Join-Path $root "tools\cloudflared.exe"
$envPath = Join-Path $root ".env"
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logs | Out-Null
$mainLog = Join-Path $logs "autostart.log"

function Write-Log($text) {
  $line = "{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $text
  Add-Content -Path $mainLog -Value $line -Encoding UTF8
}

# one copy only
$mutex = New-Object System.Threading.Mutex($false, "Local\XenoStarsAutostart")
if (-not $mutex.WaitOne(0)) { exit 0 }

function Get-EnvValue($name) {
  $line = Get-Content $envPath -Encoding UTF8 | Where-Object { $_ -match "^$name=" } | Select-Object -First 1
  if ($line) { return ($line -replace "^$name=", "").Trim().Trim('"') }
  return ""
}

function Set-EnvValue($name, $value) {
  $lines = Get-Content $envPath -Encoding UTF8 | ForEach-Object { if ($_ -match "^$name=") { "$name=$value" } else { $_ } }
  [System.IO.File]::WriteAllLines($envPath, $lines, (New-Object System.Text.UTF8Encoding $false))
}

function Send-Admin($html) {
  try {
    $token = Get-EnvValue "BOT_TOKEN"; $admin = Get-EnvValue "ADMIN_TELEGRAM_ID"
    if (-not $token -or -not $admin) { return }
    $body = @{ chat_id = $admin; text = $html; parse_mode = "HTML"; disable_web_page_preview = $true } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "https://api.telegram.org/bot$token/sendMessage" -TimeoutSec 20 `
      -ContentType "application/json; charset=utf-8" -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) | Out-Null
  } catch { Write-Log "telegram notify failed: $($_.Exception.Message)" }
}

function Stop-Tree($proc) {
  if ($proc -and -not $proc.HasExited) { & taskkill.exe /PID $proc.Id /T /F 2>$null | Out-Null }
}

# leftovers of an earlier run (only this project's programs)
Get-CimInstance Win32_Process | Where-Object {
  $_.CommandLine -and ($_.CommandLine -match 'manage\.py.+(runserver|run_local_worker|run_cardxabar)|-m bot\.main|next\\dist\\bin\\next|cloudflared\.exe.+trycloudflare|cloudflared\.exe.+--url')
} | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop } catch {} }

# wait for the internet (after boot Wi-Fi can take a while)
Write-Log "waiting for internet"
for ($i = 0; $i -lt 180; $i++) {
  try { [System.Net.Dns]::GetHostAddresses("api.telegram.org") | Out-Null; break } catch { Start-Sleep -Seconds 5 }
}

$svc = @{}
$specs = [ordered]@{
  backend = @{ file = $py; args = @("manage.py", "runserver", "127.0.0.1:8000", "--noreload"); dir = $backend }
  worker  = @{ file = $py; args = @("manage.py", "run_local_worker"); dir = $backend }
  web     = @{ file = "node.exe"; args = @("node_modules\next\dist\bin\next", "start", "-p", "3000"); dir = $frontend }
  bot     = @{ file = $py; args = @("-m", "bot.main"); dir = $root }
}

if (Test-Path (Join-Path $root "secrets\cardxabar.session")) {
  # card notifications from @CardXabarBot (sign in once: manage.py run_cardxabar --login)
  $specs["cardxabar"] = @{ file = $py; args = @("manage.py", "run_cardxabar"); dir = $backend }
}

$started = @{}; $quickFails = @{}; $notBefore = @{}
function Start-Svc($name) {
  $s = $specs[$name]
  $started[$name] = Get-Date
  $svc[$name] = Start-Process -FilePath $s.file -ArgumentList $s.args -WorkingDirectory $s.dir -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $logs "$name.out.log") -RedirectStandardError (Join-Path $logs "$name.err.log")
  Write-Log "started $name (pid $($svc[$name].Id))"
}

$script:tunnel = $null
$script:url = ""
function Start-Tunnel {
  $tlog = Join-Path $logs "tunnel.log"
  # the old cloudflared can hold the file for a moment after taskkill; reading a stale log would give the dead URL
  for ($i = 0; $i -lt 15 -and (Test-Path $tlog); $i++) {
    try { Remove-Item $tlog -Force -Confirm:$false -ErrorAction Stop } catch { Start-Sleep -Seconds 1 }
  }
  if (Test-Path $tlog) { Write-Log "tunnel.log is locked, will retry"; return $false }
  $script:tunnel = Start-Process -FilePath $cf -WindowStyle Hidden -PassThru `
    -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://localhost:3000", "--logfile", "`"$tlog`""
  for ($i = 0; $i -lt 90; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $tlog) {
      $m = Select-String -Path $tlog -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1
      if ($m) { $script:url = $m.Matches[0].Value; break }
    }
  }
  if (-not $script:url) { Write-Log "tunnel gave no URL"; Stop-Tree $script:tunnel; return $false }
  Set-EnvValue "WEBAPP_URL" $script:url
  Write-Log "tunnel up: $($script:url)"
  return $true
}

function Send-Addresses {
  $sms = Get-EnvValue "SMS_WEBHOOK_SECRET"
  $text = "<b>RMR STARS ishga tushdi</b>`n`nMini App: $($script:url)"
  if ($sms) { $text += "`n`n<b>MacroDroid uchun yangi manzil</b> (eskisini shu bilan almashtiring):`n<code>$($script:url)/api/payments/sms/$sms/</code>" }
  Send-Admin $text
}

while (-not (Start-Tunnel)) { Start-Sleep -Seconds 30; $script:url = "" }
Start-Process -FilePath $py -ArgumentList "manage.py", "migrate", "--noinput" -WorkingDirectory $backend -WindowStyle Hidden -Wait `
  -RedirectStandardOutput (Join-Path $logs "migrate.out.log") -RedirectStandardError (Join-Path $logs "migrate.err.log")
foreach ($n in $specs.Keys) { Start-Svc $n; if ($n -eq "web") { Start-Sleep -Seconds 5 } }
Send-Addresses

# watchdog
$tunnelFails = 0
$tick = 0
while ($true) {
  Start-Sleep -Seconds 20
  $tick++
  try {
  foreach ($n in @($specs.Keys)) {
    if (-not $svc[$n].HasExited) { continue }
    if (-not $notBefore[$n]) {
      # a program that dies right after start (e.g. no internet) is retried slower and slower, up to every 5 min
      if (((Get-Date) - $started[$n]).TotalSeconds -lt 90) { $quickFails[$n] = [int]$quickFails[$n] + 1 } else { $quickFails[$n] = 0 }
      $wait = [Math]::Min(300, 20 * [Math]::Pow(2, [Math]::Max(0, $quickFails[$n] - 2)))
      $notBefore[$n] = (Get-Date).AddSeconds($wait - 20)
      Write-Log "$n stopped (exit $($svc[$n].ExitCode)), restarting in ~$([int]$wait)s"
    }
    if ((Get-Date) -ge $notBefore[$n]) { $notBefore[$n] = $null; Start-Svc $n }
  }
  # every ~2 min make sure the public address still answers (quick tunnels sometimes die quietly)
  $tunnelDown = $script:tunnel.HasExited
  # Cloudflare has dropped this quick tunnel (typically after sleep or a network break): it never comes back
  if (-not $tunnelDown -and (Get-Content (Join-Path $logs "tunnel.log") -Tail 4 -ErrorAction SilentlyContinue | Select-String -SimpleMatch "Tunnel not found")) {
    $tunnelDown = $true
  }
  if (-not $tunnelDown -and $tick % 6 -eq 0) {
    try {
      Invoke-WebRequest "$($script:url)/api/public/settings/" -UseBasicParsing -TimeoutSec 20 | Out-Null
      $tunnelFails = 0
    } catch {
      $online = $true
      try { [System.Net.Dns]::GetHostAddresses("api.telegram.org") | Out-Null } catch { $online = $false }
      if ($online) { $tunnelFails++ } # no internet at all: nothing a new tunnel would fix
      if ($tunnelFails -ge 3) { $tunnelDown = $true }
    }
  }
  if ($tunnelDown) {
    Write-Log "tunnel down, starting a new one"
    Stop-Tree $script:tunnel
    $script:url = ""
    if (Start-Tunnel) {
      $tunnelFails = 0
      foreach ($n in @("backend", "bot")) { Stop-Tree $svc[$n]; Start-Svc $n }  # they read WEBAPP_URL at start
      Send-Addresses
    }
  }
  } catch { Write-Log "watchdog error (continuing): $($_.Exception.Message)" }
}
