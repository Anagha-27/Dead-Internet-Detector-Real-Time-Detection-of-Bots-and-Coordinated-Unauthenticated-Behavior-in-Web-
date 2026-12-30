// scripts/build_review_dataset.py – Build the unified review dataset
// ---------------------------------------------------------------
// Generates data/data_reviews.csv (~50 000 rows) with a unified schema:
//   text, rating, reviewer_name, date, product, platform,
//   label, label_source, cluster_id, split, provenance
// The script combines:
//   (a) public human‑written review CSVs placed in data/raw/ (Flipkart, Amazon, Yelp, …)
//   (b) public fake‑review CSVs (if any) in data/raw/
//   (c) LLM‑generated synthetic reviews (English & Hinglish)
//   (d) Synthetic coordinated‑bot review farms (shared templates, bursts, etc.)
// If data/raw/ is empty, only (c) and (d) are generated and the script prints a
//   reminder of which public datasets to download and where to place them.
// ---------------------------------------------------------------

import csv
import json
import os
import random
import re
import string
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
SEED = 42
random.seed(SEED)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUTPUT_CSV = PROJECT_ROOT / "data" / "data_reviews.csv"
TARGET_ROWS = 50000
TRAIN_RATIO = 0.8
VAL_RATIO = 0.1  # test gets remaining 0.1

# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------
def read_csv_file(path: Path) -> List[Dict[str, Any]]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    return rows

