import pytest
import numpy as np
from app.services.stage2_binoculars import stage2_engine

class TestContentEngineShoppingReviews:
    """Unit tests for Stage 2 Content Engine review-aware adaptations."""

    def test_generic_praise_without_product_attributes(self):
        # Generic praise without any specifics (fabric, size, fit, etc.)
        text_generic = "Awesome product, loved it, value for money, must buy blindly!"
        risk, flags, details = stage2_engine.evaluate_review_features(text_generic)
        assert risk >= 0.30
        assert details["has_generic_praise"] is True
        assert details["attribute_count"] == 0
        assert any("generic praise without specific product attributes" in f.lower() for f in flags)

    def test_attribute_rich_review_not_flagged_as_generic(self):
        # Specific review detailing fabric, fit, size, color
        text_specific = "The cotton fabric is very breathable and soft. The size M fits true to size and the stitching is durable."
        risk, flags, details = stage2_engine.evaluate_review_features(text_specific)
        assert details["attribute_count"] >= 3
        assert "fabric" in details["attributes"]
        assert "size" in details["attributes"]
        assert not any("generic praise" in f.lower() for f in flags)
        assert risk == 0.0

    def test_review_template_detection(self):
        # Template: "Pros: ... Cons: ..."
        text_template = "Pros: good color. Cons: slightly tight fit."
        risk, flags, details = stage2_engine.evaluate_review_features(text_template)
        assert details["has_template"] is True
        assert any("formulaic review template detected" in f.lower() for f in flags)

        # Template: "I was initially skeptical, but..."
        text_skeptical = "I was initially skeptical, but after wearing it for two weeks I am thrilled with the product."
        _, flags_sk, details_sk = stage2_engine.evaluate_review_features(text_skeptical)
        assert details_sk["has_template"] is True

    def test_promotional_language_detection(self):
        text_promo = "Use my discount coupon code SAVE20 for an extra 20% off or DM me on whatsapp!"
        risk, flags, details = stage2_engine.evaluate_review_features(text_promo)
        assert details["has_promo"] is True
        assert any("promotional" in f.lower() for f in flags)
        assert risk >= 0.40

    def test_near_duplicate_detection_across_same_product(self):
        product_reviews = [
            "This black sneakers shoe has very comfortable sole and fits great for daily running.",
            "This black sneakers shoe has very comfortable sole and fits great for daily running.",
            "Completely different red jacket with zipper."
        ]
        risk, flags, details = stage2_engine.evaluate_review_features(
            product_reviews[0],
            product_reviews=product_reviews
        )
        assert details["near_duplicate_count"] >= 1
        assert any("near-identical wording" in f.lower() for f in flags)

    def test_batched_sbert_similarity_matrix_computation(self):
        reviews = [
            "The cotton shirt fits nicely and is comfortable.",
            "The cotton shirt fits nicely and is very comfortable.",
            "The battery life of this smartphone lasts two days.",
            "Battery life of this phone lasts almost two days."
        ]
        sim_matrix, review_stats = stage2_engine.compute_product_reviews_similarity_matrix(reviews)

        # Check matrix shape
        assert isinstance(sim_matrix, np.ndarray)
        assert sim_matrix.shape == (4, 4)

        # Diagonal entries should be 1.0 (self-similarity)
        for i in range(4):
            assert sim_matrix[i, i] >= 0.99

        # Pair 0 and 1 should have high similarity
        assert sim_matrix[0, 1] >= 0.80

        # Pair 2 and 3 should have high similarity
        assert sim_matrix[2, 3] >= 0.80

        # Review stats should reflect near-duplicates
        assert review_stats[0]["max_similarity"] >= 0.80
        assert review_stats[1]["is_near_duplicate"] is True
