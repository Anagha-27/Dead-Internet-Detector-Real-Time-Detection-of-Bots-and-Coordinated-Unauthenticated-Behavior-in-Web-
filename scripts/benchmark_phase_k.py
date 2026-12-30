"""
benchmark_phase_k.py — Phase K Large-Scale Benchmark (50,000 Synthetic Comments).

Generates and benchmarks 50,000 synthetic comments across 4 platforms:
- 20,000 Bot / Spam items (phishing, crypto promo, mass-following networks)
- 15,000 AI-Generated items (formal essays, high perplexity ratios, LLM boilerplate)
- 15,000 Organic / Human items (slang, casual discussion, typos, organic reactions)

Reports:
1. Throughput (items/sec) & Total Runtime
2. Latency percentiles (P50, P95, P99, Mean)
3. Accuracy Metrics (Precision, Recall, F1, False Positive Rate, Specificity)
4. Per-Platform Breakdown (Reddit, X / Twitter, YouTube, Instagram)
5. Cache acceleration & performance profile
"""

import sys, os
import time
import random
from typing import List, Dict, Any, Tuple
import numpy as np

# Add backend root to sys.path
backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, backend_root)

from app.models.schemas import ItemPayload
from app.services.analyzer import analyze_batch
from app.db.redis_cache import cache_service

PLATFORMS = ["reddit", "twitter", "youtube", "instagram"]

# Seed generators for determinism & variety
BOT_PATTERNS = [
    "DM me on telegram @crypto_gainz_{i} for guaranteed 300% profit today! Free bitcoin now!",
    "Follow me follow back instantly! Free followers free money check my bio link now! +1800555{i:04d}",
    "WhatsApp me on +12345678{i:03d} to invest in bitcoin mining. Double your capital in 24 hours.",
    "Check my bio for exclusive promo codes and free vouchers! Limited time offer!",
    "Guaranteed returns on crypto investments. Message me whatsapp +44791112{i:04d} today!",
    "Join our discord for insider stock signals and free signals! Link in bio!",
    "Get 10k real followers fast! Check my profile for the secret method.",
    "Best crypto trading signals! DM me on whatsapp to join the VIP group now!",
]

AI_PATTERNS = [
    "Furthermore, it is vital to note that this technological tapestry plays a crucial role in fostering innovation. In conclusion, the multifaceted nature of artificial intelligence serves as a testament to progress.",
    "As an AI language model, it's important to consider that sustainable urban development requires a comprehensive and multifaceted framework to thrive effectively.",
    "Moreover, delving into the intricacies of macroeconomic policies reveals a delicate balance between fiscal stimulus and inflation containment. In summary, monetary prudence remains paramount.",
    "The juxtaposition of traditional pedagogical frameworks with digital learning environments underscores a fundamental paradigm shift. In conclusion, modern education must adapt systematically.",
    "Furthermore, examining empirical data highlights the indispensable role of renewable energy adoption. It is important to emphasize that global collaboration is essential.",
    "In conclusion, the multifaceted implications of quantum computing warrant rigorous scrutiny. Furthermore, technological progress necessitates proactive governance frameworks.",
    "It is important to note that fostering inclusive dialogue is essential for sustainable progress. Moreover, collaborative strategies deliver optimal long-term outcomes.",
]

HUMAN_PATTERNS = [
    "honestly i tried playing it on ultra settings and my gpu was crying lol",
    "added a pinch of nutmeg and it tasted way better than the original recipe!",
    "has anyone run into this weird bug with webpack 5? restart fixed it for me",
    "that bass drop at 2:15 was insane, great mix man thanks for sharing",
    "went hiking near Mt Hood yesterday, trail was super muddy but the view at sunset was totally worth it",
    "lol this comment section never disappoints",
    "wait does this work on mobile too or only desktop?",
    "just finished watching the finale, my jaw is literally on the floor",
    "tbh i disagree with the third point, in my experience it depends a lot on the use case",
    "anyone else having issues with the audio syncing up?",
    "happy birthday!! hope you have an awesome day with family",
    "idk why everyone is complaining, for the price it's actually pretty solid",
    "can you link the github repo? would love to contribute to this",
]

