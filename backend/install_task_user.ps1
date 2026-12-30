$taskName   = "DeadInternetDetectorMonitor"
$scriptPath = "C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\backend\monitor_backend.ps1"

# Action: launch the monitor script hidden, bypass execution policy
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`""

# Trigger – when you log on (runs under your account)
$triggerLogOn = New-ScheduledTaskTrigger -AtLogOn

# Trigger – start 1 minute after log-on and repeat every 5 minutes (30-day duration)
$triggerRepeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
                    -RepetitionInterval (New-TimeSpan -Minutes 5) `
                    -RepetitionDuration (New-TimeSpan -Days 30)

# Register (or replace) the task under your user account – **Limited** run level (no admin needed)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($triggerLogOn,$triggerRepeat) `
    -Description "Monitor and auto-start Dead Internet Detector backend" -RunLevel Limited -Force

Write-Host "? Scheduled task '$taskName' created/updated successfully."
