from typing import Dict, Type
from adapters.base import PlatformAdapter
from adapters.youtube import YouTubeAdapter
from adapters.reddit import RedditAdapter
from adapters.instagram import InstagramAdapter
from adapters.x import XAdapter
from adapters.ajio import AjioAdapter
from app.models.schemas import Platform

# Registry mapping platform identifiers to Adapter classes
_ADAPTER_REGISTRY: Dict[str, Type[PlatformAdapter]] = {
    "youtube": YouTubeAdapter,
    "reddit": RedditAdapter,
    "instagram": InstagramAdapter,
    "x": XAdapter,
    "twitter": XAdapter,
    "ajio": AjioAdapter,
}

def register_adapter(platform_name: str, adapter_cls: Type[PlatformAdapter]) -> None:
    """Registers or overrides an adapter for a platform (e.g. tiktok, discord, flipkart)."""
    _ADAPTER_REGISTRY[platform_name.lower().strip()] = adapter_cls

def get_adapter(platform: str | Platform) -> PlatformAdapter:
    """
    Returns an instantiated PlatformAdapter for the given platform.
    Raises ValueError if platform is not supported.
    """
    plat_str = str(getattr(platform, "value", platform)).lower().strip()
    adapter_cls = _ADAPTER_REGISTRY.get(plat_str)
    if not adapter_cls:
        available = ", ".join(sorted(_ADAPTER_REGISTRY.keys()))
        raise ValueError(f"Unsupported platform '{plat_str}'. Available platforms: {available}")
    return adapter_cls()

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
