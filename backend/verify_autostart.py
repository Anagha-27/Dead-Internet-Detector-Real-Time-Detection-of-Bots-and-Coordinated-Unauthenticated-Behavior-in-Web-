import os
import sys
from pathlib import Path

def main():
    startup_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    shortcut_path = startup_dir / "DeadInternetDetector.lnk"

    print("=== Auto-Start Verification ===")
    print(f"Checking Windows Startup Folder: {startup_dir}")
    print(f"Target Shortcut: {shortcut_path}")
    
    if shortcut_path.exists():
        print(f"[FOUND] Shortcut exists! Size: {shortcut_path.stat().st_size} bytes")
        print("[STATUS] Auto-start is ACTIVE. Service will start on every Windows boot/logon.")
    else:
        print("[NOT FOUND] Shortcut does not exist in Startup folder.")

if __name__ == "__main__":
    main()
