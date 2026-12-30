# Dead Internet Detector — Startup & Operation Guide

This document describes how Dead Internet Detector automatically launches upon Windows login, how to check its status, how to troubleshoot, and how to reload the Chrome extension.

---

## 1. What Happens at Windows Login

When you turn on your PC and log in to Windows:
1. **Task Scheduler & Startup Shortcut:**
   - Windows Task Scheduler task `DeadInternetDetector` triggers after a **20-second delay** (to allow network connections and OneDrive sync to settle).
   - A secondary shortcut in `shell:startup` (`DeadInternetDetector.lnk`) acts as an immediate safety net.
2. **Terminal Window:**
   - A terminal window titled **`Dead Internet Detector - Backend`** appears automatically.
   - It runs using the dedicated Python virtual environment at `backend\.venv\Scripts\python.exe`.
   - Port `8000` is bound immediately, responding to health requests within 1–2 seconds.
3. **Background Model Loading:**
   - In the first few seconds, `/api/v1/health` reports `{"status": "ok", "models_ready": false}` while heavy machine learning models (Stage 2 Binoculars dual LM, Stage 3 SBERT) load in a daemon background thread.
   - During this brief window, inspection requests are answered immediately via heuristic rules.
   - Once models finish loading, `/api/v1/health` flips to `{"models_ready": true}`.
4. **Chrome Extension Activation:**
   - When you browse YouTube, Reddit, X (Twitter), Instagram, or Flipkart, the content scripts batch comments/reviews and query `http://127.0.0.1:8000/api/v1/inspect/batch`.
   - Real badges (**HUMAN**, **AI SYNTHETIC**, **SUSPICIOUS**, **LIKELY FAKE**) and summary banners appear automatically without manual actions.

---

## 2. Where Logs Are Located

- **Backend Startup & Restart Loop Log:**
  `logs\backend.log` (in the project root)
- **FastAPI / Uvicorn Service Output Log:**
  `backend\data\service_output.log`
- **Database (SQLite):**
  `backend\data\dead_internet.db`

---

## 3. How to Check Status

### Quick Health Check via PowerShell:
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" | ConvertTo-Json
```
Expected output:
```json
{
  "status": "ok",
  "models_ready": true,
  "version": "0.2.0",
  "database": "sql_active, mongodb_connected"
}
```

### Check Intelligence Dashboard:
Open your browser to:
[http://localhost:8000/dashboard](http://localhost:8000/dashboard)
The header includes a real-time status pill indicating whether the backend is online and models are loaded.

### Check Task Scheduler:
```cmd
schtasks /query /tn DeadInternetDetector /v /fo list
```

---

## 4. How to Uninstall or Re-install Auto-Start

- **To Uninstall:** Double-click `uninstall_auto_start.bat` (removes the scheduled task and the startup shortcut).
- **To Re-install:** Double-click `install_auto_start.bat` (registers the scheduled task and updates the startup shortcut).

---

## 5. How to Reload the Chrome Extension

1. Open Google Chrome and navigate to `chrome://extensions`.
2. Ensure **Developer mode** (top-right toggle) is enabled.
3. Find **Dead Internet Detector** and click the **🔄 Reload** (circular arrow) icon.
4. If installing fresh, click **Load unpacked** and select the `extension` folder:
   `C:\Users\Anagha bv\OneDrive\Documents\Dead internet Detector\extension`

---

## 6. What to Do if Badges Say "Backend Offline" or "Starting Engine..."

- **"Starting engine..." badge:** The backend has started and is currently loading the dual language models. Wait 5–15 seconds; badges automatically re-scan and populate real results without refreshing the page.
- **"Backend offline" badge:**
  1. Check if the terminal window titled `Dead Internet Detector - Backend` is open.
  2. If closed, run `start_service.bat` in the project root.
  3. Ensure no third-party firewall or VPN is blocking connections to `127.0.0.1:8000`.
