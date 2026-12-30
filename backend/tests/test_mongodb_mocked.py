"""
test_mongodb_mocked.py — Phase J tests for MongoDB service in resilient fallback mode.

Verifies:
1. Resilient fallback initialization when MongoDB server is offline
2. save_analysis_batch persistence to in-memory fallback collections
3. get_dashboard_metrics aggregation schema
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from app.models.schemas import ItemPayload, AnalysisResult, Explanation
from app.db.mongodb import mongo_service, MOCK_DETECTION_RESULTS, MOCK_ACCOUNTS


class TestMongoDBMockedFallback:

    def test_service_initialization(self):
        """MongoDBService initializes in connected or resilient fallback mode without crashing."""
        assert mongo_service is not None

    def test_save_and_retrieve_batch(self):
        """save_analysis_batch stores results in in-memory collections when offline."""
        items = [
            ItemPayload(
                id="mock_test_item_1",
                platform="reddit",
                username="test_author_1",
                text="Sample text for testing persistence",
                followers=100,
                following=100
            )
        ]
        results = [
            AnalysisResult(
                id="mock_test_item_1",
                label="HUMAN",
                confidence=0.88,
                ai_score=0.12,
                similarity_score=0.05,
                bot_score=0.10,
                cluster_id=None,
                explanation=Explanation(
                    note="Analyzed by Test",
                    behaviour_score="Organic",
                    features_triggered=[]
                )
            )
        ]
        mongo_service.save_analysis_batch(items, results)
        if mongo_service.is_connected and mongo_service.db is not None:
            found = mongo_service.db["detection_results"].find_one({"item_id": "mock_test_item_1"})
            assert found is not None
        else:
            assert len(MOCK_DETECTION_RESULTS) > 0
            assert any(r.get("item_id") == "mock_test_item_1" or r.get("id") == "mock_test_item_1" for r in MOCK_DETECTION_RESULTS)

    def test_dashboard_metrics_aggregation(self):
        """get_dashboard_metrics returns aggregated total, by_label, and by_platform metrics."""
        metrics = mongo_service.get_dashboard_metrics()
        assert "total_analyzed" in metrics
        assert "by_label" in metrics
        assert "by_platform" in metrics
        assert isinstance(metrics["by_label"], dict)
        assert isinstance(metrics["by_platform"], dict)
        assert metrics["total_analyzed"] >= 1
