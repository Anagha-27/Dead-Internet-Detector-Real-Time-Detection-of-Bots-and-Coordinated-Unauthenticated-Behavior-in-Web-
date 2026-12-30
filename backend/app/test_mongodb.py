import unittest
from fastapi.testclient import TestClient
from app.main import app
from app.db.mongodb import mongo_service, COLLECTION_NAMES, MOCK_DETECTION_RESULTS
from app.core.config import settings

class TestMongoDBIntegration(unittest.TestCase):

    def setUp(self):
        self.client = TestClient(app)
        self.headers = {}
        if settings.API_KEY:
            self.headers["X-API-Key"] = settings.API_KEY

    def test_five_collections_exist_or_initialized(self):
        """
        Verifies that all 5 required collections are defined:
        detection_results, accounts, clusters, feedback, cross_platform_links
        """
        self.assertEqual(len(COLLECTION_NAMES), 5)
        expected = ["detection_results", "accounts", "clusters", "feedback", "cross_platform_links"]
        for col in expected:
            self.assertIn(col, COLLECTION_NAMES)

    def test_analyze_persists_to_detection_results(self):
        """
        Verifies that posting to /v1/analyze automatically saves results
        with timestamp to detection_results collection (or mock store).
        """
        initial_count = len(MOCK_DETECTION_RESULTS) if not mongo_service.is_connected else mongo_service.db["detection_results"].count_documents({})

        payload = [
            {
                "id": "mongo_test_1",
                "platform": "reddit",
                "username": "mongo_user_1",
                "text": "Great post, totally agree with your analysis!",
                "post_url": "https://reddit.com/r/test/comments/1",
                "timestamp": "2026-08-13T20:00:00Z",
                "followers": 150,
                "following": 40
            }
        ]

        response = self.client.post("/v1/analyze", json=payload, headers=self.headers)
        self.assertEqual(response.status_code, 200)

        new_count = len(MOCK_DETECTION_RESULTS) if not mongo_service.is_connected else mongo_service.db["detection_results"].count_documents({})
        self.assertGreater(new_count, initial_count)

    def test_dashboard_stats_endpoint(self):
        """
        Verifies GET /v1/stats returns total_analyzed, label_counts, and platform_counts.
        """
        response = self.client.get("/v1/stats", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertIn("total_analyzed", data)
        self.assertIn("label_counts", data)
        self.assertIn("platform_counts", data)
        self.assertGreaterEqual(data["total_analyzed"], 1)

if __name__ == "__main__":
    unittest.main()
