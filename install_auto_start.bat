@echo off
setlocal

REM ============================================================
REM  Dead Internet Detector — Install Auto-Start
REM  Registers the Task Scheduler task AND updates the
REM  Startup folder shortcut (dual safety net).
REM  No admin required when running as current user (interactive logon).
REM ============================================================

cd /d "%~dp0"
echo ============================================================
echo  Dead Internet Detector — Install Auto-Start
echo ============================================================
echo.

REM ── 1. Register Task Scheduler task via PowerShell ───────────
echo [1/2] Registering Windows Task Scheduler task...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_task.ps1"
if %errorlevel% neq 0 (
    echo [WARN] Task Scheduler registration returned a non-zero exit code.
    echo        Will still try the Startup shortcut fallback.
) else (
    echo [OK] Task Scheduler task registered.
)

echo.

REM ── 2. Update shell:startup shortcut ─────────────────────────
echo [2/2] Updating Startup folder shortcut...
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LNK=%STARTUP%\DeadInternetDetector.lnk"
set "BAT=%~dp0start_service.bat"

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
  "$wsh = New-Object -ComObject WScript.Shell; ^
   $lnk = $wsh.CreateShortcut('%LNK%'); ^
   $lnk.TargetPath = '%BAT%'; ^
   $lnk.WorkingDirectory = '%~dp0'.TrimEnd('\'); ^
   $lnk.WindowStyle = 1; ^
   $lnk.Description = 'Dead Internet Detector backend'; ^
   $lnk.Save()"

if %errorlevel% == 0 (
    echo [OK] Startup shortcut created: %LNK%
) else (
    echo [WARN] Could not create startup shortcut.
)

echo.
echo ============================================================
echo  Auto-start installed.  What happens at next login:
echo   1. Task Scheduler fires start_service.bat after 20 s
echo      (or Startup shortcut as backup).
echo   2. A terminal window "Dead Internet Detector - Backend"
echo      opens and starts the backend.
echo   3. Chrome extension badges show real results once
echo      http://127.0.0.1:8000/api/v1/health returns ok.
echo ============================================================
echo.
echo To run the task right now (test without rebooting):
echo   schtasks /run /tn DeadInternetDetector
echo.
pause
