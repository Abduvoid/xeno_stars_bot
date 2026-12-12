# Stops RMR STARS (the watchdog first, so it does not start things again). Start again: scripts\autostart.ps1
# or just sign in to Windows again.
try { Stop-ScheduledTask -TaskName "XenoStars" -ErrorAction Stop } catch {}
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match 'autostart\.ps1' } |
  ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop } catch {} }
Get-CimInstance Win32_Process | Where-Object {
  $_.CommandLine -and ($_.CommandLine -match 'manage\.py.+(runserver|run_local_worker|run_cardxabar)|-m bot\.main|next\\dist\\bin\\next|cloudflared\.exe.+--url')
} | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop } catch {} }
Write-Host "RMR STARS stopped."
