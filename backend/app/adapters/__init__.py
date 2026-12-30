import sys
from pathlib import Path

# Add backend directory to path if needed
backend_dir = Path(__file__).resolve().parent.parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from adapters import (
    PlatformAdapter,
    YouTubeAdapter,
    RedditAdapter,
    InstagramAdapter,
    XAdapter,
    AjioAdapter,
    get_adapter,
    register_adapter,
)

__all__ = [
    "PlatformAdapter",
    "YouTubeAdapter",
    "RedditAdapter",
    "InstagramAdapter",
    "XAdapter",
    "AjioAdapter",
    "get_adapter",
    "register_adapter",
]
