import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.rate_limiter import rate_limiter

client = TestClient(app)

class TestInspectEndpoints:
    def test_health_endpoint(self):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "database" in data

    def test_inspect_single_social_comment(self):
        payload = {
            "platform": "youtube",
            "content_type": "comment",
            "text": "Great tutorial on Python backend development! Thanks for sharing.",
            "author_handle": "learner_coder",
            "followers": 50,
            "following": 100
        }
        response = client.post("/api/v1/inspect", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        result = data["result"]
        assert result["platform"] == "youtube"
        assert result["content_type"] == "comment"
        assert result["label"] == "HUMAN"
        assert "engine_scores" in result
        assert "tier" in result
        assert result["tier"] == "LOW"

    def test_inspect_single_ajio_review(self):
        payload = {
            "platform": "ajio",
            "content_type": "review",
            "text": "Free product in exchange for honest review! Contact seller on whatsapp +919876543210 for free items!",
            "author_handle": "PromoBot",
            "rating": 5.0,
            "product_id": "ajio_shirt_101",
            "product_name": "Casual Denim Shirt",
            "verified_purchase": False
        }
        response = client.post("/api/v1/inspect", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        result = data["result"]
        assert result["platform"] == "ajio"
        assert result["content_type"] == "review"
        assert result["product_id"] == "ajio_shirt_101"
        assert result["label"] in ("BOT_NETWORK", "SUSPICIOUS")
        assert result["tier"] in ("HIGH", "CRITICAL", "MEDIUM")
        assert result["engine_scores"]["content_bot_score"] > 0

    def test_inspect_batch_mixed_platforms(self):
        payload = {
            "items": [
                {
                    "platform": "reddit",
                    "content_type": "comment",
                    "text": "Check out this open source library on GitHub.",
                    "author_handle": "dev_dan"
                },
                {
                    "platform": "ajio",
                    "content_type": "review",
                    "text": "Furthermore, it is vital to note that this technological tapestry fosters quality. In conclusion, an excellent garment.",
                    "author_handle": "ScholarShopper",
                    "rating": 5.0,
                    "product_id": "ajio_shoes_202",
                    "verified_purchase": True
                }
            ]
        }
        response = client.post("/api/v1/inspect/batch", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["total"] == 2
        assert len(data["results"]) == 2
        assert data["results"][0]["platform"] == "reddit"
        assert data["results"][1]["platform"] == "ajio"
        assert data["results"][1]["label"] in ("AI_GENERATED", "SUSPICIOUS")

    def test_product_summary_endpoint(self):
        # 1. Post reviews for a product
        p_id = "test_jacket_999"
        client.post("/api/v1/inspect", json={
            "platform": "ajio",
            "content_type": "review",
            "text": "Really warm jacket, fits true to size.",
            "author_handle": "Buyer1",
            "rating": 4.0,
            "product_id": p_id,
            "product_name": "Winter Puffer Jacket",
            "verified_purchase": True
        })
        client.post("/api/v1/inspect", json={
            "platform": "ajio",
            "content_type": "review",
            "text": "DM me for free vouchers! 100% original promo codes here!",
            "author_handle": "SpamBot",
            "rating": 5.0,
            "product_id": p_id,
            "product_name": "Winter Puffer Jacket",
            "verified_purchase": False
        })

        # 2. Get product summary
        response = client.get(f"/api/v1/product/ajio/{p_id}/summary")
        assert response.status_code == 200
        data = response.json()
        assert data["platform"] == "ajio"
        assert data["product_id"] == p_id
        assert data["total_reviews"] >= 2
        assert data["human_count"] >= 1
        assert "integrity_score" in data
        assert "fake_review_percentage" in data

    def test_product_summary_not_found(self):
        response = client.get("/api/v1/product/ajio/non_existent_product_xyz/summary")
        assert response.status_code == 404

    def test_clusters_endpoints(self):
        # List all clusters
        response = client.get("/api/v1/clusters")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

        # Get specific cluster (cluster 999999 should 404)
        response_specific = client.get("/api/v1/clusters/999999")
        assert response_specific.status_code == 404

    def test_feedback_endpoint(self):
        fb_payload = {
            "item_id": "test_item_fb_1",
            "label": "AI_GENERATED",
            "is_correct": True,
            "feedback_text": "Accurately flagged ChatGPT review",
            "platform": "ajio"
        }
        response = client.post("/api/v1/feedback", json=fb_payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"

    def test_cors_headers_present(self):
        response = client.options(
            "/api/v1/inspect",
            headers={
                "Origin": "chrome-extension://abcdefghijklmnop",
                "Access-Control-Request-Method": "POST"
            }
        )
        assert "access-control-allow-origin" in response.headers

    def test_rate_limiter_exceeded_error_response(self):
        # Configure a test rate limiter with 3 rpm
        rate_limiter.requests.clear()
        rate_limiter.rpm = 3
        test_headers = {"x-client-id": "stress_test_client"}

        # 3 requests succeed
        for _ in range(3):
            r = client.get("/api/v1/clusters", headers=test_headers)
            assert r.status_code == 200

        # 4th request triggers 429 RateLimitExceeded with clear error detail
        r_blocked = client.get("/api/v1/clusters", headers=test_headers)
        assert r_blocked.status_code == 429
        data = r_blocked.json()
        assert data["status"] == "error"
        assert data["error"] == "RateLimitExceeded"
        assert "Maximum 3 requests per minute" in data["detail"]
        assert "retry_after" in data
        assert "Retry-After" in r_blocked.headers

        # Restore rate limiter default
        rate_limiter.rpm = 120
        rate_limiter.requests.clear()

    def test_legacy_endpoint_remains_functional(self):
        # Ensure /v1/ping and /v1/analyze are unchanged
        ping = client.get("/v1/ping")
        assert ping.status_code == 200
        assert ping.json()["message"] == "pong"
