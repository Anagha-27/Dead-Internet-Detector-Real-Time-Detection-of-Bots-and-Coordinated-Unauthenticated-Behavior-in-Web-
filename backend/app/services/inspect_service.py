import hashlib
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.schemas import (
    InspectRequest, InspectResult, EngineScores, RiskTier, ItemPayload, ProductSummaryResponse
)
from app.services.analyzer import (
    SPAM_PATTERNS, STRONG_SPAM_PATTERNS, _evaluate_spam_signals, compute_three_stage_fusion
)
from app.services.stage1_profile import evaluate_profile_score
from app.services.stage2_binoculars import stage2_engine, AI_BUZZWORDS
from app.services.stage3_clustering import stage3_engine
from app.db.sql_db import hash_handle
from app.db.sql_service import sql_service

# Shared pool to execute Stage 2 (Binoculars) and Stage 3 (SBERT) concurrently
_STAGE_POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="did-stage")


def calculate_risk_tier(label: str, risk_score: float) -> RiskTier:
    """Maps detection label and continuous risk score to a RiskTier enum."""
    if label == "BOT_NETWORK" or risk_score >= 0.75:
        return RiskTier.CRITICAL
    elif label == "AI_GENERATED" or risk_score >= 0.50:
        return RiskTier.HIGH
    elif label == "SUSPICIOUS" or risk_score >= 0.30:
        return RiskTier.MEDIUM
    return RiskTier.LOW


def inspect_items(requests: List[InspectRequest], db: Optional[Session] = None) -> List[InspectResult]:
    """
    Platform-Aware 3-Stage Inspection Engine running Stage 2 and Stage 3 concurrently.
    """
    if not requests:
        return []

    texts = []
    for req in requests:
        item_id = req.id or f"{req.platform}_{hashlib.sha256(req.text.encode()).hexdigest()[:10]}"
        req.id = item_id
        texts.append(req.text)

    # Execute Stage 2 (Binoculars + Text Structure) & Stage 3 (SBERT Network & Prototypes) concurrently
    if len(requests) >= 2:
        fut_s2 = _STAGE_POOL.submit(stage2_engine.evaluate_batch_detailed, texts)
        fut_s3 = _STAGE_POOL.submit(stage3_engine.evaluate_batch_network, requests, True)
        stage2_details = fut_s2.result()
        stage3_details = fut_s3.result()
    else:
        stage2_details = stage2_engine.evaluate_batch_detailed(texts)
        stage3_details = stage3_engine.evaluate_batch_network(requests, record_to_buffer=True)

    # Product review similarity matrices (for shopping reviews sharing product_id)
    product_review_map: Dict[str, List[str]] = {}
    for req in requests:
        if req.product_id:
            product_review_map.setdefault(req.product_id, []).append(req.text)

    product_sim_stats: Dict[str, Any] = {}
    for pid, p_reviews in product_review_map.items():
        if len(p_reviews) > 1:
            _, stats = stage2_engine.compute_product_reviews_similarity_matrix(p_reviews)
            product_sim_stats[pid] = stats

    inspect_results: List[InspectResult] = []
    persistence_pairs: List[tuple] = []

    for req, s2, s3 in zip(requests, stage2_details, stage3_details):
        platform_str = str(getattr(req.platform, "value", req.platform)).lower()
        content_type_str = str(getattr(req.content_type, "value", req.content_type)).lower()
        is_review = content_type_str == "review" or platform_str in ("ajio", "flipkart") or req.rating is not None

        explanations: List[str] = []

        # ── 1. Stage 1: Profile Baseline Engine ───────────────────────────────
        profile_score, profile_flags = evaluate_profile_score(req)
        explanations.extend(profile_flags)

        # ── 2. Stage 2: Binoculars, Text Structure & Manipulation Signals ─────
        text_lower = req.text.lower()
        ai_score = s2["ai_score"]
        struct_ai_score = s2["struct_ai_score"]
        struct_susp_score = s2["struct_susp_score"]
        explanations.extend(s2["flags"])

        ai_hits = sum(1 for bw in AI_BUZZWORDS if bw in text_lower)
        if ai_hits > 0 and ai_score < 0.5:
            ai_score = max(ai_score, min(1.0, ai_hits * 0.35))
            explanations.append(f"AI vocabulary detected ({ai_hits} key phrases)")

        if len(req.text) > 120 and ("furthermore" in text_lower or "in conclusion" in text_lower):
            ai_score = max(ai_score, 0.75)
            if "Formal AI essay structure" not in explanations:
                explanations.append("Formal AI essay structure")

        content_bot_score, bot_hits, strong_hits = _evaluate_spam_signals(
            text_lower, profile_score, struct_susp_score
        )
        if bot_hits >= 2:
            explanations.append(f"Multiple promotional / trading manipulation signals ({bot_hits} patterns)")
        elif bot_hits == 1:
            explanations.append("Promotional / crypto-funnel phrase matched")
        if strong_hits > 0:
            explanations.append(f"High-confidence scam/spam pattern matched ({strong_hits} strong hits)")

        similarity_score = s3["similarity_score"]
        network_cluster_sim = s3["network_cluster_sim"]
        cluster_id = s3["cluster_id"]
        cluster_size = s3["cluster_size"]
        coordination_strength = s3["coordination_strength"]
        explanations.extend(s3["stage3_flags"])

        if is_review:
            p_reviews = product_review_map.get(req.product_id, [])
            rev_risk, rev_flags, _ = stage2_engine.evaluate_review_features(
                req.text, product_reviews=p_reviews
            )
            explanations.extend(rev_flags)
            content_bot_score = min(1.0, max(content_bot_score, rev_risk))

            if req.product_id in product_sim_stats:
                try:
                    p_texts = product_review_map[req.product_id]
                    p_idx = p_texts.index(req.text)
                    stats = product_sim_stats[req.product_id][p_idx]
                    similarity_score = max(similarity_score, stats["max_similarity"])
                    network_cluster_sim = max(network_cluster_sim, stats["max_similarity"])
                    if stats["is_near_duplicate"]:
                        explanations.append(
                            f"Near-duplicate wording with other reviews of this product (similarity: {stats['max_similarity']})"
                        )
                        content_bot_score = min(1.0, max(content_bot_score, 0.70))
                except (ValueError, IndexError):
                    pass

        # ── 3. True 3-Stage Weighted Fusion ───────────────────────────────────
        fusion = compute_three_stage_fusion(
            profile_score=profile_score,
            ai_score=ai_score,
            content_bot_score=content_bot_score,
            similarity_score=similarity_score,
            network_cluster_sim=network_cluster_sim,
            sbert_ai_score=0.0 if is_review else s3["sbert_ai_score"],
            sbert_crypto_susp_score=0.0 if is_review else s3["sbert_crypto_susp_score"],
            weak_hits=bot_hits,
            strong_hits=strong_hits,
            cluster_id=cluster_id,
            is_review=is_review
        )

        label = fusion["label"]
        final_risk = fusion["final_risk"]
        tier = calculate_risk_tier(label, final_risk)

        deduped_explanations = list(dict.fromkeys(explanations))
        if not deduped_explanations:
            if label == "HUMAN":
                deduped_explanations.append("Organic human phrasing with natural sentence variation")
                if is_review and req.verified_purchase:
                    deduped_explanations.append("Verified buyer with organic product feedback")
            elif label == "AI_GENERATED":
                deduped_explanations.append(
                    f"AI text structure & semantic signature detected (AI score: {int(fusion['fused_ai_score'] * 100)}%)"
                )
            elif label == "BOT_NETWORK":
                deduped_explanations.append("Coordinated manipulation & SBERT semantic clustering detected")
            else:
                deduped_explanations.append("Suspicious text structure, trading hype, or behavioral signals detected")

        scores = EngineScores(
            profile_score=fusion["stage1_score"],
            content_ai_score=fusion["fused_ai_score"],
            content_bot_score=fusion["fused_bot_score"],
            similarity_score=fusion["stage3_score"],
            text_structure_score=round(max(struct_ai_score, struct_susp_score), 2),
            sbert_semantic_score=s3["sbert_semantic_score"]
        )

        res_item = InspectResult(
            id=req.id,
            platform=platform_str,
            content_type=content_type_str,
            label=label,
            risk_score=final_risk,
            confidence=fusion["confidence"],
            tier=tier,
            engine_scores=scores,
            cluster_id=cluster_id,
            cluster_size=cluster_size,
            coordination_strength=coordination_strength,
            explanations=deduped_explanations,
            product_id=req.product_id,
            author_handle_hashed=hash_handle(req.author_handle),
            timestamp=req.timestamp,
            stage_weights=fusion["weights"]
        )

        if db is not None:
            persistence_pairs.append((req, res_item))

        inspect_results.append(res_item)

    if db is not None and persistence_pairs:
        try:
            sql_service.save_inspection_batch(persistence_pairs, db)
        except Exception:
            pass

    return inspect_results


