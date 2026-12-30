from typing import Dict, Any, Optional
from adapters.base import PlatformAdapter
from app.models.schemas import InspectRequest, Platform, ContentType

class InstagramAdapter(PlatformAdapter):
    platform_name: str = "instagram"

    def normalize(self, raw_data: Dict[str, Any]) -> InspectRequest:
        text = (
            raw_data.get("text")
            or raw_data.get("caption")
            or raw_data.get("comment")
            or ""
        )
        author = (
            raw_data.get("author_handle")
            or raw_data.get("username")
            or raw_data.get("user", {}).get("username") if isinstance(raw_data.get("user"), dict) else None
            or raw_data.get("author")
            or "anonymous"
        )
        item_id = str(raw_data.get("id") or raw_data.get("pk") or self.generate_id("ig", text, author))
        timestamp = raw_data.get("timestamp") or raw_data.get("created_time")
        post_url = raw_data.get("post_url") or raw_data.get("shortcode_url") or ""
        likes = raw_data.get("likes") or raw_data.get("like_count") or raw_data.get("helpful_count")

        extra = {
            "is_verified": raw_data.get("is_verified") or (raw_data.get("user", {}).get("is_verified") if isinstance(raw_data.get("user"), dict) else False),
            "media_type": raw_data.get("media_type", "comment"),
            **raw_data.get("extra", {})
        }

        return InspectRequest(
            id=item_id,
            platform=Platform.INSTAGRAM,
            content_type=ContentType.COMMENT,
            text=str(text).strip(),
            author_handle=str(author).lstrip("@").strip(),
            timestamp=str(timestamp) if timestamp else None,
            post_url=post_url,
            helpful_count=int(likes) if likes is not None and str(likes).isdigit() else None,
            followers=raw_data.get("followers"),
            following=raw_data.get("following"),
            extra=extra
        )
