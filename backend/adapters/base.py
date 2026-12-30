from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import hashlib
import uuid
from app.models.schemas import InspectRequest, Platform, ContentType

class PlatformAdapter(ABC):
    """
    Abstract base class for platform-specific adapters.
    Normalizes raw payload dictionaries or scrapers into the canonical InspectRequest.
    """
    platform_name: str = "generic"

    @abstractmethod
    def normalize(self, raw_data: Dict[str, Any]) -> InspectRequest:
        """Transforms raw platform payload into a normalized InspectRequest."""
        pass

    def validate(self, raw_data: Dict[str, Any]) -> bool:
        """Validates that minimum required content exists for inspection."""
        if not isinstance(raw_data, dict):
            return False
        # Must have some extractable text
        text = raw_data.get("text") or raw_data.get("body") or raw_data.get("review_text") or raw_data.get("review") or raw_data.get("comment")
        return bool(text and str(text).strip())

    @staticmethod
    def generate_id(prefix: str, content: str, salt: Optional[str] = None) -> str:
        """Generates a deterministic or stable unique ID based on payload content."""
        key = f"{prefix}:{content}:{salt or ''}"
        h = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
        return f"{prefix}_{h}"
