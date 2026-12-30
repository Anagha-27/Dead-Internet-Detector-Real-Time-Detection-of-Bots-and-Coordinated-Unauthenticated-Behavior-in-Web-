import pytest
from app.services.inspect_service import inspect_items, aggregate_product_reviews
from app.models.schemas import InspectRequest, InspectResult, RiskTier

class TestPipelineAndAggregation:
    """Unit tests for platform-aware pipeline fusion, explanations, and product aggregation."""

    def test_platform_aware_fusion_shopping_review_vs_social(self):
        # Shopping review with no followers should NOT fail or default to high follower penalty
        review_req = InspectRequest(
            platform="ajio",
            content_type="review",
            text="The cotton t-shirt size L fits nicely and fabric is good quality.",
            author_handle="Ananya",
            rating=4.0,
            verified_purchase=True,
            followers=None,
            following=None
        )
        res = inspect_items([review_req])
        assert len(res) == 1
        r = res[0]
        assert r.label == "HUMAN"
        assert r.risk_score <= 0.25
        assert r.tier == RiskTier.LOW
        assert len(r.explanations) >= 1

    def test_human_readable_explanations_generated_for_every_result(self):
        reqs = [
            # Human organic
            InspectRequest(
                platform="ajio",
                content_type="review",
                text="The cotton shirt size M fits true to size and color is vibrant.",
                author_handle="Naveen",
                rating=4.0,
                verified_purchase=True
            ),
            # AI generated
            InspectRequest(
                platform="ajio",
                content_type="review",
                text="In conclusion, this multifaceted garment serves as a testament to contemporary sustainable design, furthermore fostering elegance.",
                author_handle="BotAI",
                rating=5.0,
                verified_purchase=False
            ),
            # Sentiment mismatch
            InspectRequest(
                platform="ajio",
                content_type="review",
                text="Worst terrible product ever fake damaged material waste of money!",
                author_handle="ReviewerX",
                rating=5.0
            )
        ]
        results = inspect_items(reqs)
        for res in results:
            assert len(res.explanations) >= 1
            # Every explanation should be a descriptive human-readable sentence
            for exp in res.explanations:
                assert len(exp.strip()) > 5
                assert isinstance(exp, str)

        # Specifically check AI explanation
        ai_res = results[1]
        assert any("ai" in e.lower() or "predictable" in e.lower() or "vocabulary" in e.lower() for e in ai_res.explanations)

        # Specifically check mismatch explanation
        mismatch_res = results[2]
        assert any("contradiction" in e.lower() for e in mismatch_res.explanations)

    def test_product_level_aggregation_metrics(self):
        # 10 mock reviews: 6 Human, 2 AI, 2 Suspicious
        results = [
            InspectResult(
                id=f"r{i}", platform="ajio", content_type="review",
                label="HUMAN", risk_score=0.1, confidence=0.9, tier=RiskTier.LOW,
                engine_scores={"profile_score": 0.0, "content_ai_score": 0.1, "content_bot_score": 0.0, "similarity_score": 0.0},
                explanations=["Organic human review"]
            )
            for i in range(6)
        ] + [
            InspectResult(
                id=f"ai_{i}", platform="ajio", content_type="review",
                label="AI_GENERATED", risk_score=0.7, confidence=0.85, tier=RiskTier.HIGH,
                engine_scores={"profile_score": 0.1, "content_ai_score": 0.8, "content_bot_score": 0.1, "similarity_score": 0.0},
                explanations=["High AI probability"]
            )
            for i in range(2)
        ] + [
            InspectResult(
                id=f"sus_{i}", platform="ajio", content_type="review",
                label="SUSPICIOUS", risk_score=0.45, confidence=0.75, tier=RiskTier.MEDIUM,
                cluster_id=1,
                engine_scores={"profile_score": 0.4, "content_ai_score": 0.2, "content_bot_score": 0.4, "similarity_score": 0.5},
                explanations=["Generic praise without product attributes"]
            )
            for i in range(2)
        ]

        summary = aggregate_product_reviews("PROD_AJIO_777", results, platform="ajio", product_name="Running Shoes")

        assert summary.total_reviews == 10
        assert summary.human_count == 6
        assert summary.ai_generated_count == 2
        assert summary.suspicious_count == 2
        assert summary.bot_network_count == 0
        # 4 fake/suspicious out of 10 -> 40% fake review percentage
        assert summary.fake_review_percentage == 40.0
        # Trust score = 100 - 40 = 60.0
        assert summary.trust_score == 60.0
        assert summary.integrity_score == 0.60
        assert summary.risk_tier == RiskTier.CRITICAL
        # Cluster 1 has size 2
        assert len(summary.top_clusters) == 1
        assert summary.top_clusters[0]["cluster_id"] == 1
        assert summary.top_clusters[0]["size"] == 2

    def test_product_level_aggregation_empty_list(self):
        summary = aggregate_product_reviews("EMPTY_PROD", [], platform="ajio")
        assert summary.total_reviews == 0
        assert summary.fake_review_percentage == 0.0
        assert summary.trust_score == 100.0
        assert summary.risk_tier == RiskTier.LOW
        assert summary.top_clusters == []
