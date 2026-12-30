from typing import Dict, Any, Optional
from adapters.base import PlatformAdapter
from app.models.schemas import InspectRequest, Platform, ContentType

class XAdapter(PlatformAdapter):
    platform_name: str = "x"

    def normalize(self, raw_data: Dict[str, Any]) -> InspectRequest:
        user_obj = raw_data.get("user") if isinstance(raw_data.get("user"), dict) else {}

        text = (
            raw_data.get("text")
            or raw_data.get("full_text")
            or raw_data.get("tweet")
            or ""
        )
        author = (
            raw_data.get("author_handle")
            or raw_data.get("username")
            or user_obj.get("screen_name")
            or user_obj.get("username")
            or raw_data.get("author")
            or "anonymous"
        )
        item_id = str(raw_data.get("id") or raw_data.get("id_str") or raw_data.get("tweet_id") or self.generate_id("x", text, author))
        timestamp = raw_data.get("timestamp") or raw_data.get("created_at")
        post_url = raw_data.get("post_url") or (f"https://x.com/{author}/status/{item_id}" if author and item_id else "")

        followers = raw_data.get("followers") or user_obj.get("followers_count")
        following = raw_data.get("following") or user_obj.get("friends_count")
        likes = raw_data.get("helpful_count") or raw_data.get("favorite_count") or raw_data.get("likes")

        extra = {
            "retweet_count": raw_data.get("retweet_count"),
            "reply_count": raw_data.get("reply_count"),
            "is_blue_verified": user_obj.get("verified") or raw_data.get("is_blue_verified", False),
            **raw_data.get("extra", {})
        }

        return InspectRequest(
            id=item_id,
            platform=Platform.X,
            content_type=ContentType.POST if raw_data.get("is_root") else ContentType.COMMENT,
            text=str(text).strip(),
            author_handle=str(author).lstrip("@").strip(),
            timestamp=str(timestamp) if timestamp else None,
            post_url=post_url,
            helpful_count=int(likes) if likes is not None and str(likes).isdigit() else None,
            followers=int(followers) if followers is not None and str(followers).isdigit() else None,
            following=int(following) if following is not None and str(following).isdigit() else None,
            extra=extra
        )
