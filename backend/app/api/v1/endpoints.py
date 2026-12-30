import asyncio
import logging
import queue
import threading
from collections import OrderedDict
from typing import List, Optional, Union, Dict, Any
from fastapi import APIRouter, Header, HTTPException, status, BackgroundTasks, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.models.schemas import (
    ItemPayload, BatchAnalyzeResponse, PingResponse, HealthResponse, ItemClusterResponse,
    FeedbackPayload, FeedbackResponse,
    InspectRequest, InspectResponse, BatchInspectRequest, BatchInspectResponse,
    ProductSummaryResponse
)
from app.services.analyzer import analyze_batch
from app.services.stage3_clustering import (
    CLUSTER_RESULTS_CACHE,
    run_stage3_clustering_background,
    get_cluster_result,
)
from app.services.inspect_service import inspect_items
from app.services.realtime_collector import collect_and_analyze_realtime_crypto
from app.db.mongodb import mongo_service
from app.db.sql_db import get_db, SessionLocal
from app.db.sql_service import sql_service
from app.core.config import settings

logger = logging.getLogger(__name__)
router = APIRouter()

_MONGO_PERSIST_QUEUE: queue.Queue = queue.Queue(maxsize=256)
_RECENT_PERSIST_KEYS: OrderedDict = OrderedDict()
_PERSIST_KEY_LIMIT = 4096
_PERSIST_LOCK = threading.Lock()


def _mongo_persist_worker() -> None:
    """Drain asynchronous MongoDB/local-JSON writes off the HTTP keep-alive path."""
    while True:
        payload_items, mongo_results = _MONGO_PERSIST_QUEUE.get()
        try:
            mongo_service.save_analysis_batch(payload_items, mongo_results)
        except Exception as e:
            logger.warning(f"Background Mongo/JSON persistence error: {e}")
        finally:
            _MONGO_PERSIST_QUEUE.task_done()


threading.Thread(target=_mongo_persist_worker, daemon=True, name="MongoPersistWorker").start()


class RealtimeCollectRequest(BaseModel):
    tags: Optional[List[str]] = Field(default=None, description="Crypto/trading tags to collect")
    limit_per_tag: int = Field(default=8, ge=1, le=20)
    include_rss: bool = True


def verify_api_key(x_api_key: Optional[str] = Header(None, alias="X-API-Key")):
    if settings.API_KEY:
        if not x_api_key or x_api_key != settings.API_KEY:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing X-API-Key header"
            )


def _filter_unpersisted_pairs(pairs: List[tuple]) -> List[tuple]:
    """Skip redundant DB writes for repeat/cached inspection items."""
    fresh_pairs: List[tuple] = []
    with _PERSIST_LOCK:
        for req, res in pairs:
            key = f"{res.platform}:{res.id}:{res.label}:{round(res.risk_score, 3)}:{len(req.text or '')}"
            if key in _RECENT_PERSIST_KEYS:
                _RECENT_PERSIST_KEYS.move_to_end(key)
                continue
            _RECENT_PERSIST_KEYS[key] = True
            if len(_RECENT_PERSIST_KEYS) > _PERSIST_KEY_LIMIT:
                _RECENT_PERSIST_KEYS.popitem(last=False)
            fresh_pairs.append((req, res))
    return fresh_pairs


def _sync_cluster_cache(results: List[Any]) -> None:
    """Populate legacy cluster lookup cache directly from synchronous Stage 3 evaluation."""
    for res in results:
        CLUSTER_RESULTS_CACHE[res.id] = {
            "id": res.id,
            "status": "completed" if res.cluster_id is not None else "insufficient_evidence",
            "cluster_id": res.cluster_id,
            "cluster_size": res.cluster_size,
            "coordination_strength": res.coordination_strength,
            "stage3_method": "sbert",
            "graph_stats": {
                "status": "sufficient" if res.cluster_id is not None else "insufficient_network_evidence"
            },
            "note": "Stage 3 network analysis completed inline",
        }


def _persist_inspections_in_background(pairs: List[tuple]) -> None:
    """Persist new inspection pairs to SQLite and enqueue async MongoDB persistence."""
    if not pairs:
        return
    db = SessionLocal()
    try:
        sql_service.save_inspection_batch(pairs, db)
    except Exception as e:
        logger.warning(f"Background SQLite persistence error: {e}")
    finally:
        db.close()

    try:
        payload_items = [
            ItemPayload(
                id=res.id,
                platform=res.platform,
                username=req.author_handle or "anonymous",
                text=req.text,
                followers=req.followers,
                following=req.following,
                posts_count=req.posts_count,
                post_url=req.post_url or "",
                timestamp=req.timestamp
            )
            for req, res in pairs
        ]
        mongo_results = [
            {
                "id": res.id,
                "label": res.label,
                "confidence": res.confidence,
                "ai_score": res.engine_scores.content_ai_score,
                "similarity_score": res.engine_scores.similarity_score,
                "bot_score": res.engine_scores.content_bot_score,
                "cluster_id": res.cluster_id,
                "explanation": {
                    "note": "3-Stage Weighted Fusion (Stage 1 + Stage 2 + Stage 3 SBERT)",
                    "behaviour_score": ", ".join(res.explanations),
                    "features_triggered": res.explanations,
                    "stage2_method": "binoculars+text_structure",
                    "stage3_method": "sbert"
                }
            }
            for _, res in pairs
        ]
        _MONGO_PERSIST_QUEUE.put_nowait((payload_items, mongo_results))
    except queue.Full:
        logger.warning("Mongo persistence queue full; dropping background batch write")
    except Exception as e:
        logger.warning(f"Background Mongo/JSON enqueue error: {e}")


