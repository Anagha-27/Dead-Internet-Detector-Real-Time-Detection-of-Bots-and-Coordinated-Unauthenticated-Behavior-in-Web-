"""
test_api_contract.py — Phase J API Contract Tests.

Tests:
1. GET /v1/ping
2. GET /v1/health
3. POST /v1/analyze (batch analysis & background task trigger)
4. GET /v1/cluster/{item_id} (polling endpoint)
5. GET /v1/stats
6. GET /v1/clusters (Step 35 Cluster Explorer)
7. GET /v1/cross_platform_links (Step 36 Cross-Platform Connections)
8. POST /v1/feedback (Step 38 Feedback Submission)
9. GET /v1/export/evidence (Step 37 Forensic Evidence Export)
10. Authentication enforcement via X-API-Key header
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings

client = TestClient(app)
VALID_API_KEY = settings.API_KEY or "did_dev_key_secret"


class TestAPIContract:

    def test_ping_endpoint(self):
        """GET /v1/ping returns 200 OK without requiring authentication."""
        response = client.get("/v1/ping")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "message": "pong"}

    def test_health_endpoint(self):
        """GET /v1/health returns system and database status."""
        response = client.get("/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "database" in data
        assert "version" in data

    def test_analyze_requires_api_key(self):
        """POST /v1/analyze rejects requests with missing or invalid API key."""
        payload = [{
            "id": "t1",
            "platform": "reddit",
            "username": "tester",
            "text": "Hello world"
        }]
        
        # Missing key
        resp_missing = client.post("/v1/analyze", json=payload)
        assert resp_missing.status_code == 401
        
        # Invalid key
        resp_invalid = client.post(
            "/v1/analyze",
            json=payload,
            headers={"X-API-Key": "invalid_wrong_key"}
        )
        assert resp_invalid.status_code == 401

    def test_analyze_valid_payload_returns_immediate_stage1_2_results(self):
        """
        POST /v1/analyze returns immediate analysis results with
        network_analysis: 'pending' (Stage 3 offloaded).
        """
        payload = [
            {
                "id": "api_test_01",
                "platform": "reddit",
                "username": "generic_user9921",
                "text": "Furthermore, in conclusion this tapestry is vital.",
                "followers": 10,
                "following": 500
            }
        ]
        response = client.post(
            "/v1/analyze",
            json=payload,
            headers={"X-API-Key": VALID_API_KEY}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["network_analysis"] == "pending"
        assert len(data["results"]) == 1
        
        res = data["results"][0]
        assert res["id"] == "api_test_01"
        assert res["label"] in ("HUMAN", "AI_GENERATED", "SUSPICIOUS", "BOT_NETWORK")
        assert 0.0 <= res["confidence"] <= 1.0
        assert res["cluster_id"] is None

    def test_cluster_polling_endpoint(self):
        """GET /v1/cluster/{item_id} retrieves cluster info or pending status."""
        response = client.get(
            "/v1/cluster/some_unknown_item_id",
            headers={"X-API-Key": VALID_API_KEY}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "pending"
        assert data["cluster_id"] is None

    def test_dashboard_stats_endpoint(self):
        """GET /v1/stats returns aggregated metrics."""
        response = client.get(
            "/v1/stats",
            headers={"X-API-Key": VALID_API_KEY}
        )
        assert response.status_code == 200
        data = response.json()
        assert "total_analyzed" in data
        assert "by_label" in data
        assert "by_platform" in data

    def test_clusters_explorer_endpoint(self):
        """Step 35: GET /v1/clusters returns list of detected clusters."""
        response = client.get(
            "/v1/clusters",
            headers={"X-API-Key": VALID_API_KEY}
        )
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_cross_platform_links_endpoint(self):
        """Step 36: GET /v1/cross_platform_links returns multi-platform campaigns."""
        response = client.get(
            "/v1/cross_platform_links",
            headers={"X-API-Key": VALID_API_KEY}
        )
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_feedback_submission_endpoint(self):
        """Step 38: POST /v1/feedback logs thumbs-up / down feedback."""
        feedback_payload = {
            "item_id": "test_item_fb_01",
            "label": "AI_GENERATED",
            "is_correct": True,
            "feedback_text": "Accurate detection",
            "platform": "reddit"
        }
        response = client.post(
            "/v1/feedback",
            json=feedback_payload,
            headers={"X-API-Key": VALID_API_KEY}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "Feedback recorded" in data["message"]

    def test_evidence_export_endpoint(self):
        """Step 37: GET /v1/export/evidence returns structured forensic export JSON."""
        response = client.get(
            "/v1/export/evidence",
            headers={"X-API-Key": VALID_API_KEY}
        )
        assert response.status_code == 200
        data = response.json()
        assert "detection_results" in data
        assert "clusters" in data
        assert "cross_platform_connections" in data
        assert "exported_at" in data
