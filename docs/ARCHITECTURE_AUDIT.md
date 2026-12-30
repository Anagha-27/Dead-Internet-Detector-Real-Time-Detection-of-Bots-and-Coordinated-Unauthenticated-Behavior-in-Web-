# Dead Internet Detector — Architecture Audit
> **Generated:** 2026-11-29 · **Auditor:** Automated code-read of every source file

---

## 1. Repo Layout

```
Dead internet Detector/
├── backend/
│   ├── app/
│   │   ├── main.py                        # FastAPI app factory + startup
│   │   ├── core/config.py                 # Settings (Pydantic BaseModel, env-vars)
│   │   ├── api/v1/endpoints.py            # All HTTP route handlers
│   │   ├── models/schemas.py              # Pydantic V2 request/response models
│   │   ├── services/
│   │   │   ├── analyzer.py                # Fusion engine (Stage 1 + Stage 2)
│   │   │   ├── stage1_profile.py          # Profile heuristics engine
│   │   │   ├── stage2_binoculars.py       # Dual-model perplexity engine
│   │   │   └── stage3_clustering.py       # SBERT / HDBSCAN graph engine
│   │   └── db/
│   │       ├── mongodb.py                 # MongoDB + JSON fallback persistence
│   │       └── redis_cache.py             # Redis + in-memory TTL cache
│   ├── data/
│   │   └── detection_records.json         # Local JSON persistence file (~5 MB)
│   └── benchmark_stage2.py                # Manual benchmark driver
├── dashboard/
│   └── index.html                         # Single-file SPA (Chart.js, Vis.js)
├── extension/
│   ├── manifest.json                      # Chrome MV3 manifest
│   ├── background.js                      # Service worker
│   ├── content/
│   │   ├── youtube.js  reddit.js  twitter.js  instagram.js
│   └── popup/ options/ styles/
├── scripts/
│   ├── benchmark_phase_k.py               # 50k synthetic benchmark
│   ├── build_ground_truth_sample.py       # Sampling for manual GT labeling
│   ├── compute_real_metrics.py            # Metrics on hand-labeled CSV
│   └── run_real_model_validation.py       # Full validation pipeline
└── docs/  reports/  fly.toml  render.yaml
```

---

## 2. End-to-End Data Flow

```
Browser (content script)
        │  collects items: {id, platform, username, text, followers, following, ...}
        │  POST /v1/analyze  [X-API-Key header]
        ▼
FastAPI /v1/analyze  (endpoints.py:analyze)
        │
        ├─► Cache lookup (redis_cache.py · SHA-256 of normalized text)
        │        HIT ──► return cached AnalysisResult immediately
        │        MISS ──► continue
        │
        ├─► analyze_batch(items)  [analyzer.py]
        │        ├─► Stage 1: evaluate_profile_score(item)
        │        │       username regex heuristics + follower/following ratio
        │        │       returns (profile_score: float, flags: List[str])
        │        │
        │        ├─► Stage 2: stage2_engine.evaluate_batch(texts)
        │        │       distilgpt2 (observer) + gpt2 (performer) perplexity
        │        │       Binoculars ratio = log(PPL_observer) / log(PPL_performer)
        │        │       + AI_BUZZWORDS keyword scan
        │        │       returns (ai_score, flags, method) per item
        │        │
        │        ├─► FUSION (inlined in analyzer.py)
        │        │       content_bot_score = SPAM_PATTERNS + STRONG_SPAM_PATTERNS
        │        │       bot_score = max(profile_score, content_bot_score) + 0.05
        │        │       label ← BOT_NETWORK | AI_GENERATED | SUSPICIOUS | HUMAN
        │        │
        │        └─► Cache write  →  return List[AnalysisResult]
        │
        ├─► BackgroundTask: mongo_service.save_analysis_batch(items, results)
        │       MongoDB upsert if connected, else JSON file + in-memory list
        │
        └─► BackgroundTask: stage3_engine.process_batch(items)
                SBERT all-MiniLM-L6-v2 embeddings → HDBSCAN → graph edges
                writes to CLUSTER_RESULTS_CACHE (in-memory dict, process-local)

GET /v1/clusters/{item_id}
        └─► CLUSTER_RESULTS_CACHE lookup → {"status":"pending"|"completed", cluster_id, graph_stats}

GET /v1/stats
        └─► mongo_service.get_dashboard_metrics() → label_counts, platform_counts

GET /v1/clusters  (Cluster Explorer)
        └─► mongo_service.get_cluster_explorer_data()
                reads detection_results, groups by cluster_id
                dynamic HDBSCAN fallback if no clusters assigned yet
                returns [{cluster_id, size, platforms, accounts, sample_text, items[:10]}]

GET /v1/cross_platform_links
        └─► mongo_service.get_cross_platform_connections()
                username-match across platforms + exact text-match cross-platform

GET /v1/export/evidence
        └─► mongo_service.get_evidence_export()
POST /v1/feedback
        └─► mongo_service.save_feedback()
POST /v1/reset
        └─► mongo_service.clear_all_records()

Dashboard (dashboard/index.html)
        └─► polls /v1/stats every N seconds → Chart.js donut/bar charts
            Cluster Explorer tab → GET /v1/clusters  → renders cards (no Vis.js graph yet)
            Cross-Platform tab  → GET /v1/cross_platform_links
```