# ── Health & Diagnostics ───────────────────────────────────────────────────

@router.get("/ping", response_model=PingResponse)
async def ping():
    return PingResponse(status="ok", message="pong")


@router.get("/health", response_model=HealthResponse)
async def health(db: Session = Depends(get_db)):
    try:
        import sys
        main_mod = sys.modules.get("app.main")
        _models_ready = getattr(main_mod, "models_ready", False) if main_mod else False
    except Exception:
        _models_ready = False

    db_statuses = []
    try:
        db.execute(text("SELECT 1"))
        db_statuses.append("sql_active")
    except Exception:
        db_statuses.append("sql_connected")

    if mongo_service.is_connected:
        db_statuses.append("mongodb_connected")
    else:
        db_statuses.append("local_json_storage")

    return HealthResponse(
        status="ok",
        version="0.2.0",
        database=", ".join(db_statuses),
        models_ready=_models_ready
    )


# ── Real-Time Crypto & Trading Collector Endpoint ──────────────────────────

@router.post("/collect/realtime")
async def collect_realtime_crypto_data(request: Optional[RealtimeCollectRequest] = None):
    """
    Collects real-time public crypto & trading posts (Reddit crypto feeds + CoinTelegraph RSS),
    analyzes them through all 3 stages (Profile + Binoculars/Text Structure + SBERT),
    and stores them in SQLite & MongoDB/JSON for dashboard & cluster exploration.
    """
    req = request or RealtimeCollectRequest()
    return await asyncio.to_thread(
        collect_and_analyze_realtime_crypto,
        tags=req.tags,
        limit_per_tag=req.limit_per_tag,
        include_rss=req.include_rss
    )


# ── High-Speed 3-Stage Inspection Endpoints ────────────────────────────────

@router.post("/inspect", response_model=InspectResponse)
async def inspect_single(
    request: InspectRequest,
    background_tasks: BackgroundTasks,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key")
):
    results = await asyncio.to_thread(inspect_items, [request], None)
    if not results:
        raise HTTPException(status_code=400, detail="Failed to analyze inspection item")

    _sync_cluster_cache(results)
    fresh_pairs = _filter_unpersisted_pairs([(request, results[0])])
    if fresh_pairs:
        background_tasks.add_task(_persist_inspections_in_background, fresh_pairs)

    return InspectResponse(status="ok", result=results[0])


@router.post("/inspect/batch", response_model=BatchInspectResponse)
async def inspect_batch(
    payload: Union[BatchInspectRequest, List[InspectRequest]],
    background_tasks: BackgroundTasks,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key")
):
    items = payload.items if isinstance(payload, BatchInspectRequest) else payload
    if not items:
        return BatchInspectResponse(status="ok", total=0, results=[], network_analysis="completed")

    results = await asyncio.to_thread(inspect_items, items, None)
    _sync_cluster_cache(results)

    fresh_pairs = _filter_unpersisted_pairs(list(zip(items, results)))
    if fresh_pairs:
        background_tasks.add_task(_persist_inspections_in_background, fresh_pairs)

    return BatchInspectResponse(status="ok", total=len(results), results=results, network_analysis="completed")


@router.get("/product/{platform}/{product_id}/summary", response_model=ProductSummaryResponse)
async def get_product_summary(
    platform: str,
    product_id: str,
    db: Session = Depends(get_db)
):
    summary = sql_service.get_product_summary(platform.lower().strip(), product_id.strip(), db)
    if not summary:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No reviews analyzed yet for product '{product_id}' on platform '{platform}'"
        )
    return summary


# ── Cluster Explorer Endpoints ─────────────────────────────────────────────

@router.get("/clusters")
async def get_all_clusters(db: Session = Depends(get_db)):
    sql_clusters = sql_service.get_clusters(db) or []
    mongo_clusters = await asyncio.to_thread(mongo_service.get_cluster_explorer_data) or []

    all_clusters = []
    seen_ids = set()
    for c in (sql_clusters + mongo_clusters):
        cid = c.get("cluster_id")
        if cid not in seen_ids:
            seen_ids.add(cid)
            all_clusters.append(c)

    return sorted(all_clusters, key=lambda x: x.get("size", 0), reverse=True)


