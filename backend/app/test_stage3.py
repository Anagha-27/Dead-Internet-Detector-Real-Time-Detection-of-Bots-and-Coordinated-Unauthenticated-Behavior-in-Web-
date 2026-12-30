import sys
import unittest
from fastapi.testclient import TestClient
from app.main import app
from app.models.schemas import ItemPayload
from app.services.stage3_clustering import Stage3ClusteringEngine, stage3_engine, CLUSTER_RESULTS_CACHE, get_cluster_result
from app.core.config import settings

class TestStage3Clustering(unittest.TestCase):

    def setUp(self):
        self.engine = Stage3ClusteringEngine(min_cluster_size=2)
        self.client = TestClient(app)
        self.headers = {}
        if settings.API_KEY:
            self.headers["X-API-Key"] = settings.API_KEY

    def test_hdbscan_noise_and_small_batch_returns_null_cluster_id(self):
        """
        Requirement (2): When there aren't enough points to cluster meaningfully
        (e.g., batch size < min_cluster_size or HDBSCAN noise), return cluster_id: None (null).
        """
        single_item = [ItemPayload(
            id="item_1",
            platform="reddit",
            username="user1",
            text="Unique standalone comment with random text.",
            post_url="https://reddit.com/r/1",
            timestamp="2026-08-13T20:00:00Z"
        )]
        
        texts = [item.text for item in single_item]
        embeddings, method = self.engine.compute_embeddings(texts)
        cluster_ids = self.engine.cluster_hdbscan(embeddings)
        
        self.assertEqual(len(cluster_ids), 1)
        self.assertIsNone(cluster_ids[0], "Single item batch must return cluster_id: None")
        self.assertIn(method, ["sbert", "tfidf_fallback"])

    def test_multi_signal_graph_edges(self):
        """
        Requirement (3): Graph edges must come from actual signals (similarity + timing combined).
        """
        texts = [
            "Join Telegram crypto channel for daily 100x signals!",
            "Join Telegram crypto channel for daily 100x signals!",
            "Completely unrelated discussion about macroeconomics and monetary policy."
        ]
        timestamps = [
            "2026-08-13T20:00:00Z",
            "2026-08-13T20:01:00Z",
            "2026-08-13T23:00:00Z"
        ]
        
        embeddings, method = self.engine.compute_embeddings(texts)
        edges, stats = self.engine.build_network_graph(texts, timestamps, embeddings, similarity_threshold=0.60)
        
        self.assertGreater(len(edges), 0)
        edge_0_1 = next((e for e in edges if e["source"] == 0 and e["target"] == 1), None)
        self.assertIsNotNone(edge_0_1)
        self.assertGreater(edge_0_1["text_similarity"], 0.90)
        self.assertGreater(edge_0_1["temporal_similarity"], 0.95)
        self.assertGreaterEqual(edge_0_1["weight"], 0.90)

    def test_process_batch_and_in_memory_polling_retrieval(self):
        """
        Verifies process_batch execution, stage3_method tag ("sbert" | "tfidf_fallback"),
        and retrieval polling via GET /v1/clusters/{item_id}.
        """
        items = [
            ItemPayload(
                id=f"poll_item_{i}",
                platform="reddit",
                username=f"user_{i}",
                text=f"Duplicate spam post for cluster testing {i%2}",
                post_url="https://reddit.com/r/test",
                timestamp="2026-08-13T20:00:00Z"
            ) for i in range(4)
        ]

        # Execute process_batch directly
        batch_res = self.engine.process_batch(items)
        self.assertEqual(batch_res["status"], "completed")
        self.assertIn(batch_res["stage3_method"], ["sbert", "tfidf_fallback"])
        
        # Verify in-memory cache storage
        for item in items:
            self.assertIn(item.id, CLUSTER_RESULTS_CACHE)
            cached_data = get_cluster_result(item.id)
            self.assertEqual(cached_data["status"], "completed")
            self.assertEqual(cached_data["stage3_method"], batch_res["stage3_method"])

        # Test API Polling Endpoint GET /v1/clusters/{item_id}
        response = self.client.get(f"/v1/clusters/{items[0].id}", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        poll_json = response.json()
        self.assertEqual(poll_json["id"], items[0].id)
        self.assertEqual(poll_json["status"], "completed")
        self.assertIn(poll_json["stage3_method"], ["sbert", "tfidf_fallback"])

if __name__ == "__main__":
    unittest.main()
