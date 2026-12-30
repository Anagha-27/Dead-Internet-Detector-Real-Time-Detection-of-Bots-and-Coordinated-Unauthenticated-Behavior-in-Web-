"""
test_redis_cache.py — Step 51 Cache Verification & Concurrency Tests.

Tests:
1. Deterministic SHA-256 content hashing
2. First call populates cache; second call with identical text returns cached outcome
3. Cache hit preserves detection accuracy while skipping model forward pass
4. 24h TTL expiration handling
5. Multi-threaded concurrency race-condition testing
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import time
import concurrent.futures
import pytest
from app.models.schemas import ItemPayload
from app.db.redis_cache import cache_service, RedisCacheService
from app.services.analyzer import analyze_batch, analyze_item


class TestRedisCacheStep51:

    @pytest.fixture(autouse=True)
    def clear_cache(self):
        cache_service.clear()
        yield
        cache_service.clear()

    def test_content_hashing_normalization(self):
        """Whitespace differences normalize to identical SHA-256 hash."""
        text1 = "This is a coordinated message."
        text2 = "  This   is   a   coordinated   message.  "
        hash1 = RedisCacheService.compute_content_hash(text1)
        hash2 = RedisCacheService.compute_content_hash(text2)
        assert hash1 == hash2
        assert len(hash1) == 64

    def test_second_call_hits_cache_and_skips_inference(self):
        """
        Step 51 requirement:
        Sending identical text twice: 1st call analyzes & caches; 2nd call hits cache immediately.
        """
        item1 = ItemPayload(
            id="req_001",
            platform="reddit",
            username="bot_tester",
            text="Furthermore in conclusion this tapestry is vital.",
            followers=10,
            following=500
        )
        item2 = ItemPayload(
            id="req_002",  # different ID, identical text
            platform="twitter",
            username="another_user",
            text="Furthermore in conclusion this tapestry is vital."
        )

        # Call 1: Miss & Compute
        start_1 = time.perf_counter()
        res1 = analyze_batch([item1])
        elapsed_1 = time.perf_counter() - start_1
        assert len(res1) == 1
        assert res1[0].id == "req_001"

        # Verify cache was populated
        cached = cache_service.get(item1.text)
        assert cached is not None
        assert cached["label"] == res1[0].label

        # Call 2: Hit cache (instantaneous)
        start_2 = time.perf_counter()
        res2 = analyze_batch([item2])
        elapsed_2 = time.perf_counter() - start_2
        assert len(res2) == 1
        assert res2[0].id == "req_002"
        assert res2[0].label == res1[0].label
        assert res2[0].ai_score == res1[0].ai_score

        assert elapsed_2 < max(0.1, elapsed_1)

    def test_ttl_expiration(self):
        """Items past TTL return None (cache miss)."""
        text = "Expiring message test"
        cache_service.set(text, {"label": "HUMAN", "confidence": 0.99, "ai_score": 0.0, "bot_score": 0.0}, ttl=1)
        
        # Immediate get
        assert cache_service.get(text) is not None
        
        # After 1.1s expiry
        time.sleep(1.1)
        assert cache_service.get(text) is None

    def test_concurrent_multithreaded_cache_access(self):
        """
        Concurrency test: 20 simultaneous threads reading and writing to the cache
        simultaneously to verify thread-safety without race conditions or data corruption.
        """
        num_threads = 20
        unique_texts = [f"Unique comment for concurrency test #{i}" for i in range(num_threads)]
        
        def worker(idx: int):
            text = unique_texts[idx % 5]  # 5 distinct texts shared across 20 threads
            item = ItemPayload(
                id=f"thread_item_{idx}",
                platform="reddit",
                username=f"user_{idx}",
                text=text
            )
            # Mix of reads, writes, and full analyze calls
            res = analyze_item(item)
            cached = cache_service.get(text)
            return res.label, cached is not None

        with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
            futures = [executor.submit(worker, i) for i in range(num_threads)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]

        assert len(results) == num_threads
        for label, was_cached in results:
            assert label in ("HUMAN", "AI_GENERATED", "SUSPICIOUS", "BOT_NETWORK")
            assert was_cached is True
