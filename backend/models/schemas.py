"""
CryptoPhishEye — Pydantic request/response schemas.
Defines the API contract for POST /analyze and internal models.
"""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ──────────────────────────────────────────────
#  Request Schema
# ──────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    """Inbound payload from the Chrome extension."""

    url: str = Field(..., description="Full current URL")
    domain: str = Field(..., description="Extracted domain (e.g. binance.com)")
    page_title: str = Field(..., description="document.title")
    favicon_url: Optional[str] = Field(None, description="Favicon href")
    external_scripts: List[str] = Field(
        default_factory=list,
        description="All <script src> URLs on the page",
    )
    form_actions: List[str] = Field(
        default_factory=list,
        description="All <form action> URLs on the page",
    )
    has_wallet_events: bool = Field(
        False,
        description="True if window.ethereum / WalletConnect listeners detected",
    )
    screenshot_b64: str = Field(
        ...,
        description="Base64-encoded PNG screenshot, already resized to 224×224",
    )
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="Client-side timestamp of the capture",
    )

    @field_validator("screenshot_b64")
    @classmethod
    def validate_screenshot(cls, v: str) -> str:
        """Strip optional data-URI prefix so downstream code always gets raw base64."""
        if v.startswith("data:image"):
            v = v.split(",", 1)[1]
        if len(v) < 50:
            raise ValueError("screenshot_b64 is too short to be a valid image")
        return v


# ──────────────────────────────────────────────
#  Response Schema
# ──────────────────────────────────────────────

class AnalyzeResponse(BaseModel):
    """Outbound response returned by POST /analyze."""

    risk_score: int = Field(..., ge=0, le=100, description="Overall risk score 0–100")
    verdict: Literal["safe", "suspicious", "phishing"] = Field(
        ..., description="Human-readable verdict"
    )
    matched_brand: Optional[str] = Field(
        None, description="Domain of the best-matching legitimate brand"
    )
    visual_similarity: float = Field(
        ..., ge=0.0, le=1.0, description="Cosine similarity to matched brand"
    )
    url_heuristic_score: int = Field(..., ge=0, le=100, description="URL sub-score")
    dom_anomaly_score: int = Field(..., ge=0, le=100, description="DOM sub-score")
    ml_visual_score: int = Field(..., ge=0, le=100, description="ML visual sub-score")
    explanation: str = Field(..., description="Human-readable explanation of verdict")
    latency_ms: int = Field(..., ge=0, description="Server-side processing time in ms")
    cached: bool = Field(False, description="Whether the result came from cache")


# ──────────────────────────────────────────────
#  Brand Profile (internal)
# ──────────────────────────────────────────────

class BrandProfile(BaseModel):
    """Brand registry entry used for DOM cross-checking."""

    id: Optional[str] = None
    domain: str = Field(..., description="Canonical domain e.g. binance.com")
    display_name: str = Field(..., description="Human-readable brand name")
    category: str = Field(
        ..., description="exchange | dex | wallet | defi | bank"
    )
    official_script_origins: List[str] = Field(
        default_factory=list,
        description="Whitelisted script CDN origins",
    )
    official_form_actions: List[str] = Field(
        default_factory=list,
        description="Whitelisted form action domains",
    )
    wallet_events_expected: bool = Field(
        False,
        description="Whether this brand legitimately uses wallet events",
    )
    faiss_index_ids: List[int] = Field(
        default_factory=list,
        description="FAISS vector IDs associated with this brand",
    )
    last_scraped: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ──────────────────────────────────────────────
#  FAISS Search Result (internal)
# ──────────────────────────────────────────────

class SearchResult(BaseModel):
    """Single result from FAISS ANN search."""

    brand_domain: str
    similarity: float = Field(..., ge=0.0, le=1.0)
    faiss_id: int
