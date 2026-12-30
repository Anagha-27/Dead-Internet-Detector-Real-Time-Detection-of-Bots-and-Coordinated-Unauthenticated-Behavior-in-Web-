import sys
import os

sys.path.insert(0, os.path.abspath("backend"))

from app.services.analyzer import analyze_item
from app.models.schemas import ItemPayload

tests = [
    ("Eagle_7154", "I started investing 6 months ago in mutual funds."),
    ("user1", "This is a great investment decision for any investor who wants to reinvest or divest."),
    ("user2", "Sent via telegraph service."),
    ("spam_bot", "DM me on Telegram for crypto signals")
]

print("=== TESTING ANALYZER EDGE CASES ===")
for i, (username, text) in enumerate(tests):
    payload = ItemPayload(
        id=str(i),
        platform="reddit",
        username=username,
        text=text,
        post_url="http://localhost",
        timestamp="2026-08-13T12:00:00Z"
    )
    result = analyze_item(payload)
    print(f"[{username}] '{text[:40]}...' -> Label: {result.label} (bot_score: {result.bot_score}, ai_score: {result.ai_score})")
