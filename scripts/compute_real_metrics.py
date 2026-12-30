"""
compute_real_metrics.py

Step 2 of the ground-truth evaluation pipeline.

Reads ground_truth_to_label.csv (after YOU have filled in 'your_true_label'),
compares your manual labels against the model's predicted labels, and
computes honest accuracy, precision, recall, and F1 — per class and overall.

Usage:
    python scripts/compute_real_metrics.py

Label mapping used in computation:
    Your label   → evaluation class
    HUMAN        → HUMAN
    BOT          → covers model labels: BOT_NETWORK, SUSPICIOUS
    AI           → covers model label:  AI_GENERATED
    UNSURE       → excluded entirely (not counted for or against)

Per-class F1 breakdown shows which class the model struggles on most.
"""

import csv
import os
import sys
from collections import defaultdict

INPUT_CSV = os.path.join(os.path.dirname(__file__), "ground_truth_to_label.csv")

# ── Label normalisation ────────────────────────────────────────────────────────
# Maps the model's 4-way output to the 3-way human review scheme
# (BOT_NETWORK and SUSPICIOUS both collapse to "BOT" for reviewer purposes)
MODEL_TO_EVAL = {
    "HUMAN":        "HUMAN",
    "SUSPICIOUS":   "BOT",        # reviewer judges: is this really a bot/fake?
    "BOT_NETWORK":  "BOT",
    "AI_GENERATED": "AI",
}

EVAL_CLASSES = ["HUMAN", "BOT", "AI"]

def precision_recall_f1(tp, fp, fn):
    prec   = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1     = (2 * prec * recall) / (prec + recall) if (prec + recall) > 0 else 0.0
    return prec, recall, f1

