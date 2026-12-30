"""Benchmark script for Dead Internet Detector API latency."""
import urllib.request
import json
import time

BASE = "http://127.0.0.1:8000"

def post_batch(items):
    payload = json.dumps({"items": items}).encode()
    req = urllib.request.Request(
        BASE + "/api/v1/inspect/batch",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    t0 = time.time()
    res = urllib.request.urlopen(req)
    elapsed = time.time() - t0
    data = json.loads(res.read().decode())
    return elapsed, data

# Wait for backend
for _ in range(15):
    try:
        r = urllib.request.urlopen(BASE + "/api/v1/health", timeout=2)
        if r.status == 200:
            health = json.loads(r.read().decode())
            print("Health:", health)
            break
    except Exception:
        time.sleep(1)

# TEST 1: 10 typical short human comments (should hit heuristic_fast path)
human_items = [
    {"id": "h1", "platform": "youtube", "content_type": "comment", "text": "awesome video!", "author_handle": "alice"},
    {"id": "h2", "platform": "youtube", "content_type": "comment", "text": "loved it", "author_handle": "bob"},
    {"id": "h3", "platform": "youtube", "content_type": "comment", "text": "first comment!", "author_handle": "charlie"},
    {"id": "h4", "platform": "youtube", "content_type": "comment", "text": "great breakdown of the topic", "author_handle": "dave"},
    {"id": "h5", "platform": "youtube", "content_type": "comment", "text": "what camera do you use?", "author_handle": "eve"},
    {"id": "h6", "platform": "reddit", "content_type": "comment", "text": "this is so true lol", "author_handle": "frank"},
    {"id": "h7", "platform": "reddit", "content_type": "comment", "text": "underrated comment right here", "author_handle": "grace"},
    {"id": "h8", "platform": "twitter", "content_type": "comment", "text": "facts!!", "author_handle": "hank"},
    {"id": "h9", "platform": "twitter", "content_type": "comment", "text": "can someone explain this?", "author_handle": "iris"},
    {"id": "h10", "platform": "instagram", "content_type": "comment", "text": "love this photo so much", "author_handle": "jack"},
]
elapsed1, d1 = post_batch(human_items)
labels1 = [r["label"] for r in d1["results"]]
print(f"TEST 1 - 10 human comments: {round(elapsed1*1000)}ms  labels={labels1}")

# TEST 2: Same batch again (server-side cache)
elapsed2, d2 = post_batch(human_items)
print(f"TEST 2 - Same 10 (cached):  {round(elapsed2*1000)}ms")

# TEST 3: Mixed batch with AI text + spam + review
mixed_items = [
    {"id": "m1", "platform": "youtube", "content_type": "comment", "text": "nice vid", "author_handle": "u1"},
    {"id": "m2", "platform": "youtube", "content_type": "comment",
     "text": "In conclusion, this multifaceted tapestry underscores the pedagogical paradigm shift and its vital role in fostering sustainable urban development.",
     "author_handle": "u2"},
    {"id": "m3", "platform": "twitter", "content_type": "comment",
     "text": "Free crypto giveaway! DM me on telegram for daily profits! Use code MAPLE for 10% off!",
     "author_handle": "spambot99"},
    {"id": "m4", "platform": "flipkart", "content_type": "review",
     "text": "nice product good quality", "author_handle": "buyer1", "rating": 5},
    {"id": "m5", "platform": "reddit", "content_type": "comment",
     "text": "totally agree with this take", "author_handle": "u5"},
]
elapsed3, d3 = post_batch(mixed_items)
print(f"TEST 3 - 5 mixed items:     {round(elapsed3*1000)}ms")
for r in d3["results"]:
    es = r.get("engine_scores", {})
    print(f"  {r['id']}: {r['label']:15s} risk={r['risk_score']}  ai={es.get('content_ai_score',0)}  bot={es.get('content_bot_score',0)}")

# TEST 4: 25-item batch simulating a full YouTube page load
big_items = [
    {"id": f"big_{i}", "platform": "youtube", "content_type": "comment",
     "text": t, "author_handle": f"user{i}"}
    for i, t in enumerate([
        "great video", "subscribed!", "love this channel", "so helpful",
        "can you do a tutorial?", "first!", "nice edit", "10/10",
        "this is exactly what I needed", "perfect explanation", "wow amazing",
        "super cool", "best video on this topic", "thanks for sharing",
        "learned something new today", "very informative", "good stuff",
        "the editing is fire", "bro this is sick", "keep it up",
        "love the vibe", "clean content", "W video", "goated creator", "like if you agree"
    ])
]
elapsed4, d4 = post_batch(big_items)
print(f"TEST 4 - 25 short comments: {round(elapsed4*1000)}ms")

# TEST 5: Same 25 again (cached)
elapsed5, d5 = post_batch(big_items)
print(f"TEST 5 - Same 25 (cached):  {round(elapsed5*1000)}ms")

print("\n=== SUMMARY ===")
print(f"  10 human comments (fresh):  {round(elapsed1*1000)}ms")
print(f"  10 human comments (cached): {round(elapsed2*1000)}ms")
print(f"   5 mixed items (fresh):     {round(elapsed3*1000)}ms")
print(f"  25 short comments (fresh):  {round(elapsed4*1000)}ms")
print(f"  25 short comments (cached): {round(elapsed5*1000)}ms")