---

## 3. All API Endpoints

| Method | Path | Auth | Handler | Description |
|--------|------|------|---------|-------------|
| GET | `/` | None | `root()` | Health ping, returns docs link |
| GET | `/v1/ping` | None | `ping()` | Uptime check |
| GET | `/v1/health` | None | `health()` | DB connection status |
| POST | `/v1/analyze` | X-API-Key | `analyze()` | Core detection (batch) |
| GET | `/v1/cluster/{item_id}` | X-API-Key | `get_cluster()` | Poll Stage 3 result |
| GET | `/v1/clusters/{item_id}` | X-API-Key | `get_cluster()` | Alias (duplicate route) |
| GET | `/v1/clusters` | None | `get_all_clusters()` | Cluster Explorer data |
| GET | `/v1/stats` | None | `get_stats()` | Dashboard metrics |
| GET | `/v1/cross_platform_links` | None | `get_cross_platform_links()` | Multi-platform accounts |
| GET | `/v1/export/evidence` | None | `export_evidence()` | Full evidence dump |
| POST | `/v1/feedback` | None | `submit_feedback()` | Thumbs up/down logging |
| POST | `/v1/reset` | None | `reset_records()` | Clear all data |
| GET | `/dashboard/*` | None | Static files | Mounted SPA |

> **Security Debt:** 7 of 12 endpoints have no auth gate. `/v1/reset` wipes all data with zero authentication.

---

## 4. All Pydantic Schemas (models/schemas.py)

| Schema | Fields | Used in |
|--------|--------|---------|
| `ItemPayload` | `id, platform, username, text, post_url?, timestamp?, followers?, following?` | POST /analyze request body |
| `AnalysisResult` | `id, label, confidence, ai_score, similarity_score, bot_score, cluster_id?, explanation` | analyze response items |
| `Explanation` | `note, behaviour_score?, features_triggered?, stage2_method?, stage3_method?` | nested in AnalysisResult |
| `BatchAnalyzeResponse` | `network_analysis, results: List[AnalysisResult]` | POST /analyze response |
| `ItemClusterResponse` | `id, status, cluster_id?, stage3_method?, graph_stats?` | GET /cluster/{id} |
| `PingResponse` | `status, message` | GET /ping |
| `HealthResponse` | `status, version, database` | GET /health |
| `FeedbackPayload` | `item_id, label, is_correct, feedback_text?, user_suggested_label?, platform?` | POST /feedback |
| `FeedbackResponse` | `status, message` | POST /feedback response |

> **Missing schema debt:** `/v1/stats`, `/v1/clusters`, `/v1/cross_platform_links`, `/v1/export/evidence` all return raw `Dict` with no Pydantic model — no validation, no OpenAPI docs.

---

## 5. Hardcoded Platform Names

All platform hardcoding is enumerated below:

### 5.1 Backend

| File | Line / Pattern | Hardcoded value |
|------|---------------|-----------------|
| `stage1_profile.py:56` | `if item.platform == "twitter"` | `"twitter"` (default handle check) |
| `benchmark_phase_k.py:31` | `PLATFORMS = [...]` | `["reddit","twitter","youtube","instagram"]` |
| `mongodb.py:293–304` | Cluster Explorer candidate filter | Label strings only, no platform filter |
| `schemas.py` | `platform: str` — free-form string, no `Literal` / `Enum` constraint | — |

### 5.2 Extension (manifest.json)

```
host_permissions: youtube.com, reddit.com, twitter.com, x.com, instagram.com
content_scripts:  content/youtube.js  reddit.js  twitter.js  instagram.js
```

Adding **Ajio** requires:
- New `content/ajio.js` file
- Two new `host_permissions` entries (`ajio.com`, `*.ajio.com`)
- New `content_scripts` block in `manifest.json`

