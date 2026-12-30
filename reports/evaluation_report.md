
# Dead Internet Detector — Multi-Cohort Evaluation Report

**Generated:** 2026-11-29T07:09:58.182245+00:00  |  **Seed:** 42

This evaluation benchmarks detection performance across four independent cohorts: synthetic social data, synthetic shopping reviews, public human reviews, and the held-out real Ajio eval set.


## Cross-Cohort Performance Overview

| Cohort | Type | Items | Accuracy | Macro F1 | Weighted F1 | ROC-AUC |
|---|---|---|---|---|---|---|
| Synthetic Social (YouTube/Reddit/X/IG) | Synthetic ⚠️ | 2,500 | 78.16% | 76.67% | 79.11% | 0.8472 |
| Synthetic Reviews (LLM & Review Farms) | Synthetic ⚠️ | 2,000 | 57.00% | 25.54% | 51.10% | nan |
| Public Real Reviews (Amazon/Flipkart/Kaggle) | Real World 🛡️ | 2,000 | 43.80% | 15.23% | 60.92% | 0.5000 |
| Ajio Real Eval (200 Held-out Reviews) | Real World 🛡️ | 200 | 6.50% | 3.05% | 0.79% | 0.5000 |

## Cohort: Synthetic Social (YouTube/Reddit/X/IG)

> [!WARNING]
> ⚠️ WARNING: Metrics in this section were evaluated on synthetic data. Real-world performance may differ due to distribution shift.

- **Total Samples:** 2,500
- **Accuracy:** 78.16%
- **Macro F1:** 76.67%
- **Weighted F1:** 79.11%
- **Throughput:** 60.9 items/sec


### Per-Class Metrics — Synthetic Social (YouTube/Reddit/X/IG)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| HUMAN | 99.85% | 100.00% | 99.93% | 673 |
| AI_GENERATED | 100.00% | 78.31% | 87.83% | 733 |
| SUSPICIOUS | 66.12% | 73.38% | 69.56% | 601 |
| BOT_NETWORK | 45.47% | 53.96% | 49.35% | 493 |

### Confusion Matrix — Synthetic Social (YouTube/Reddit/X/IG)

| True \ Pred | HUMAN | AI_GENERATED | SUSPICIOUS | BOT_NETWORK |
|---|---|---|---|---|
| HUMAN | 673 | 0 | 0 | 0 |
| AI_GENERATED | 0 | 574 | 0 | 159 |
| SUSPICIOUS | 0 | 0 | 441 | 160 |
| BOT_NETWORK | 1 | 0 | 226 | 266 |

## Cohort: Synthetic Reviews (LLM & Review Farms)

> [!WARNING]
> ⚠️ WARNING: Metrics in this section were evaluated on synthetic data. Real-world performance may differ due to distribution shift.

- **Total Samples:** 2,000
- **Accuracy:** 57.00%
- **Macro F1:** 25.54%
- **Weighted F1:** 51.10%
- **Throughput:** 50.7 items/sec


### Per-Class Metrics — Synthetic Reviews (LLM & Review Farms)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| HUMAN | 0.00% | 0.00% | 0.00% | 0 |
| AI_GENERATED | 100.00% | 13.91% | 24.43% | 999 |
| SUSPICIOUS | 0.00% | 0.00% | 0.00% | 0 |
| BOT_NETWORK | 63.56% | 100.00% | 77.72% | 1,001 |

### Confusion Matrix — Synthetic Reviews (LLM & Review Farms)

| True \ Pred | HUMAN | AI_GENERATED | SUSPICIOUS | BOT_NETWORK |
|---|---|---|---|---|
| HUMAN | 0 | 0 | 0 | 0 |
| AI_GENERATED | 147 | 139 | 139 | 574 |
| SUSPICIOUS | 0 | 0 | 0 | 0 |
| BOT_NETWORK | 0 | 0 | 0 | 1001 |

## Cohort: Public Real Reviews (Amazon/Flipkart/Kaggle)

> [!NOTE]
> Evaluated on real-world human reviews. Zero contamination / held-out.

- **Total Samples:** 2,000
- **Accuracy:** 43.80%
- **Macro F1:** 15.23%
- **Weighted F1:** 60.92%
- **Throughput:** 69.9 items/sec


### Per-Class Metrics — Public Real Reviews (Amazon/Flipkart/Kaggle)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| HUMAN | 100.00% | 43.80% | 60.92% | 2,000 |
| AI_GENERATED | 0.00% | 0.00% | 0.00% | 0 |
| SUSPICIOUS | 0.00% | 0.00% | 0.00% | 0 |
| BOT_NETWORK | 0.00% | 0.00% | 0.00% | 0 |

### Confusion Matrix — Public Real Reviews (Amazon/Flipkart/Kaggle)

| True \ Pred | HUMAN | AI_GENERATED | SUSPICIOUS | BOT_NETWORK |
|---|---|---|---|---|
| HUMAN | 876 | 0 | 0 | 1124 |
| AI_GENERATED | 0 | 0 | 0 | 0 |
| SUSPICIOUS | 0 | 0 | 0 | 0 |
| BOT_NETWORK | 0 | 0 | 0 | 0 |

## Cohort: Ajio Real Eval (200 Held-out Reviews)

> [!NOTE]
> Evaluated on real-world human reviews. Zero contamination / held-out.

- **Total Samples:** 200
- **Accuracy:** 6.50%
- **Macro F1:** 3.05%
- **Weighted F1:** 0.79%
- **Throughput:** 19.4 items/sec


### Per-Class Metrics — Ajio Real Eval (200 Held-out Reviews)

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| HUMAN | 0.00% | 0.00% | 0.00% | 135 |
| AI_GENERATED | 0.00% | 0.00% | 0.00% | 26 |
| SUSPICIOUS | 0.00% | 0.00% | 0.00% | 26 |
| BOT_NETWORK | 6.50% | 100.00% | 12.21% | 13 |

### Confusion Matrix — Ajio Real Eval (200 Held-out Reviews)

| True \ Pred | HUMAN | AI_GENERATED | SUSPICIOUS | BOT_NETWORK |
|---|---|---|---|---|
| HUMAN | 0 | 0 | 0 | 135 |
| AI_GENERATED | 0 | 0 | 0 | 26 |
| SUSPICIOUS | 0 | 0 | 0 | 26 |
| BOT_NETWORK | 0 | 0 | 0 | 13 |

## Data Governance & Hygiene Standards

- **Evaluation Quarantine:** The `ajio_real_eval` dataset (200 records) is strictly held-out and was never used for training or heuristic tuning.
- **Synthetic Label Warning:** Synthetic metrics reflect simulation fidelity and should not be used as standalone production guarantees without real evaluation.
