"""
build_ground_truth_sample.py

Step 1 of the ground-truth evaluation pipeline.

Samples real items from backend/data/detection_records.json across all
four platforms and all label classes. Exports a CSV file ready for
manual human review — deliberately OMITTING confidence scores so the
reviewer cannot be biased by the model's certainty level.

Output: scripts/ground_truth_to_label.csv
    Columns: item_id, platform, username, text, model_predicted_label,
             your_true_label (empty — fill this in yourself)

Valid values for your_true_label:
    HUMAN        — clearly a real person, organic post
    BOT          — clearly automated, spam, or fake account
    AI           — clearly AI-generated text
    UNSURE       — genuinely ambiguous, skip from evaluation
"""

import json
import csv
import random
import sys
import os

random.seed(42)  # Reproducible sample

BACKEND_DATA = os.path.join(os.path.dirname(__file__), "..", "backend", "data", "detection_records.json")
OUTPUT_CSV   = os.path.join(os.path.dirname(__file__), "ground_truth_to_label.csv")

# How many items to sample per label class
# (capped at what's actually available)
SAMPLE_TARGETS = {
    "HUMAN":        60,   # 60 from HUMAN pool  — largest class, sample subset
    "SUSPICIOUS":   60,   # 60 from SUSPICIOUS  — all 199 available, take 60
    "AI_GENERATED":  7,   # take all 7           — very rare class
    "BOT_NETWORK":   2,   # take all 2           — extremely rare
}
# Total: ~129 items — manageable for a manual review session

def main():
    print(f"Loading detection records from:\n  {BACKEND_DATA}\n")
    with open(BACKEND_DATA, "r", encoding="utf-8") as f:
        data = json.load(f)

    records = data["detection_results"]
    print(f"Total records in file: {len(records):,}")

    # ── Bucket by label ───────────────────────────────────────────────────────
    buckets: dict[str, list] = {"HUMAN": [], "SUSPICIOUS": [], "AI_GENERATED": [], "BOT_NETWORK": []}
    for r in records:
        lbl = r.get("label", "HUMAN")
        if lbl in buckets:
            buckets[lbl].append(r)

    print("\nAvailable per class:")
    for lbl, items in buckets.items():
        print(f"  {lbl:<15}: {len(items):>5} items")

    # ── Stratified sample ─────────────────────────────────────────────────────
    sampled = []
    print("\nSampling:")
    for lbl, target_n in SAMPLE_TARGETS.items():
        pool = buckets[lbl]
        n = min(target_n, len(pool))
        chosen = random.sample(pool, n)
        print(f"  {lbl:<15}: sampled {n} / {len(pool)} available")
        for item in chosen:
            sampled.append({
                "item_id":               item.get("item_id", ""),
                "platform":              item.get("platform", ""),
                "username":              item.get("username", ""),
                "text":                  item.get("text", "").replace("\n", " ").strip(),
                "model_predicted_label": lbl,
                # Deliberately excluded: confidence, ai_score, bot_score, similarity_score
                "your_true_label":       "",   # ← YOU fill this in
            })

    # Shuffle so labels aren't grouped — prevents labeling fatigue bias
    random.shuffle(sampled)

    # ── Write CSV ─────────────────────────────────────────────────────────────
    fieldnames = ["item_id", "platform", "username", "text", "model_predicted_label", "your_true_label"]
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(sampled)

    print(f"\n✓ Exported {len(sampled)} items to:\n  {OUTPUT_CSV}")
    print("\nInstructions:")
    print("  Open ground_truth_to_label.csv in Excel or any CSV editor.")
    print("  Fill in the 'your_true_label' column for each row.")
    print("  Valid values: HUMAN | BOT | AI | UNSURE")
    print("  Items marked UNSURE are excluded from the metric calculation.")
    print("\nOnce done, run:")
    print("  python scripts/compute_real_metrics.py")

if __name__ == "__main__":
    main()
