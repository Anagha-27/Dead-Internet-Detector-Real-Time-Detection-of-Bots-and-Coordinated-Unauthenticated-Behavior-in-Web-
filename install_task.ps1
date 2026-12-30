# install_task.ps1 — Registers the DeadInternetDetector Task Scheduler task.
# Task: runs start_service.bat at logon, 20 s delay, visible terminal, restarts on failure.

$ProjectRoot = $PSScriptRoot
$BatPath     = Join-Path $ProjectRoot "start_service.bat"
$TaskName    = "DeadInternetDetector"

Write-Host "[DID] Project root : $ProjectRoot"
Write-Host "[DID] Bat file     : $BatPath"

if (-not (Test-Path $BatPath)) {
    Write-Host "[DID] ERROR: start_service.bat not found at $BatPath" -ForegroundColor Red
    exit 1
}

# Remove old task if it exists
& schtasks.exe /delete /tn $TaskName /f 2>$null | Out-Null

$currentUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name

$xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Dead Internet Detector — starts backend at login</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>$currentUser</UserId>
      <Delay>PT20S</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$currentUser</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure>
      <Interval>PT1M</Interval>
      <Count>5</Count>
    </RestartOnFailure>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>cmd.exe</Command>
      <Arguments>/c "$BatPath"</Arguments>
      <WorkingDirectory>$ProjectRoot</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@

$xmlPath = Join-Path $env:TEMP "did_task.xml"
[System.IO.File]::WriteAllText($xmlPath, $xml, [System.Text.Encoding]::Unicode)
& schtasks.exe /create /tn $TaskName /xml $xmlPath /f | Out-Null
Remove-Item $xmlPath -Force -ErrorAction SilentlyContinue

Write-Host "[DID] Verifying task registration..."
& schtasks.exe /query /tn $TaskName /fo list /v | Select-String -Pattern "Task Name|Status|Next Run|Run As User|Trigger|Task To Run"
Write-Host "[DID] Done. Task '$TaskName' is ready." -ForegroundColor Green
