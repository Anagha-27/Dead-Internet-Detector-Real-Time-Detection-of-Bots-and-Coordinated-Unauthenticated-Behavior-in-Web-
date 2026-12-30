@echo off
cd /d "%~dp0backend"
echo === Dead Internet Detector Debug Capture === > "%~dp0backend\data\service_output.log"
echo Started: %date% %time% >> "%~dp0backend\data\service_output.log"
echo. >> "%~dp0backend\data\service_output.log"
"%~dp0backend\.venv\Scripts\python.exe" "%~dp0backend\run_service.py" >> "%~dp0backend\data\service_output.log" 2>&1
echo. >> "%~dp0backend\data\service_output.log"
echo === Process exited with code %ERRORLEVEL% === >> "%~dp0backend\data\service_output.log"
