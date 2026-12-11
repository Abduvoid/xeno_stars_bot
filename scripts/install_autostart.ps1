# One-time setup: run XENO STARS at every Windows logon, and keep the laptop awake while it is plugged in.
#   powershell -ExecutionPolicy Bypass -File scripts\install_autostart.ps1
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "autostart.ps1"

$action = New-ScheduledTaskAction -Execute "powershell.exe" `
  -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$trigger.Delay = "PT20S"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "XenoStars" -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
  -Description "XENO STARS bot: tunnel, backend, worker, Mini App, bot + watchdog" -Force | Out-Null
Write-Host "Scheduled task 'XenoStars' registered (runs at logon)."

# Plugged in: never sleep or hibernate, and keep running with the lid closed. On battery Windows keeps its defaults.
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
Write-Host "Power: no sleep while plugged in, lid close does nothing while plugged in."
