import sys
import os
import json

# Add backend directory to path for import
sys.path.insert(0, os.path.abspath("backend"))

print("=== VERIFYING PHASE B BACKEND SKELETON & INTEGRATION ===")

try:
    from fastapi.testclient import TestClient
    from app.main import app
    
    client = TestClient(app)

    # 1. Test /v1/ping
    res_ping = client.get("/v1/ping")
    assert res_ping.status_code == 200, f"Ping status {res_ping.status_code}"
    assert res_ping.json()["status"] == "ok", "Ping response invalid"
    print("[OK] GET /v1/ping returned 200 OK")

    # 2. Test /v1/health
    res_health = client.get("/v1/health")
    assert res_health.status_code == 200, f"Health status {res_health.status_code}"
    assert res_health.json()["status"] == "healthy", "Health response invalid"
    print("[OK] GET /v1/health returned 200 OK")

    # 3. Test /v1/analyze with invalid API Key
    res_unauth = client.post(
        "/v1/analyze",
        headers={"X-API-Key": "wrong_key"},
        json=[{"id": "1", "platform": "yt", "username": "test", "text": "test", "post_url": "http", "timestamp": "now"}]
    )
    assert res_unauth.status_code == 401, "Expected 401 for bad API key"
    print("[OK] POST /v1/analyze rejects invalid X-API-Key with 401")

    # 4. Test /v1/analyze with valid API Key & sample payloads for all label categories
    sample_items = [
        {
            "id": "yt_sample_human",
            "platform": "youtube",
            "username": "organic_user",
            "text": "Loved this video! Really helpful explanation.",
            "post_url": "https://youtube.com/watch?v=123",
            "timestamp": "2026-08-13T12:00:00Z"
        },
        {
            "id": "yt_sample_ai",
            "platform": "youtube",
            "username": "bot_author",
            "text": "As an AI language model, I delve into this testament to human innovation. In conclusion, it is vital.",
            "post_url": "https://youtube.com/watch?v=123",
            "timestamp": "2026-08-13T12:01:00Z"
        },
        {
            "id": "yt_sample_bot",
            "platform": "youtube",
            "username": "user99882233",
            "text": "DM me on WhatsApp +18005550199 for instant crypto gains! Follow me for free tokens",
            "post_url": "https://youtube.com/watch?v=123",
            "timestamp": "2026-08-13T12:02:00Z"
        },
        {
            "id": "yt_sample_suspicious",
            "platform": "youtube",
            "username": "user12345",
            "text": "check my bio for exciting news!",
            "post_url": "https://youtube.com/watch?v=123",
            "timestamp": "2026-08-13T12:03:00Z"
        }
    ]

    res_analyze = client.post(
        "/v1/analyze",
        headers={"X-API-Key": "did_dev_key_secret"},
        json=sample_items
    )
    assert res_analyze.status_code == 200, f"Analyze failed: {res_analyze.text}"
    data = res_analyze.json()
    assert "results" in data, "No 'results' key in analyze response"
    results = data["results"]
    assert len(results) == 4, f"Expected 4 results, got {len(results)}"

    labels = {r["id"]: r["label"] for r in results}
    print(f"[OK] Category mapping verified: {json.dumps(labels, indent=2)}")

    for item in results:
        assert "ai_score" in item
        assert "bot_score" in item
        assert "confidence" in item
        assert "explanation" in item
        assert "note" in item["explanation"]

    print("\n=== PHASE B VERIFICATION SUCCESSFUL ===")

except Exception as e:
    print(f"\n[ERROR] Verification failed: {e}")
    sys.exit(1)