### 5.3 Dashboard (index.html)

- Platform filter chips are hard-coded HTML strings (reddit, twitter, youtube, instagram) in the JS section around line ~700–900.
- Chart colors are keyed by platform name string (not an enum).

---

## 6. Fusion Weights (where they live)

> There is **no central config file** for fusion weights. All weights are inline magic numbers scattered across `analyzer.py`.

| Weight | Value | Location | Meaning |
|--------|-------|----------|---------|
| Bot-both bonus | `+0.05` | `analyzer.py:110` | Small boost when profile AND content both flag |
| Profile floor | `min(0.25, profile_score)` | `analyzer.py:115` | Caps profile-only score at 0.25 without content signal |
| Weak-spam per-hit | `0.25` | `analyzer.py:94` | Score per weak SPAM_PATTERNS hit (requires ≥2) |
| Strong-spam per-hit | `0.50` | `analyzer.py:95` | Score per STRONG_SPAM_PATTERNS hit |
| AI-buzzword boost | `hits * 0.35` (heuristic) | `analyzer.py:80` | When model gives low score but keywords fire |
| AI-essay floor | `0.75` | `analyzer.py:84` | Long text with essay connectors |
| Similarity proxy (bot) | `0.85` | `analyzer.py:120` | Fake similarity_score when bot_score ≥ 0.4 |
| Similarity proxy (AI) | `0.65` | `analyzer.py:122` | Fake similarity_score when ai_score ≥ 0.6 |
| Confidence formula | `0.50 + max_score * 0.45` clamped `[0.60, 0.99]` | `analyzer.py:125` | Confidence from max of ai/bot score |
| BOT_NETWORK threshold | `bot_score ≥ 0.65` | `analyzer.py:129` | Label escalation |
| AI_GENERATED threshold | `ai_score ≥ 0.60` | `analyzer.py:135` | — |
| SUSPICIOUS threshold | `bot_score ≥ 0.35` | `analyzer.py:137` | — |
| Stage 3 edge weight | `0.7 * cosine + 0.3 * temporal` | `stage3_clustering.py:177` | Graph edge formation |

**Same logic is duplicated verbatim** in both `analyze_item()` and `analyze_batch()` — a maintenance hazard.

---

## 7. Where the Dashboard Gets Cluster Data

```
dashboard/index.html
  JS fetchClusters()
      └─► GET /v1/clusters
              └─► mongo_service.get_cluster_explorer_data()
                      1. Groups existing detection_results by cluster_id field
                      2. If empty → runs dynamic HDBSCAN on suspicious items (≤150)
                      3. Returns [{cluster_id, size, platforms, accounts, sample_text, items[:10]}]
                      4. 30-second cache (_cluster_cache, _cluster_cache_time)
  JS renders cards (HTML) — no Vis.js network graph rendered here despite CDN import in index.html
```

**Key gap:** `cluster_id` is populated by Stage 3 (async background), but the `AnalysisResult` written by the analyzer always has `cluster_id=None` at analysis time. Only after `CLUSTER_RESULTS_CACHE` is polled does `cluster_id` become available — and it is **never written back** to MongoDB. The dashboard therefore nearly always falls back to the dynamic re-clustering path.

---

## 8. Technical Debt Blocking a New Platform (e.g. Ajio)

### 8.1 Critical blockers

| # | File | Issue | Fix required |
|---|------|-------|-------------|
| 1 | `manifest.json` | `host_permissions` and `content_scripts` list is exhaustive — Ajio missing | Add Ajio entries, write `content/ajio.js` |
| 2 | `stage1_profile.py:56` | `platform == "twitter"` special-case; no Ajio-specific handle heuristics | Add `elif item.platform == "ajio"` block with review-username heuristics |
| 3 | `schemas.py` | `platform: str` is unconstrained — typo `"ajio "` silently passes | Change to `Literal["youtube","reddit","twitter","instagram","ajio"]` or `Enum` |
| 4 | `analyzer.py` | Spam/AI patterns tuned for social network jargon, not shopping reviews | Add review-specific patterns: rating stuffing, incentivised review phrases |
| 5 | `stage2_binoculars.py` | `is_ui_artifact()` looks for social UI strings — Ajio has different DOM text artifacts | Extend or parameterize the filter |
| 6 | `stage1_profile.py` | No follower/following data available on Ajio (reviewer account ≠ social) | Profile engine outputs near-zero score for Ajio; dead weight, hurts fusion |
| 7 | `mongodb.py:get_cluster_explorer_data` | Filter for `SUSPICIOUS|AI_GENERATED|BOT_NETWORK` agnostic but `platforms` list in results is derived at display time — no filtering UI | Needs platform filter param on endpoint |

