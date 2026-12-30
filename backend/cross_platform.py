import itertools
import re
import datetime
from typing import List, Dict, Tuple, Any
from collections import defaultdict

# Optional third‑party imports (fallback if unavailable)
try:
    from jellyfish import jaro_winkler_similarity
except Exception:
    # Simple fallback Jaro‑Winkler approximator using normalized Levenshtein distance
    def jaro_winkler_similarity(a: str, b: str) -> float:
        def levenshtein(s1, s2):
            if len(s1) < len(s2):
                return levenshtein(s2, s1)
            if len(s2) == 0:
                return len(s1)
            previous_row = range(len(s2) + 1)
            for i, c1 in enumerate(s1):
                current_row = [i + 1]
                for j, c2 in enumerate(s2):
                    insertions = previous_row[j + 1] + 1
                    deletions = current_row[j] + 1
                    substitutions = previous_row[j] + (c1 != c2)
                    current_row.append(min(insertions, deletions, substitutions))
                previous_row = current_row
            return previous_row[-1]
        max_len = max(len(a), len(b))
        if max_len == 0:
            return 1.0
        return 1.0 - levenshtein(a, b) / max_len

# SBERT model is lazily loaded – reuse the one from stage2 if already in memory
try:
    from sentence_transformers import SentenceTransformer
    _sbert = SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')
    _sbert_device = 'cuda' if _sbert.device.type == 'cuda' else 'cpu'
except Exception:
    _sbert = None
    _sbert_device = None

# ---------------------------------------------------------------------------
# Helper signal calculators
# ---------------------------------------------------------------------------

def _strip_digit_suffix(username: str) -> str:
    """Remove trailing digit sequences (e.g., "john123" → "john")."""
    return re.sub(r"\d+$", "", username.lower())

def name_similarity(name_a: str, name_b: str, platform_a: str, platform_b: str) -> float:
    """Compute Jaro‑Winkler similarity of usernames.
    For Ajio we down‑weight the score because names are often masked.
    """
    base = jaro_winkler_similarity(_strip_digit_suffix(name_a), _strip_digit_suffix(name_b))
    if "ajio" in (platform_a, platform_b):
        # Reduce impact of masked names
        return base * 0.3
    return base

def text_similarity(texts_a: List[str], texts_b: List[str]) -> float:
    """SBERT cosine similarity between two sets of texts.
    Returns the average maximal similarity.
    """
    if not _sbert:
        return 0.0
    emb_a = _sbert.encode(texts_a, convert_to_tensor=True, normalize_embeddings=True)
    emb_b = _sbert.encode(texts_b, convert_to_tensor=True, normalize_embeddings=True)
    # Compute pairwise cosine similarity matrix and take the max per row, then average
    import torch
    sim = torch.mm(emb_a, emb_b.t())  # shape (len(a), len(b))
    max_per_a, _ = sim.max(dim=1)
    max_per_b, _ = sim.max(dim=0)
    return float((max_per_a.mean() + max_per_b.mean()) / 2.0)

def temporal_sync(times_a: List[datetime.datetime], times_b: List[datetime.datetime]) -> float:
    """Score how tightly the two streams of timestamps align.
    Uses the average absolute difference (in seconds) and maps it to [0,1].
    """
    if not times_a or not times_b:
        return 0.0
    # Compute minimal pairwise differences
    diffs = []
    for t1 in times_a:
        for t2 in times_b:
            diffs.append(abs((t1 - t2).total_seconds()))
    avg_diff = sum(diffs) / len(diffs)
    # Map: < 60s → 1.0, > 24h → 0.0 (linear interpolation)
    if avg_diff < 60:
        return 1.0
    if avg_diff > 86400:
        return 0.0
    return 1.0 - (avg_diff - 60) / (86400 - 60)

def shared_links_hashtags(links_a: List[str], links_b: List[str]) -> float:
    """Jaccard similarity of sets of URLs / hashtags."""
    set_a = set(map(str.lower, links_a))
    set_b = set(map(str.lower, links_b))
    if not set_a and not set_b:
        return 0.0
    intersect = set_a & set_b
    union = set_a | set_b
    return len(intersect) / len(union)

