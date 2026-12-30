import pytest
from app.models.schemas import Platform, ContentType, InspectRequest
from adapters import (
    get_adapter, register_adapter, PlatformAdapter,
    YouTubeAdapter, RedditAdapter, InstagramAdapter, XAdapter, AjioAdapter
)

class TestYouTubeAdapter:
    def test_youtube_normalization_raw(self):
        adapter = get_adapter("youtube")
        raw = {
            "id": "yt_c1",
            "username": "cryptofan100",
            "text": "Great video! DM me on telegram for signals.",
            "post_url": "https://youtube.com/watch?v=123",
            "likes": 12,
            "followers": 5
        }
        req = adapter.normalize(raw)
        assert req.id == "yt_c1"
        assert req.platform == Platform.YOUTUBE
        assert req.content_type == ContentType.COMMENT
        assert req.author_handle == "cryptofan100"
        assert req.text == "Great video! DM me on telegram for signals."
        assert req.helpful_count == 12
        assert req.followers == 5

    def test_youtube_normalization_api_snippet(self):
        adapter = get_adapter("youtube")
        raw = {
            "snippet": {
                "videoId": "vid_abc123",
                "topLevelComment": {
                    "snippet": {
                        "authorDisplayName": "@TechReviewer",
                        "textDisplay": "Super informative breakdown, thanks!",
                        "publishedAt": "2026-10-15T10:00:00Z",
                        "likeCount": 42
                    }
                }
            }
        }
        req = adapter.normalize(raw)
        assert req.platform == Platform.YOUTUBE
        assert req.author_handle == "TechReviewer"
        assert req.text == "Super informative breakdown, thanks!"
        assert req.helpful_count == 42
        assert req.extra.get("video_id") == "vid_abc123"

class TestRedditAdapter:
    def test_reddit_comment_normalization(self):
        adapter = get_adapter("reddit")
        raw = {
            "id": "t1_abc",
            "author": "u/coding_enthusiast",
            "body": "Have you tried restarting the dev server?",
            "subreddit": "reactjs",
            "score": 15,
            "permalink": "/r/reactjs/comments/1/help/abc",
            "created_utc": 1700000000
        }
        req = adapter.normalize(raw)
        assert req.id == "t1_abc"
        assert req.platform == Platform.REDDIT
        assert req.content_type == ContentType.COMMENT
        assert req.author_handle == "coding_enthusiast"
        assert req.text == "Have you tried restarting the dev server?"
        assert req.helpful_count == 15
        assert req.extra.get("subreddit") == "reactjs"
        assert req.post_url == "https://reddit.com/r/reactjs/comments/1/help/abc"
        assert "2023-" in req.timestamp

class TestInstagramAdapter:
    def test_instagram_comment_normalization(self):
        adapter = get_adapter("instagram")
        raw = {
            "pk": "ig_999",
            "user": {"username": "travel_lover", "is_verified": True},
            "text": "Stunning view! Where was this taken?",
            "likes": 8,
            "post_url": "https://instagram.com/p/xyz123"
        }
        req = adapter.normalize(raw)
        assert req.id == "ig_999"
        assert req.platform == Platform.INSTAGRAM
        assert req.content_type == ContentType.COMMENT
        assert req.author_handle == "travel_lover"
        assert req.text == "Stunning view! Where was this taken?"
        assert req.helpful_count == 8
        assert req.extra.get("is_verified") is True

class TestXAdapter:
    def test_x_tweet_normalization(self):
        adapter = get_adapter("x")
        raw = {
            "id_str": "1234567890",
            "user": {
                "screen_name": "ai_researcher",
                "followers_count": 15000,
                "friends_count": 350
            },
            "full_text": "Excited to share our latest paper on synthetic text detection!",
            "favorite_count": 120,
            "retweet_count": 35,
            "is_root": True
        }
        req = adapter.normalize(raw)
        assert req.id == "1234567890"
        assert req.platform == Platform.X
        assert req.content_type == ContentType.POST
        assert req.author_handle == "ai_researcher"
        assert req.followers == 15000
        assert req.following == 350
        assert req.helpful_count == 120
        assert req.extra.get("retweet_count") == 35

    def test_twitter_alias(self):
        adapter = get_adapter("twitter")
        assert isinstance(adapter, XAdapter)

class TestAjioAdapter:
    def test_ajio_review_normalization(self):
        adapter = get_adapter("ajio")
        raw = {
            "review_id": "ajio_rev_789",
            "reviewer_name": "Rohan Sharma",
            "review_title": "Great fabric and fit",
            "review_text": "The cotton material is breathable and sizing is accurate. Loved the navy color.",
            "rating": 5,
            "product_id": "460012345_navy",
            "product_name": "Slim Fit Cotton Casual Shirt",
            "verified_purchase": True,
            "helpful_count": 14,
            "date": "2026-11-20T14:30:00Z",
            "size_purchased": "L"
        }
        req = adapter.normalize(raw)
        assert req.id == "ajio_rev_789"
        assert req.platform == Platform.AJIO
        assert req.content_type == ContentType.REVIEW
        assert req.author_handle == "Rohan Sharma"
        assert "Great fabric and fit" in req.text
        assert req.rating == 5.0
        assert req.product_id == "460012345_navy"
        assert req.product_name == "Slim Fit Cotton Casual Shirt"
        assert req.verified_purchase is True
        assert req.helpful_count == 14
        assert req.extra.get("size_purchased") == "L"
        # Crucial requirement: social follower counts MUST be None for Ajio
        assert req.followers is None
        assert req.following is None

    def test_ajio_unverified_extreme_rating(self):
        adapter = get_adapter("ajio")
        raw = {
            "reviewer": "Guest User",
            "text": "100% original product! Guaranteed quality! Contact seller for discounts.",
            "stars": "1",
            "is_verified_buyer": False,
            "product_code": "prod_99"
        }
        req = adapter.normalize(raw)
        assert req.platform == Platform.AJIO
        assert req.content_type == ContentType.REVIEW
        assert req.rating == 1.0
        assert req.verified_purchase is False
        assert req.product_id == "prod_99"

class TestAdapterRegistry:
    def test_get_adapter_case_insensitive(self):
        assert isinstance(get_adapter("AJIO"), AjioAdapter)
        assert isinstance(get_adapter("YouTube"), YouTubeAdapter)
        assert isinstance(get_adapter("REDDIT"), RedditAdapter)
        assert isinstance(get_adapter("Instagram"), InstagramAdapter)
        assert isinstance(get_adapter("X"), XAdapter)

    def test_unsupported_platform_raises_error(self):
        with pytest.raises(ValueError, match="Unsupported platform"):
            get_adapter("myspace_90s")

    def test_extensibility_register_new_platform(self):
        class TikTokAdapter(PlatformAdapter):
            platform_name = "tiktok"
            def normalize(self, raw_data):
                return InspectRequest(
                    platform=Platform.TIKTOK,
                    content_type=ContentType.COMMENT,
                    text=raw_data.get("comment", "")
                )

        register_adapter("tiktok", TikTokAdapter)
        adapter = get_adapter("tiktok")
        assert isinstance(adapter, TikTokAdapter)
        req = adapter.normalize({"comment": "Cool dance!"})
        assert req.platform == Platform.TIKTOK
        assert req.text == "Cool dance!"

    def test_adapter_validate_method(self):
        adapter = get_adapter("ajio")
        assert adapter.validate({"text": "Valid review text"}) is True
        assert adapter.validate({"text": "   "}) is False
        assert adapter.validate({}) is False
        assert adapter.validate(None) is False
