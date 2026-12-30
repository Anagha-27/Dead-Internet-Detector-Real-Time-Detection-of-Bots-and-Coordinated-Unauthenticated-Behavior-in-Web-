import pytest
import numpy as np
from app.services.stage3_clustering import Stage3ClusteringEngine
from app.models.schemas import ItemPayload

class TestNetworkEngineShoppingReviews:
    """Unit tests for Stage 3 Network Engine review-aware adaptations."""

    def test_build_reviewer_graph_with_reviewer_nodes_and_multisignal_edges(self):
        engine = Stage3ClusteringEngine(min_cluster_size=2)
        reviewers = ["reviewer_1", "reviewer_2", "reviewer_3"]
        texts = [
            "Great cotton t-shirt with durable stitching.",
            "Great cotton t-shirt with durable stitching.",
            "Unrelated laptop review with poor battery."
        ]
        timestamps = ["2026-11-29T10:00:00Z", "2026-11-29T10:02:00Z", "2026-11-20T10:00:00Z"]
        product_ids = ["PROD_100", "PROD_100", "PROD_999"]
        ratings = [5.0, 5.0, 1.0]

        embeddings, _ = engine.compute_embeddings(texts)
        edges, stats = engine.build_reviewer_graph(
            reviewers=reviewers,
            texts=texts,
            timestamps=timestamps,
            product_ids=product_ids,
            ratings=ratings,
            embeddings=embeddings,
            similarity_threshold=0.50
        )

        assert stats["num_nodes"] == 3
        # Reviewer 1 and Reviewer 2 share text, close timestamp, same product, and same 5-star rating
        assert len(edges) >= 1
        edge_1_2 = next(e for e in edges if (e["source"] == "reviewer_1" and e["target"] == "reviewer_2") or (e["source"] == "reviewer_2" and e["target"] == "reviewer_1"))
        assert edge_1_2["same_product"] is True
        assert edge_1_2["rating_match"] == 1.0
        assert edge_1_2["weight"] >= 0.70

    def test_sparse_graph_single_review_returns_insufficient_evidence(self):
        engine = Stage3ClusteringEngine(min_cluster_size=2)
        single_item = [ItemPayload(
            id="rev_1",
            platform="ajio",
            username="lonely_buyer",
            text="Nice blue jeans with solid fit."
        )]
        result = engine.process_batch(single_item)
        assert result["status"] == "insufficient_evidence"
        assert result["clusters"]["rev_1"]["cluster_id"] is None
        assert result["clusters"]["rev_1"]["coordination_strength"] == 0.0
        assert "insufficient" in result["note"].lower()

    def test_sparse_graph_empty_batch(self):
        engine = Stage3ClusteringEngine(min_cluster_size=2)
        result = engine.process_batch([])
        assert result["status"] == "insufficient_evidence"
        assert result["clusters"] == {}

    def test_hdbscan_clustering_coordination_strength_and_cluster_size(self):
        engine = Stage3ClusteringEngine(min_cluster_size=2)
        items = [
            ItemPayload(id="r1", platform="ajio", username="u1", text="Identical review text copy paste bot.", post_url="", timestamp="2026-11-29T10:00:00Z"),
            ItemPayload(id="r2", platform="ajio", username="u2", text="Identical review text copy paste bot.", post_url="", timestamp="2026-11-29T10:01:00Z"),
            ItemPayload(id="r3", platform="ajio", username="u3", text="Completely different organic review about shoe size and fit.", post_url="", timestamp="2026-11-25T10:00:00Z")
        ]
        result = engine.process_batch(items)
        assert result["status"] == "completed"
        # r1 and r2 should cluster together
        c1 = result["clusters"]["r1"]["cluster_id"]
        c2 = result["clusters"]["r2"]["cluster_id"]
        assert c1 is not None
        assert c1 == c2
        assert result["clusters"]["r1"]["cluster_size"] >= 2
        assert result["clusters"]["r1"]["coordination_strength"] >= 0.60