@router.get("/clusters/{cluster_id}")
async def get_cluster_by_id(
    cluster_id: str,
    db: Session = Depends(get_db)
):
    if cluster_id.isdigit():
        details = sql_service.get_cluster_details(int(cluster_id), db)
        if details:
            return details

    res = get_cluster_result(cluster_id)
    if res.get("status") == "completed" and res.get("cluster_id") is not None:
        details = sql_service.get_cluster_details(int(res["cluster_id"]), db)
        if details:
            return details
        return res

    if cluster_id.isdigit():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Cluster with ID {cluster_id} not found"
        )

    return res


@router.get("/cluster/{item_id}", response_model=ItemClusterResponse)
async def get_cluster_legacy(
    item_id: str,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key")
):
    verify_api_key(x_api_key)
    res = get_cluster_result(item_id)
    return ItemClusterResponse(**res)


# ── Feedback Logging ───────────────────────────────────────────────────────

@router.post("/feedback", response_model=FeedbackResponse)
async def submit_feedback(
    feedback: FeedbackPayload,
    db: Session = Depends(get_db)
):
    fb_dict = feedback.model_dump()
    sql_service.save_feedback(fb_dict, db)
    await asyncio.to_thread(mongo_service.save_feedback, fb_dict)
    return FeedbackResponse(status="ok", message="Feedback recorded successfully")


# ── Legacy Endpoints ───────────────────────────────────────────────────────

@router.post("/analyze", response_model=BatchAnalyzeResponse)
async def analyze(
    payload: List[ItemPayload],
    background_tasks: BackgroundTasks,
    x_api_key: Optional[str] = Header(None, alias="X-API-Key")
):
    verify_api_key(x_api_key)
    results = await asyncio.to_thread(analyze_batch, payload)
    background_tasks.add_task(mongo_service.save_analysis_batch, payload, results)
    background_tasks.add_task(run_stage3_clustering_background, payload)
    return BatchAnalyzeResponse(network_analysis="completed", results=results)


@router.get("/stats")
async def get_stats(db: Session = Depends(get_db)):
    mongo_stats = await asyncio.to_thread(mongo_service.get_dashboard_metrics)
    sql_records = sql_service.get_dashboard_records(db, limit=5000)
    if not sql_records:
        return mongo_stats

    mongo_export = await asyncio.to_thread(mongo_service.get_evidence_export)
    merged = _merge_detection_records(mongo_export.get("detection_results", []), sql_records)
    label_counts: Dict[str, int] = {}
    platform_counts: Dict[str, int] = {}
    for d in merged:
        lbl = (d.get("label") or "HUMAN").upper()
        plat = (d.get("platform") or "general").lower()
        if plat == "x":
            plat = "twitter"
        label_counts[lbl] = label_counts.get(lbl, 0) + 1
        platform_counts[plat] = platform_counts.get(plat, 0) + 1

    return {
        "connected": mongo_stats.get("connected", True),
        "total_analyzed": len(merged),
        "label_counts": label_counts,
        "platform_counts": platform_counts,
        "by_label": label_counts,
        "by_platform": platform_counts,
    }


def _merge_detection_records(mongo_docs: List[Dict[str, Any]], sql_docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    seen_ids = set()
    seen_sigs = set()
    for doc in (mongo_docs or []) + (sql_docs or []):
        d = dict(doc)
        plat = (d.get("platform") or "general").lower()
        if plat == "x":
            plat = "twitter"
        d["platform"] = plat
        iid = d.get("item_id") or d.get("id")
        sig = (plat, (d.get("text") or "")[:120])
        if (iid and iid in seen_ids) or sig in seen_sigs:
            continue
        if iid:
            seen_ids.add(iid)
        seen_sigs.add(sig)
        merged.append(d)
    return merged


@router.get("/cross_platform_links")
async def get_cross_platform_links(db: Session = Depends(get_db)):
    sql_links = sql_service.get_cross_platform_connections(db) or []
    mongo_links = await asyncio.to_thread(mongo_service.get_cross_platform_connections) or []

    seen = set()
    combined = []
    for link in (sql_links + mongo_links):
        name = link.get("username", "")
        if name and name not in seen:
            seen.add(name)
            combined.append(link)
    return combined


@router.get("/export/evidence")
async def export_evidence(db: Session = Depends(get_db)):
    mongo_export = await asyncio.to_thread(mongo_service.get_evidence_export)
    sql_records = sql_service.get_dashboard_records(db, limit=5000)
    merged = _merge_detection_records(mongo_export.get("detection_results", []), sql_records)
    mongo_export["detection_results"] = merged
    mongo_export["total_items"] = len(merged)
    return mongo_export


@router.post("/reset")
async def reset_records():
    with _PERSIST_LOCK:
        _RECENT_PERSIST_KEYS.clear()
    await asyncio.to_thread(mongo_service.clear_all_records)
    return {"status": "ok", "message": "All detection records cleared"}
