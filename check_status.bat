@echo off
setlocal
echo =========================================================
echo Dead Internet Detector - Background Service Status Check
echo =========================================================

"%~dp0backend\.venv\Scripts\python.exe" "%~dp0backend\check_status.py"

echo =========================================================
pause
