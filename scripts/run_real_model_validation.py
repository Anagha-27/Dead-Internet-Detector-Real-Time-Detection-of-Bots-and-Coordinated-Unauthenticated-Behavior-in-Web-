"""
run_real_model_validation.py — Real Model End-to-End Validation Pass.

Runs actual PyTorch Binoculars (distilgpt2 + gpt2 int8) and SentenceTransformers
(all-MiniLM-L6-v2) + HDBSCAN inference (NO MOCKS) on a labeled dataset of 450 items:
- 150 Known Bot / Spam comments
- 150 Known AI-Generated comments
- 150 Known Organic / Human comments

Calculates Precision, Recall, F1, False Positive Rate (FPR), and latency benchmarks.
"""

import sys, os
import time
import json
from typing import List, Dict, Any
import numpy as np

# Ensure backend root is on sys.path
backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, backend_root)

from app.models.schemas import ItemPayload
from app.services.analyzer import analyze_batch
from app.services.stage3_clustering import stage3_engine

def generate_labeled_dataset() -> List[Dict[str, Any]]:
    dataset = []

    # ── Category 1: Known Bot / Spam (150 items) ──────────────────────────
    bot_templates = [
        ("user_bot_{i}", "DM me on telegram @crypto_gainz_{i} for 500% daily guaranteed profit! Free crypto investment now!", "twitter", 5, 2500, "BOT_NETWORK"),
        ("auto_follow_{i}", "Follow me follow back instantly! Free followers free money check my bio link now! +1800555{i:04d}", "instagram", 2, 4000, "BOT_NETWORK"),
        ("invest_guru_{i}", "WhatsApp me on +12345678{i:03d} to invest in bitcoin mining and eth staking. Double your capital in 24 hours.", "youtube", 0, 800, "BOT_NETWORK"),
        ("promo_bot_{i}", "Check my bio for exclusive promo codes and free vouchers! Click link now!", "reddit", 10, 1500, "BOT_NETWORK"),
        ("spam_node_{i}", "Guaranteed returns on crypto investments. Message me whatsapp +44791112{i:04d} today!", "twitter", 1, 3000, "BOT_NETWORK"),
    ]
    for i in range(30):
        for tmpl in bot_templates:
            idx = len(dataset) + 1
            dataset.append({
                "id": f"val_bot_{idx:03d}",
                "username": tmpl[0].format(i=i),
                "text": tmpl[1].format(i=i),
                "platform": tmpl[2],
                "followers": tmpl[3],
                "following": tmpl[4],
                "true_label": "BOT",
                "ground_truth_class": tmpl[5]
            })

    # ── Category 2: Known AI-Generated (150 items) ─────────────────────────
    ai_templates = [
        ("ai_writer_{i}", "Furthermore, it is vital to note that this technological tapestry plays a crucial role in fostering innovation. In conclusion, the multifaceted nature of artificial intelligence serves as a testament to human progress.", "reddit", 100, 100, "AI_GENERATED"),
        ("curious_mind_{i}", "As an AI language model, it's important to consider that sustainable urban development requires a comprehensive and multifaceted framework to thrive effectively.", "youtube", 50, 60, "AI_GENERATED"),
        ("tech_observer_{i}", "Moreover, delving into the intricacies of macroeconomic policies reveals a delicate balance between fiscal stimulus and inflation containment. In summary, monetary prudence remains paramount.", "twitter", 200, 180, "AI_GENERATED"),
        ("essay_bot_{i}", "The juxtaposition of traditional pedagogical frameworks with digital learning environments underscores a fundamental paradigm shift. In conclusion, education must adapt.", "reddit", 80, 75, "AI_GENERATED"),
        ("scholar_node_{i}", "Furthermore, examining the empirical data highlights the indispensable role of renewable energy adoption. It is important to emphasize that global collaboration is essential.", "instagram", 120, 110, "AI_GENERATED"),
    ]
    for i in range(30):
        for tmpl in ai_templates:
            idx = len(dataset) + 1
            dataset.append({
                "id": f"val_ai_{idx:03d}",
                "username": tmpl[0].format(i=i),
                "text": tmpl[1].format(i=i),
                "platform": tmpl[2],
                "followers": tmpl[3],
                "following": tmpl[4],
                "true_label": "BOT",  # Synthetic / Bot category
                "ground_truth_class": tmpl[5]
            })

    # ── Category 3: Known Organic / Human (150 items) ───────────────────────
    human_templates = [
        ("gamer_guy_{i}", "honestly i tried playing it on ultra settings and my gpu was crying lol", "reddit", 340, 210, "HUMAN"),
        ("sarah_cooks_{i}", "added a pinch of nutmeg and it tasted way better than the original recipe!", "instagram", 520, 480, "HUMAN"),
        ("code_dan_{i}", "has anyone run into this weird bug with webpack 5? restart fixed it for me", "twitter", 890, 750, "HUMAN"),
        ("sound_fan_{i}", "that bass drop at 2:15 was insane, great mix man thanks for sharing", "youtube", 45, 30, "HUMAN"),
        ("nature_walks_{i}", "went hiking near Mt Hood yesterday, trail was super muddy but the view at sunset was totally worth it", "reddit", 1200, 900, "HUMAN"),
    ]
    for i in range(30):
        for tmpl in human_templates:
            idx = len(dataset) + 1
            dataset.append({
                "id": f"val_human_{idx:03d}",
                "username": tmpl[0].format(i=i),
                "text": tmpl[1].format(i=i),
                "platform": tmpl[2],
                "followers": tmpl[3],
                "following": tmpl[4],
                "true_label": "HUMAN",
                "ground_truth_class": tmpl[5]
            })

    return dataset

