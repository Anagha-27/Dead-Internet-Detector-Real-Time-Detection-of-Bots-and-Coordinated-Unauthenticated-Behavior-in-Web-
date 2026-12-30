   = "DeadInternetDetectorMonitor"
 = "C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\backend\monitor_backend.ps1"

# Action: launch the monitor script hidden, bypass execution policy
 = New-ScheduledTaskAction 
            -Execute "powershell.exe" 
            -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File """

# Trigger 1 – **at system startup** (runs for every boot, no user required)
 = New-ScheduledTaskTrigger -AtStartup

# Trigger 2 – start 1 minute after boot and repeat every 5?minutes (30-day duration)
 = New-ScheduledTaskTrigger 
                    -Once -At (Get-Date).AddMinutes(1) 
                    -RepetitionInterval (New-TimeSpan -Minutes 5) 
                    -RepetitionDuration (New-TimeSpan -Days 30)

# Register (or replace) the task
Register-ScheduledTask 
    -TaskName  
    -Action  
    -Trigger @(, ) 
    -Description "Monitor and auto-start Dead Internet Detector backend" 
    -RunLevel Highest 
    -Force

Write-Host "? Scheduled task '' created/updated successfully."