### 8.2 Medium-priority debt

| # | Issue |
|---|-------|
| 8 | **No `data_50k.csv` file exists** — the benchmark uses `generate_50k_dataset()` which produces synthetic data with highly stereotyped bot/AI patterns. This inflates metrics. A real CSV from actual platforms is needed. |
| 9 | **Fusion logic duplicated** — `analyze_item()` and `analyze_batch()` share 60+ lines of identical fusion code with a subtle difference (batch has a one-hit + profile ≥ 0.35 upgrade). Should be a single `_fuse()` function. |
| 10 | **`similarity_score` is a proxy, not real** — always set to 0.05, 0.65, or 0.85 based on thresholds, not actual text similarity. Misleads the dashboard. |
| 11 | **Stage 3 cluster_id never persisted** — `CLUSTER_RESULTS_CACHE` is in-memory, lost on restart. MongoDB cluster documents are never updated after Stage 3 runs. |
| 12 | **`/v1/reset` has no auth** — anyone who can reach the API can wipe all data. |
| 13 | **CORS wildcard `"*"` in both config and main.py** — settings.ALLOWED_ORIGINS is ignored; `allow_origins=["*"]` is hardcoded in `main.py:14`. |
| 14 | **No `data_50k.csv`** — there is no such file; `benchmark_phase_k.py` generates synthetic data on-the-fly. The evaluate.py script requested in Step 2 must generate its own labeled dataset or accept the synthetic one. |
| 15 | **Cluster Explorer shows `items[:10]` only** — no pagination, no filtering. |
| 16 | **Vis.js is listed as a stack component but is not imported** — `index.html` loads only Chart.js via CDN; Vis.js is not included. The network graph panel is a stub. |
| 17 | **`behaviour_score` field is a comma-joined string** — not a numeric score, despite the name. Breaking change to fix cleanly. |
| 18 | **AI buzzword list is duplicated** — identical (mostly) in both `analyzer.py` and `stage2_binoculars.py` with slight divergence. Single source of truth needed. |

---

## 9. Configuration Surface

```python
# core/config.py — all settings
PROJECT_NAME   = "Dead Internet Detector Backend"
API_V1_STR     = "/v1"
PORT           = int(os.getenv("PORT", "8000"))
HOST           = os.getenv("HOST", "0.0.0.0")
API_KEY        = os.getenv("DID_API_KEY") or os.getenv("API_KEY") or "did_dev_key_secret"
DATA_DIR       = os.getenv("DATA_DIR") or "<backend>/data"
ALLOWED_ORIGINS = [...]  # effectively unused — main.py uses "*"
```

No configuration for:
- Stage 2 model names (hardcoded as `"distilgpt2"` / `"gpt2"` in `Stage2TextEngine.__init__`)
- Stage 3 model name (hardcoded as `"all-MiniLM-L6-v2"`)
- Fusion weights (all inline)
- Label thresholds (all inline)
- Redis host/port (hardcoded `localhost:6379`)
- MongoDB URI (hardcoded `mongodb://localhost:27017`)

---

## 10. Engine-by-Engine Summary Table

| Engine | Inputs | Outputs | Notes |
|--------|--------|---------|-------|
| **Stage 1** (`stage1_profile.py`) | username, followers, following, platform | `(profile_score: float, flags: List[str])` | Purely heuristic; Twitter-specific branch; no ML |
| **Stage 2** (`stage2_binoculars.py`) | text | `(ai_score, flags, method)` | distilgpt2 + gpt2 int8-quantized; char-length bucketed; falls back to heuristic |
| **Fusion** (`analyzer.py`) | profile_score, ai_score, SPAM patterns | `AnalysisResult` | Inline magic numbers; duplicated in item/batch paths |
| **Stage 3** (`stage3_clustering.py`) | List[ItemPayload] | cluster_ids, graph_edges, graph_stats | Async; SBERT + HDBSCAN; result lost on restart |
| **Cache** (`redis_cache.py`) | text (hashed) | cached AnalysisResult dict | Redis or in-memory TTL 24h |
| **Storage** (`mongodb.py`) | items + results | Persisted to MongoDB or JSON | cluster_id never updated after Stage 3 |

---

*End of Architecture Audit — docs/ARCHITECTURE_AUDIT.md*