def stylometry_score(texts_a: List[str], texts_b: List[str]) -> float:
    """Very lightweight stylometry: compare character‑level n‑gram distributions.
    Returns a cosine‑like similarity in [0,1].
    """
    from collections import Counter
    def ngrams(s, n=3):
        s = re.sub(r"\s+", " ", s.lower())
        return [s[i:i+n] for i in range(len(s)-n+1)]
    vec_a = Counter()
    vec_b = Counter()
    for t in texts_a:
        vec_a.update(ngrams(t))
    for t in texts_b:
        vec_b.update(ngrams(t))
    # Cosine similarity of two sparse vectors
    dot = sum(vec_a[k] * vec_b.get(k, 0) for k in vec_a)
    norm_a = sum(v*v for v in vec_a.values())**0.5
    norm_b = sum(v*v for v in vec_b.values())**0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)

# ---------------------------------------------------------------------------
# Core linking logic
# ---------------------------------------------------------------------------

def compute_link_score(account_a: Dict[str, Any], account_b: Dict[str, Any]) -> Tuple[float, Dict[str, float]]:
    """Given two account dicts, compute a confidence score and per‑signal contributions.
    Expected keys in each dict:
        - ``username`` (str)
        - ``platform`` (str)
        - ``texts`` (List[str]) – review/comments content
        - ``timestamps`` (List[datetime]) – posting times
        - ``links`` (List[str]) – extracted URLs / hashtags
    Returns ``(overall_score, signal_dict)`` where ``signal_dict`` maps signal names to
    their individual normalized contributions (0‑1).
    """
    signals = {}
    # 1️⃣ Username similarity (down‑weighted for Ajio automatically)
    signals["name"] = name_similarity(
        account_a.get("username", ""), account_b.get("username", ""),
        account_a.get("platform", ""), account_b.get("platform", "")
    )
    # 2️⃣ Text similarity (SBERT)
    signals["text"] = text_similarity(account_a.get("texts", []), account_b.get("texts", []))
    # 3️⃣ Temporal synchronization
    signals["temporal"] = temporal_sync(account_a.get("timestamps", []), account_b.get("timestamps", []))
    # 4️⃣ Shared links / hashtags
    signals["links"] = shared_links_hashtags(account_a.get("links", []), account_b.get("links", []))
    # 5️⃣ Stylometry
    signals["stylometry"] = stylometry_score(account_a.get("texts", []), account_b.get("texts", []))

    # Weighting – Ajio gets reduced name weight (already handled) and higher text/temporal weight
    weights = {
        "name": 0.2,
        "text": 0.35,
        "temporal": 0.25,
        "links": 0.1,
        "stylometry": 0.1,
    }
    overall = sum(signals[k] * weights[k] for k in signals)
    return overall, signals

def link_accounts(accounts: List[Dict[str, Any]], threshold: float = 0.6) -> List[Dict[str, Any]]:
    """Generate *possible* cross‑platform links between accounts.
    The function performs an all‑pair comparison (O(N²)). For large N you would replace
    this with a blocking strategy – the current implementation is suitable for the
    prototype / dashboard tab.

    Returns a list of dicts:
    ```json
    {
        "account_a_id": ..., "account_b_id": ..., "confidence": ..., "signals": {...}
    }
    ```
    """
    results = []
    for a, b in itertools.combinations(accounts, 2):
        # Skip same‑platform pairs – we only care about cross‑platform links
        if a["platform"] == b["platform"]:
            continue
        confidence, signals = compute_link_score(a, b)
        if confidence >= threshold:
            results.append({
                "account_a_id": a["id"],
                "account_b_id": b["id"],
                "platform_a": a["platform"],
                "platform_b": b["platform"],
                "confidence": round(confidence, 3),
                "signals": {k: round(v, 3) for k, v in signals.items()},
                "label": "possible link"
            })
    return results

# ---------------------------------------------------------------------------
# Evaluation utilities (requires a labelled set of true links)
# ---------------------------------------------------------------------------

