import json
import logging
import re
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.schemas import (
    InspectRequest, InspectResult, RiskTier, ProductSummaryResponse
)
from app.db.sql_db import (
    AccountModel, PostReviewModel, AnalysisResultModel, ClusterModel,
    ClusterMemberModel, CrossPlatformLinkModel, FeedbackModel, ProductSummaryModel,
    hash_handle, hash_text
)

logger = logging.getLogger("sql_service")


class SQLDataService:
    """
    Persistence service using SQLAlchemy (SQLite or Postgres).
    Handles saving analysis results, privacy-preserving account tracking,
    product summaries for shopping platforms, clusters, and feedback.
    """

    @staticmethod
    def save_single_inspection(req: InspectRequest, res: InspectResult, db: Session) -> None:
        """Saves a single normalized InspectRequest and InspectResult to SQL tables."""
        SQLDataService.save_inspection_batch([(req, res)], db)

    @staticmethod
    def save_inspection_batch(items: List[tuple], db: Session) -> None:
        """
        Saves a batch of (InspectRequest, InspectResult) pairs in a single database transaction,
        tracking pending ORM objects in-memory so autoflush=False never creates duplicate PK rows.
        """
        if not items:
            return

        now = datetime.now(timezone.utc)
        seen_post_ids = set()
        seen_accounts: Dict[tuple, AccountModel] = {}
        seen_clusters: Dict[int, ClusterModel] = {}
        seen_cluster_members = set()

        try:
            for req, res in items:
                handle_hash = hash_handle(req.author_handle)
                platform_val = str(getattr(req.platform, "value", req.platform))
                content_type_val = str(getattr(req.content_type, "value", req.content_type))

                # 1. Upsert Account (deduplicated within batch)
                if handle_hash:
                    acc_key = (platform_val, handle_hash)
                    account = seen_accounts.get(acc_key)
                    if account is None:
                        account = db.query(AccountModel).filter(
                            AccountModel.platform == platform_val,
                            AccountModel.handle_hash == handle_hash
                        ).first()

                    if account:
                        account.last_seen = now
                        account.total_posts += 1
                        if req.followers is not None:
                            account.followers = req.followers
                        if req.following is not None:
                            account.following = req.following
                        account.bot_score_avg = round(
                            (account.bot_score_avg * (account.total_posts - 1) + res.risk_score) / account.total_posts,
                            3
                        )
                    else:
                        account = AccountModel(
                            platform=platform_val,
                            handle_hash=handle_hash,
                            followers=req.followers,
                            following=req.following,
                            first_seen=now,
                            last_seen=now,
                            bot_score_avg=res.risk_score,
                            total_posts=1
                        )
                        db.add(account)
                    seen_accounts[acc_key] = account

                # 2. Insert or Update Post / Review (deduplicated within batch)
                if res.id not in seen_post_ids:
                    post = db.query(PostReviewModel).filter(PostReviewModel.id == res.id).first()
                    if not post:
                        post = PostReviewModel(
                            id=res.id,
                            platform=platform_val,
                            content_type=content_type_val,
                            text=req.text,
                            text_hash=hash_text(req.text),
                            author_handle_hash=handle_hash,
                            product_id=req.product_id,
                            product_name=req.product_name,
                            rating=req.rating,
                            verified_purchase=req.verified_purchase,
                            helpful_count=req.helpful_count,
                            created_at=now,
                            timestamp_raw=req.timestamp,
                            post_url=req.post_url,
                            extra_json=json.dumps(req.extra) if req.extra else None
                        )
                        db.add(post)
                    else:
                        post.text = req.text
                        post.text_hash = hash_text(req.text)
                        if req.rating is not None:
                            post.rating = req.rating
                        if req.verified_purchase is not None:
                            post.verified_purchase = req.verified_purchase
                    seen_post_ids.add(res.id)

                # 3. Insert Analysis Result
                analysis_record = AnalysisResultModel(
                    item_id=res.id,
                    label=res.label,
                    risk_score=res.risk_score,
                    confidence=res.confidence,
                    tier=res.tier.value if hasattr(res.tier, "value") else str(res.tier),
                    profile_score=res.engine_scores.profile_score,
                    content_ai_score=res.engine_scores.content_ai_score,
                    content_bot_score=res.engine_scores.content_bot_score,
                    similarity_score=res.engine_scores.similarity_score,
                    cluster_id=res.cluster_id,
                    explanations_json=json.dumps(res.explanations) if res.explanations else None,
                    analyzed_at=now
                )
                db.add(analysis_record)

                # 4. If cluster_id is present, associate in cluster_members (deduplicated under autoflush=False)
                if res.cluster_id is not None:
                    cluster = seen_clusters.get(res.cluster_id)
                    if cluster is None:
                        cluster = db.query(ClusterModel).filter(ClusterModel.id == res.cluster_id).first()
                    if not cluster:
                        cluster = ClusterModel(
                            id=res.cluster_id,
                            size=1,
                            dominant_label=res.label,
                            sample_text=req.text[:200],
                            created_at=now,
                            updated_at=now
                        )
                        db.add(cluster)
                    else:
                        cluster.size += 1
                        cluster.updated_at = now
                    seen_clusters[res.cluster_id] = cluster

                    cm_key = (res.cluster_id, res.id)
                    if cm_key not in seen_cluster_members:
                        existing_member = db.query(ClusterMemberModel).filter(
                            ClusterMemberModel.cluster_id == res.cluster_id,
                            ClusterMemberModel.item_id == res.id
                        ).first()
                        if not existing_member:
                            member = ClusterMemberModel(
                                cluster_id=res.cluster_id,
                                item_id=res.id,
                                similarity=res.engine_scores.similarity_score or 1.0,
                                added_at=now
                            )
                            db.add(member)
                        seen_cluster_members.add(cm_key)

                # 5. Update Product Summary
                if req.product_id:
                    SQLDataService._update_product_summary(
                        platform_val, req.product_id, req.product_name, req.rating, res.label, db
                    )

            db.commit()
        except Exception as e:
            logger.warning(f"Error persisting inspection batch: {e}")
            db.rollback()
            raise

    @staticmethod
    def _update_product_summary(platform: str, product_id: str, product_name: Optional[str], rating: Optional[float], label: str, db: Session) -> None:
        summary = db.query(ProductSummaryModel).filter(
            ProductSummaryModel.platform == platform,
            ProductSummaryModel.product_id == product_id
        ).first()

        now = datetime.now(timezone.utc)
        if not summary:
            summary = ProductSummaryModel(
                platform=platform,
                product_id=product_id,
                product_name=product_name,
                total_reviews=0,
                human_count=0,
                ai_generated_count=0,
                suspicious_count=0,
                bot_network_count=0,
                average_rating=rating,
                fake_review_percentage=0.0,
                integrity_score=100.0,
                risk_tier="LOW",
                updated_at=now
            )
            db.add(summary)

        summary.total_reviews += 1
        if product_name and not summary.product_name:
            summary.product_name = product_name

        if label == "HUMAN":
            summary.human_count += 1
        elif label == "AI_GENERATED":
            summary.ai_generated_count += 1
        elif label == "SUSPICIOUS":
            summary.suspicious_count += 1
        elif label == "BOT_NETWORK":
            summary.bot_network_count += 1

        if rating is not None:
            if summary.average_rating is None:
                summary.average_rating = rating
            else:
                summary.average_rating = round(
                    (summary.average_rating * (summary.total_reviews - 1) + rating) / summary.total_reviews,
                    2
                )

        non_human = summary.ai_generated_count + summary.suspicious_count + summary.bot_network_count
        fake_pct = round((non_human / summary.total_reviews) * 100.0, 1) if summary.total_reviews > 0 else 0.0
        summary.fake_review_percentage = fake_pct
        summary.integrity_score = max(0.0, round(100.0 - fake_pct, 1))

        if fake_pct >= 60.0:
            summary.risk_tier = RiskTier.CRITICAL.value
        elif fake_pct >= 35.0:
            summary.risk_tier = RiskTier.HIGH.value
        elif fake_pct >= 15.0:
            summary.risk_tier = RiskTier.MEDIUM.value
        else:
            summary.risk_tier = RiskTier.LOW.value

        summary.updated_at = now

    @staticmethod
    def get_product_summary(platform: str, product_id: str, db: Session) -> Optional[ProductSummaryResponse]:
        summary = db.query(ProductSummaryModel).filter(
            ProductSummaryModel.platform == platform,
            ProductSummaryModel.product_id == product_id
        ).first()

        if not summary:
            return None

        tier_enum = RiskTier(summary.risk_tier) if summary.risk_tier in RiskTier.__members__.values() else RiskTier.LOW

        return ProductSummaryResponse(
            platform=summary.platform,
            product_id=summary.product_id,
            product_name=summary.product_name,
            total_reviews=summary.total_reviews,
            human_count=summary.human_count,
            ai_generated_count=summary.ai_generated_count,
            suspicious_count=summary.suspicious_count,
            bot_network_count=summary.bot_network_count,
            average_rating=summary.average_rating,
            fake_review_percentage=summary.fake_review_percentage,
            integrity_score=summary.integrity_score,
            trust_score=summary.integrity_score,
            risk_tier=tier_enum
        )

    @staticmethod
    def get_clusters(db: Session, limit: int = 50) -> List[Dict[str, Any]]:
        clusters = (
            db.query(ClusterModel)
            .filter(ClusterModel.dominant_label != "HUMAN")
            .order_by(ClusterModel.size.desc())
            .limit(limit)
            .all()
        )
        results = []
        for c in clusters:
            if (c.dominant_label or "").upper() == "HUMAN":
                continue

            members = db.query(ClusterMemberModel, PostReviewModel, AnalysisResultModel).join(
                PostReviewModel, ClusterMemberModel.item_id == PostReviewModel.id
            ).outerjoin(
                AnalysisResultModel, PostReviewModel.id == AnalysisResultModel.item_id
            ).filter(ClusterMemberModel.cluster_id == c.id).limit(25).all()

            non_human_members = [
                (m, post, analysis)
                for m, post, analysis in members
                if not analysis or (analysis.label or "").upper() != "HUMAN"
            ]
            if members and not non_human_members:
                continue

            platforms = list({post.platform for _, post, _ in non_human_members if post.platform})
            accounts = list({(post.author_handle_hash[:8] if post.author_handle_hash else "anon") for _, post, _ in non_human_members})
            item_list = [{
                "item_id": post.id,
                "platform": post.platform,
                "content_type": post.content_type,
                "label": analysis.label if analysis else (c.dominant_label or "SUSPICIOUS"),
                "text": post.text[:140] + "..." if len(post.text) > 140 else post.text,
                "post_url": post.post_url or "",
                "product_id": post.product_id,
                "similarity": round(m.similarity, 2) if m.similarity else 0.85
            } for m, post, analysis in non_human_members]

            results.append({
                "cluster_id": c.id,
                "name": c.name or f"Cluster #{c.id}",
                "size": max(c.size, len(item_list)) if item_list else c.size,
                "dominant_label": c.dominant_label or "SUSPICIOUS",
                "sample_text": c.sample_text or (item_list[0]["text"] if item_list else "Cluster activity"),
                "platforms": platforms if platforms else ["general"],
                "accounts": accounts,
                "items": item_list,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None
            })

        if results:
            return results

        high_risk_posts = db.query(PostReviewModel, AnalysisResultModel).join(
            AnalysisResultModel, PostReviewModel.id == AnalysisResultModel.item_id
        ).filter(
            AnalysisResultModel.label.in_(["BOT_NETWORK", "AI_GENERATED", "SUSPICIOUS"])
        ).order_by(AnalysisResultModel.risk_score.desc()).limit(100).all()

        if not high_risk_posts:
            return []

        dynamic_groups: Dict[str, List[Any]] = {}
        for post, analysis in high_risk_posts:
            group_key = post.platform or "general"
            if post.product_id:
                group_key = f"{post.platform}_{post.product_id}"
            dynamic_groups.setdefault(group_key, []).append((post, analysis))

        dyn_results = []
        c_idx = 1
        for g_key, pairs in dynamic_groups.items():
            if len(pairs) >= 1:
                plats = list({p.platform for p, _ in pairs})
                accs = list({(p.author_handle_hash[:8] if p.author_handle_hash else "anon") for p, _ in pairs})
                items = [{
                    "item_id": p.id,
                    "platform": p.platform,
                    "content_type": p.content_type,
                    "text": p.text[:140] + "..." if len(p.text) > 140 else p.text,
                    "confidence": a.confidence,
                    "risk_score": a.risk_score,
                    "post_url": p.post_url or ""
                } for p, a in pairs[:15]]

                dyn_results.append({
                    "cluster_id": c_idx,
                    "name": f"Network Group #{c_idx} ({g_key.replace('_', ' ').upper()})",
                    "size": len(pairs),
                    "dominant_label": pairs[0][1].label,
                    "sample_text": pairs[0][0].text[:120] + "...",
                    "platforms": plats,
                    "accounts": accs,
                    "items": items,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat()
                })
                c_idx += 1

        return dyn_results

    @staticmethod
    def get_cluster_details(cluster_id: int, db: Session) -> Optional[Dict[str, Any]]:
        cluster = db.query(ClusterModel).filter(ClusterModel.id == cluster_id).first()
        if not cluster:
            all_c = SQLDataService.get_clusters(db)
            for c in all_c:
                if c.get("cluster_id") == cluster_id:
                    return {
                        "cluster_id": cluster_id,
                        "name": c.get("name"),
                        "size": c.get("size"),
                        "dominant_label": c.get("dominant_label"),
                        "platforms": c.get("platforms"),
                        "members": c.get("items", [])
                    }
            return None

        if (cluster.dominant_label or "").upper() == "HUMAN":
            return None

        members = db.query(ClusterMemberModel, PostReviewModel, AnalysisResultModel).join(
            PostReviewModel, ClusterMemberModel.item_id == PostReviewModel.id
        ).outerjoin(
            AnalysisResultModel, PostReviewModel.id == AnalysisResultModel.item_id
        ).filter(ClusterMemberModel.cluster_id == cluster_id).limit(50).all()

        item_list = []
        platforms = set()
        for member, post, analysis in members:
            if analysis and (analysis.label or "").upper() == "HUMAN":
                continue
            platforms.add(post.platform)
            item_list.append({
                "item_id": post.id,
                "platform": post.platform,
                "content_type": post.content_type,
                "label": analysis.label if analysis else cluster.dominant_label,
                "text": post.text[:150] + "..." if len(post.text) > 150 else post.text,
                "product_id": post.product_id,
                "rating": post.rating,
                "verified_purchase": post.verified_purchase,
                "similarity": member.similarity
            })

        return {
            "cluster_id": cluster.id,
            "name": cluster.name or f"Cluster {cluster.id}",
            "size": cluster.size,
            "dominant_label": cluster.dominant_label,
            "platforms": list(platforms),
            "members": item_list
        }

    @staticmethod
    def get_cross_platform_connections(db: Session) -> List[Dict[str, Any]]:
        existing_links = db.query(CrossPlatformLinkModel).limit(50).all()
        results = []
        for l in existing_links:
            try:
                plats = json.loads(l.platforms_json)
            except Exception:
                plats = ["general"]
            results.append({
                "username": f"Campaign #{l.id} ({l.connection_type})",
                "platforms": plats,
                "post_count": 2,
                "sample_text": l.sample_text or "Cross-platform coordinated activity",
                "confidence_avg": l.confidence,
                "connection_type": l.connection_type
            })

        posts = db.query(PostReviewModel).all()
        if not posts:
            return results

        handle_groups: Dict[str, List[PostReviewModel]] = {}
        for p in posts:
            if p.author_handle_hash:
                handle_groups.setdefault(p.author_handle_hash, []).append(p)

        for h_hash, p_list in handle_groups.items():
            plats = list({p.platform for p in p_list if p.platform})
            if len(plats) >= 2:
                results.append({
                    "username": f"Handle @{h_hash[:8]}",
                    "platforms": plats,
                    "post_count": len(p_list),
                    "sample_text": p_list[0].text[:120] + "...",
                    "confidence_avg": 0.94,
                    "connection_type": "Multi-Platform Identity Entity",
                    "items": [{
                        "platform": p.platform,
                        "text": p.text[:100],
                        "post_url": p.post_url or ""
                    } for p in p_list[:5]]
                })

        CAMPAIGN_RULES = [
            {
                "name": "Cross-Platform Crypto & Referral Scheme Syndicate",
                "keywords": ["crypto", "referral", "whatsapp", "telegram", "daily profit", "bonus", "maple", "dm me"],
                "type": "Coordinated Financial / Referral Spam",
                "confidence": 0.93
            },
            {
                "name": "Coordinated Synthetic AI Narrative Network",
                "keywords": ["paradigm shift", "nuanced interplay", "multifaceted", "in conclusion", "furthermore", "vital role", "technological advancements"],
                "type": "Automated Synthetic Narrative Campaign",
                "confidence": 0.91
            },
            {
                "name": "Cross-Platform Shopping Review Ring",
                "keywords": ["awesome must buy", "good quality awesome", "worth the money", "certified buyer", "honest review", "nice product"],
                "type": "Commercial Fake Review Ring",
                "confidence": 0.88
            },
            {
                "name": "Social Traffic & Engagement Pod",
                "keywords": ["follow me back", "check my bio", "free gifts", "dm me on telegram", "dm for promo", "followback"],
                "type": "Automated Engagement & Traffic Pod",
                "confidence": 0.90
            }
        ]

        for rule in CAMPAIGN_RULES:
            matched_posts = []
            for p in posts:
                text_lower = (p.text or "").lower()
                if any(kw in text_lower for kw in rule["keywords"]):
                    matched_posts.append(p)

            plats = list({p.platform for p in matched_posts if p.platform})
            if len(plats) >= 2:
                if not any(r["username"] == rule["name"] for r in results):
                    results.append({
                        "username": rule["name"],
                        "platforms": plats,
                        "post_count": len(matched_posts),
                        "sample_text": matched_posts[0].text[:120] + "...",
                        "confidence_avg": rule["confidence"],
                        "connection_type": rule["type"],
                        "items": [{
                            "platform": p.platform,
                            "text": p.text[:100],
                            "post_url": p.post_url or ""
                        } for p in matched_posts[:5]]
                    })

        return results

    @staticmethod
    def save_feedback(feedback_data: Dict[str, Any], db: Session) -> None:
        fb = FeedbackModel(
            item_id=feedback_data.get("item_id"),
            label=feedback_data.get("label", "UNKNOWN"),
            is_correct=feedback_data.get("is_correct", True),
            user_suggested_label=feedback_data.get("user_suggested_label"),
            feedback_text=feedback_data.get("feedback_text"),
            platform=feedback_data.get("platform"),
            created_at=datetime.now(timezone.utc)
        )
        db.add(fb)
        db.commit()

    @staticmethod
    def get_dashboard_records(db: Session, limit: int = 5000) -> List[Dict[str, Any]]:
        """Returns recent analyzed posts/reviews joined with their latest analysis result."""
        rows = (
            db.query(PostReviewModel, AnalysisResultModel)
            .join(AnalysisResultModel, PostReviewModel.id == AnalysisResultModel.item_id)
            .order_by(PostReviewModel.created_at.desc())
            .limit(limit)
            .all()
        )
        out: List[Dict[str, Any]] = []
        seen_ids = set()
        for post, analysis in rows:
            if post.id in seen_ids:
                continue
            seen_ids.add(post.id)
            plat = (post.platform or "general").lower()
            if plat == "x":
                plat = "twitter"
            out.append({
                "item_id": post.id,
                "platform": plat,
                "username": post.author_handle_hash or post.id,
                "text": post.text or "",
                "post_url": post.post_url or "",
                "timestamp": post.timestamp_raw or (post.created_at.isoformat() if post.created_at else ""),
                "label": analysis.label,
                "confidence": analysis.confidence,
                "ai_score": analysis.content_ai_score or 0.0,
                "similarity_score": analysis.similarity_score or 0.0,
                "bot_score": analysis.content_bot_score or analysis.profile_score or 0.0,
                "cluster_id": None,
            })
        return out

sql_service = SQLDataService()
