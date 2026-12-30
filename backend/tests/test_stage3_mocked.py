"""
test_stage3_mocked.py — Phase J tests for Stage 3 SBERT+HDBSCAN clustering engine.

Verifies:
1. SBERT embeddings + TF-IDF fallback
2. HDBSCAN noise mapping (noise -> None)
3. Multi-signal edge generation (0.7*text + 0.3*temporal)
4. Cache polling via get_cluster_result
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
import numpy as np
from app.models.schemas import ItemPayload
from app.services.stage3_clustering import Stage3ClusteringEngine, get_cluster_result, CLUSTER_RESULTS_CACHE


class TestStage3ClusteringMocked:

    @pytest.fixture(autouse=True)
    def setup_engine(self):
        self.engine = Stage3ClusteringEngine()

    def test_compute_embeddings_returns_tuple(self):
        """compute_embeddings returns (embeddings_array, stage3_method)."""
        texts = ["Text one about tech", "Text two about tech"]
        embeddings, method = self.engine.compute_embeddings(texts)
        assert isinstance(embeddings, np.ndarray)
        assert method in ("sbert", "tfidf_fallback")
        assert embeddings.shape[0] == 2

    def test_cluster_hdbscan_small_sample_returns_none(self):
        """Batch smaller than min_cluster_size returns [None] for all items."""
        dummy_embeddings = np.array([[0.1, 0.2, 0.3]])
        clusters = self.engine.cluster_hdbscan(dummy_embeddings)
        assert clusters == [None]

    def test_temporal_similarity_calculation(self):
        """Temporal similarity produces 1.0 for same timestamp and decays as delta_t increases."""
        ts1 = "2026-08-13T20:00:00Z"
        ts2 = "2026-08-13T20:00:00Z"
        sim_same = self.engine.compute_temporal_similarity(ts1, ts2)
        assert round(sim_same, 2) == 1.0

        ts3 = "2026-08-13T22:00:00Z"  # 2 hours later
        sim_diff = self.engine.compute_temporal_similarity(ts1, ts3)
        assert sim_diff < sim_same

    def test_multi_signal_graph_edges(self):
        """build_network_graph combines cosine similarity and temporal proximity."""
        texts = ["Identical coordinated spam post", "Identical coordinated spam post"]
        timestamps = ["2026-08-13T20:00:00Z", "2026-08-13T20:01:00Z"]
        embeddings, _ = self.engine.compute_embeddings(texts)
        edges, stats = self.engine.build_network_graph(texts, timestamps, embeddings, similarity_threshold=0.50)
        assert "num_nodes" in stats
        assert stats["num_nodes"] == 2
        assert len(edges) >= 1
        assert "weight" in edges[0]

    def test_process_batch_populates_cache(self):
        """process_batch stores completed items in CLUSTER_RESULTS_CACHE for async polling."""
        items = [
            ItemPayload(
                id="item_test_cache_1",
                platform="twitter",
                username="bot1",
                text="Coordinated campaign message alpha",
                timestamp="2026-08-13T20:00:00Z"
            ),
            ItemPayload(
                id="item_test_cache_2",
                platform="twitter",
                username="bot2",
                text="Coordinated campaign message alpha",
                timestamp="2026-08-13T20:00:05Z"
            )
        ]
        result = self.engine.process_batch(items)
        assert result["status"] == "completed"
        
        # Test polling helper
        cached1 = get_cluster_result("item_test_cache_1")
        assert cached1["status"] == "completed"
        assert cached1["id"] == "item_test_cache_1"

    def test_polling_unknown_id_returns_pending(self):
        """get_cluster_result for an unseen item returns status: 'pending' cleanly."""
        res = get_cluster_result("non_existent_item_id_xyz")
        assert res["status"] == "pending"
        assert res["cluster_id"] is None
