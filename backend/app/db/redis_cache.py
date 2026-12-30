import hashlib
import json
import logging
import socket
import threading
import time
from typing import Optional, Dict, Any, Tuple

logger = logging.getLogger("redis_cache")

class RedisCacheService:
    """
    Phase F Step 24 — Redis Analysis Cache.
    Keys on content hash (SHA-256 of normalized text) with 24-hour TTL (86,400s).
    
    Resilience:
    - If Redis server is available, uses real Redis.
    - If Redis is unavailable or fails, falls back transparently to in-memory TTL dictionary.
    - Connects lazily with a short probe (<= 0.5s), logs one warning, and NEVER crashes startup.
    """
    CACHE_PREFIX = "did:v2:cache:"

    def __init__(self, host: str = "127.0.0.1", port: int = 6379, db: int = 0, default_ttl: int = 86400):
        self.host = host
        self.port = port
        self.db = db
        self.default_ttl = default_ttl
        self.redis_client = None
        self.is_connected = False
        self._connection_attempted = False
        self._lock = threading.Lock()
        self._in_memory_store: Dict[str, Tuple[Dict[str, Any], float]] = {}

    def _ensure_connected(self):
        if self._connection_attempted:
            return
        with self._lock:
            if self._connection_attempted:
                return
            self._connection_attempted = True
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.5)
                s.connect((self.host, self.port))
                s.close()
                import redis
                client = redis.Redis(
                    host=self.host,
                    port=self.port,
                    db=self.db,
                    socket_timeout=1.0,
                    socket_connect_timeout=1.0,
                    decode_responses=True
                )
                client.ping()
                self.redis_client = client
                self.is_connected = True
                logger.info(f"[RedisCache] Connected to Redis at {self.host}:{self.port}/{self.db} (TTL: {self.default_ttl}s).")
            except Exception as e:
                logger.warning(f"[RedisCache] Redis not available ({e}). Operating in in-memory TTL cache fallback mode.")
                self.redis_client = None
                self.is_connected = False

    @staticmethod
    def compute_content_hash(text: str) -> str:
        """Computes deterministic SHA-256 hash of normalized text."""
        normalized = " ".join(text.strip().split())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def get(self, text: str) -> Optional[Dict[str, Any]]:
        self._ensure_connected()
        content_hash = self.compute_content_hash(text)
        cache_key = f"{self.CACHE_PREFIX}{content_hash}"

        if self.is_connected and self.redis_client:
            try:
                cached_str = self.redis_client.get(cache_key)
                if cached_str:
                    return json.loads(cached_str)
            except Exception as e:
                logger.warning(f"[RedisCache] Read error: {e}")

        with self._lock:
            if cache_key in self._in_memory_store:
                data, expiry = self._in_memory_store[cache_key]
                if time.time() < expiry:
                    return data
                else:
                    del self._in_memory_store[cache_key]

        return None

    def set(self, text: str, analysis_data: Dict[str, Any], ttl: Optional[int] = None) -> bool:
        self._ensure_connected()
        ttl_seconds = ttl or self.default_ttl
        content_hash = self.compute_content_hash(text)
        cache_key = f"{self.CACHE_PREFIX}{content_hash}"

        if self.is_connected and self.redis_client:
            try:
                self.redis_client.setex(cache_key, ttl_seconds, json.dumps(analysis_data))
                return True
            except Exception as e:
                logger.warning(f"[RedisCache] Write error: {e}")

        expiry = time.time() + ttl_seconds
        with self._lock:
            self._in_memory_store[cache_key] = (analysis_data, expiry)
        return True

    def clear(self):
        self._ensure_connected()
        if self.is_connected and self.redis_client:
            try:
                keys = self.redis_client.keys(f"{self.CACHE_PREFIX}*")
                if keys:
                    self.redis_client.delete(*keys)
            except Exception:
                pass
        with self._lock:
            self._in_memory_store.clear()

# Singleton cache instance
cache_service = RedisCacheService()
