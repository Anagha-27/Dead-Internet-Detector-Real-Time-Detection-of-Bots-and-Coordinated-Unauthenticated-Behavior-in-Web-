from typing import Dict, Any, Optional
from datetime import datetime, timezone
from adapters.base import PlatformAdapter
from app.models.schemas import InspectRequest, Platform, ContentType

class RedditAdapter(PlatformAdapter):
    platform_name: str = "reddit"

    def normalize(self, raw_data: Dict[str, Any]) -> InspectRequest:
        text = (
            raw_data.get("text")
            or raw_data.get("body")
            or raw_data.get("selftext")
            or raw_data.get("comment")
            or ""
        )
        author = (
            raw_data.get("author_handle")
            or raw_data.get("username")
            or raw_data.get("author")
            or "[deleted]"
        )
        item_id = str(raw_data.get("id") or raw_data.get("name") or self.generate_id("rd", text, author))
        
        # Handle created_utc timestamp if float/int
        created_utc = raw_data.get("created_utc") or raw_data.get("timestamp")
        timestamp_str = None
        if isinstance(created_utc, (int, float)):
            timestamp_str = datetime.fromtimestamp(created_utc, timezone.utc).isoformat()
        elif isinstance(created_utc, str):
            timestamp_str = created_utc

        content_type = ContentType.POST if ("title" in raw_data and not raw_data.get("body")) else ContentType.COMMENT
        post_url = raw_data.get("post_url") or (f"https://reddit.com{raw_data['permalink']}" if raw_data.get("permalink") else "")

        score = raw_data.get("score") or raw_data.get("ups") or raw_data.get("helpful_count")

        extra = {
            "subreddit": raw_data.get("subreddit"),
            "subreddit_id": raw_data.get("subreddit_id"),
            "score": score,
            "num_comments": raw_data.get("num_comments"),
            **raw_data.get("extra", {})
        }

        return InspectRequest(
            id=item_id,
            platform=Platform.REDDIT,
            content_type=content_type,
            text=str(text).strip(),
            author_handle=author.lstrip("u/").strip(),
            timestamp=timestamp_str,
            post_url=post_url,
            helpful_count=int(score) if score is not None and str(score).lstrip("-").isdigit() else None,
            followers=raw_data.get("followers"),
            following=raw_data.get("following"),
            extra=extra
        )
