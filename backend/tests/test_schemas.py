import pytest
from app.models.schemas import (
    Platform, ContentType, RiskTier, InspectRequest, EngineScores,
    InspectResult, InspectResponse, BatchInspectRequest, BatchInspectResponse,
    ProductSummaryResponse, ItemPayload
)

class TestPlatformEnums:
    def test_platform_values(self):
        assert Platform.AJIO.value == "ajio"
        assert Platform.YOUTUBE.value == "youtube"
        assert Platform.REDDIT.value == "reddit"
        assert Platform.INSTAGRAM.value == "instagram"
        assert Platform.X.value == "x"
        assert Platform.TWITTER.value == "twitter"
        # Extensible future platforms
        assert Platform.TIKTOK.value == "tiktok"
        assert Platform.DISCORD.value == "discord"
        assert Platform.TELEGRAM.value == "telegram"
        assert Platform.FLIPKART.value == "flipkart"

    def test_content_type_values(self):
        assert ContentType.COMMENT.value == "comment"
        assert ContentType.REVIEW.value == "review"
        assert ContentType.POST.value == "post"

    def test_risk_tier_values(self):
        assert RiskTier.LOW.value == "LOW"
        assert RiskTier.MEDIUM.value == "MEDIUM"
        assert RiskTier.HIGH.value == "HIGH"
        assert RiskTier.CRITICAL.value == "CRITICAL"

class TestInspectSchemas:
    def test_inspect_request_social(self):
        req = InspectRequest(
            platform=Platform.YOUTUBE,
            content_type=ContentType.COMMENT,
            text="Check out my channel!",
            author_handle="creator99",
            followers=100,
            following=50
        )
        assert req.platform == Platform.YOUTUBE
        assert req.rating is None
        assert req.product_id is None
        assert req.verified_purchase is None

    def test_inspect_request_shopping_review(self):
        req = InspectRequest(
            platform=Platform.AJIO,
            content_type=ContentType.REVIEW,
            text="The color bled on first wash. Disappointed with the fabric.",
            author_handle="Pooja M.",
            rating=2.0,
            product_id="ajio_tshirt_01",
            product_name="Printed Graphic Tee",
            verified_purchase=True,
            helpful_count=5
        )
        assert req.platform == Platform.AJIO
        assert req.content_type == ContentType.REVIEW
        assert req.rating == 2.0
        assert req.product_id == "ajio_tshirt_01"
        assert req.verified_purchase is True
        # Followers must be optional (None)
        assert req.followers is None
        assert req.following is None

    def test_inspect_result_model(self):
        scores = EngineScores(
            profile_score=0.1,
            content_ai_score=0.85,
            content_bot_score=0.2,
            similarity_score=0.65
        )
        res = InspectResult(
            id="rev_1",
            platform="ajio",
            content_type="review",
            label="AI_GENERATED",
            risk_score=0.85,
            confidence=0.92,
            tier=RiskTier.HIGH,
            engine_scores=scores,
            cluster_id=4,
            explanations=["Dual-model perplexity anomaly", "AI vocabulary detected"],
            product_id="prod_123"
        )
        assert res.label == "AI_GENERATED"
        assert res.tier == RiskTier.HIGH
        assert res.risk_score == 0.85
        assert res.engine_scores.content_ai_score == 0.85
        assert res.cluster_id == 4

    def test_product_summary_response_schema(self):
        summary = ProductSummaryResponse(
            platform="ajio",
            product_id="dress_001",
            product_name="Floral Maxi Dress",
            total_reviews=100,
            human_count=80,
            ai_generated_count=10,
            suspicious_count=8,
            bot_network_count=2,
            average_rating=4.2,
            fake_review_percentage=20.0,
            integrity_score=80.0,
            risk_tier=RiskTier.MEDIUM
        )
        assert summary.platform == "ajio"
        assert summary.total_reviews == 100
        assert summary.fake_review_percentage == 20.0
        assert summary.integrity_score == 80.0
        assert summary.risk_tier == RiskTier.MEDIUM

    def test_legacy_item_payload_backward_compatibility(self):
        item = ItemPayload(
            id="legacy_1",
            platform="twitter",
            username="test_user",
            text="Hello world"
        )
        assert item.id == "legacy_1"
        assert item.platform == "twitter"
        assert item.username == "test_user"
        assert item.post_url == ""
