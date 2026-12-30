import re
from typing import List, Dict, Any
from app.models.schemas import ItemPayload, AnalysisResult, Explanation
from app.services.stage1_profile import evaluate_profile_score
from app.services.stage2_binoculars import stage2_engine, AI_BUZZWORDS
from app.services.stage3_clustering import stage3_engine
from app.db.redis_cache import cache_service

# Weak signals — promotional, referral, affiliate, trading/crypto funnel or redirection phrases.
SPAM_PATTERNS = [
    r"\b(?:dm|message|inbox)\s+(?:me|us|for)\b",
    r"\b(?:whatsapp|telegram|t\.me|wa\.me)\b",
    r"\b(?:check|click|visit)\s+(?:my|the|our)?\s*(?:bio|link|profile|pinned)\b",
    r"\b(?:follow|subscribe)\s+(?:me|back)\b",
    r"\b(?:drop|comment|reply)\s+[\"']?[a-z]{2,12}[\"']?\s+(?:below|to\s+get|or\s+(?:dm|message))\b",

    r"\b(?:daily|monthly|weekly|passive)\s+(?:profits?|returns?|signals?|payouts?|income|alpha)\b",
    r"\b(?:promo|discount|referral|coupon)\s*(?:codes?|vouchers?|links?)\b",
    r"\buse\s+(?:code|coupon|referral)\s+[a-zA-Z0-9_-]+\b",
    r"\b(?:for|get)\s+\d+%\s+off\b",
    r"\b(?:stacking|daily|instant)\s+payouts?\b",
    r"\b(?:target|targeting|make|earn|turned)\s+\$?\d+[\d,]*\s+(?:a|per|into)\b",
    r"\b(?:insane|crazy|massive|huge|consistent)\s+(?:roi|returns?|gains?|win\s*rate)\b",
    r"\broi\s+is\s+(?:insane|crazy|massive|huge|guaranteed)\b",
    r"\b(?:start|join)\s+(?:our\s+)?(?:trading|vip|signals?)\s+(?:with|now|today|on|group|channel|academy)\b",
    r"\b(?:copy\s*(?:my|our|exact)?\s*(?:forex|crypto|trading)?(?:\s*(?:&|and)\s*(?:forex|crypto|trading))?\s*trades?|trading\s*signals?|vip\s*signals?|forex\s*signals?|crypto\s*signals?|alpha\s*signals?)\b",
    r"\b(?:funded\s+(?:account|trader)|buying\s+evals?|\d+k\s+evals?|prop\s*firm)\b",
    r"\b(?:perps?|100x\s+leverage|50x\s+leverage|proprietary\s+indicators?)\b",
    r"\b(?:automated\s+(?:crypto\s+)?trading\s+bot|smart\s+money\s+is\s+(?:already\s+)?positioned)\b",

    r"\bfree\s+mint\b",
    r"\bsold\s*out\s+in\s+(?:\d+|one|a|record)\s*(?:day|hour|min)s?\b",
    r"\b(?:minting\s*now|mint\s*is\s*live)\b",
    r"\b(?:whitelist|presale|stealth\s+launch|fair\s+launch)\s*(?:is\s+)?(?:live|open|spot|spots|now)?\b",
    r"\b(?:airdrop|giveaway)\s+(?:is\s+)?(?:live|reward|open)\b",
    r"\b(?:100x|500x|1000x)\s+(?:gem|gems|potential|moon|moonshot|crypto|altcoin)\b",
    r"\bbefore\s+(?:cex|binance|coinbase)\s+(?:listing|announcement)\b",
]

