import os
from pathlib import Path
from pydantic import BaseModel

try:
    from dotenv import load_dotenv
    # Load .env from backend directory or project root if present
    backend_dir = Path(__file__).resolve().parent.parent.parent
    load_dotenv(backend_dir / ".env")
    load_dotenv(backend_dir.parent / ".env")
except ImportError:
    pass

class Settings(BaseModel):
    PROJECT_NAME: str = "Dead Internet Detector Backend"
    API_V1_STR: str = "/v1"
    PORT: int = int(os.getenv("PORT", "8000"))
    HOST: str = os.getenv("HOST", "0.0.0.0")
    API_KEY: str = os.getenv("DID_API_KEY") or os.getenv("API_KEY") or "did_dev_key_secret"
    DATA_DIR: str = os.getenv("DATA_DIR") or str(backend_dir / "data")
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "https://*.onrender.com",
        "https://*.up.railway.app",
        "https://*.fly.dev",
        "*"
    ]

settings = Settings()


