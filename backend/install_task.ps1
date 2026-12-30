   = "DeadInternetDetectorMonitor"
 = "C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\backend\monitor_backend.ps1"

# Action: run PowerShell hidden, bypass execution policy, execute the monitor script
 = New-ScheduledTaskAction 
            -Execute "powershell.exe" 
            -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File """

# Trigger 1 – at logon (runs once)
 = New-ScheduledTaskTrigger -AtLogOn

# Trigger 2 – one-minute after logon, then repeat every 5?minutes for 30?days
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