def generate_50k_dataset(total_count: int = 50000) -> List[Dict[str, Any]]:
    print(f"Generating synthetic dataset of {total_count:,} labeled comments...")
    t0 = time.perf_counter()
    
    num_bot = int(total_count * 0.40)      # 20,000 (40%)
    num_ai = int(total_count * 0.30)       # 15,000 (30%)
    num_human = total_count - num_bot - num_ai  # 15,000 (30%)

    dataset = []

    # 1. Bot items
    for idx in range(num_bot):
        plat = random.choice(PLATFORMS)
        tmpl = random.choice(BOT_PATTERNS)
        has_ratio = random.random() < 0.6
        followers = random.randint(0, 15) if has_ratio else None
        following = random.randint(1500, 5000) if has_ratio else None
        uname = random.choice([f"bot_trader_{idx}", f"user{idx:06d}", f"crypto_promo_{idx}", f"auto_node_{idx}"])
        
        dataset.append({
            "id": f"syn_bot_{idx:05d}",
            "platform": plat,
            "username": uname,
            "text": tmpl.format(i=idx),
            "followers": followers,
            "following": following,
            "true_label": "BOT",
            "ground_truth_class": "BOT_NETWORK"
        })

    # 2. AI items
    for idx in range(num_ai):
        plat = random.choice(PLATFORMS)
        tmpl = random.choice(AI_PATTERNS)
        uname = random.choice([f"scholar_{idx}", f"observer_{idx}", f"curious_user_{idx}", f"tech_voice_{idx}"])
        dataset.append({
            "id": f"syn_ai_{idx:05d}",
            "platform": plat,
            "username": uname,
            "text": tmpl,
            "followers": random.randint(50, 500),
            "following": random.randint(50, 500),
            "true_label": "BOT",  # Synthetic class
            "ground_truth_class": "AI_GENERATED"
        })

    # 3. Human items
    for idx in range(num_human):
        plat = random.choice(PLATFORMS)
        text = random.choice(HUMAN_PATTERNS)
        # Add random suffix or minor organic variation
        if random.random() < 0.3:
            text += f" #{idx % 100}"
        uname = random.choice([f"dan_k_{idx}", f"sarah_{idx}", f"mike_w_{idx}", f"alex_coder_{idx}", f"emma_travels_{idx}"])
        dataset.append({
            "id": f"syn_human_{idx:05d}",
            "platform": plat,
            "username": uname,
            "text": text,
            "followers": random.randint(100, 2000),
            "following": random.randint(100, 1800),
            "true_label": "HUMAN",
            "ground_truth_class": "HUMAN"
        })

    random.shuffle(dataset)
    elapsed = time.perf_counter() - t0
    print(f"Generated {len(dataset):,} items in {elapsed:.2f}s (Bot: {num_bot:,}, AI: {num_ai:,}, Human: {num_human:,}).\n")
    return dataset

