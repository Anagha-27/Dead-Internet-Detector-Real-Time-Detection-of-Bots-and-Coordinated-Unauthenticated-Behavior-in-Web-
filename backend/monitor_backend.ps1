# -------------------------------------------------
# monitor_backend.ps1 – starts the FastAPI backend
# -------------------------------------------------

# Resolve the folder that contains this script (the backend folder)
$projectDir = $PSScriptRoot

# Path to the Python interpreter inside the virtual‑env
$pythonExe    = Join-Path $projectDir ".venv\Scripts\python.exe"

# Path to the FastAPI entry script
$serviceScript = Join-Path $projectDir "run_service.py"

# -------------------------------------------------
# Helper: write a timestamped log line (optional)
# -------------------------------------------------
function Log-Info {
    param([string]$msg)
    Write-Host "[$(Get-Date -Format HH:mm:ss)] $msg"
}

# -------------------------------------------------
# If the backend is already running, do nothing.
# -------------------------------------------------
# -------------------------------------------------
$existing = Get-Process -Name python -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -eq $pythonExe -and $_.CommandLine -match [regex]::Escape($serviceScript) }

if ($existing) {
    Log-Info "Found existing backend (PID $($existing.Id)). Stopping to free port 8000..."
    try { $existing | Stop-Process -Force } catch { Log-Info "Failed to stop existing backend: $_" }
    Start-Sleep -Seconds 1
}


# -------------------------------------------------
# Start the backend **detached** so it survives this script.
# -------------------------------------------------
Log-Info "Starting backend..."

$startInfo = New-Object System.Diagnostics.ProcessStartInfo
$startInfo.FileName = $pythonExe
$startInfo.Arguments = "`"$serviceScript`""
$startInfo.WorkingDirectory = $projectDir
$startInfo.CreateNoWindow = $true          # no console window
$startInfo.UseShellExecute = $false
$startInfo.RedirectStandardOutput = $true
$startInfo.RedirectStandardError  = $true

$process = [System.Diagnostics.Process]::Start($startInfo)

# Give the process a moment to report any immediate startup error
Start-Sleep -Seconds 2

if ($process.HasExited) {
    Log-Info "Backend terminated early (exit code $($process.ExitCode))."
    $process.StandardError.ReadToEnd() | Write-Host
} else {
    Log-Info "Backend started with PID $($process.Id)."
}