def main():
    if not os.path.exists(INPUT_CSV):
        print(f"ERROR: File not found:\n  {INPUT_CSV}")
        print("Run build_ground_truth_sample.py first, then fill in 'your_true_label'.")
        sys.exit(1)

    rows = []
    with open(INPUT_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)

    print(f"Loaded {len(rows)} rows from ground_truth_to_label.csv\n")

    # ── Validate and filter ────────────────────────────────────────────────────
    valid   = []
    skipped = []
    errors  = []

    VALID_YOUR_LABELS = {"HUMAN", "BOT", "AI", "UNSURE"}
    for i, row in enumerate(rows, start=2):  # row 2 = first data row (row 1 = header)
        your_label = row.get("your_true_label", "").strip().upper()
        model_pred = row.get("model_predicted_label", "").strip().upper()

        if your_label == "":
            errors.append(f"  Row {i}: 'your_true_label' is empty — did you forget to label this item?")
            continue
        if your_label not in VALID_YOUR_LABELS:
            errors.append(f"  Row {i}: invalid label '{your_label}' — must be HUMAN, BOT, AI, or UNSURE")
            continue
        if model_pred not in MODEL_TO_EVAL:
            errors.append(f"  Row {i}: unrecognised model label '{model_pred}'")
            continue

        if your_label == "UNSURE":
            skipped.append(row)
            continue

        # Map model prediction to 3-way eval scheme
        model_eval = MODEL_TO_EVAL[model_pred]
        valid.append({"your": your_label, "model": model_eval, "row": row})

    if errors:
        print("ERRORS found — fix these before computing metrics:")
        for e in errors: print(e)
        sys.exit(1)

    if skipped:
        print(f"Excluded {len(skipped)} UNSURE items from evaluation.\n")

    if not valid:
        print("No labeled items to evaluate. Fill in 'your_true_label' in the CSV first.")
        sys.exit(1)

    # ── Confusion matrix (per class: one-vs-rest) ─────────────────────────────
    # For each class C:
    #   TP = your label is C AND model predicted C
    #   FP = your label is NOT C AND model predicted C  (false alarm)
    #   FN = your label is C AND model predicted NOT C  (missed detection)
    #   TN = neither is C

    total    = len(valid)
    correct  = sum(1 for v in valid if v["your"] == v["model"])
    accuracy = correct / total

    print("=" * 65)
    print("DEAD INTERNET DETECTOR — REAL GROUND-TRUTH EVALUATION")
    print("=" * 65)
    print(f"Labeled sample size (excluding UNSURE): {total}")
    print(f"Correct predictions:                    {correct}")
    print(f"\n  ✦ Overall Accuracy: {accuracy * 100:.2f}%\n")
    print("-" * 65)

    # Per-class breakdown
    per_class = {}
    for cls in EVAL_CLASSES:
        tp = sum(1 for v in valid if v["your"] == cls and v["model"] == cls)
        fp = sum(1 for v in valid if v["your"] != cls and v["model"] == cls)
        fn = sum(1 for v in valid if v["your"] == cls and v["model"] != cls)
        tn = sum(1 for v in valid if v["your"] != cls and v["model"] != cls)
        prec, rec, f1 = precision_recall_f1(tp, fp, fn)
        per_class[cls] = {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
                          "precision": prec, "recall": rec, "f1": f1}

    print(f"{'Class':<14} {'TP':>5} {'FP':>5} {'FN':>5} {'TN':>5}  {'Precision':>10} {'Recall':>8} {'F1':>8}")
    print("-" * 65)
    for cls in EVAL_CLASSES:
        pc = per_class[cls]
        print(f"{cls:<14} {pc['tp']:>5} {pc['fp']:>5} {pc['fn']:>5} {pc['tn']:>5}  "
              f"{pc['precision']*100:>9.2f}% {pc['recall']*100:>7.2f}% {pc['f1']*100:>7.2f}%")

    # Macro-averaged F1 (unweighted mean across classes — treats all classes equally)
    macro_f1 = sum(pc["f1"] for pc in per_class.values()) / len(EVAL_CLASSES)

    # Weighted F1 (weighted by support = number of true instances per class)
    support   = {cls: sum(1 for v in valid if v["your"] == cls) for cls in EVAL_CLASSES}
    weighted_f1 = sum(per_class[cls]["f1"] * support[cls] for cls in EVAL_CLASSES) / total

    print("-" * 65)
    print(f"\n  ✦ Macro-averaged F1:    {macro_f1 * 100:.2f}%  (unweighted mean across classes)")
    print(f"  ✦ Weighted F1:          {weighted_f1 * 100:.2f}%  (weighted by class frequency)")

    # ── Label distribution comparison ─────────────────────────────────────────
    print("\n" + "=" * 65)
    print("LABEL DISTRIBUTION COMPARISON")
    print("=" * 65)
    print(f"{'Class':<14} {'Your labels':>12} {'Model predicted':>16}")
    print("-" * 45)
    for cls in EVAL_CLASSES:
        your_count  = sum(1 for v in valid if v["your"]  == cls)
        model_count = sum(1 for v in valid if v["model"] == cls)
        print(f"{cls:<14} {your_count:>12} {model_count:>16}")

    # ── Disagreements (where model was wrong) ────────────────────────────────
    wrong = [v for v in valid if v["your"] != v["model"]]
    if wrong:
        print(f"\n{'='*65}")
        print(f"DISAGREEMENTS — {len(wrong)} items where model prediction ≠ your label")
        print(f"{'='*65}")
        print(f"{'#':<4} {'Platform':<10} {'Username':<20} {'Your':>8} {'Model':>14}  Text (truncated)")
        print("-" * 65)
        for i, v in enumerate(wrong, 1):
            row      = v["row"]
            text_trunc = (row["text"][:55] + "…") if len(row["text"]) > 55 else row["text"]
            print(f"{i:<4} {row['platform']:<10} {row['username']:<20} {v['your']:>8} {v['model']:>14}  {text_trunc}")
    else:
        print("\n✓ No disagreements — model matched all your labels.")

    print("\n" + "=" * 65)
    print("HOW TO READ THESE NUMBERS")
    print("=" * 65)
    print("  Precision: of items the model flagged as class X, how many were actually X?")
    print("  Recall:    of items that ARE class X, how many did the model catch?")
    print("  F1:        harmonic mean of precision & recall (balances both)")
    print("  Macro F1:  treats all classes equally — best for class imbalance diagnosis")
    print("  Weighted F1: accounts for class frequency — closer to real-world impact")

if __name__ == "__main__":
    main()
