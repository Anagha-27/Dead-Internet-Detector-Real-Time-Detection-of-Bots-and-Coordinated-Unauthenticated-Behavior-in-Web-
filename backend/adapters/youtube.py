from typing import Dict, Any, Optional
from adapters.base import PlatformAdapter
from app.models.schemas import InspectRequest, Platform, ContentType

class YouTubeAdapter(PlatformAdapter):
    platform_name: str = "youtube"

    def normalize(self, raw_data: Dict[str, Any]) -> InspectRequest:
        # Support YouTube Data API v3 snippet format or raw frontend payload
        snippet = raw_data.get("snippet", {})
        top_level = snippet.get("topLevelComment", {}).get("snippet", {}) if "topLevelComment" in snippet else snippet

        text = (
            raw_data.get("text")
            or top_level.get("textDisplay")
            or top_level.get("textOriginal")
            or raw_data.get("comment")
            or ""
        )
        author = (
            raw_data.get("author_handle")
            or raw_data.get("username")
            or raw_data.get("author")
            or top_level.get("authorDisplayName")
            or "anonymous"
        )
        item_id = str(raw_data.get("id") or raw_data.get("comment_id") or self.generate_id("yt", text, author))
        timestamp = raw_data.get("timestamp") or top_level.get("publishedAt")
        post_url = raw_data.get("post_url") or raw_data.get("video_url") or ""
        video_id = raw_data.get("video_id") or snippet.get("videoId")
        helpful = raw_data.get("helpful_count") or top_level.get("likeCount") or raw_data.get("likes")

        extra = {
            "video_id": video_id,
            "like_count": helpful,
            "channel_id": top_level.get("authorChannelId", {}).get("value") if isinstance(top_level.get("authorChannelId"), dict) else top_level.get("authorChannelId"),
            **raw_data.get("extra", {})
        }

        return InspectRequest(
            id=item_id,
            platform=Platform.YOUTUBE,
            content_type=ContentType.COMMENT,
            text=str(text).strip(),
            author_handle=author.lstrip("@").strip(),
            timestamp=timestamp,
            post_url=post_url,
            helpful_count=int(helpful) if helpful is not None and str(helpful).isdigit() else None,
            followers=raw_data.get("followers"),
            following=raw_data.get("following"),
            extra=extra
        )