def evaluate_linker(predicted: List[Dict[str, Any]], ground_truth: List[Tuple[int, int]]) -> Dict[str, float]:
    """Compute precision/recall/F1 for the linker.
    ``ground_truth`` is a list of tuples ``(account_a_id, account_b_id)`` representing
    known linked accounts. The order of the pair does not matter.
    """
    pred_set = {(r["account_a_id"], r["account_b_id"]) for r in predicted}
    # Make ground‑truth unordered as well
    gt_set = {tuple(sorted(pair)) for pair in ground_truth}
    # Since our predicted pairs are always ordered (a<b by combination order), we sort them too
    pred_set = {tuple(sorted(p)) for p in pred_set}
    tp = len(pred_set & gt_set)
    fp = len(pred_set - gt_set)
    fn = len(gt_set - pred_set)
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}

# ---------------------------------------------------------------------------
# Campaign aggregation
# ---------------------------------------------------------------------------

def group_into_campaigns(links: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cluster linked pairs into *campaign* objects.
    A very simple approach: treat each account as a node in an undirected graph, then
    find connected components. Each component becomes a campaign.
    Returns a list of dicts with keys:
        - ``campaign_id`` (int)
        - ``members`` (list of account ids)
        - ``platforms`` (list of platform names present)
        - ``first_seen`` / ``last_seen`` (datetime, derived from the linked accounts)
        - ``volume`` (number of links in the component)
        - ``confidence`` (average confidence of constituent links)
    """
    # Build adjacency list
    adjacency = defaultdict(set)
    for link in links:
        a, b = link["account_a_id"], link["account_b_id"]
        adjacency[a].add(b)
        adjacency[b].add(a)
    visited = set()
    campaigns = []
    campaign_id = 1
    for node in adjacency:
        if node in visited:
            continue
        # BFS/DFS to collect component
        stack = [node]
        component = set()
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            component.add(cur)
            stack.extend(adjacency[cur] - visited)
        # Gather metadata from links belonging to this component
        comp_links = [l for l in links if l["account_a_id"] in component or l["account_b_id"] in component]
        platforms = set()
        confidences = []
        timestamps = []
        for l in comp_links:
            platforms.update([l["platform_a"], l["platform_b"]])
            confidences.append(l["confidence"])
            # timestamps are not stored per‑link; in a real system we would pull them from the DB.
            # Here we leave first/last seen as None placeholders.
        campaign = {
            "campaign_id": campaign_id,
            "members": sorted(component),
            "platforms": sorted(platforms),
            "first_seen": None,
            "last_seen": None,
            "volume": len(comp_links),
            "confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
        }
        campaigns.append(campaign)
        campaign_id += 1
    return campaigns

# ---------------------------------------------------------------------------
# FastAPI router (optional – expose the functionality to the front‑end)
# ---------------------------------------------------------------------------

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

router = APIRouter()

class AccountRecord(BaseModel):
    id: int
    username: str
    platform: str
    texts: List[str]
    timestamps: List[datetime.datetime]
    links: List[str] = []

class LinkResult(BaseModel):
    account_a_id: int
    account_b_id: int
    platform_a: str
    platform_b: str
    confidence: float
    signals: Dict[str, float]
    label: str = "possible link"

class Campaign(BaseModel):
    campaign_id: int
    members: List[int]
    platforms: List[str]
    first_seen: datetime.datetime | None = None
    last_seen: datetime.datetime | None = None
    volume: int
    confidence: float

@router.post("/cross_platform/link", response_model=List[LinkResult])
async def api_link(accounts: List[AccountRecord], threshold: float = Query(0.6, ge=0.0, le=1.0)):
    """Return possible cross‑platform links for the supplied accounts."""
    try:
        raw = link_accounts([a.dict() for a in accounts], threshold=threshold)
        return raw
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/cross_platform/evaluate", response_model=Dict[str, float])
async def api_evaluate(predicted: List[LinkResult], ground_truth: List[Tuple[int, int]]):
    """Evaluate the linker against a labelled set of true pairs."""
    return evaluate_linker([p.dict() for p in predicted], ground_truth)

@router.post("/cross_platform/campaigns", response_model=List[Campaign])
async def api_campaigns(links: List[LinkResult]):
    """Group a list of links into campaign objects."""
    try:
        camps = group_into_campaigns([l.dict() for l in links])
        return camps
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Export for import elsewhere
__all__ = [
    "router",
    "link_accounts",
    "compute_link_score",
    "evaluate_linker",
    "group_into_campaigns",
    "AccountRecord",
    "LinkResult",
    "Campaign",
]
