"""
scripts/generate_dataset.py — Unified Social Media & Shopping Review Dataset Generator
======================================================================================
Produces a consolidated, schema-aligned dataset combining social media discussions
(YouTube, Reddit, Twitter/X, Instagram) and shopping reviews (Ajio, Flipkart, Amazon).

Unified Schema:
  1. id: Unique deterministic identifier
  2. platform: "youtube" | "reddit" | "twitter" | "instagram" | "ajio" | "flipkart"
  3. content_type: "comment" | "review"
  4. author_handle: Anonymized / generated account handle
  5. text: Post body or review text
  6. rating: Optional float (1.0 - 5.0) for reviews, empty for social posts
  7. timestamp: ISO-8601 UTC timestamp
  8. product_id: Optional string (e.g. AJIO_101) for reviews, empty for social posts
  9. product_name: Optional string for reviews, empty for social posts
  10. verified_purchase: Optional boolean for reviews, empty for social posts
  11. helpful_count: Optional integer for reviews/comments
  12. followers: Optional integer for social accounts, empty for shopping reviews
  13. following: Optional integer for social accounts, empty for shopping reviews
  14. provenance: Source origin (e.g., 'synthetic_social', 'public_human_shopping', etc.)
  15. cluster_id: Optional cluster ID for coordinated bot networks / farms
  16. true_label: Ground truth ("HUMAN" | "AI_GENERATED" | "SUSPICIOUS" | "BOT_NETWORK")
"""

import sys
import csv
import random
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Any

SEED = 42
random.seed(SEED)

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
OUTPUT_CSV = SCRIPT_DIR / "data_unified.csv"

FIELDNAMES = [
    "id",
    "platform",
    "content_type",
    "author_handle",
    "text",
    "rating",
    "timestamp",
    "product_id",
    "product_name",
    "verified_purchase",
    "helpful_count",
    "followers",
    "following",
    "provenance",
    "cluster_id",
    "true_label"
]

SOCIAL_PLATFORMS = ["twitter", "reddit", "youtube", "instagram"]

HUMAN_SOCIAL_CORPUS = [
    "honestly think the camera on the pixel is way better in low light compared to the iphone",
    "added a pinch of nutmeg and it tasted way better than the original recipe!",
    "just finished the novel. that ending broke my heart into a thousand pieces",
    "can someone explain why public transit is so underfunded in suburban areas?",
    "great match today! defense was rock solid in the second half",
    "the typography in this design looks really clean, which font did you use?",
    "my cat decided the new expensive bed is evil and slept in the cardboard box instead",
    "traffic on the interstate was completely stopped for two hours this morning",
    "really appreciate you making this tutorial! solved the exact bug i was stuck on",
    "the acoustics in this concert hall are unbelievable. best live sound i've heard"
]

BOT_SOCIAL_CORPUS = [
    "DM me on telegram @crypto_gainz_{i} for guaranteed 300% profit today! Free bitcoin now!",
    "Follow me follow back instantly! Free followers free money check my bio link now! +1800555{i:04d}",
    "WhatsApp me on +12345678{i:03d} to invest in bitcoin mining. Double your capital in 24 hours.",
    "Check my bio for exclusive promo codes and free vouchers! Limited time offer!",
    "Guaranteed returns on crypto investments. Message me whatsapp +44791112{i:04d} today!",
    "Join our discord for insider stock signals and free signals! Link in bio!"
]

AI_SOCIAL_CORPUS = [
    "In conclusion, this multifaceted development underscores the nuanced interplay between technological progress and ethical governance.",
    "It is important to note that the tapestry of modern urban development requires a balanced synthesis of sustainable planning and human-centric design.",
    "Furthermore, delving into the intricacies of this pedagogical approach reveals a profound testament to educational innovation.",
    "As an AI language model, exploring the multidimensional paradigm shift in renewable energy illustrates the vital role of civic engagement."
]

def generate_social_records(n: int = 25000) -> List[Dict[str, Any]]:
    records = []
    base_date = datetime(2026, 9, 1, 10, 0, 0)
    for i in range(n):
        r = random.random()
        platform = random.choice(SOCIAL_PLATFORMS)
        ts = (base_date + timedelta(days=random.randint(0, 70), minutes=random.randint(0, 1440))).isoformat() + "Z"

        if r < 0.50:
            # Human
            text = random.choice(HUMAN_SOCIAL_CORPUS)
            author = f"user_{random.randint(100, 9999)}"
            followers = random.randint(50, 2500)
            following = random.randint(40, 800)
            label = "HUMAN"
            cid = None
            prov = "synthetic_social_human"
        elif r < 0.75:
            # Bot / Network
            text = random.choice(BOT_SOCIAL_CORPUS).format(i=i)
            author = f"bot_promo_{random.randint(100, 9999)}"
            followers = random.randint(0, 15)
            following = random.randint(500, 3000)
            label = "BOT_NETWORK"
            cid = (i % 50) + 1
            prov = "synthetic_social_bot"
        elif r < 0.90:
            # AI
            text = random.choice(AI_SOCIAL_CORPUS)
            author = f"author_{random.randint(100, 9999)}"
            followers = random.randint(100, 1200)
            following = random.randint(100, 600)
            label = "AI_GENERATED"
            cid = None
            prov = "synthetic_social_ai"
        else:
            # Suspicious
            text = "Follow back fast! Check my link! Promo deal!"
            author = f"acc_{random.randint(1000, 9999)}"
            followers = random.randint(5, 50)
            following = random.randint(800, 2500)
            label = "SUSPICIOUS"
            cid = None
            prov = "synthetic_social_suspicious"

        records.append({
            "id": f"soc_{i:06d}",
            "platform": platform,
            "content_type": "comment",
            "author_handle": author,
            "text": text,
            "rating": "",
            "timestamp": ts,
            "product_id": "",
            "product_name": "",
            "verified_purchase": "",
            "helpful_count": random.randint(0, 50),
            "followers": followers,
            "following": following,
            "provenance": prov,
            "cluster_id": cid or "",
            "true_label": label
        })
    return records

def load_or_generate_review_records() -> List[Dict[str, Any]]:
    reviews_csv = SCRIPT_DIR / "data_reviews.csv"
    if not reviews_csv.exists():
        from build_review_dataset import build_dataset
        build_dataset()

    records = []
    with open(reviews_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            records.append({k: row.get(k, "") for k in FIELDNAMES})
    return records

def generate_unified_dataset(total_records: int = 35000):
    print(f"[UnifiedDataset] Generating unified dataset with {total_records} rows...")
    # 25,000 social + 10,000 reviews = 35,000 total
    social_records = generate_social_records(25000)
    review_records = load_or_generate_review_records()

    combined = social_records + review_records
    random.shuffle(combined)

    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(combined)

    print(f"[UnifiedDataset] Wrote {len(combined)} rows to {OUTPUT_CSV}")
    print("[UnifiedDataset] By Content Type:")
    c_counts = {}
    for r in combined:
        ct = r["content_type"]
        c_counts[ct] = c_counts.get(ct, 0) + 1
    for k, v in c_counts.items():
        print(f"  • {k}: {v} ({round(v/len(combined)*100, 1)}%)")

if __name__ == "__main__":
    generate_unified_dataset()