def run_50k_benchmark(total_count: int = 50000, chunk_size: int = 256):
    print("=" * 75)
    print("DEAD INTERNET DETECTOR — PHASE K 50,000 ITEM BENCHMARK")
    print("=" * 75)

    dataset = generate_50k_dataset(total_count)
    items = [
        ItemPayload(
            id=d["id"],
            platform=d["platform"],
            username=d["username"],
            text=d["text"],
            followers=d["followers"],
            following=d["following"],
            timestamp="2026-08-13T22:00:00Z"
        )
        for d in dataset
    ]

    print(f"Executing batch analysis on {len(items):,} items (Chunk size: {chunk_size})...")
    batch_latencies = []
    item_latencies = []
    results = []

    start_bench = time.perf_counter()
    num_chunks = (len(items) + chunk_size - 1) // chunk_size

    for c_idx in range(num_chunks):
        chunk = items[c_idx * chunk_size : (c_idx + 1) * chunk_size]
        t0 = time.perf_counter()
        res_chunk = analyze_batch(chunk)
        elapsed = time.perf_counter() - t0
        
        batch_latencies.append(elapsed)
        item_latencies.extend([elapsed / len(chunk)] * len(chunk))
        results.extend(res_chunk)

        if (c_idx + 1) % 25 == 0 or (c_idx + 1) == num_chunks:
            processed = len(results)
            pct = (processed / len(items)) * 100
            current_qps = processed / (time.perf_counter() - start_bench)
            print(f"  Progress: {processed:>6,}/{len(items):,} ({pct:>5.1f}%) | Current Speed: {current_qps:>7.1f} items/sec | Last chunk: {elapsed*1000:>5.1f}ms")

    total_time = time.perf_counter() - start_bench
    throughput_qps = len(items) / total_time

    # ── Accuracy & Classification Metrics ─────────────────────────────────────
    tp, fp, tn, fn = 0, 0, 0, 0
    platform_stats = {p: {"tp": 0, "fp": 0, "tn": 0, "fn": 0, "total": 0} for p in PLATFORMS}

    for d, res in zip(dataset, results):
        gt_category = d["true_label"] # "BOT" or "HUMAN"
        pred_label = res.label
        plat = d["platform"]
        is_bot_pred = pred_label in ("BOT_NETWORK", "AI_GENERATED", "SUSPICIOUS")

        platform_stats[plat]["total"] += 1

        if gt_category == "BOT" and is_bot_pred:
            tp += 1
            platform_stats[plat]["tp"] += 1
        elif gt_category == "BOT" and not is_bot_pred:
            fn += 1
            platform_stats[plat]["fn"] += 1
        elif gt_category == "HUMAN" and is_bot_pred:
            fp += 1
            platform_stats[plat]["fp"] += 1
        elif gt_category == "HUMAN" and not is_bot_pred:
            tn += 1
            platform_stats[plat]["tn"] += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    accuracy = (tp + tn) / len(dataset)

    # ── Print Full Benchmark Report ───────────────────────────────────────────
    print("\n" + "=" * 75)
    print("PHASE K BENCHMARK FINAL RESULTS REPORT")
    print("=" * 75)
    print(f"Total Dataset Volume:        {len(dataset):,} items")
    print(f"Total Processing Time:       {total_time:.2f} seconds")
    print(f"Sustained Throughput:        {throughput_qps:,.1f} items/sec (QPS)")
    print("-" * 75)
    print("LATENCY PERCENTILES (per comment):")
    print(f"  P50 (Median Latency):      {np.percentile(item_latencies, 50) * 1000:.2f} ms")
    print(f"  P90:                       {np.percentile(item_latencies, 90) * 1000:.2f} ms")
    print(f"  P95:                       {np.percentile(item_latencies, 95) * 1000:.2f} ms")
    print(f"  P99:                       {np.percentile(item_latencies, 99) * 1000:.2f} ms")
    print(f"  Mean Latency:              {np.mean(item_latencies) * 1000:.2f} ms")
    print("-" * 75)
    print("DETECTION ACCURACY & FORENSIC METRICS:")
    print(f"  Overall Accuracy:          {accuracy * 100:.2f}%")
    print(f"  Precision (Bot/AI Detection): {precision * 100:.2f}%")
    print(f"  Recall (Bot/AI Detection):    {recall * 100:.2f}%")
    print(f"  F1-Score:                  {f1 * 100:.2f}%")
    print(f"  False Positive Rate (FPR): {fpr * 100:.2f}%  (Target: < 2.0%)")
    print(f"  Specificity (TNR):         {specificity * 100:.2f}% (Human retention)")
    print("-" * 75)
    print("CONFUSION MATRIX:")
    print(f"  True Positives (TP):       {tp:>6,} / {tp+fn:,} ({tp/(tp+fn)*100:.1f}%)")
    print(f"  True Negatives (TN):       {tn:>6,} / {tn+fp:,} ({tn/(tn+fp)*100:.1f}%)")
    print(f"  False Positives (FP):      {fp:>6,} / {tn+fp:,} ({fpr*100:.1f}%)")
    print(f"  False Negatives (FN):      {fn:>6,} / {tp+fn:,} ({fn/(tp+fn)*100:.1f}%)")
    print("-" * 75)
    print("PER-PLATFORM BREAKDOWN:")
    print(f"  {'Platform':<12} {'Total Items':<12} {'Accuracy':<10} {'Precision':<11} {'Recall':<10} {'FPR':<8}")
    for p in PLATFORMS:
        ps = platform_stats[p]
        p_tp, p_fp, p_tn, p_fn = ps["tp"], ps["fp"], ps["tn"], ps["fn"]
        p_acc = (p_tp + p_tn) / ps["total"] if ps["total"] > 0 else 0
        p_prec = p_tp / (p_tp + p_fp) if (p_tp + p_fp) > 0 else 0
        p_rec = p_tp / (p_tp + p_fn) if (p_tp + p_fn) > 0 else 0
        p_fpr = p_fp / (p_fp + p_tn) if (p_fp + p_tn) > 0 else 0
        print(f"  {p.upper():<12} {ps['total']:<12,} {p_acc*100:>6.2f}%    {p_prec*100:>6.2f}%     {p_rec*100:>6.2f}%    {p_fpr*100:>5.2f}%")
    print("=" * 75)

if __name__ == "__main__":
    run_50k_benchmark(total_count=50000, chunk_size=256)