# Strong signals — explicit financial scams, phishing, wallet-drainers, phone numbers, direct spam links
STRONG_SPAM_PATTERNS = [
    r"\bfree\s+(?:followers?|money|crypto|airdrop|eth|btc|usdt|vouchers?)\b",
    r"\b(?:guaranteed|100%|risk[- ]free)\s+(?:profits?|returns?|income|roi|payouts?)\b",
    r"\b(?:double|triple)\s+your\s+(?:money|capital|crypto|investment|portfolio)\b",
    r"\+\d{1,3}[\s-]?\d{9,}",
    r"\b(?:t\.me|wa\.me|bit\.ly)/[a-zA-Z0-9_]+",
    r"\b(?:connect\s+(?:your\s+)?wallet|verify\s+eligibility|claim\s+(?:your|free)\s+\$?\d*[\d,]*\s*(?:usdt|eth|btc|sol|airdrop|reward))\b",
    r"\buse\s+(?:code|coupon|referral)\s+[a-zA-Z0-9_-]+\s+(?:for|to\s+get)\s+\d+%\s+off\b",
    r"\b(?:targeting|make|earn)\s+\$\d+\s+(?:a|per)\s+(?:day|daily)\s+(?:and|to)\s+(?:start\s+)?stacking\s+payouts?\b",
    r"\bturned\s+\$?\d+[\d,]*\s+into\s+\$?\d+[\d,]*\b.{0,50}\b(?:bot|dm|drop|telegram)\b"
]


def compute_three_stage_fusion(
    profile_score: float,
    ai_score: float,
    content_bot_score: float,
    similarity_score: float,
    network_cluster_sim: float = 0.0,
    sbert_ai_score: float = 0.0,
    sbert_crypto_susp_score: float = 0.0,
    weak_hits: int = 0,
    strong_hits: int = 0,
    cluster_id: Any = None,
    is_review: bool = False
) -> Dict[str, Any]:
    """
    Unified, transparent 3-Stage Weighted Calculation combining:
      - Stage 1 (Profile & Account Signals):     weight 0.20 (social/crypto) | 0.30 (reviews)
      - Stage 2 (Content, Binoculars & Structure): weight 0.50 (social/crypto) | 0.45 (reviews)
      - Stage 3 (SBERT Semantic & Network Graph):  weight 0.30 (social/crypto) | 0.25 (reviews)
    Plus multi-stage agreement bonus when 2+ independent stages corroborate manipulation.
    """
    fused_ai = round(min(1.0, max(ai_score, 0.55 * ai_score + 0.45 * sbert_ai_score)), 2)
    if ai_score >= 0.30 and sbert_ai_score >= 0.30:
        fused_ai = round(min(1.0, max(fused_ai, 0.50 * ai_score + 0.50 * sbert_ai_score + 0.08)), 2)

    fused_bot = round(min(1.0, max(content_bot_score, 0.50 * content_bot_score + 0.50 * sbert_crypto_susp_score)), 2)
    if content_bot_score >= 0.25 and sbert_crypto_susp_score >= 0.35:
        fused_bot = round(min(1.0, max(fused_bot, 0.55 * content_bot_score + 0.45 * sbert_crypto_susp_score + 0.08)), 2)

    stage1_score = round(min(1.0, max(0.0, profile_score)), 2)
    stage2_score = round(min(1.0, max(fused_ai, fused_bot)), 2)
    if fused_ai >= 0.35 and fused_bot >= 0.35:
        stage2_score = round(min(1.0, stage2_score + 0.06), 2)
    stage3_score = round(min(1.0, max(0.0, similarity_score)), 2)

    if is_review:
        w1, w2, w3 = 0.30, 0.45, 0.25
    else:
        w1, w2, w3 = 0.20, 0.50, 0.30

    weighted_sum = w1 * stage1_score + w2 * stage2_score + w3 * stage3_score

    active_stages = sum([
        1 if stage1_score >= 0.28 else 0,
        1 if stage2_score >= 0.32 else 0,
        1 if stage3_score >= 0.35 else 0,
    ])
    agreement_bonus = 0.12 if active_stages == 3 else (0.07 if active_stages == 2 else 0.0)

    final_risk = round(min(1.0, max(0.0, weighted_sum + agreement_bonus)), 2)

    is_bot_network = (
        (strong_hits >= 1 and (stage1_score >= 0.25 or weak_hits >= 1 or stage3_score >= 0.45)) or
        (strong_hits >= 2) or
        (fused_bot >= 0.72 and (stage1_score >= 0.25 or stage3_score >= 0.60 or network_cluster_sim >= 0.75)) or
        (cluster_id is not None and network_cluster_sim >= 0.80 and (stage1_score >= 0.25 or stage2_score >= 0.35)) or
        (is_review and (network_cluster_sim >= 0.85 or fused_bot >= 0.75)) or
        (not is_review and final_risk >= 0.75 and fused_bot >= 0.55)
    )

    if is_bot_network:
        label = "BOT_NETWORK"
    elif fused_ai >= 0.52 and (fused_ai >= fused_bot or fused_bot < 0.45):
        label = "AI_GENERATED"
    elif (
        final_risk >= 0.34 or
        fused_bot >= 0.36 or
        fused_ai >= 0.38 or
        (stage1_score >= 0.45 and (stage2_score >= 0.28 or stage3_score >= 0.35)) or
        (is_review and (stage1_score >= 0.40 or fused_bot >= 0.40))
    ):
        label = "SUSPICIOUS"
    else:
        label = "HUMAN"

    max_sig = max(final_risk, stage2_score, stage3_score)
    if label == "HUMAN":
        confidence = round(max(0.75, 1.0 - max_sig * 0.5), 2)
    else:
        confidence = round(min(0.99, max(0.62, 0.52 + max(final_risk, stage2_score) * 0.45)), 2)

    return {
        "label": label,
        "final_risk": final_risk,
        "confidence": confidence,
        "fused_ai_score": fused_ai,
        "fused_bot_score": fused_bot,
        "stage1_score": stage1_score,
        "stage2_score": stage2_score,
        "stage3_score": stage3_score,
        "weights": {"stage1": w1, "stage2": w2, "stage3": w3, "agreement_bonus": agreement_bonus}
    }