def aggregate_product_reviews(
    product_id: str,
    results: List[InspectResult],
    platform: str = "ajio",
    product_name: Optional[str] = None
) -> ProductSummaryResponse:
    total = len(results)
    if total == 0:
        return ProductSummaryResponse(
            platform=platform,
            product_id=product_id,
            product_name=product_name,
            total_reviews=0,
            human_count=0,
            ai_generated_count=0,
            suspicious_count=0,
            bot_network_count=0,
            average_rating=None,
            fake_review_percentage=0.0,
            integrity_score=1.0,
            trust_score=100.0,
            risk_tier=RiskTier.LOW,
            top_clusters=[]
        )

    human_count = sum(1 for r in results if r.label == "HUMAN")
    ai_count = sum(1 for r in results if r.label == "AI_GENERATED")
    suspicious_count = sum(1 for r in results if r.label == "SUSPICIOUS")
    bot_count = sum(1 for r in results if r.label == "BOT_NETWORK")
    fake_count = ai_count + suspicious_count + bot_count

    fake_pct = round((fake_count / total) * 100.0, 1)
    trust_score = round(max(0.0, min(100.0, 100.0 - fake_pct)), 1)
    integrity_score = round(trust_score / 100.0, 3)

    cluster_counts: Dict[int, int] = {}
    for r in results:
        if r.cluster_id is not None:
            cluster_counts[r.cluster_id] = cluster_counts.get(r.cluster_id, 0) + 1

    top_clusters = [
        {"cluster_id": cid, "size": size, "coordination_strength": 0.85}
        for cid, size in sorted(cluster_counts.items(), key=lambda x: x[1], reverse=True)
        if size > 1
    ]

    tier = RiskTier.LOW
    if fake_pct >= 40.0:
        tier = RiskTier.CRITICAL
    elif fake_pct >= 25.0:
        tier = RiskTier.HIGH
    elif fake_pct >= 10.0:
        tier = RiskTier.MEDIUM

    return ProductSummaryResponse(
        platform=platform,
        product_id=product_id,
        product_name=product_name,
        total_reviews=total,
        human_count=human_count,
        ai_generated_count=ai_count,
        suspicious_count=suspicious_count,
        bot_network_count=bot_count,
        average_rating=None,
        fake_review_percentage=fake_pct,
        integrity_score=integrity_score,
        trust_score=trust_score,
        risk_tier=tier,
        top_clusters=top_clusters
    )
