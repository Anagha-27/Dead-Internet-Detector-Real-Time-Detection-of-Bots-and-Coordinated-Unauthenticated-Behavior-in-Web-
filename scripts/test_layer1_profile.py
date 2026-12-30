"""
test_layer1_profile.py — Layer 1 (Stage 1 Profile Engine) Calibration & Test Suite.

Evaluates Stage 1 performance on diverse account profiles:
- Organic human handles
- Normal users with trailing birth years or random digits
- Bot handles (explicit keywords, high-density random hex/digits)
- Mass-following and abnormal follower/following ratios
"""

import sys, os
backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, backend_root)

from app.models.schemas import ItemPayload
from app.services.stage1_profile import evaluate_profile_score

TEST_PROFILES = [
    # ── Category 1: Organic Human Profiles (Should score <= 0.15) ─────────────
    {"username": "science_lover", "platform": "reddit", "followers": 350, "following": 220, "is_bot": False},
    {"username": "sarah_cooks_1994", "platform": "instagram", "followers": 820, "following": 710, "is_bot": False},
    {"username": "john_dave_2001", "platform": "twitter", "followers": 150, "following": 140, "is_bot": False},
    {"username": "Remarkable-Air-412", "platform": "reddit", "followers": 12, "following": 5, "is_bot": False},
    {"username": "elonmusk", "platform": "twitter", "followers": 150000000, "following": 600, "is_bot": False},
    {"username": "jack", "platform": "twitter", "followers": 6500000, "following": 4500, "is_bot": False},
    {"username": "dave_r", "platform": "youtube", "followers": 50, "following": 30, "is_bot": False},
    {"username": "memeking2003", "platform": "reddit", "followers": 450, "following": 380, "is_bot": False},
    {"username": "normaluser", "platform": "twitter", "followers": 80, "following": 95, "is_bot": False},
    {"username": "audiophile_99", "platform": "youtube", "followers": 15, "following": 10, "is_bot": False},

    # ── Category 2: Definite Bot / Malicious Profiles (Should score >= 0.40) ────
    {"username": "crypto_bot_trader", "platform": "twitter", "followers": 5, "following": 2500, "is_bot": True},
    {"username": "auto_follow_bot99", "platform": "instagram", "followers": 1, "following": 4200, "is_bot": True},
    {"username": "bot_signal_service", "platform": "twitter", "followers": 10, "following": 1500, "is_bot": True},
    {"username": "user88392109", "platform": "twitter", "followers": 0, "following": 650, "is_bot": True},
    {"username": "spam_network_node1", "platform": "reddit", "followers": 2, "following": 3800, "is_bot": True},
    {"username": "free_crypto_bot", "platform": "twitter", "followers": 0, "following": 1200, "is_bot": True},
    {"username": "trader_signals_bot", "platform": "youtube", "followers": 3, "following": 2800, "is_bot": True},
    {"username": "auto_earner_bot", "platform": "instagram", "followers": 0, "following": 5100, "is_bot": True},
]

def run_layer1_test():
    print("=" * 65)
    print("LAYER 1 (STAGE 1: PROFILE ENGINE) CALIBRATION & TEST")
    print("=" * 65)

    correct = 0
    total = len(TEST_PROFILES)
    results = []

    for p in TEST_PROFILES:
        item = ItemPayload(
            id="test",
            platform=p["platform"],
            username=p["username"],
            text="Hello world",
            followers=p["followers"],
            following=p["following"]
        )
        score, flags = evaluate_profile_score(item)
        # Prediction: bot if score >= 0.35
        pred_bot = (score >= 0.35)
        passed = (pred_bot == p["is_bot"])
        if passed:
            correct += 1

        results.append({
            "username": p["username"],
            "expected_bot": p["is_bot"],
            "score": score,
            "pred_bot": pred_bot,
            "passed": passed,
            "flags": flags
        })

    print(f"{'Username':<26} {'Expected':<10} {'Score':<8} {'Pred':<10} {'Status':<8}")
    print("-" * 65)
    for r in results:
        exp_str = "BOT" if r["expected_bot"] else "HUMAN"
        pred_str = "BOT" if r["pred_bot"] else "HUMAN"
        status_str = "PASS" if r["passed"] else "FAIL"
        print(f"{r['username']:<26} {exp_str:<10} {r['score']:<8.2f} {pred_str:<10} {status_str:<8}")

    accuracy = (correct / total) * 100
    print("-" * 65)
    print(f"Layer 1 Accuracy: {accuracy:.1f}% ({correct}/{total})")
    print("=" * 65)
    return accuracy

if __name__ == "__main__":
    run_layer1_test()
