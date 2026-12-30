import re
import math
from datetime import datetime
from collections import Counter
from typing import Optional, Dict, Any, List, Tuple, Union
from app.models.schemas import ItemPayload, InspectRequest

# Common negative and positive sentiment cues for mismatch detection
STRONG_NEGATIVE_WORDS = {
    "terrible", "worst", "waste", "fake", "damaged", "poor", "horrible", "awful",
    "defective", "broken", "cheap", "useless", "disappointed", "fraud", "bad"
}

STRONG_POSITIVE_WORDS = {
    "excellent", "superb", "loved", "perfect", "awesome", "outstanding", "brilliant",
    "best", "amazing", "wonderful", "flawless", "fantastic", "exceptional"
}

def calculate_shannon_entropy(text: str) -> float:
    """
    Computes Shannon entropy: H = -sum(p_i * log2(p_i)).
    Safe for handles and names. Returns 0.0 for empty strings.
    """
    if not text:
        return 0.0
    counts = Counter(text.lower())
    length = len(text)
    entropy = 0.0
    for count in counts.values():
        p = count / length
        entropy -= p * math.log2(p)
    return round(entropy, 3)

def sanitize_masked_name(handle: str) -> Tuple[str, bool]:
    """
    Safely handles masked ecommerce handles (e.g., 'R***h', 'A***a', 'J*****n', 'John D.').
    Returns (cleaned_handle, is_masked).
    Masked asterisks are stripped so they do not artificially distort entropy or look like hex/bots.
    """
    if not handle:
        return "", False
    is_masked = "*" in handle or bool(re.search(r"\b[A-Za-z]\.(?:$|\s)", handle)) or handle.endswith(".")
    # Strip masking characters
    cleaned = re.sub(r"[\*_\.\-]+", "", handle).strip()
    return cleaned, is_masked

