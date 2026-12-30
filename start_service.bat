@echo off
setlocal EnableDelayedExpansion

REM ============================================================
REM  Dead Internet Detector - Backend Launcher
REM  Runs at logon via Task Scheduler.
REM  - Uses backend\.venv\Scripts\python.exe if present
REM  - Checks if port 8000 is already serving /api/v1/health
REM  - Auto-restarts on crash (loop with 5 s delay)
REM  - Writes logs to logs\backend.log
REM  - Optionally opens dashboard if AUTO_OPEN_DASHBOARD=true in .env
REM ============================================================

cd /d "%~dp0"
title Dead Internet Detector - Backend

REM ── Logging setup ────────────────────────────────────────────
if not exist logs mkdir logs
set "LOGFILE=%~dp0logs\backend.log"
echo. >> "%LOGFILE%"
echo ======================================================== >> "%LOGFILE%"
echo [%DATE% %TIME%] start_service.bat started >> "%LOGFILE%"

REM ── Pick Python ──────────────────────────────────────────────
set "VENV_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if exist "%VENV_PYTHON%" (
    set "PYTHON=%VENV_PYTHON%"
    echo [%TIME%] Using venv python: %VENV_PYTHON% >> "%LOGFILE%"
) else (
    set "PYTHON=python"
    echo [%TIME%] venv not found, using system python >> "%LOGFILE%"
)

REM ── Check if already running ─────────────────────────────────
curl -sf --max-time 2 "http://127.0.0.1:8000/api/v1/health" >nul 2>&1
if !errorlevel! == 0 (
    echo [%TIME%] Backend already running on port 8000 — skipping start. >> "%LOGFILE%"
    echo [DID] Backend already running on port 8000.
    exit /b 0
)

REM ── Load .env to check AUTO_OPEN_DASHBOARD ───────────────────
set "AUTO_OPEN_DASHBOARD=false"
if exist "%~dp0.env" (
    for /f "usebackq tokens=1,* delims==" %%A in ("%~dp0.env") do (
        if /i "%%A"=="AUTO_OPEN_DASHBOARD" set "AUTO_OPEN_DASHBOARD=%%B"
    )
)

echo [%TIME%] Starting backend loop... >> "%LOGFILE%"
echo ========================================================
echo   Dead Internet Detector - Backend Service
echo   Port: 8000  ^|  Dashboard: http://localhost:8000/dashboard
echo ========================================================

:LOOP
    echo [%TIME%] Launching: "%PYTHON%" backend\run_service.py >> "%LOGFILE%"
    echo [DID] [%TIME%] Starting backend process...

    "%PYTHON%" backend\run_service.py
    set "EXIT_CODE=!errorlevel!"

    echo. >> "%LOGFILE%"
    echo [%TIME%] Backend exited with code !EXIT_CODE! >> "%LOGFILE%"
    echo [DID] Backend process exited (code !EXIT_CODE!). Restarting in 5 seconds...

    REM Optional: open dashboard on first successful start
    if /i "!AUTO_OPEN_DASHBOARD!"=="true" (
        curl -sf --max-time 3 "http://127.0.0.1:8000/api/v1/health" >nul 2>&1
        if !errorlevel! == 0 (
            start "" "http://localhost:8000/dashboard"
            set "AUTO_OPEN_DASHBOARD=done"
        )
    )

    timeout /t 5 /nobreak >nul
    goto LOOP
