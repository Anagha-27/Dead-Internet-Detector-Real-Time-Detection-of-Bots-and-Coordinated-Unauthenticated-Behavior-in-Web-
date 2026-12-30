# =============================================================
# Dead Internet Detector – One‑click setup script
# -------------------------------------------------------------
# 1. Activate the Python virtual environment
# 2. Start the FastAPI backend (detached)
# 3. Add a Run‑registry entry so the backend starts on login
# -------------------------------------------------------------
# Run this script in a normal PowerShell window (not the sandbox).
# -------------------------------------------------------------

# ---- 1️⃣ Activate the venv ------------------------------------
$venv = "C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\backend\.venv\Scripts\Activate.ps1"
if (Test-Path $venv) {
    Write-Host "Activating virtual environment…"
    & $venv
} else {
    Write-Error "Virtual‑env activation script not found at $venv"
    exit 1
}

# ---- 2️⃣ Start the backend (detached) -----------------------
$backendDir = "C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\backend"
$scriptPath = Join-Path $backendDir "monitor_backend.ps1"
if (-not (Test-Path $scriptPath)) {
    Write-Error "monitor_backend.ps1 not found at $scriptPath"
    exit 1
}

# Start the backend (detached) with a hidden window
Write-Host "Starting backend (detached)…"
Start-Process -FilePath "powershell" -ArgumentList "-NoProfile","-ExecutionPolicy","Bypass","-WindowStyle","Hidden","-File",$scriptPath -WorkingDirectory $backendDir

# Small pause to let the process launch
Start-Sleep -Seconds 2

# ---- 3️⃣ Add Run‑registry entry -------------------------------
$runKeyPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$runValueName = "DeadInternetDetector"
$runCmd = "powershell -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`""
Set-ItemProperty -Path $runKeyPath -Name $runValueName -Value $runCmd -Force
Write-Host "Registry entry added: $runValueName -> $runCmd"

Write-Host "Setup complete. You can now test the service with:"
Write-Host "   Invoke-RestMethod -Uri http://127.0.0.1:8000/v1/ping -Method GET"
Write-Host "After you log out/in the backend will start automatically."
