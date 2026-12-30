@echo off
setlocal

REM ============================================================
REM  Dead Internet Detector — Uninstall Auto-Start
REM ============================================================

echo Removing Task Scheduler task "DeadInternetDetector"...
schtasks /delete /tn "DeadInternetDetector" /f 2>nul
if %errorlevel% == 0 (
    echo [OK] Task removed.
) else (
    echo [INFO] Task was not registered (nothing to remove).
)

echo Removing Startup shortcut...
set "LNK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\DeadInternetDetector.lnk"
if exist "%LNK%" (
    del /f "%LNK%"
    echo [OK] Shortcut removed.
) else (
    echo [INFO] Shortcut not found (nothing to remove).
)

echo.
echo Auto-start uninstalled. The backend will no longer start at login.
pause
