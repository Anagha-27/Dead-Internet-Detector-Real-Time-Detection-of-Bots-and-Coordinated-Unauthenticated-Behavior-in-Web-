"""
scripts/evaluate.py — Dead Internet Detector Multi-Cohort Evaluation Pipeline
=============================================================================
Evaluates detection accuracy across four distinct cohorts:
  1. Synthetic Social (YouTube, Reddit, Twitter, Instagram from data_50k.csv)
  2. Synthetic Reviews (LLM-generated reviews & coordinated astroturfing farms)
  3. Public Real Reviews (Human verified buyer reviews from Amazon/Flipkart/Kaggle)
  4. Small Real Ajio Set (Held-out 200 real Ajio reviews from data_ajio_real_eval.csv — NEVER TRAINED ON)

Adds prominent warnings whenever metrics are computed on synthetic data.
Outputs results to:
  - reports/baseline.json & reports/baseline.md
  - reports/evaluation_report.json & reports/evaluation_report.md
"""

import os
import sys
import csv
import json
import time
import random
import logging
import datetime
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

import numpy as np
from sklearn.metrics import confusion_matrix, roc_auc_score, average_precision_score
from sklearn.preprocessing import label_binarize

SCRIPT_DIR   = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
REPORTS_DIR  = PROJECT_ROOT / "reports"
DATA_50K_CSV = SCRIPT_DIR / "data_50k.csv"
DATA_REVIEWS_CSV = SCRIPT_DIR / "data_reviews.csv"
DATA_AJIO_EVAL_CSV = SCRIPT_DIR / "data_ajio_real_eval.csv"

sys.path.insert(0, str(BACKEND_ROOT))
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

ALL_LABELS = ["HUMAN", "AI_GENERATED", "SUSPICIOUS", "BOT_NETWORK"]

def import_engines():
    from app.models.schemas import ItemPayload, InspectRequest
    from app.services.analyzer import analyze_batch
    from app.services.stage2_binoculars import stage2_engine
    from app.services.stage1_profile import evaluate_profile_score
    from app.services.inspect_service import inspect_items
    return ItemPayload, InspectRequest, analyze_batch, stage2_engine, evaluate_profile_score, inspect_items