def evaluate_profile_score(item: Union[ItemPayload, InspectRequest, Dict[str, Any]]) -> Tuple[float, List[str]]:
    """
    Stage 1 Profile & Behavior Baseline Scoring Engine.
    
    Platform-aware:
    - For social accounts (YouTube, Twitter, Reddit, Instagram), evaluates
      follower/following ratio, handle entropy, bot/promotional crypto-shill handles,
      post velocity, default avatar, and account age.
    - For shopping reviews (Ajio, Flipkart), skips follower metrics and evaluates
      reviewer behavior: timing bursts, review length, rating extremity, sentiment mismatch,
      verified purchase, and helpful vote anomalies.
    
    Returns:
        (profile_score: float between 0.0 and 1.0, flags: List[str])
    """
    # Normalize input fields across ItemPayload, InspectRequest, or dict
    if isinstance(item, dict):
        username = str(item.get("author_handle") or item.get("username") or "anonymous").strip()
        text = str(item.get("text") or "")
        platform = str(item.get("platform") or "").lower()
        content_type = str(item.get("content_type") or "comment").lower()
        followers = item.get("followers")
        following = item.get("following")
        posts_count = item.get("posts_count") if item.get("posts_count") is not None else item.get("num_posts")
        profile_name = str(item.get("profile_name") or item.get("name") or "").strip()
        has_default_pfp = item.get("has_default_pfp")
        account_age_days = item.get("account_age_days")
        rating = item.get("rating")
        timestamp = item.get("timestamp")
        verified_purchase = item.get("verified_purchase")
        helpful_count = item.get("helpful_count")
        extra = item.get("extra") or {}
    else:
        username = str(getattr(item, "author_handle", None) or getattr(item, "username", "anonymous")).strip()
        text = str(getattr(item, "text", ""))
        platform = str(getattr(getattr(item, "platform", None), "value", getattr(item, "platform", ""))).lower()
        content_type = str(getattr(getattr(item, "content_type", None), "value", getattr(item, "content_type", "comment"))).lower()
        followers = getattr(item, "followers", None)
        following = getattr(item, "following", None)
        posts_count = getattr(item, "posts_count", None) if getattr(item, "posts_count", None) is not None else getattr(item, "num_posts", None)
        profile_name = str(getattr(item, "profile_name", None) or getattr(item, "name", "") or "").strip()
        has_default_pfp = getattr(item, "has_default_pfp", None)
        account_age_days = getattr(item, "account_age_days", None)
        rating = getattr(item, "rating", None)
        timestamp = getattr(item, "timestamp", None)
        verified_purchase = getattr(item, "verified_purchase", None)
        helpful_count = getattr(item, "helpful_count", None)
        extra = getattr(item, "extra", {}) or {}

    # Check extra dict fallbacks
    if posts_count is None and extra:
        posts_count = extra.get("posts_count") if extra.get("posts_count") is not None else extra.get("num_posts")
    if not profile_name and extra:
        profile_name = str(extra.get("profile_name") or extra.get("name") or "").strip()
    if has_default_pfp is None and extra:
        has_default_pfp = extra.get("has_default_pfp")
    if account_age_days is None and extra:
        account_age_days = extra.get("account_age_days")

    flags: List[str] = []
    score: float = 0.0
    username_lower = username.lower()
    is_review = content_type == "review" or platform in ("ajio", "flipkart") or rating is not None

    # ── 1. Handle & Shannon Entropy Analysis (Safe for masked names) ──────────
    cleaned_handle, is_masked = sanitize_masked_name(username)
    
    if not is_masked and len(cleaned_handle) >= 5:
        entropy = calculate_shannon_entropy(cleaned_handle)
        has_vowels = bool(re.search(r"[aeiou]", cleaned_handle.lower()))
        has_high_digits = sum(1 for c in cleaned_handle if c.isdigit()) >= (len(cleaned_handle) * 0.5)

        if entropy > 3.2 and not has_vowels:
            score += 0.30
            flags.append(f"High-entropy randomized handle structure (entropy: {entropy})")
        elif re.search(r"[a-zA-Z]+[0-9]{5,}$", cleaned_handle):
            score += 0.35
            flags.append("Generic handle with 5+ trailing numbers")
        elif has_high_digits and len(cleaned_handle) >= 8:
            digits = sum(1 for c in cleaned_handle if c.isdigit())
            score += 0.30
            flags.append(f"High numeric handle density ({digits}/{len(cleaned_handle)} digits)")

    # Explicit bot or promotional crypto/trading keyword in handle or display name
    profile_name_lower = profile_name.lower()
    high_risk_promo_handle = re.search(
        r"(?:signals?|promo|giveaway|airdrop|profits?|wealth|affiliate|collab|fxtrade|vip|100x|1000x|cashback|earn\d+)",
        username_lower
    ) or re.search(
        r"\b(?:signals?|dm for promo|wealth|giveaway|airdrop|guaranteed|100x)\b",
        profile_name_lower
    )
    topical_crypto_handle = re.search(
        r"(?:crypto|forex|trader|trading|invest|bitcoin|btc|defi|whale|alpha|trade)",
        username_lower
    )

    if re.search(r"(?:^|[\W_])bot(?:[\W_]|\d+|$)", username_lower) or username_lower.endswith("_bot") or username_lower.startswith("bot_"):
        score += 0.45
        flags.append("Explicit bot keyword in handle")
    elif high_risk_promo_handle:
        score += 0.28
        flags.append("Promotional/financial-shill keyword in account identity")
    elif topical_crypto_handle:
        # Mild prior: topical crypto/trading handles alone are NOT flagged unless paired with other anomalies
        score += 0.14
        flags.append("Crypto/trading topical keyword in account handle")

    # ── 2. Social-Only Follower/Following, Post Count & Avatar Metrics ────────
    if not is_review:
        followers_cnt = max(0, followers) if followers is not None else None
        following_cnt = max(0, following) if following is not None else None
        
        if following_cnt is not None and followers_cnt is not None:
            ratio = round(followers_cnt / (following_cnt + 1), 3)
            if following_cnt > 150 and followers_cnt == 0:
                score += 0.50
                flags.append(f"Zero followers with high following count ({following_cnt})")
            elif following_cnt > 1500 and followers_cnt < 50:
                score += 0.45
                flags.append(f"Mass-following account behavior ({following_cnt} following, {followers_cnt} followers)")
            elif following_cnt > 300 and ratio < 0.05:
                score += 0.40
                flags.append(f"Abnormal follower/following ratio ({ratio})")
            elif following_cnt > 80 and ratio < 0.02:
                score += 0.35
                flags.append(f"Extremely lopsided follower ratio ({followers_cnt} followers / {following_cnt} following)")
            elif followers_cnt <= 15 and posts_count is not None and posts_count >= 50:
                # High-output low-follower account (typical automated feed / spam bot)
                score += 0.25
                flags.append(f"Automated broadcast pattern ({posts_count} posts with only {followers_cnt} followers)")

        # Post Count Analysis
        if posts_count is not None:
            if posts_count == 0:
                if following_cnt is not None and following_cnt > 30:
                    score += 0.40
                    flags.append(f"Zero posts with active following ({following_cnt} following)")
                else:
                    score += 0.25
                    flags.append("Zero posts on account")
            elif 1 <= posts_count <= 3 and following_cnt is not None and following_cnt > 200:
                score += 0.25
                flags.append(f"Minimal post history ({posts_count} posts) with high following ({following_cnt})")
            elif posts_count >= 15 and followers_cnt is not None and followers_cnt >= 100 and (following_cnt is None or followers_cnt >= following_cnt * 0.3):
                # Active established account credit
                score = max(0.0, score - 0.15)

        # Default Avatar
        if has_default_pfp is True:
            score += 0.25
            flags.append("Default profile picture (no custom avatar)")
            if posts_count == 0:
                score += 0.15
                flags.append("Blank avatar with zero posts")

        # Account Age Velocity
        if account_age_days is not None:
            if account_age_days < 7:
                score += 0.35
                flags.append(f"Freshly created account ({account_age_days} days old)")
            elif account_age_days < 30 and following_cnt is not None and following_cnt > 200:
                score += 0.25
                flags.append("High following velocity on new account")
            elif account_age_days < 30 and posts_count is not None and posts_count >= 100:
                score += 0.25
                flags.append(f"High posting velocity on new account ({posts_count} posts in {account_age_days}d)")

    # ── 3. Review Behavior Features (Shopping Platforms e.g. Ajio / Flipkart) ──
    if is_review:
        words = text.strip().split()
        word_count = len(words)
        lower_words = set(re.findall(r"\b[a-z]{3,}\b", text.lower()))

        if word_count < 4 and len(text.strip()) > 0:
            score += 0.25
            flags.append(f"Abnormally short review ({word_count} words)")

        if rating is not None:
            if rating in (1.0, 5.0):
                score += 0.15
                flags.append(f"Extreme rating polarity ({int(rating)}-star)")
            
            neg_matches = lower_words.intersection(STRONG_NEGATIVE_WORDS)
            pos_matches = lower_words.intersection(STRONG_POSITIVE_WORDS)

            if rating >= 4.5 and neg_matches:
                score += 0.45
                flags.append(f"Contradiction: {rating}-star rating with negative text words ({', '.join(sorted(neg_matches))})")
            elif rating <= 1.5 and pos_matches:
                score += 0.45
                flags.append(f"Contradiction: {rating}-star rating with glowing positive words ({', '.join(sorted(pos_matches))})")

        if verified_purchase is False:
            score += 0.20
            flags.append("Unverified purchase reviewer")
        elif verified_purchase is True:
            score = max(0.0, score - 0.15)

        if helpful_count is not None and helpful_count > 30:
            if word_count <= 5 or verified_purchase is False:
                score += 0.35
                flags.append(f"Helpful vote anomaly ({helpful_count} helpful votes on short/unverified review)")

        if extra.get("is_timing_burst") or extra.get("burst_count", 0) >= 3:
            burst_n = extra.get("burst_count", 3)
            score += 0.35
            flags.append(f"Review timing burst detected ({burst_n} reviews in close temporal proximity)")

    final_score = min(1.0, max(0.0, round(score, 2)))
    return final_score, flags