def _evaluate_spam_signals(text_lower: str, profile_score: float, struct_susp_score: float) -> tuple:
    bot_hits = sum(1 for pattern in SPAM_PATTERNS if re.search(pattern, text_lower))
    strong_hits = sum(1 for pattern in STRONG_SPAM_PATTERNS if re.search(pattern, text_lower))

    if bot_hits >= 2:
        weak_score = min(1.0, bot_hits * 0.25)
    elif bot_hits == 1 and (profile_score >= 0.25 or struct_susp_score >= 0.25):
        weak_score = 0.28
    elif bot_hits == 1:
        weak_score = 0.15
    else:
        weak_score = 0.0

    strong_score = min(1.0, strong_hits * 0.50)
    pattern_score = min(1.0, weak_score + strong_score)
    content_bot_score = min(1.0, max(pattern_score, struct_susp_score))
    if pattern_score >= 0.25 and struct_susp_score >= 0.25:
        content_bot_score = min(1.0, max(pattern_score, struct_susp_score) + 0.10)

    return content_bot_score, bot_hits, strong_hits


def analyze_item(item: ItemPayload) -> AnalysisResult:
    return analyze_batch([item])[0]


def analyze_batch(items: List[ItemPayload]) -> List[AnalysisResult]:
    if not items:
        return []

    results_map: Dict[int, AnalysisResult] = {}
    uncached_indices: List[int] = []
    uncached_items: List[ItemPayload] = []

    for idx, item in enumerate(items):
        cached = cache_service.get(item.text)
        if cached:
            explanation_data = cached.get("explanation", {})
            results_map[idx] = AnalysisResult(
                id=item.id,
                label=cached["label"],
                confidence=cached["confidence"],
                ai_score=cached["ai_score"],
                similarity_score=cached.get("similarity_score", 0.05),
                bot_score=cached["bot_score"],
                cluster_id=cached.get("cluster_id"),
                explanation=Explanation(
                    note=explanation_data.get("note", "Analyzed (cached)"),
                    behaviour_score=explanation_data.get("behaviour_score"),
                    features_triggered=explanation_data.get("features_triggered"),
                    stage2_method=explanation_data.get("stage2_method", "binoculars"),
                    stage3_method=explanation_data.get("stage3_method", "sbert")
                )
            )
        else:
            uncached_indices.append(idx)
            uncached_items.append(item)

    if uncached_items:
        uncached_texts = [it.text for it in uncached_items]
        stage2_details = stage2_engine.evaluate_batch_detailed(uncached_texts)
        stage3_details = stage3_engine.evaluate_batch_network(uncached_items, record_to_buffer=True)

        for u_idx, item, s2, s3 in zip(uncached_indices, uncached_items, stage2_details, stage3_details):
            text_lower = item.text.lower()
            triggered_features: List[str] = []

            profile_score, profile_flags = evaluate_profile_score(item)
            if profile_flags:
                triggered_features.extend(profile_flags)

            ai_score = s2["ai_score"]
            struct_susp_score = s2["struct_susp_score"]
            stage2_method = s2["method"]
            if s2["flags"]:
                triggered_features.extend(s2["flags"])

            ai_hits = sum(1 for bw in AI_BUZZWORDS if bw in text_lower)
            if ai_hits > 0 and ai_score < 0.5:
                ai_score = max(ai_score, min(1.0, ai_hits * 0.35))
                triggered_features.append(f"AI vocabulary detected ({ai_hits} key phrases)")

            if len(item.text) > 120 and ("furthermore" in text_lower or "in conclusion" in text_lower):
                ai_score = max(ai_score, 0.75)
                if "Formal AI essay structure" not in triggered_features:
                    triggered_features.append("Formal AI essay structure")

            content_bot_score, bot_hits, strong_hits = _evaluate_spam_signals(
                text_lower, profile_score, struct_susp_score
            )

            if bot_hits >= 2:
                triggered_features.append(f"Multiple spam signals detected ({bot_hits} patterns)")
            elif bot_hits == 1:
                triggered_features.append("Promotional / crypto-funnel phrase matched")
            if strong_hits > 0:
                triggered_features.append(f"High-confidence manipulation signal ({strong_hits} strong patterns)")

            if len(item.text.strip()) < 5 and not any(c.isalpha() for c in item.text):
                content_bot_score = max(content_bot_score, 0.30)

            if s3["stage3_flags"]:
                triggered_features.extend(s3["stage3_flags"])

            cluster_id = s3["cluster_id"]
            similarity_score = s3["similarity_score"]

            fusion = compute_three_stage_fusion(
                profile_score=profile_score,
                ai_score=ai_score,
                content_bot_score=content_bot_score,
                similarity_score=similarity_score,
                network_cluster_sim=s3["network_cluster_sim"],
                sbert_ai_score=s3["sbert_ai_score"],
                sbert_crypto_susp_score=s3["sbert_crypto_susp_score"],
                weak_hits=bot_hits,
                strong_hits=strong_hits,
                cluster_id=cluster_id,
                is_review=False
            )

            deduped_features = list(dict.fromkeys(triggered_features))
            note = (
                f"3-Stage Weighted Fusion (S1={fusion['stage1_score']}, "
                f"S2={fusion['stage2_score']}, S3={fusion['stage3_score']}, "
                f"Risk={fusion['final_risk']})"
            )
            behaviour_score = ", ".join(deduped_features) if deduped_features else "Organic posting behaviour"

            res = AnalysisResult(
                id=item.id,
                label=fusion["label"],
                confidence=fusion["confidence"],
                ai_score=fusion["fused_ai_score"],
                similarity_score=fusion["stage3_score"],
                bot_score=fusion["fused_bot_score"],
                cluster_id=cluster_id,
                explanation=Explanation(
                    note=note,
                    behaviour_score=behaviour_score,
                    features_triggered=deduped_features if deduped_features else None,
                    stage2_method=stage2_method,
                    stage3_method=s3["stage3_method"]
                )
            )

            cache_service.set(item.text, res.model_dump())
            results_map[u_idx] = res

    return [results_map[i] for i in range(len(items))]