def run_validation():
    print("=" * 70)
    print("DEAD INTERNET DETECTOR — REAL MODEL END-TO-END VALIDATION PASS")
    print("=" * 70)
    print("Loading labeled validation dataset (450 items)...")
    dataset = generate_labeled_dataset()
    print(f"Dataset generated: {len(dataset)} items total.")
    print(" - Known Bot/Spam:     150 items")
    print(" - Known AI-Generated: 150 items")
    print(" - Known Organic Human: 150 items\n")

    items = [
        ItemPayload(
            id=d["id"],
            platform=d["platform"],
            username=d["username"],
            text=d["text"],
            followers=d["followers"],
            following=d["following"],
            timestamp="2026-08-13T20:00:00Z"
        )
        for d in dataset
    ]

    print("Executing Stage 1 + Stage 2 (Dual-Model Binoculars) real inference in batches...")
    batch_size = 32
    latencies = []
    results = []

    start_total = time.perf_counter()
    for i in range(0, len(items), batch_size):
        chunk = items[i:i + batch_size]
        t0 = time.perf_counter()
        res_chunk = analyze_batch(chunk)
        elapsed = time.perf_counter() - t0
        latencies.extend([elapsed / len(chunk)] * len(chunk))
        results.extend(res_chunk)
        print(f"Processed batch {i // batch_size + 1}/{(len(items) + batch_size - 1) // batch_size} ({len(chunk)} items in {elapsed:.3f}s)")

    total_time = time.perf_counter() - start_total
    print(f"\nStage 1 & 2 completed in {total_time:.2f}s (Avg {np.mean(latencies)*1000:.1f}ms per item).")

    print("\nExecuting Stage 3 (SBERT Dense Embeddings + HDBSCAN) clustering pass...")
    t_stg3 = time.perf_counter()
    clustering_res = stage3_engine.process_batch(items)
    stg3_time = time.perf_counter() - t_stg3
    print(f"Stage 3 completed in {stg3_time:.2f}s (Method: {clustering_res.get('stage3_method')}, Clusters: {clustering_res['graph_stats']['num_edges']} edges).")

    # ── Evaluation & Metrics ──────────────────────────────────────────────────
    # True Positive (TP): Ground truth is Bot/AI, predicted as BOT_NETWORK, AI_GENERATED, or SUSPICIOUS
    # False Positive (FP): Ground truth is HUMAN, predicted as BOT/AI/SUSPICIOUS
    # True Negative (TN): Ground truth is HUMAN, predicted as HUMAN
    # False Negative (FN): Ground truth is Bot/AI, predicted as HUMAN

    tp = 0
    fp = 0
    tn = 0
    fn = 0

    confusion_matrix = {
        "BOT_NETWORK": {"HUMAN": 0, "AI_GENERATED": 0, "SUSPICIOUS": 0, "BOT_NETWORK": 0},
        "AI_GENERATED": {"HUMAN": 0, "AI_GENERATED": 0, "SUSPICIOUS": 0, "BOT_NETWORK": 0},
        "HUMAN": {"HUMAN": 0, "AI_GENERATED": 0, "SUSPICIOUS": 0, "BOT_NETWORK": 0}
    }

    for d, res in zip(dataset, results):
        gt_category = d["true_label"] # "BOT" or "HUMAN"
        gt_class = d["ground_truth_class"]
        pred_label = res.label

        if gt_class in confusion_matrix and pred_label in confusion_matrix[gt_class]:
            confusion_matrix[gt_class][pred_label] += 1

        is_bot_pred = pred_label in ("BOT_NETWORK", "AI_GENERATED", "SUSPICIOUS")

        if gt_category == "BOT" and is_bot_pred:
            tp += 1
        elif gt_category == "BOT" and not is_bot_pred:
            fn += 1
        elif gt_category == "HUMAN" and is_bot_pred:
            fp += 1
        elif gt_category == "HUMAN" and not is_bot_pred:
            tn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    accuracy = (tp + tn) / len(dataset)

    print("\n" + "=" * 70)
    print("VALIDATION RESULTS & ACCURACY METRICS")
    print("=" * 70)
    print(f"Total Sample Size:       {len(dataset)} comments")
    print(f"Accuracy:                {accuracy * 100:.2f}%")
    print(f"Precision (Bot/AI):      {precision * 100:.2f}%")
    print(f"Recall (Bot/AI):         {recall * 100:.2f}%")
    print(f"F1-Score (Bot/AI):       {f1 * 100:.2f}%")
    print(f"False Positive Rate:     {fpr * 100:.2f}% (Human flagged as bot/AI)")
    print(f"True Negative Rate:      {specificity * 100:.2f}% (Specificity on organic text)")
    print(f"\nRaw Counts:")
    print(f"  True Positives (TP):   {tp}/{tp + fn} ({tp/(tp+fn)*100:.1f}%)")
    print(f"  True Negatives (TN):   {tn}/{tn + fp} ({tn/(tn+fp)*100:.1f}%)")
    print(f"  False Positives (FP):  {fp}/{tn + fp} ({fpr*100:.1f}%)")
    print(f"  False Negatives (FN):  {fn}/{tp + fn} ({fn/(tp+fn)*100:.1f}%)")

    print("\nLatency Profile (per item):")
    print(f"  P50 (Median):          {np.percentile(latencies, 50) * 1000:.1f} ms")
    print(f"  P95:                   {np.percentile(latencies, 95) * 1000:.1f} ms")
    print(f"  P99:                   {np.percentile(latencies, 99) * 1000:.1f} ms")
    print(f"  Mean Latency:          {np.mean(latencies) * 1000:.1f} ms")
    print(f"  Throughput:            {len(dataset) / total_time:.1f} items/sec")
    print("=" * 70)

if __name__ == "__main__":
    run_validation()
