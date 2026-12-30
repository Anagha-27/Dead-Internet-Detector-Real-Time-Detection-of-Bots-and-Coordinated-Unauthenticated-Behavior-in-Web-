"""
Real-Time Crypto & Trading Data Collector.

Fetches live public posts from open crypto/trading feeds (Reddit crypto/trading subreddits
and CoinTelegraph RSS), extracts real account & text metadata, scores them through
the 3-Stage Dead Internet Detector pipeline (Profile + Text Structure/Binoculars + SBERT),
and persists results to both SQLite and MongoDB/JSON storage.
"""

import html
import logging
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.db.mongodb import mongo_service
from app.db.sql_db import SessionLocal
from app.db.sql_service import sql_service
from app.models.schemas import InspectRequest, ItemPayload
from app.services.inspect_service import inspect_items
from app.services.stage3_clustering import stage3_engine

logger = logging.getLogger("realtime_collector")

DEFAULT_CRYPTO_TAGS = [
    "crypto",
    "trading",
    "bitcoin",
    "forex",
    "airdrop",
    "solana",
    "memecoin",
]


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    s = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    s = re.sub(r"</p>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    # Collapse excess spaces while preserving intentional line breaks for bullet structure detection
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


def _parse_account_age_days(created_at_str: Optional[str]) -> Optional[int]:
    if not created_at_str:
        return None
    try:
        dt = datetime.fromisoformat(created_at_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        return max(0, (now - dt).days)
    except Exception:
        return None


DEFAULT_CRYPTO_SUBREDDITS = [
    "CryptoCurrency",
    "Bitcoin",
    "solana",
    "CryptoMoonShots",
    "trading",
]


def fetch_reddit_crypto_posts(
    tags: Optional[List[str]] = None,
    limit_per_tag: int = 8,
    timeout: float = 8.0
) -> List[InspectRequest]:
    """Fetches real-time public posts from Reddit crypto/trading feeds."""
    import json

    selected_subs = tags or DEFAULT_CRYPTO_SUBREDDITS
    requests_out: List[InspectRequest] = []
    seen_ids = set()

    for sub in selected_subs:
        clean_sub = re.sub(r"[^a-zA-Z0-9_]", "", sub.strip())
        if not clean_sub:
            continue
        url = f"https://www.reddit.com/r/{clean_sub}/new.json?limit={min(20, max(1, limit_per_tag))}"
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "DeadInternetDetector-RealTimeCollector/1.0"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            logger.warning(f"[RealtimeCollector] Reddit r/{clean_sub} fetch failed: {e}")
            continue

        children = ((data.get("data") or {}).get("children") or []) if isinstance(data, dict) else []
        for child in children:
            p = child.get("data") or {}
            post_id = str(p.get("id") or "")
            if not post_id:
                continue
            item_id = f"rd_{post_id}"
            if item_id in seen_ids:
                continue

            title = (p.get("title") or "").strip()
            body = _strip_html(p.get("selftext") or "")
            text = f"{title}. {body}".strip() if body else title
            if len(text.split()) < 4:
                continue

            seen_ids.add(item_id)
            author = str(p.get("author") or "anonymous").strip()
            created_utc = p.get("created_utc")
            ts_iso = (
                datetime.fromtimestamp(float(created_utc), tz=timezone.utc).isoformat()
                if created_utc
                else datetime.now(timezone.utc).isoformat()
            )

            requests_out.append(InspectRequest(
                id=item_id,
                platform="reddit",
                content_type="post",
                text=text[:600],
                author_handle=f"u/{author}",
                timestamp=ts_iso,
                post_url=f"https://www.reddit.com{p.get('permalink', '')}" if p.get("permalink") else "",
                extra={"source": "reddit_realtime", "subreddit": clean_sub}
            ))

    return requests_out


def fetch_cointelegraph_rss_posts(limit: int = 8, timeout: float = 8.0) -> List[InspectRequest]:
    """Fetches latest crypto/trading feed items from CoinTelegraph RSS."""
    url = "https://cointelegraph.com/rss"
    items_out: List[InspectRequest] = []
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "DeadInternetDetector-RealTimeCollector/1.0"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        channel = root.find("channel")
        if channel is None:
            return []

        for idx, item_el in enumerate(channel.findall("item")[:limit]):
            title = (item_el.findtext("title") or "").strip()
            desc = _strip_html(item_el.findtext("description") or "")
            link = (item_el.findtext("link") or "").strip()
            pub_date = (item_el.findtext("pubDate") or "").strip()
            text = f"{title}. {desc}".strip() if desc else title
            if len(text.split()) < 4:
                continue

            item_id = f"ct_rss_{abs(hash(link or title)) % 10**9}"
            items_out.append(InspectRequest(
                id=item_id,
                platform="twitter",
                content_type="post",
                text=text[:600],
                author_handle="Cointelegraph_RSS",
                timestamp=datetime.now(timezone.utc).isoformat(),
                followers=100000,
                following=500,
                posts_count=5000,
                post_url=link,
                extra={"source": "cointelegraph_rss", "pub_date": pub_date}
            ))
    except Exception as e:
        logger.warning(f"[RealtimeCollector] CoinTelegraph RSS fetch failed: {e}")

    return items_out


def collect_and_analyze_realtime_crypto(
    tags: Optional[List[str]] = None,
    limit_per_tag: int = 8,
    include_rss: bool = True
) -> Dict[str, Any]:
    """
    Collects real-time crypto & trading posts, evaluates them through all 3 stages
    (Profile + Binoculars/Text Structure + SBERT Network/Semantic), persists results
    to SQLite and MongoDB/JSON, and returns structured analytics.
    """
    collected: List[InspectRequest] = fetch_reddit_crypto_posts(
        tags=tags, limit_per_tag=limit_per_tag
    )
    if include_rss:
        collected.extend(fetch_cointelegraph_rss_posts(limit=6))

    if not collected:
        return {
            "status": "ok",
            "collected": 0,
            "by_label": {},
            "by_platform": {},
            "flagged_samples": [],
            "message": "No real-time items could be fetched right now (network unavailable)."
        }

    # Evaluate using the full 3-stage pipeline
    results = inspect_items(collected, db=None)

    # Persist to SQLite
    pairs = list(zip(collected, results))
    db = SessionLocal()
    try:
        sql_service.save_inspection_batch(pairs, db)
    except Exception as e:
        logger.warning(f"[RealtimeCollector] SQLite save error: {e}")
    finally:
        db.close()

    # Sync to MongoDB / detection_records.json for Overview Dashboard & Cross-Platform Links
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
        # Convert InspectResult to compatible dict objects for mongo_service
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
                    "note": "3-Stage Weighted Fusion (Real-Time Crypto/Trading Collector)",
                    "behaviour_score": ", ".join(res.explanations),
                    "features_triggered": res.explanations,
                    "stage2_method": "text_structure+binoculars",
                    "stage3_method": "sbert"
                }
            }
            for res in results
        ]
        mongo_service.save_analysis_batch(payload_items, mongo_results)
        # Update Stage 3 cluster cache asynchronously/synchronously
        stage3_engine.process_batch(payload_items)
    except Exception as e:
        logger.warning(f"[RealtimeCollector] Mongo/JSON save error: {e}")

    by_label: Dict[str, int] = {}
    by_platform: Dict[str, int] = {}
    flagged_samples: List[Dict[str, Any]] = []

    for req, res in pairs:
        by_label[res.label] = by_label.get(res.label, 0) + 1
        by_platform[res.platform] = by_platform.get(res.platform, 0) + 1
        if res.label in ("SUSPICIOUS", "AI_GENERATED", "BOT_NETWORK"):
            flagged_samples.append({
                "id": res.id,
                "platform": res.platform,
                "author_handle": req.author_handle,
                "label": res.label,
                "risk_score": res.risk_score,
                "confidence": res.confidence,
                "engine_scores": res.engine_scores.model_dump(),
                "cluster_id": res.cluster_id,
                "explanations": res.explanations,
                "text": req.text[:220],
                "post_url": req.post_url
            })

    return {
        "status": "ok",
        "collected": len(results),
        "by_label": by_label,
        "by_platform": by_platform,
        "flagged_count": len(flagged_samples),
        "flagged_samples": flagged_samples[:25]
    }
