# PowerShell script to (re)create the scheduled task for Dead Internet Detector

$taskName = "DeadInternetDetectorMonitor"
$scriptPath = "C:\\Users\\Anagha bv\\OneDrive\\Documents\\Dead internet Detector\\backend\\monitor_backend.ps1"

# Action: launch the monitor script hidden, bypass execution policy
$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`""

# Trigger at system startup (runs for every boot, no user required)
$triggerStart = New-ScheduledTaskTrigger -AtStartup

# Trigger that starts 1 minute after boot and repeats every 5 minutes (30‑day duration)
$triggerRepeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 30)

# Register (or replace) the task
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($triggerStart,$triggerRepeat) -Description "Monitor and auto‑start Dead Internet Detector backend" -RunLevel Highest -Force

Write-Host "✅ Scheduled task '$taskName' created/updated successfully."
