from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

# ── Platform & Content Type Enums ──────────────────────────────────────────

class Platform(str, Enum):
    YOUTUBE = "youtube"
    REDDIT = "reddit"
    INSTAGRAM = "instagram"
    X = "x"
    TWITTER = "twitter"  # Backwards-compatible alias for x
    AJIO = "ajio"
    # Extensible future platforms
    TIKTOK = "tiktok"
    DISCORD = "discord"
    TELEGRAM = "telegram"
    FLIPKART = "flipkart"

class ContentType(str, Enum):
    COMMENT = "comment"
    REVIEW = "review"
    POST = "post"

class RiskTier(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"

# ── Normalized Inspect Models ──────────────────────────────────────────────

class InspectRequest(BaseModel):
    id: Optional[str] = None
    platform: Platform | str
    content_type: ContentType | str = "comment"
    text: str
    author_handle: Optional[str] = None
    rating: Optional[float] = None
    timestamp: Optional[str] = None
    product_id: Optional[str] = None
    product_name: Optional[str] = None
    verified_purchase: Optional[bool] = None
    helpful_count: Optional[int] = None
    # Optional social metadata — strictly optional for shopping reviews
    followers: Optional[int] = None
    following: Optional[int] = None
    posts_count: Optional[int] = None
    profile_name: Optional[str] = None
    has_default_pfp: Optional[bool] = None
    account_age_days: Optional[int] = None
    post_url: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)

class EngineScores(BaseModel):
    profile_score: float = 0.0
    content_ai_score: float = 0.0
    content_bot_score: float = 0.0
    similarity_score: float = 0.0
    text_structure_score: float = 0.0
    sbert_semantic_score: float = 0.0

class InspectResult(BaseModel):
    id: str
    platform: str
    content_type: str = "comment"
    label: str  # "HUMAN", "AI_GENERATED", "SUSPICIOUS", "BOT_NETWORK"
    risk_score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    tier: RiskTier
    engine_scores: EngineScores
    cluster_id: Optional[int] = None
    cluster_size: Optional[int] = None
    coordination_strength: Optional[float] = None
    explanations: List[str] = Field(default_factory=list)
    product_id: Optional[str] = None
    author_handle_hashed: Optional[str] = None
    timestamp: Optional[str] = None
    stage_weights: Optional[Dict[str, float]] = None

class InspectResponse(BaseModel):
    status: str = "ok"
    result: InspectResult

class BatchInspectRequest(BaseModel):
    items: List[InspectRequest]

class BatchInspectResponse(BaseModel):
    status: str = "ok"
    total: int
    results: List[InspectResult]
    network_analysis: str = "completed"

class ProductSummaryResponse(BaseModel):
    platform: str
    product_id: str
    product_name: Optional[str] = None
    total_reviews: int
    human_count: int
    ai_generated_count: int
    suspicious_count: int
    bot_network_count: int
    average_rating: Optional[float] = None
    fake_review_percentage: float
    integrity_score: float
    trust_score: float = 100.0
    risk_tier: RiskTier
    top_clusters: List[Dict[str, Any]] = Field(default_factory=list)

# ── Legacy Models (Kept for strict backward compatibility) ──────────────────

class ItemPayload(BaseModel):
    id: str
    platform: str
    username: str
    text: str
    post_url: Optional[str] = ""
    timestamp: Optional[str] = None
    followers: Optional[int] = None
    following: Optional[int] = None
    posts_count: Optional[int] = None
    profile_name: Optional[str] = None
    has_default_pfp: Optional[bool] = None
    account_age_days: Optional[int] = None

class Explanation(BaseModel):
    note: str
    behaviour_score: Optional[str] = None
    features_triggered: Optional[List[str]] = None
    stage2_method: Optional[str] = None
    stage3_method: Optional[str] = None

class AnalysisResult(BaseModel):
    id: str
    label: str  # "HUMAN", "AI_GENERATED", "SUSPICIOUS", "BOT_NETWORK"
    confidence: float
    ai_score: float
    similarity_score: float
    bot_score: float
    cluster_id: Optional[int] = None
    explanation: Explanation

class BatchAnalyzeResponse(BaseModel):
    network_analysis: str = Field(default="pending", description="Status of asynchronous Stage 3 network clustering")
    results: List[AnalysisResult]

class ItemClusterResponse(BaseModel):
    id: str
    status: str = Field(default="pending", description="Status of Stage 3 clustering ('pending' or 'completed')")
    cluster_id: Optional[int] = None
    stage3_method: Optional[str] = None
    graph_stats: Optional[Dict[str, Any]] = None

class PingResponse(BaseModel):
    status: str = "ok"
    message: str = "pong"

class HealthResponse(BaseModel):
    status: str = "ok"
    models_ready: bool = False
    version: str = "0.2.0"
    database: str = "connected"

class FeedbackPayload(BaseModel):
    item_id: str
    label: str
    is_correct: bool  # True for thumbs up, False for thumbs down
    feedback_text: Optional[str] = None
    user_suggested_label: Optional[str] = None
    platform: Optional[str] = None

class FeedbackResponse(BaseModel):
    status: str = "ok"
    message: str
