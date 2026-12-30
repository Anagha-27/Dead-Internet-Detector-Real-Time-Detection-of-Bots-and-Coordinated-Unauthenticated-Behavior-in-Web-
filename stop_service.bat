@echo off
echo ===================================================
echo Stopping Dead Internet Detector Background Service
echo ===================================================

:: Find PID listening on port 8000 and kill it
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000" ^| findstr "LISTENING"') do (
    echo Terminating process PID %%a on port 8000...
    taskkill /F /PID %%a >nul 2>&1
)

echo.
echo Service stopped.
echo ===================================================
timeout /t 2 >nul
