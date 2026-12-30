# Dead-Internet-Detector-Real-Time-Detection-of-Bots-and-Coordinated-Unauthenticated-Behavior-in-Web-
Dead Internet Detector is a Chrome extension with a FastAPI backend that detects bots, AI-generated text and coordinated fake accounts while you browse. It checks the profile, the content and the links between accounts, then shows a risk label on the page.

## Problem
Users have no easy way to spot automated accounts while browsing. Checking one post at a time misses paraphrased text and coordinated accounts.

## Features
- Captures comments and reviews from the page you are browsing
- Labels content as Human, Suspicious, AI-generated or Bot network
- Groups coordinated accounts into clusters
- Dashboard with trends, cross-platform links, audit log, feedback and JSON export

## How it works
1. **Profile engine:** follower ratio and username randomness
2. **Content engine:** Binoculars, stylometry and Sentence-BERT
3. **Network engine:** NetworkX, Graph Attention Network and HDBSCAN

`Risk = 0.20 × Profile + 0.50 × Text + 0.30 × Network`

## Architecture flow
```mermaid
flowchart TD
    A[User browses a page] --> B[Chrome extension captures comments]
    B --> C[FastAPI receives and validates request]
    C --> D[Profile engine<br>follower ratio, username entropy]
    C --> E[Content engine<br>Binoculars, stylometry, SBERT]
    C --> F[Network engine<br>NetworkX, GAT, HDBSCAN]
    D -- 0.20 --> G[Weighted fusion]
    E -- 0.50 --> G
    F -- 0.30 --> G
    G --> H[Risk badge on the page]
    G --> I[(Database)]
    I --> J[Dashboard]
```

## Tech stack
Python, FastAPI, Pydantic, PyTorch, PyTorch Geometric, Hugging Face Transformers, NetworkX, HDBSCAN, Pandas, SQLite, MongoDB, JavaScript (Manifest V3), Chart.js, Vis.js

## Datasets
| File | Rows | Use |
|---|---|---|
| data_50k.csv | 50,000 | Generated social media benchmark |
| data_unified.csv | 35,000 | Social and shopping benchmark |
| data_reviews.csv | 10,000 | Fake-review benchmark |
| data_ajio_real_eval.csv | 200 | Labelled shopping test set (35 unique texts) |
| ground_truth_to_label.csv | 129 | Extension captures, labels pending |

The large files contain many repeated texts, so results on them do not show real-world accuracy.

## Results
On a 70-sample test: 84.3% accuracy and 82.1% macro F1, compared with 72.9% accuracy for a keyword-only baseline.

## Future work
Deepfake and media detection, temporal GNNs, in-browser inference and more platforms.
