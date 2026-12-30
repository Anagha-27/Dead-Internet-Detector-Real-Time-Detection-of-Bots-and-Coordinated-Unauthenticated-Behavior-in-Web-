"""
test_layer3_clustering.py — Layer 3 (Stage 3 Network & Graph Clustering Engine) Test Suite.

Evaluates:
1. Coordinated bot network clustering (must group into Cluster ID)
2. Organic diverse comments (must remain unclustered noise, cluster_id=None)
3. SBERT dense embeddings & multi-signal graph edge construction
"""

import sys, os
backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, backend_root)

from app.models.schemas import ItemPayload
from app.services.stage3_clustering import stage3_engine

def run_layer3_test():
    print("=" * 70)
    print("LAYER 3 (STAGE 3: NETWORK & GRAPH CLUSTERING ENGINE) CALIBRATION & TEST")
    print("=" * 70)

    # ── Test Batch 1: Coordinated Bot Network (5 bots, slightly varied spam text, tight time window)
    bot_campaign = [
        ItemPayload(id="bot_1", platform="twitter", username="trader_alpha_1",
                    text="DM me on telegram @crypto_profit_99 for 500% daily guaranteed profit! Free crypto investment now!",
                    timestamp="2026-11-17T12:00:00Z"),
        ItemPayload(id="bot_2", platform="twitter", username="trader_alpha_2",
                    text="DM me on telegram @crypto_profit_99 for 500% daily guaranteed profit! Free bitcoin investment now!",
                    timestamp="2026-11-17T12:01:30Z"),
        ItemPayload(id="bot_3", platform="twitter", username="trader_alpha_3",
                    text="Message me on telegram @crypto_profit_99 for 500% daily guaranteed returns! Free crypto investment!",
                    timestamp="2026-11-17T12:02:15Z"),
        ItemPayload(id="bot_4", platform="twitter", username="trader_alpha_4",
                    text="DM me on telegram @crypto_profit_99 for 500% guaranteed profit! Free ethereum investment now!",
                    timestamp="2026-11-17T12:03:00Z"),
    ]

    # ── Test Batch 2: Organic Human Comments (Different topics, natural text)
    organic_comments = [
        ItemPayload(id="hum_1", platform="youtube", username="chef_mike",
                    text="The sourdough hydration technique you demonstrated at 4:15 made all the difference in my loaf.",
                    timestamp="2026-11-17T12:00:00Z"),
        ItemPayload(id="hum_2", platform="youtube", username="gamer_dan",
                    text="Has anyone tried playing the new patch on Linux with Proton? Audio stuttered for me on Fedora.",
                    timestamp="2026-11-17T12:05:00Z"),
        ItemPayload(id="hum_3", platform="youtube", username="traveler_jen",
                    text="We visited the national park last spring. Best sunset view was definitely from the eastern ridge trail.",
                    timestamp="2026-11-17T12:15:00Z"),
        ItemPayload(id="hum_4", platform="youtube", username="student_alex",
                    text="Can someone explain the third theorem covered in the lecture? The proof skipped step two.",
                    timestamp="2026-11-17T12:30:00Z"),
    ]

    all_items = bot_campaign + organic_comments
    print(f"Processing combined batch of {len(all_items)} items ({len(bot_campaign)} coordinated bots, {len(organic_comments)} organic humans)...")

    res = stage3_engine.process_batch(all_items)
    clusters = res.get("clusters", [])
    graph_stats = res.get("graph_stats", {})
    method = res.get("stage3_method", "unknown")

    print(f"\nStage 3 Method: {method}")
    print(f"Graph Nodes: {graph_stats.get('num_nodes')}, Graph Edges: {graph_stats.get('num_edges')}")
    print("-" * 70)
    print(f"{'Item ID':<10} {'Type':<12} {'Cluster ID':<15} {'Status':<8}")
    print("-" * 70)

    bot_pass = 0
    hum_pass = 0

    # Bots should have a valid cluster_id (not None), and ideally share the same cluster_id
    bot_cluster_ids = []
    for item in bot_campaign:
        item_entry = clusters.get(item.id, {})
        cid = item_entry.get("cluster_id") if isinstance(item_entry, dict) else item_entry
        bot_cluster_ids.append(cid)
        is_clustered = (cid is not None)
        status = "PASS" if is_clustered else "FAIL"
        if is_clustered: bot_pass += 1
        print(f"{item.id:<10} {'BOT':<12} {str(cid):<15} {status:<8}")

    # Organic humans should NOT be clustered (cid is None)
    for item in organic_comments:
        item_entry = clusters.get(item.id, {})
        cid = item_entry.get("cluster_id") if isinstance(item_entry, dict) else item_entry
        is_isolated = (cid is None)
        status = "PASS" if is_isolated else "FAIL"
        if is_isolated: hum_pass += 1
        print(f"{item.id:<10} {'HUMAN':<12} {str(cid):<15} {status:<8}")

    print("-" * 70)
    print(f"Bot Cluster Detection Rate: {bot_pass}/{len(bot_campaign)} ({bot_pass/len(bot_campaign)*100:.1f}%)")
    print(f"Human Noise Isolation Rate: {hum_pass}/{len(organic_comments)} ({hum_pass/len(organic_comments)*100:.1f}%)")
    all_passed = (bot_pass == len(bot_campaign) and hum_pass == len(organic_comments))
    print(f"Layer 3 Overall Status: {'PASS' if all_passed else 'NEEDS CALIBRATION'}")
    print("=" * 70)
    return all_passed

if __name__ == "__main__":
    run_layer3_test()
