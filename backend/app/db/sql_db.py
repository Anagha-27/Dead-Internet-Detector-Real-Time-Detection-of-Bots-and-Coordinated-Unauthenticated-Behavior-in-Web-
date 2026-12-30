import os
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Optional, Dict, Any, List

from sqlalchemy import (
    create_engine, Column, Integer, String, Float, Boolean, Text, DateTime, ForeignKey, Index
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

# ── Database Path & URL ──────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR") or (BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_SQLITE_PATH = DATA_DIR / "dead_internet.db"
# Easy to swap for Postgres via DATABASE_URL env var
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{DEFAULT_SQLITE_PATH}"

# Connection arguments (check_same_thread=False for SQLite)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ── Privacy Helper: Handle Hashing ─────────────────────────────────────────
HANDLE_SALT = os.getenv("HANDLE_HASH_SALT", "did_privacy_salt_v1")

def hash_handle(handle: Optional[str]) -> Optional[str]:
    """Generates a privacy-preserving SHA-256 hash of author handle."""
    if not handle or not str(handle).strip():
        return None
    clean = str(handle).strip().lower().lstrip("@").lstrip("u/")
    return hashlib.sha256(f"{clean}:{HANDLE_SALT}".encode("utf-8")).hexdigest()[:24]

def hash_text(text: str) -> str:
    """Deterministic hash of normalized text for deduplication."""
    norm = " ".join(str(text).strip().split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()

# ── SQLAlchemy Models (8 Tables) ──────────────────────────────────────────

class AccountModel(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(32), index=True, nullable=False)
    handle_hash = Column(String(64), index=True, nullable=False)
    followers = Column(Integer, nullable=True)
    following = Column(Integer, nullable=True)
    first_seen = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_seen = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    bot_score_avg = Column(Float, default=0.0)
    total_posts = Column(Integer, default=1)

    __table_args__ = (
        Index("idx_account_plat_handle", "platform", "handle_hash", unique=True),
    )

class PostReviewModel(Base):
    __tablename__ = "posts_reviews"

    id = Column(String(128), primary_key=True)
    platform = Column(String(32), index=True, nullable=False)
    content_type = Column(String(32), default="comment", nullable=False)
    text = Column(Text, nullable=False)
    text_hash = Column(String(64), index=True, nullable=False)
    author_handle_hash = Column(String(64), index=True, nullable=True)
    product_id = Column(String(128), index=True, nullable=True)
    product_name = Column(String(256), nullable=True)
    rating = Column(Float, nullable=True)
    verified_purchase = Column(Boolean, nullable=True)
    helpful_count = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    timestamp_raw = Column(String(64), nullable=True)
    post_url = Column(String(512), nullable=True)
    extra_json = Column(Text, nullable=True)

class AnalysisResultModel(Base):
    __tablename__ = "analysis_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(String(128), ForeignKey("posts_reviews.id"), index=True, nullable=False)
    label = Column(String(32), nullable=False)
    risk_score = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    tier = Column(String(16), nullable=False)
    profile_score = Column(Float, default=0.0)
    content_ai_score = Column(Float, default=0.0)
    content_bot_score = Column(Float, default=0.0)
    similarity_score = Column(Float, default=0.0)
    cluster_id = Column(Integer, nullable=True, index=True)
    explanations_json = Column(Text, nullable=True)
    analyzed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class ClusterModel(Base):
    __tablename__ = "clusters"

    id = Column(Integer, primary_key=True)  # Cluster ID (1-indexed or custom)
    name = Column(String(128), nullable=True)
    size = Column(Integer, default=0)
    dominant_label = Column(String(32), nullable=True)
    sample_text = Column(String(256), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class ClusterMemberModel(Base):
    __tablename__ = "cluster_members"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cluster_id = Column(Integer, ForeignKey("clusters.id"), index=True, nullable=False)
    item_id = Column(String(128), ForeignKey("posts_reviews.id"), index=True, nullable=False)
    similarity = Column(Float, default=1.0)
    added_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("idx_cluster_item_unique", "cluster_id", "item_id", unique=True),
    )

class CrossPlatformLinkModel(Base):
    __tablename__ = "cross_platform_links"

    id = Column(Integer, primary_key=True, autoincrement=True)
    handle_hash = Column(String(64), index=True, nullable=False)
    platforms_json = Column(Text, nullable=False)
    connection_type = Column(String(64), nullable=False)
    confidence = Column(Float, default=0.90)
    sample_text = Column(String(256), nullable=True)
    first_detected = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class FeedbackModel(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, autoincrement=True)
    item_id = Column(String(128), index=True, nullable=False)
    label = Column(String(32), nullable=False)
    is_correct = Column(Boolean, nullable=False)
    user_suggested_label = Column(String(32), nullable=True)
    feedback_text = Column(Text, nullable=True)
    platform = Column(String(32), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class ProductSummaryModel(Base):
    __tablename__ = "product_summaries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(32), index=True, nullable=False)
    product_id = Column(String(128), index=True, nullable=False)
    product_name = Column(String(256), nullable=True)
    total_reviews = Column(Integer, default=0)
    human_count = Column(Integer, default=0)
    ai_generated_count = Column(Integer, default=0)
    suspicious_count = Column(Integer, default=0)
    bot_network_count = Column(Integer, default=0)
    average_rating = Column(Float, nullable=True)
    fake_review_percentage = Column(Float, default=0.0)
    integrity_score = Column(Float, default=100.0)
    risk_tier = Column(String(16), default="LOW")
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("idx_product_platform_id", "platform", "product_id", unique=True),
    )

# ── Initialization & Session Dependency ────────────────────────────────────

def init_db():
    """Initializes SQLite/Postgres tables if they don't already exist."""
    Base.metadata.create_all(bind=engine)

def get_db() -> Generator[Session, None, None]:
    """FastAPI Dependency for database session management."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