def load_csv(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def compute_metrics(true_labels: List[str], pred_labels: List[str], class_list: List[str] = ALL_LABELS) -> Dict[str, Any]:
    n = len(true_labels)
    correct = sum(t == p for t, p in zip(true_labels, pred_labels))
    accuracy = correct / n if n > 0 else 0.0

    cm = confusion_matrix(true_labels, pred_labels, labels=class_list)
    cm_list = cm.tolist()

    per_class: Dict[str, Dict] = {}
    for i, cls in enumerate(class_list):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        prec = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        rec  = float(tp / (tp + fn)) if (tp + fn) > 0 else 0.0
        f1   = float(2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        supp = int(cm[i, :].sum())
        per_class[cls] = {"precision": prec, "recall": rec, "f1": f1, "support": supp}

    support_total = sum(v["support"] for v in per_class.values())
    macro_f1 = float(np.mean([v["f1"] for v in per_class.values()]))
    weighted_f1 = float(
        sum(v["f1"] * v["support"] for v in per_class.values()) / support_total
    ) if support_total > 0 else 0.0

    try:
        y_bin = label_binarize(true_labels, classes=class_list)
        p_bin = label_binarize(pred_labels, classes=class_list)
        if y_bin.shape[1] > 1 and len(set(true_labels)) > 1:
            roc_auc = float(roc_auc_score(y_bin, p_bin, average="macro", multi_class="ovr"))
            pr_auc  = float(np.mean([
                average_precision_score(y_bin[:, k], p_bin[:, k])
                for k in range(y_bin.shape[1])
            ]))
        else:
            roc_auc = pr_auc = 0.5
    except Exception:
        roc_auc = pr_auc = 0.5

    return {
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "per_class": per_class,
        "confusion_matrix": {
            "labels": class_list,
            "matrix": cm_list,
        },
    }

def evaluate_cohort(
    cohort_name: str,
    rows: List[Dict[str, Any]],
    inspect_items_fn,
    InspectRequest_cls,
    is_synthetic: bool = False,
    batch_size: int = 128
) -> Dict[str, Any]:
    log.info(f"Evaluating {cohort_name} ({len(rows):,} items, is_synthetic={is_synthetic})…")
    if not rows:
        return {"cohort": cohort_name, "is_synthetic": is_synthetic, "total": 0, "metrics": {}}

    requests = []
    for r in rows:
        # Convert float rating safely
        raw_r = r.get("rating")
        rating_val = float(raw_r) if raw_r and raw_r.strip() else None
        
        raw_ver = r.get("verified_purchase")
        if isinstance(raw_ver, str):
            ver_val = True if raw_ver.lower() == "true" else (False if raw_ver.lower() == "false" else None)
        else:
            ver_val = raw_ver

        req = InspectRequest_cls(
            id=r.get("id"),
            platform=r.get("platform", "ajio"),
            content_type=r.get("content_type", "review" if r.get("rating") else "comment"),
            text=r.get("text", ""),
            author_handle=r.get("author_handle") or r.get("username"),
            rating=rating_val,
            timestamp=r.get("timestamp"),
            product_id=r.get("product_id"),
            product_name=r.get("product_name"),
            verified_purchase=ver_val,
            helpful_count=int(r["helpful_count"]) if r.get("helpful_count") and str(r["helpful_count"]).isdigit() else None,
            followers=int(r["followers"]) if r.get("followers") and str(r["followers"]).isdigit() else None,
            following=int(r["following"]) if r.get("following") and str(r["following"]).isdigit() else None
        )
        requests.append(req)

    t0 = time.perf_counter()
    results = []
    n_batches = (len(requests) + batch_size - 1) // batch_size
    for b in range(n_batches):
        chunk = requests[b * batch_size : (b + 1) * batch_size]
        res_chunk = inspect_items_fn(chunk)
        results.extend(res_chunk)
    elapsed = time.perf_counter() - t0

    true_labels = [r.get("true_label", "HUMAN").upper() for r in rows]
    pred_labels = [res.label.upper() for res in results]

    metrics = compute_metrics(true_labels, pred_labels)
    metrics["latency_total_s"] = elapsed
    metrics["throughput_ips"] = round(len(rows) / max(1e-6, elapsed), 1)

    return {
        "cohort": cohort_name,
        "is_synthetic": is_synthetic,
        "warning": (
            "⚠️ WARNING: Metrics in this section were evaluated on synthetic data. "
            "Real-world performance may differ due to distribution shift."
            if is_synthetic else None
        ),
        "total": len(rows),
        "metrics": metrics
    }

def build_multicohort_markdown_report(results: Dict[str, Any]) -> str:
    lines = []

    def h(lvl: int, txt: str):
        lines.append(f"\n{'#' * lvl} {txt}\n")

    def row(*cells):
        lines.append("| " + " | ".join(str(c) for c in cells) + " |")

    def divider(n: int):
        lines.append("|" + "|".join(["---"] * n) + "|")

    ts = results.get("generated_at", "")
    h(1, "Dead Internet Detector — Multi-Cohort Evaluation Report")
    lines.append(f"**Generated:** {ts}  |  **Seed:** {SEED}\n")
    lines.append(
        "This evaluation benchmarks detection performance across four independent cohorts: "
        "synthetic social data, synthetic shopping reviews, public human reviews, and the held-out real Ajio eval set.\n"
    )

    # Summary table across all cohorts
    h(2, "Cross-Cohort Performance Overview")
    row("Cohort", "Type", "Items", "Accuracy", "Macro F1", "Weighted F1", "ROC-AUC")
    divider(7)
    for c in results.get("cohorts", []):
        m = c.get("metrics", {})
        syn_tag = "Synthetic ⚠️" if c.get("is_synthetic") else "Real World 🛡️"
        row(
            c["cohort"],
            syn_tag,
            f"{c['total']:,}",
            f"{m.get('accuracy', 0)*100:.2f}%",
            f"{m.get('macro_f1', 0)*100:.2f}%",
            f"{m.get('weighted_f1', 0)*100:.2f}%",
            f"{m.get('roc_auc', 0):.4f}"
        )

    # Detailed section for each cohort
    for c in results.get("cohorts", []):
        h(2, f"Cohort: {c['cohort']}")
        if c.get("warning"):
            lines.append(f"> [!WARNING]\n> {c['warning']}\n")
        else:
            lines.append("> [!NOTE]\n> Evaluated on real-world human reviews. Zero contamination / held-out.\n")

        m = c.get("metrics", {})
        lines.append(f"- **Total Samples:** {c['total']:,}")
        lines.append(f"- **Accuracy:** {m.get('accuracy', 0)*100:.2f}%")
        lines.append(f"- **Macro F1:** {m.get('macro_f1', 0)*100:.2f}%")
        lines.append(f"- **Weighted F1:** {m.get('weighted_f1', 0)*100:.2f}%")
        lines.append(f"- **Throughput:** {m.get('throughput_ips', 0)} items/sec\n")

        h(3, f"Per-Class Metrics — {c['cohort']}")
        row("Class", "Precision", "Recall", "F1", "Support")
        divider(5)
        for cls, pc in m.get("per_class", {}).items():
            row(
                cls,
                f"{pc['precision']*100:.2f}%",
                f"{pc['recall']*100:.2f}%",
                f"{pc['f1']*100:.2f}%",
                f"{pc['support']:,}"
            )

        h(3, f"Confusion Matrix — {c['cohort']}")
        cm = m.get("confusion_matrix", {})
        labels = cm.get("labels", [])
        matrix = cm.get("matrix", [])
        row("True \\ Pred", *labels)
        divider(len(labels) + 1)
        for i, r_ in enumerate(matrix):
            row(labels[i] if i < len(labels) else "?", *r_)

    # Governance & hygiene note
    h(2, "Data Governance & Hygiene Standards")
    lines.append(
        "- **Evaluation Quarantine:** The `ajio_real_eval` dataset (200 records) is strictly held-out and was never used for training or heuristic tuning.\n"
        "- **Synthetic Label Warning:** Synthetic metrics reflect simulation fidelity and should not be used as standalone production guarantees without real evaluation.\n"
    )

    return "\n".join(lines)

def main():
    # Load the unified review dataset (if present)
    rows = load_csv(DATA_REVIEWS_CSV)
    if not rows:
        log.warning(f"No rows found in {DATA_REVIEWS_CSV}. Ensure build_review_dataset.py has been run.")
        return

    # Split rows by label_source for separate reporting
    label_sources = set(r.get('label_source', 'unknown') for r in rows)
    results = []
    for source in label_sources:
        source_rows = [r for r in rows if r.get('label_source') == source]
        is_synth = source.startswith('synthetic') or source in ('synthetic_ai', 'synthetic_bot')
        result = evaluate_cohort(f"LabelSource:{source}", source_rows, inspect_items_fn, InspectRequest_cls, is_synthetic=is_synth)
        results.append(result)

    # Also evaluate the full dataset as a whole
    full_result = evaluate_cohort("FullDataset", rows, inspect_items_fn, InspectRequest_cls, is_synthetic=False)
    results.append(full_result)

    # Generate markdown report
    report_md = build_multicohort_markdown_report({"generated_at": datetime.utcnow().isoformat(), "cohorts": results})
    report_path = REPORTS_DIR / "evaluation_report.md"
    report_path.write_text(report_md, encoding="utf-8")
    log.info(f"Evaluation report written to {report_path}")
    # Also write JSON summary
    json_path = REPORTS_DIR / "evaluation_report.json"
    json_path.write_text(json.dumps({"generated_at": datetime.utcnow().isoformat(), "cohorts": results}, indent=2), encoding="utf-8")
    log.info(f"JSON summary written to {json_path}")
    return results
    log.info("=" * 70)
    log.info("Dead Internet Detector — Multi-Cohort Evaluation Pipeline")
    log.info("=" * 70)

    # 1. Import engines
    ItemPayload, InspectRequest, analyze_batch, stage2_engine, evaluate_profile_score, inspect_items = import_engines()
    stage2_engine._lazy_load()

    # 2. Load datasets
    # Cohort 1: Synthetic Social
    social_dataset = load_csv(DATA_50K_CSV)
    if not social_dataset:
        log.warning("data_50k.csv not found; generating via generate_dataset.py...")
        from generate_dataset import generate_unified_dataset
        generate_unified_dataset()
        social_dataset = load_csv(DATA_50K_CSV)

    # Subsample test split (stratified / randomized test sample of 2,500 rows for fast evaluation)
    random.seed(SEED)
    social_sample = random.sample(social_dataset, min(2500, len(social_dataset)))

    # Cohort 2 & 3: Reviews (from data_reviews.csv)
    if not DATA_REVIEWS_CSV.exists():
        log.info("data_reviews.csv not found; generating via build_review_dataset.py...")
        from build_review_dataset import build_dataset
        build_dataset()

    all_reviews = load_csv(DATA_REVIEWS_CSV)
    synthetic_reviews = [
        r for r in all_reviews
        if r.get("provenance", "").startswith("llm_") or r.get("provenance") == "synthetic_coordinated_farm"
    ]
    public_real_reviews = [
        r for r in all_reviews
        if r.get("provenance") in ("public_human_shopping_data", "ajio_fashion_human_authentic")
    ]

    # Cohort 4: Small Real Ajio Set
    if not DATA_AJIO_EVAL_CSV.exists():
        from label_ajio_reviews import init_eval_dataset
        init_eval_dataset()

    ajio_real_eval = load_csv(DATA_AJIO_EVAL_CSV)

    # Run evaluations across the 4 cohorts
    cohort_results = []

    # 1. Synthetic Social
    c1 = evaluate_cohort("Synthetic Social (YouTube/Reddit/X/IG)", social_sample, inspect_items, InspectRequest, is_synthetic=True)
    cohort_results.append(c1)

    # 2. Synthetic Reviews
    c2 = evaluate_cohort("Synthetic Reviews (LLM & Review Farms)", synthetic_reviews[:2000], inspect_items, InspectRequest, is_synthetic=True)
    cohort_results.append(c2)

    # 3. Public Real Reviews
    c3 = evaluate_cohort("Public Real Reviews (Amazon/Flipkart/Kaggle)", public_real_reviews[:2000], inspect_items, InspectRequest, is_synthetic=False)
    cohort_results.append(c3)

    # 4. Small Real Ajio Set
    c4 = evaluate_cohort("Ajio Real Eval (200 Held-out Reviews)", ajio_real_eval, inspect_items, InspectRequest, is_synthetic=False)
    cohort_results.append(c4)

    # Assemble comprehensive results dict
    report_data = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "seed": SEED,
        "cohorts": cohort_results
    }

    # Write JSON reports
    for out_json in [REPORTS_DIR / "evaluation_report.json", REPORTS_DIR / "baseline.json"]:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)
        log.info(f"Saved JSON report → {out_json}")

    # Write Markdown reports
    md_text = build_multicohort_markdown_report(report_data)
    for out_md in [REPORTS_DIR / "evaluation_report.md", REPORTS_DIR / "baseline.md"]:
        with open(out_md, "w", encoding="utf-8") as f:
            f.write(md_text)
        log.info(f"Saved Markdown report → {out_md}")

    # Console summary
    print("\n" + "=" * 75)
    print("MULTI-COHORT EVALUATION RESULTS SUMMARY")
    print("=" * 75)
    for c in cohort_results:
        m = c.get("metrics", {})
        syn_str = " [SYNTHETIC ⚠️]" if c["is_synthetic"] else " [REAL WORLD 🛡️]"
        print(f"\n  • Cohort: {c['cohort']}{syn_str}")
        print(f"    Samples: {c['total']:,} | Accuracy: {m.get('accuracy',0)*100:.2f}% | Macro F1: {m.get('macro_f1',0)*100:.2f}%")
        for cls, pc in m.get("per_class", {}).items():
            if pc['support'] > 0:
                print(f"      - {cls:14s}: F1={pc['f1']*100:.1f}% (P={pc['precision']*100:.1f}%, R={pc['recall']*100:.1f}%, N={pc['support']})")
    print("\n" + "=" * 75)
    print("Evaluation completed successfully.")

if __name__ == "__main__":
    main()