def write_csv_file(path: Path, fieldnames: List[str], rows: List[Dict[str, Any]]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

def slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")

def generate_random_date(start: datetime, end: datetime) -> str:
    delta = end - start
    random_days = random.randint(0, delta.days)
    dt = start + timedelta(days=random_days)
    return dt.strftime("%Y-%m-%d")

def generate_synthetic_ai_review(product: str, platform: str, language: str) -> Dict[str, Any]:
    # Very naive synthetic generation – in practice you would call an LLM.
    adjectives = ["great", "awesome", "fantastic", "amazing", "good", "decent"]
    nouns = ["battery", "design", "camera", "price", "performance", "size"]
    verb_phrases = ["works like a charm", "exceeds expectations", "is worth every rupee"]
    text = f"The {random.choice(adjectives)} {random.choice(nouns)} {random.choice(verb_phrases)}."
    if language == "hinglish":
        # inject a few Hindi words – again a placeholder.
        text = f"Ye {random.choice(['bahut', 'kafi', 'accha'])} {random.choice(['hai', 'hai bhai'])}. " + text
    rating = random.choice([5, 4, 3, 2, 1])
    return {
        "text": text,
        "rating": rating,
        "reviewer_name": "SyntheticBot",
        "date": generate_random_date(datetime(2022, 1, 1), datetime(2023, 12, 31)),
        "product": product,
        "platform": platform,
        "label": "ai",
        "label_source": "synthetic_ai",
        "cluster_id": "",
        "split": "",
        "provenance": "synthetic_ai"
    }

def generate_synthetic_bot_cluster(product: str, platform: str, cluster_id: str) -> List[Dict[str, Any]]:
    base_template = "I love this product, it is exactly what I needed."
    reviews = []
    for i in range(random.randint(5, 15)):
        # Slightly vary the text to mimic coordinated farms.
        variation = base_template + f" Review {i+1} of cluster {cluster_id}."
        rating = random.choice([5, 4])  # usually high for astroturfing.
        reviews.append({
            "text": variation,
            "rating": rating,
            "reviewer_name": f"BotUser_{cluster_id}_{i}",
            "date": generate_random_date(datetime.now() - timedelta(days=30), datetime.now()),
            "product": product,
            "platform": platform,
            "label": "coordinated_bot",
            "label_source": "synthetic_bot",
            "cluster_id": cluster_id,
            "split": "",
            "provenance": "synthetic_bot"
        })
    return reviews

# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------
def main():
    all_rows: List[Dict[str, Any]] = []
    raw_files = list(RAW_DIR.glob("*.csv"))
    if raw_files:
        for p in raw_files:
            rows = read_csv_file(p)
            # Heuristic: if filename contains "fake" treat as fake‑review dataset.
            is_fake = "fake" in p.name.lower()
            label = "fake" if is_fake else "human"
            label_source = p.stem
            for r in rows:
                # Normalise column names – we accept a superset and map to our schema.
                mapped: Dict[str, Any] = {
                    "text": r.get("review_text") or r.get("text") or r.get("content") or "",
                    "rating": r.get("rating") or r.get("stars") or "",
                    "reviewer_name": r.get("reviewer") or r.get("author") or "",
                    "date": r.get("date") or r.get("review_date") or "",
                    "product": r.get("product_name") or r.get("product") or "",
                    "platform": r.get("platform") or "unknown",
                    "label": label,
                    "label_source": label_source,
                    "cluster_id": "",
                    "split": "",
                    "provenance": str(p.relative_to(PROJECT_ROOT))
                }
                all_rows.append(mapped)
    else:
        print("[INFO] No raw CSV files found in data/raw/. Only synthetic data will be generated.")
        print("[NOTE] To obtain public human / fake datasets, download the following: ")
        print("  • Flipkart reviews CSV from Kaggle (e.g., 'flipkart_reviews.csv')")
        print("  • Amazon reviews CSV from Kaggle (e.g., 'amazon_reviews.csv')")
        print("  • Yelp reviews CSV from Kaggle (e.g., 'yelp_academic_dataset_review.csv')")
        print("Place each file under data/raw/ and re‑run this script.")

    # -------------------------------------------------------------------
    # Synthetic AI reviews (English & Hinglish) – aim for ~30 % of target
    # -------------------------------------------------------------------
    platforms = ["flipkart", "amazon", "yelp"]
    sample_products = list({r["product"] for r in all_rows if r["product"]})
    if not sample_products:
        # fallback generic product list
        sample_products = ["Wireless Earbuds", "Smartphone", "Laptop", "Backpack"]
    ai_target = int(TARGET_ROWS * 0.3)
    while len([r for r in all_rows if r["label"] == "ai"]) < ai_target:
        product = random.choice(sample_products)
        platform = random.choice(platforms)
        lang = random.choice(["english", "hinglish"])
        all_rows.append(generate_synthetic_ai_review(product, platform, lang))

    # -------------------------------------------------------------------
    # Synthetic coordinated bot farms – aim for ~20 % of target
    # -------------------------------------------------------------------
    bot_target = int(TARGET_ROWS * 0.2)
    while len([r for r in all_rows if r["label"] == "coordinated_bot"]) < bot_target:
        product = random.choice(sample_products)
        platform = random.choice(platforms)
        cluster_id = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        bot_reviews = generate_synthetic_bot_cluster(product, platform, cluster_id)
        all_rows.extend(bot_reviews)

    # -------------------------------------------------------------------
    # Trim / deduplicate to target size
    # -------------------------------------------------------------------
    # Simple deduplication on (text, product, platform)
    seen = set()
    deduped: List[Dict[str, Any]] = []
    for r in all_rows:
        key = (r["text"].strip().lower(), r["product"].strip().lower(), r["platform"]).
        if key not in seen:
            seen.add(key)
            deduped.append(r)
    if len(deduped) > TARGET_ROWS:
        deduped = random.sample(deduped, TARGET_ROWS)

    # -------------------------------------------------------------------
    # Stratified split by product (no product appears in more than one split)
    # -------------------------------------------------------------------
    products = list({r["product"] for r in deduped})
    random.shuffle(products)
    n_train = int(len(products) * TRAIN_RATIO)
    n_val = int(len(products) * VAL_RATIO)
    train_prods = set(products[:n_train])
    val_prods = set(products[n_train:n_train + n_val])
    test_prods = set(products[n_train + n_val:])

    for r in deduped:
        if r["product"] in train_prods:
            r["split"] = "train"
        elif r["product"] in val_prods:
            r["split"] = "val"
        else:
            r["split"] = "test"

    # -------------------------------------------------------------------
    # Write out CSV
    # -------------------------------------------------------------------
    fieldnames = [
        "text", "rating", "reviewer_name", "date", "product", "platform",
        "label", "label_source", "cluster_id", "split", "provenance"
    ]
    write_csv_file(OUTPUT_CSV, fieldnames, deduped)
    print(f"[DONE] Created dataset at {OUTPUT_CSV} ({len(deduped)} rows)")

if __name__ == "__main__":
    main()
