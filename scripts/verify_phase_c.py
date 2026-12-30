import sys
import os
import json

sys.path.insert(0, os.path.abspath("backend"))

print("=== VERIFYING PHASE C STAGE 1 (PROFILE SCORING) ===")

try:
    from fastapi.testclient import TestClient
    from app.main import app
    from app.models.schemas import ItemPayload
    from app.services.stage1_profile import evaluate_profile_score

    client = TestClient(app)

    # 1. Test direct Stage 1 Profile module
    item_ratio = ItemPayload(
        id="p1", platform="twitter", username="normal_user", text="hello",
        post_url="http", timestamp="now", followers=0, following=800
    )
    score1, flags1 = evaluate_profile_score(item_ratio)
    assert score1 >= 0.40, f"Expected ratio score >= 0.40, got {score1}"
    assert any("followers" in f for f in flags1), "Ratio flag missing"
    print(f"[OK] Follower/Following ratio test passed: score={score1}, flags={flags1}")

    item_handle = ItemPayload(
        id="p2", platform="twitter", username="alex994821", text="hello",
        post_url="http", timestamp="now"
    )
    score2, flags2 = evaluate_profile_score(item_handle)
    assert score2 >= 0.35, f"Expected handle score >= 0.35, got {score2}"
    assert any("trailing" in f for f in flags2), "Trailing digits flag missing"
    print(f"[OK] Handle structure test passed: score={score2}, flags={flags2}")

    # 2. Test API integration /v1/analyze with Stage 1 profile payloads
    sample_items = [
        {
            "id": "c1_organic",
            "platform": "youtube",
            "username": "tech_reviewer",
            "text": "Great video on modern software architecture!",
            "post_url": "https://youtube.com/watch?v=1",
            "timestamp": "2026-08-13T12:00:00Z"
        },
        {
            "id": "c2_mass_following",
            "platform": "twitter",
            "username": "crypto_promo_bot",
            "text": "Check out this new launch!",
            "post_url": "https://twitter.com/user/status/1",
            "timestamp": "2026-08-13T12:01:00Z",
            "followers": 2,
            "following": 2500
        },
        {
            "id": "c3_generic_handle",
            "platform": "reddit",
            "username": "user8839210",
            "text": "Interesting perspective.",
            "post_url": "https://reddit.com/r/test",
            "timestamp": "2026-08-13T12:02:00Z"
        }
    ]

    res = client.post(
        "/v1/analyze",
        headers={"X-API-Key": "did_dev_key_secret"},
        json=sample_items
    )
    assert res.status_code == 200, f"API error: {res.text}"
    results = res.json()["results"]
    assert len(results) == 3, f"Expected 3 results, got {len(results)}"

    results_map = {r["id"]: r for r in results}

    # Verify organic -> HUMAN
    assert results_map["c1_organic"]["label"] == "HUMAN"
    
    # Verify mass_following -> BOT_NETWORK or SUSPICIOUS with profile flags
    assert results_map["c2_mass_following"]["label"] in ["BOT_NETWORK", "SUSPICIOUS"]
    assert any("following" in f for f in results_map["c2_mass_following"]["explanation"]["features_triggered"])
    
    # Verify generic_handle -> SUSPICIOUS or BOT_NETWORK
    assert results_map["c3_generic_handle"]["label"] in ["SUSPICIOUS", "BOT_NETWORK"]
    assert any("handle" in f for f in results_map["c3_generic_handle"]["explanation"]["features_triggered"])

    print("\n=== PHASE C STAGE 1 VERIFICATION SUCCESSFUL ===")

except Exception as e:
    print(f"\n[ERROR] Phase C Verification failed: {e}")
    sys.exit(1)
