"""
Dead Internet Detector – FastAPI application entry point.

Startup design (Step 1 goal):
  1. init_db()   – create SQL tables (fast, synchronous)
  2. bind port   – uvicorn begins listening immediately
  3. background  – heavy models load in a daemon thread
     models_ready flips True when done.
  4. /api/v1/health responds at once with models_ready=False, then True.
  5. Requests that arrive before models are ready fall back to heuristics
     (handled inside analyzer / stage2 / stage3 – not an error here).
"""

import os
import threading
import logging
import importlib

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.rate_limiter import RateLimitMiddleware
from app.db.sql_db import init_db
from app.api.v1.endpoints import router as api_v1_router

logger = logging.getLogger(__name__)

# ── Global model-ready flag ────────────────────────────────────────────────
# Written by _load_models_background (daemon thread), read by health endpoint.
models_ready: bool = False
models_load_error: str = ""

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="0.2.0",
    description="Dead Internet Detector API Engine with Multi-Platform & Shopping Review Support",
    openapi_url="/api/v1/openapi.json"
)

# ── CORS Middleware ────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-RateLimit-Limit", "X-RateLimit-Remaining",
        "X-RateLimit-Reset", "Retry-After"
    ]
)

# ── Rate Limiting Middleware ───────────────────────────────────────────────
app.add_middleware(RateLimitMiddleware)

# ── Include Routers ────────────────────────────────────────────────────────
app.include_router(api_v1_router, prefix="/api/v1", tags=["v1"])
app.include_router(api_v1_router, prefix="/v1", tags=["legacy_v1"])

# ── Mount dashboard static directory ──────────────────────────────────────
dashboard_path = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "dashboard")
)
if os.path.exists(dashboard_path):
    app.mount("/dashboard", StaticFiles(directory=dashboard_path, html=True), name="dashboard")


# ── Background model loader ────────────────────────────────────────────────
def _load_models_background() -> None:
    """
    Load heavy ML models in a daemon thread so the HTTP server is not blocked.
    Stage 1 is plain functions – nothing to load.
    Stage 2 (Binoculars dual-LM) and Stage 3 (SBERT/TF-IDF) are loaded here.
    On any failure a warning is printed; heuristic fallback stays active.
    """
    global models_ready, models_load_error

    for label, module_name, attr, load_method in [
        ("Stage 2 (dual LM / Binoculars)",
         "app.services.stage2_binoculars", "stage2_engine", "_lazy_load"),
        ("Stage 3 (SBERT clustering)",
         "app.services.stage3_clustering", "stage3_engine", "_lazy_load_sbert"),
    ]:
        try:
            engine = getattr(importlib.import_module(module_name), attr)
            if hasattr(engine, load_method):
                logger.info("[Startup] Loading %s …", label)
                getattr(engine, load_method)()
                logger.info("[Startup] %s loaded OK.", label)
            else:
                logger.info("[Startup] %s has no %s(); skipping pre-load.", label, load_method)
        except Exception as exc:
            msg = f"[Startup] WARNING: {label} failed to load: {exc}"
            logger.warning(msg)
            models_load_error = str(exc)
            # Non-fatal – heuristic fallback remains active.

    models_ready = True
    logger.info("[Startup] All models loaded. models_ready = True")


# ── FastAPI startup event ──────────────────────────────────────────────────
@app.on_event("startup")
async def startup_event() -> None:
    # 1. Initialise SQL tables (fast – just CREATE TABLE IF NOT EXISTS).
    logger.info("[Startup] Initialising SQL database …")
    try:
        init_db()
        logger.info("[Startup] SQL database ready.")
    except Exception as exc:
        logger.warning("[Startup] database init failed: %s", exc)

    # 2. Fire off model loading in a daemon thread; return immediately so
    #    uvicorn can bind the port and start serving requests.
    t = threading.Thread(target=_load_models_background, daemon=True, name="ModelLoader")
    t.start()
    logger.info("[Startup] Model loader thread started. Server is accepting requests.")


# ── Root endpoint ──────────────────────────────────────────────────────────
@app.get("/")
async def root():
    return {
        "message": "Dead Internet Detector API Engine is running",
        "version": "0.2.0",
        "models_ready": models_ready,
        "docs": "/docs",
        "endpoints": {
            "inspect":         "/api/v1/inspect",
            "batch_inspect":   "/api/v1/inspect/batch",
            "product_summary": "/api/v1/product/{platform}/{product_id}/summary",
            "clusters":        "/api/v1/clusters",
            "feedback":        "/api/v1/feedback",
            "health":          "/api/v1/health",
        }
    }
