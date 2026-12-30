import pytest
from app.services.stage1_profile import (
    evaluate_profile_score,
    calculate_shannon_entropy,
    sanitize_masked_name
)
from app.models.schemas import ItemPayload, InspectRequest

class TestProfileEngineShoppingReviews:
    """Unit tests for Stage 1 Profile Engine review-aware adaptations."""

    def test_shannon_entropy_calculation(self):
        # Empty string
        assert calculate_shannon_entropy("") == 0.0
        # Normal handle with natural character repetition
        ent_normal = calculate_shannon_entropy("sarah1998")
        assert 2.0 <= ent_normal <= 3.2
        # Random high entropy handle
        ent_random = calculate_shannon_entropy("xkj82ms01a")
        assert ent_random > 3.0

    def test_masked_handles_handled_safely(self):
        # Masked ecommerce handles should NOT trigger high-entropy bot flags
        h1, m1 = sanitize_masked_name("R***h")
        assert m1 is True
        assert h1 == "Rh"

        h2, m2 = sanitize_masked_name("A***a")
        assert m2 is True

        h3, m3 = sanitize_masked_name("John D.")
        assert m3 is True

        req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="The cotton shirt is soft and the stitching is durable.",
            author_handle="R***h",
            rating=4.0,
            verified_purchase=True
        )
        score, flags = evaluate_profile_score(req)
        # Should not flag random entropy for masked handles
        assert not any("entropy" in f.lower() for f in flags)
        assert score <= 0.20

    def test_review_no_followers_dependency(self):
        # Shopping reviews have followers=None, following=None.
        # Ensure it does NOT get penalized for missing follower metrics.
        req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Good fit and nice color, delivery was fast.",
            author_handle="Ananya",
            followers=None,
            following=None,
            rating=4.0,
            verified_purchase=True
        )
        score, flags = evaluate_profile_score(req)
        assert not any("follower" in f.lower() for f in flags)
        assert score == 0.0

    def test_rating_extremity_polarized(self):
        # 5-star review
        req_5 = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Decent product overall.",
            author_handle="Customer_1",
            rating=5.0
        )
        score_5, flags_5 = evaluate_profile_score(req_5)
        assert any("extreme rating polarity" in f.lower() for f in flags_5)

        # 1-star review
        req_1 = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Did not like it.",
            author_handle="Customer_2",
            rating=1.0
        )
        score_1, flags_1 = evaluate_profile_score(req_1)
        assert any("extreme rating polarity" in f.lower() for f in flags_1)

        # 3-star review should NOT flag polarity
        req_3 = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Average quality product.",
            author_handle="Customer_3",
            rating=3.0
        )
        score_3, flags_3 = evaluate_profile_score(req_3)
        assert not any("extreme rating polarity" in f.lower() for f in flags_3)

    def test_sentiment_rating_mismatch_positive_rating_negative_text(self):
        req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Worst purchase ever, terrible damaged fabric and totally fake quality!",
            author_handle="Buyer123",
            rating=5.0
        )
        score, flags = evaluate_profile_score(req)
        assert score >= 0.45
        assert any("contradiction" in f.lower() for f in flags)

    def test_sentiment_rating_mismatch_negative_rating_positive_text(self):
        req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Superb amazing fabric, loved it completely, perfect fit and flawless quality!",
            author_handle="Buyer456",
            rating=1.0
        )
        score, flags = evaluate_profile_score(req)
        assert score >= 0.45
        assert any("contradiction" in f.lower() for f in flags)

    def test_review_length_distribution_abnormally_short(self):
        req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Nice",
            author_handle="Buyer789",
            rating=5.0
        )
        score, flags = evaluate_profile_score(req)
        assert any("abnormally short review" in f.lower() for f in flags)

    def test_verified_purchase_penalty_and_mitigation(self):
        # Unverified buyer with extreme rating
        req_unverified = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Amazing product must buy!",
            author_handle="User1",
            rating=5.0,
            verified_purchase=False
        )
        score_unv, flags_unv = evaluate_profile_score(req_unverified)
        assert any("unverified purchase" in f.lower() for f in flags_unv)
        assert score_unv >= 0.30

        # Verified buyer provides mitigation
        req_verified = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Nice cotton shirt with solid stitching.",
            author_handle="User2",
            rating=4.0,
            verified_purchase=True
        )
        score_ver, _ = evaluate_profile_score(req_verified)
        assert score_ver == 0.0

    def test_helpful_vote_anomaly(self):
        req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Good",
            author_handle="Anon",
            rating=5.0,
            verified_purchase=False,
            helpful_count=85
        )
        score, flags = evaluate_profile_score(req)
        assert any("helpful vote anomaly" in f.lower() for f in flags)

    def test_review_timing_burst(self):
        req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="Great shoes.",
            author_handle="UserB",
            rating=5.0,
            extra={"is_timing_burst": True, "burst_count": 5}
        )
        score, flags = evaluate_profile_score(req)
        assert any("review timing burst" in f.lower() for f in flags)
