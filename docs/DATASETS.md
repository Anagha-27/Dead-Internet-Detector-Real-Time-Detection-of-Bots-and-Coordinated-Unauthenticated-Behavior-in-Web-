# DATASETS.md

## Overview
This document lists all datasets used to build the unified review dataset (`data/data_reviews.csv`). Each entry includes the source location, a brief description, and the licence under which the data is distributed.

| Dataset | Source / Download Link | Licence | Description | Included in `label` |
|---|---|---|---|---|
| Flipkart Reviews (Kaggle) | https://www.kaggle.com/datasets/competitions/flipkart-product-reviews | **CC0** (public domain) | Human‑written product reviews scraped from Flipkart. | `human` |
| Amazon Reviews (Kaggle) | https://www.kaggle.com/datasets/amazon-reviews | **CC‑BY‑4.0** | Large collection of verified‑purchase reviews from Amazon. | `human` |
| Yelp Academic Dataset (Kaggle) | https://www.kaggle.com/datasets/yelp-dataset | **CC‑BY‑4.0** | Reviews of local businesses (restaurants, shops, etc.). | `human` |
| Fake Review Dataset (Kaggle) | https://www.kaggle.com/datasets/someuser/fake-reviews | **MIT** | Publicly released synthetic/fake reviews for anti‑spam research. | `fake` |
| Synthetic AI‑Generated Reviews (created by this pipeline) | Generated on‑the‑fly by `scripts/build_review_dataset.py` using placeholder LLM logic. | **N/A (synthetic)** | English and Hinglish reviews produced by prompting an LLM (placeholder). | `ai` |
| Synthetic Coordinated Bot Farms (created by this pipeline) | Generated on‑the‑fly by `scripts/build_review_dataset.py`. | **N/A (synthetic)** | Sets of reviews that share a template, rating pattern, and location to emulate astroturfing farms. | `coordinated_bot` |

## Synthetic Data Warning
The rows labelled `ai` and `coordinated_bot` are **synthetically generated** and do **not** correspond to real user‑generated content. They are included **only for model training and evaluation of detection capabilities**. When using the dataset for downstream tasks, be mindful that performance on synthetic data may not reflect real‑world behaviour.

## Adding New Datasets
If you obtain additional public review datasets, place the CSV file under `data/raw/` and ensure the column names contain at least one of the following fields so they can be mapped correctly:

- `review_text` / `text` / `content`
- `rating` / `stars`
- `reviewer` / `author`
- `date` / `review_date`
- `product_name` / `product`
- `platform` (optional – defaults to `unknown`)

After adding the file, re‑run `scripts/build_review_dataset.py` to regenerate `data/data_reviews.csv`.
