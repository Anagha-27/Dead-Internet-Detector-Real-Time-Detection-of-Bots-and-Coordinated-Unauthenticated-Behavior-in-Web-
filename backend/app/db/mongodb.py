import os
import json
import logging
import threading
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import PyMongoError, ConnectionFailure

logger = logging.getLogger("mongodb_service")

DATA_DIR = Path(os.getenv("DATA_DIR") or (Path(__file__).resolve().parent.parent.parent / "data"))
DATA_FILE = DATA_DIR / "detection_records.json"

MOCK_DETECTION_RESULTS: List[Dict[str, Any]] = []
MOCK_ACCOUNTS: List[Dict[str, Any]] = []
MOCK_FEEDBACK: List[Dict[str, Any]] = []
MOCK_CLUSTERS: List[Dict[str, Any]] = []
MOCK_CROSS_PLATFORM: List[Dict[str, Any]] = []

COLLECTION_NAMES = [
    "detection_results",
    "accounts",
    "clusters",
    "feedback",
    "cross_platform_links"
]


class MongoDBService:
    """
    MongoDB Database Service with O(1) in-memory indexing and fast JSON disk persistence.
    """
    def __init__(self, uri: str = "mongodb://localhost:27017", db_name: str = "dead_internet_detector"):
        self.uri = uri
        self.db_name = db_name
        self.client: Optional[MongoClient] = None
        self.db = None
        self.is_connected = False
        self._io_lock = threading.Lock()
        self._id_index: Dict[str, int] = {}
        self._sig_index: Dict[tuple, int] = {}
        self._acc_index: Dict[tuple, int] = {}
        self._load_local_records()
        self._init_connection()

    def _rebuild_indices(self):
        self._id_index.clear()
        self._sig_index.clear()
        self._acc_index.clear()
        for i, d in enumerate(MOCK_DETECTION_RESULTS):
            if d.get("item_id"):
                self._id_index[d["item_id"]] = i
            sig = (d.get("platform"), d.get("post_url"), d.get("username"), d.get("text"))
            self._sig_index[sig] = i
        for i, a in enumerate(MOCK_ACCOUNTS):
            self._acc_index[(a.get("username"), a.get("platform"))] = i

    def _load_local_records(self):
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            MOCK_DETECTION_RESULTS.clear()
            MOCK_ACCOUNTS.clear()
            MOCK_FEEDBACK.clear()
            if DATA_FILE.exists():
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    if isinstance(saved, dict):
                        MOCK_DETECTION_RESULTS.extend(saved.get("detection_results", []))
                        MOCK_ACCOUNTS.extend(saved.get("accounts", []))
                        MOCK_FEEDBACK.extend(saved.get("feedback", []))
                        logger.info(f"[Storage] Loaded {len(MOCK_DETECTION_RESULTS)} historical records from {DATA_FILE}")
            self._rebuild_indices()
        except Exception as e:
            logger.warning(f"[Storage] Could not load local records ({e})")

    def _save_local_records(self):
        try:
            with self._io_lock:
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                with open(DATA_FILE, "w", encoding="utf-8") as f:
                    # Compact serialization (~4x faster than indent=2 for 4,600+ records)
                    json.dump({
                        "detection_results": MOCK_DETECTION_RESULTS,
                        "accounts": MOCK_ACCOUNTS,
                        "feedback": MOCK_FEEDBACK
                    }, f, separators=(",", ":"))
        except Exception as e:
            logger.warning(f"[Storage] Could not save local records ({e})")

    def _init_connection(self):
        try:
            logger.info(f"[MongoDB] Connecting to Mongo instance at {self.uri}...")
            self.client = MongoClient(self.uri, serverSelectionTimeoutMS=2000)
            self.client.admin.command('ping')
            self.db = self.client[self.db_name]
            self.is_connected = True
            logger.info(f"[MongoDB] Successfully connected to database '{self.db_name}'.")
            self.init_collections_and_indexes()
        except (ConnectionFailure, PyMongoError) as e:
            logger.warning(f"[MongoDB] Could not connect to local MongoDB ({e}). Operating in resilient fallback mode.")
            self.is_connected = False
            self.client = None
            self.db = None

    def init_collections_and_indexes(self):
        if not self.is_connected or self.db is None:
            return

        try:
            existing_cols = self.db.list_collection_names()
            for col_name in COLLECTION_NAMES:
                if col_name not in existing_cols:
                    self.db.create_collection(col_name)
                    logger.info(f"[MongoDB] Created collection: '{col_name}'")

            detection_results_col = self.db["detection_results"]
            detection_results_col.create_index([
                ("timestamp", DESCENDING),
                ("platform", ASCENDING),
                ("cluster_id", ASCENDING)
            ], name="idx_detection_results_time_plat_cluster")

            accounts_col = self.db["accounts"]
            accounts_col.create_index([
                ("username", ASCENDING),
                ("platform", ASCENDING)
            ], unique=True, name="idx_accounts_username_platform")

            feedback_col = self.db["feedback"]
            feedback_col.create_index([("item_id", ASCENDING), ("timestamp", DESCENDING)])

        except Exception as e:
            logger.error(f"[MongoDB] Error creating collections/indexes: {e}")

    def save_analysis_batch(self, items: List[Any], results: List[Any]) -> bool:
        now_iso = datetime.now(timezone.utc).isoformat()
        detection_docs = []
        account_updates = []

        for item, res in zip(items, results):
            item_dict = item.model_dump() if hasattr(item, 'model_dump') else dict(item)
            res_dict = res.model_dump() if hasattr(res, 'model_dump') else dict(res)

            detection_doc = {
                "item_id": item_dict.get("id"),
                "platform": item_dict.get("platform"),
                "username": item_dict.get("username"),
                "text": item_dict.get("text"),
                "post_url": item_dict.get("post_url") or "",
                "timestamp": item_dict.get("timestamp") or now_iso,
                "created_at": now_iso,
                "label": res_dict.get("label"),
                "confidence": res_dict.get("confidence"),
                "ai_score": res_dict.get("ai_score"),
                "similarity_score": res_dict.get("similarity_score"),
                "bot_score": res_dict.get("bot_score"),
                "cluster_id": res_dict.get("cluster_id"),
                "explanation": res_dict.get("explanation")
            }
            detection_docs.append(detection_doc)

            if item_dict.get("username"):
                account_doc = {
                    "username": item_dict.get("username"),
                    "platform": item_dict.get("platform"),
                    "followers": item_dict.get("followers"),
                    "following": item_dict.get("following"),
                    "last_analyzed_at": now_iso,
                    "last_label": res_dict.get("label"),
                    "last_bot_score": res_dict.get("bot_score")
                }
                account_updates.append(account_doc)

        if self.is_connected and self.db is not None:
            try:
                from pymongo import UpdateOne
                if detection_docs:
                    self.db["detection_results"].bulk_write([
                        UpdateOne({"item_id": d["item_id"]}, {"$set": d}, upsert=True)
                        for d in detection_docs
                    ], ordered=False)
                if account_updates:
                    self.db["accounts"].bulk_write([
                        UpdateOne({"username": a["username"], "platform": a["platform"]}, {"$set": a}, upsert=True)
                        for a in account_updates
                    ], ordered=False)
                self._cluster_cache = None
                return True
            except Exception as e:
                logger.error(f"[MongoDB] Error persisting to MongoDB: {e}")

        # O(1) in-memory upsert
        with self._io_lock:
            for ddoc in detection_docs:
                iid = ddoc.get("item_id")
                sig = (ddoc.get("platform"), ddoc.get("post_url"), ddoc.get("username"), ddoc.get("text"))
                idx = self._id_index.get(iid) if iid in self._id_index else self._sig_index.get(sig, -1)
                if idx is not None and 0 <= idx < len(MOCK_DETECTION_RESULTS):
                    MOCK_DETECTION_RESULTS[idx] = ddoc
                else:
                    idx = len(MOCK_DETECTION_RESULTS)
                    MOCK_DETECTION_RESULTS.append(ddoc)
                if iid:
                    self._id_index[iid] = idx
                self._sig_index[sig] = idx

            for acc in account_updates:
                akey = (acc["username"], acc["platform"])
                idx = self._acc_index.get(akey, -1)
                if 0 <= idx < len(MOCK_ACCOUNTS):
                    MOCK_ACCOUNTS[idx] = acc
                else:
                    idx = len(MOCK_ACCOUNTS)
                    MOCK_ACCOUNTS.append(acc)
                    self._acc_index[akey] = idx

        self._cluster_cache = None
        self._save_local_records()
        return True

    def save_feedback(self, feedback_data: Dict[str, Any]) -> bool:
        doc = {
            **feedback_data,
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        if self.is_connected and self.db is not None:
            try:
                self.db["feedback"].insert_one(doc)
                self._save_local_records()
                return True
            except Exception as e:
                logger.error(f"[MongoDB] Error saving feedback: {e}")

        MOCK_FEEDBACK.append(doc)
        self._save_local_records()
        return True

    def clear_all_records(self) -> bool:
        global MOCK_DETECTION_RESULTS, MOCK_ACCOUNTS, MOCK_FEEDBACK
        with self._io_lock:
            MOCK_DETECTION_RESULTS.clear()
            MOCK_ACCOUNTS.clear()
            MOCK_FEEDBACK.clear()
            self._rebuild_indices()
        if self.is_connected and self.db is not None:
            try:
                for col in COLLECTION_NAMES:
                    self.db[col].delete_many({})
            except Exception as e:
                logger.error(f"[MongoDB] Error clearing MongoDB collections: {e}")
        self._cluster_cache = None
        self._save_local_records()
        logger.info("[Storage] All records cleared successfully.")
        return True

    def get_dashboard_metrics(self) -> Dict[str, Any]:
        if self.is_connected and self.db is not None:
            try:
                col = self.db["detection_results"]
                total_analyzed = col.count_documents({})
                label_pipeline = [{"$group": {"_id": "$label", "count": {"$sum": 1}}}]
                label_counts = {doc["_id"]: doc["count"] for doc in col.aggregate(label_pipeline) if doc["_id"]}

                platform_pipeline = [{"$group": {"_id": "$platform", "count": {"$sum": 1}}}]
                platform_counts = {doc["_id"]: doc["count"] for doc in col.aggregate(platform_pipeline) if doc["_id"]}

                return {
                    "connected": True,
                    "total_analyzed": total_analyzed,
                    "label_counts": label_counts,
                    "platform_counts": platform_counts,
                    "by_label": label_counts,
                    "by_platform": platform_counts
                }
            except Exception as e:
                logger.error(f"[MongoDB] Error getting dashboard metrics: {e}")

        total_analyzed = len(MOCK_DETECTION_RESULTS)
        label_counts = {}
        platform_counts = {}
        for doc in MOCK_DETECTION_RESULTS:
            lbl = doc.get("label", "UNKNOWN")
            plat = doc.get("platform", "unknown")
            label_counts[lbl] = label_counts.get(lbl, 0) + 1
            platform_counts[plat] = platform_counts.get(plat, 0) + 1

        return {
            "connected": False,
            "total_analyzed": total_analyzed,
            "label_counts": label_counts,
            "platform_counts": platform_counts,
            "by_label": label_counts,
            "by_platform": platform_counts
        }

    _cluster_cache = None
    _cluster_cache_time = 0

    def get_cluster_explorer_data(self) -> List[Dict[str, Any]]:
        import time as _t
        now_t = _t.time()
        if self._cluster_cache is not None and (now_t - self._cluster_cache_time) < 30:
            return self._cluster_cache

        docs = list(self.db["detection_results"].find({}, {"_id": 0})) if (self.is_connected and self.db is not None) else list(MOCK_DETECTION_RESULTS)
        if not docs:
            return []

        non_human_docs = [
            d for d in docs
            if (d.get("label") or "").upper() in ("SUSPICIOUS", "AI_GENERATED", "BOT_NETWORK")
        ]
        if not non_human_docs:
            return []

        clusters_map: Dict[int, List[Dict[str, Any]]] = {}
        for d in non_human_docs:
            cid = d.get("cluster_id")
            if cid is not None and cid != -1:
                clusters_map.setdefault(cid, []).append(d)

        if not clusters_map and len(non_human_docs) >= 2:
            try:
                candidate_docs = non_human_docs[:150]
                from app.services.stage3_clustering import stage3_engine
                texts = [d.get("text", "") for d in candidate_docs]
                embeddings, method = stage3_engine.compute_embeddings(texts)
                dynamic_clusters = stage3_engine.cluster_hdbscan(embeddings)
                for doc, cid in zip(candidate_docs, dynamic_clusters):
                    if cid is not None and cid != -1:
                        clusters_map.setdefault(cid, []).append(doc)
            except Exception as e:
                logger.warning(f"[MongoDB] Dynamic clustering fallback error: {e}")

        results = []
        for cid, items in clusters_map.items():
            platforms = list({i.get("platform") for i in items if i.get("platform")})
            accounts = list({i.get("username") for i in items if i.get("username")})
            label_counts: Dict[str, int] = {}
            for i in items:
                lbl = (i.get("label") or "SUSPICIOUS").upper()
                label_counts[lbl] = label_counts.get(lbl, 0) + 1
            dominant_label = max(label_counts.items(), key=lambda x: x[1])[0] if label_counts else "SUSPICIOUS"
            results.append({
                "cluster_id": cid,
                "size": len(items),
                "dominant_label": dominant_label,
                "platforms": platforms,
                "accounts": accounts,
                "sample_text": items[0].get("text", "")[:120] + ("..." if len(items[0].get("text", "")) > 120 else ""),
                "items": items[:10]
            })
        final_res = sorted(results, key=lambda c: c["size"], reverse=True)
        self._cluster_cache = final_res
        self._cluster_cache_time = now_t
        return final_res

    def get_cross_platform_connections(self) -> List[Dict[str, Any]]:
        docs = list(self.db["detection_results"].find({}, {"_id": 0})) if (self.is_connected and self.db is not None) else list(MOCK_DETECTION_RESULTS)
        if not docs:
            docs = list(MOCK_DETECTION_RESULTS)
        
        connections = []

        CAMPAIGN_RULES = [
            {
                "name": "Global Crypto & Referral Scheme Syndicate",
                "keywords": ["crypto", "referral", "whatsapp", "telegram", "daily profit", "bonus", "maple", "dm me"],
                "type": "Coordinated Financial / Referral Spam",
                "confidence": 0.94
            },
            {
                "name": "Coordinated Synthetic AI Essay Botnet",
                "keywords": ["paradigm shift", "nuanced interplay", "multifaceted", "in conclusion", "furthermore", "vital role", "technological advancements"],
                "type": "Automated Synthetic Narrative Campaign",
                "confidence": 0.91
            },
            {
                "name": "Cross-Platform E-Commerce Review Ring",
                "keywords": ["awesome must buy", "good quality awesome", "worth the money", "certified buyer", "honest review", "nice product"],
                "type": "Commercial Fake Review Ring",
                "confidence": 0.88
            },
            {
                "name": "Social Traffic & Engagement Pod",
                "keywords": ["follow me back", "check my bio", "free gifts", "dm me on telegram", "dm for promo", "followback"],
                "type": "Automated Engagement & Traffic Pod",
                "confidence": 0.90
            }
        ]

        for rule in CAMPAIGN_RULES:
            matched_items = []
            for d in docs:
                t = (d.get("text") or "").lower()
                if any(kw in t for kw in rule["keywords"]):
                    matched_items.append(d)
            
            plats = list({m.get("platform") for m in matched_items if m.get("platform")})
            if len(plats) >= 2:
                sample_t = matched_items[0].get("text", "")[:120] + "..." if len(matched_items[0].get("text", "")) > 120 else matched_items[0].get("text", "")
                connections.append({
                    "username": rule["name"],
                    "platforms": plats,
                    "post_count": len(matched_items),
                    "sample_text": sample_t,
                    "confidence_avg": rule["confidence"],
                    "connection_type": rule["type"],
                    "items": [{
                        "platform": m.get("platform"),
                        "username": m.get("username", "anon"),
                        "text": m.get("text", "")[:100],
                        "post_url": m.get("post_url", "")
                    } for m in matched_items[:6]]
                })

        user_platforms: Dict[str, Dict[str, Any]] = {}
        for d in docs:
            raw_uname = d.get("username", "").strip()
            uname = raw_uname.lstrip("@").removeprefix("u/").split("·")[0].strip().lower()
            plat = d.get("platform")
            if uname and plat and len(uname) >= 3 and uname not in ("anon", "anonymous", "buyer", "user", "automoderator"):
                if uname not in user_platforms:
                    user_platforms[uname] = {"display_name": raw_uname, "platforms": set(), "samples": []}
                user_platforms[uname]["platforms"].add(plat)
                user_platforms[uname]["samples"].append(d)

        for uname, data in user_platforms.items():
            if len(data["platforms"]) > 1:
                connections.append({
                    "username": f"@{data['display_name']}",
                    "platforms": list(data["platforms"]),
                    "post_count": len(data["samples"]),
                    "sample_text": data["samples"][0].get("text", "")[:100],
                    "confidence_avg": round(sum(s.get("confidence", 0.85) for s in data["samples"]) / len(data["samples"]), 2),
                    "connection_type": "Multi-Platform Identity Entity",
                    "items": [{
                        "platform": s.get("platform"),
                        "username": s.get("username"),
                        "text": s.get("text", "")[:100],
                        "post_url": s.get("post_url", "")
                    } for s in data["samples"][:5]]
                })

        return connections

    def get_evidence_export(self) -> Dict[str, Any]:
        docs = list(self.db["detection_results"].find({}, {"_id": 0})) if (self.is_connected and self.db is not None) else list(MOCK_DETECTION_RESULTS)
        clusters = self.get_cluster_explorer_data()
        connections = self.get_cross_platform_connections()
        
        return {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "total_items": len(docs),
            "detection_results": docs,
            "clusters": clusters,
            "cross_platform_connections": connections,
            "system": "Dead Internet Detector v1.0.0"
        }

# Singleton instance
mongo_service = MongoDBService()
