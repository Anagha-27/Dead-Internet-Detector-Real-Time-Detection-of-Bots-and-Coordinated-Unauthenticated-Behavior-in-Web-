$script = "C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\backend\monitor_backend.ps1"
$cmd = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File \"$script\""
# Create the Run registry entry for the current user
Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeadInternetDetector" -Value $cmd
Write-Host "✅ Autostart registry entry created. It will launch the monitor script on each login."
