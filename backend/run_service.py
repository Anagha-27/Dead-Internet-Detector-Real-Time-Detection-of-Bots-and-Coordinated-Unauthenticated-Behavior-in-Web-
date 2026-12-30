import os
import sys
from pathlib import Path
import uvicorn

if __name__ == "__main__":
    # Ensure current working directory is the backend directory
    backend_dir = Path(__file__).resolve().parent
    os.chdir(backend_dir)
    sys.path.insert(0, str(backend_dir))

    # Protect against headless/pythonw/non-interactive execution (prevents bad file descriptor or NoneType stdout crashes)
    log_dir = backend_dir / "data"
    log_dir.mkdir(parents=True, exist_ok=True)
    service_log_path = log_dir / "service_output.log"

    try:
        is_interactive = sys.stdout is not None and hasattr(sys.stdout, "isatty") and sys.stdout.isatty()
    except Exception:
        is_interactive = False

    if not is_interactive:
        log_file = open(service_log_path, "a", encoding="utf-8", buffering=1)
        sys.stdout = log_file
        sys.stderr = log_file
    
    # Run FastAPI service bound to localhost only (no network exposure)
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info"
    )
