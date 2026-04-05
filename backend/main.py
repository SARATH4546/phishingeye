"""
CryptoPhishEye — FastAPI Main Application.
Entry point for the phishing detection backend.

Startup:
  - Load FAISS index + ResNet50 encoder
  - Connect Redis cache
  - Initialize brand registry
  - Mount /analyze router

Run: uvicorn backend.main:app --host 0.0.0.0 --port 8000
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.brand_db.registry import BrandRegistry
from backend.cache.redis_cache import RedisCache
from backend.ml.encoder import PhishingEncoder
from backend.ml.pipeline import InferencePipeline
from backend.ml.similarity import FAISSIndex
from backend.routers import analyze

# ──────────────────────────────────────────────
#  Configuration from environment
# ──────────────────────────────────────────────
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
DATABASE_URL = os.getenv("DATABASE_URL", "")
MODEL_CHECKPOINT = os.getenv("MODEL_CHECKPOINT_PATH", "")
FAISS_INDEX_PATH = os.getenv("FAISS_INDEX_PATH", "")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# ──────────────────────────────────────────────
#  Logging
# ──────────────────────────────────────────────
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(name)-20s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("cpe.main")


# ──────────────────────────────────────────────
#  Lifespan — startup & shutdown
# ──────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle: load models, connect services."""

    logger.info("=" * 60)
    logger.info("CryptoPhishEye Backend — Starting up")
    logger.info("=" * 60)

    # 1. Redis cache
    cache = RedisCache(redis_url=REDIS_URL)
    await cache.connect()
    app.state.cache = cache

    # 2. Brand registry
    registry = BrandRegistry()
    await registry.initialize(database_url=DATABASE_URL or None)
    app.state.brand_registry = registry

    # 3. ML encoder (ResNet50)
    encoder = PhishingEncoder(
        checkpoint_path=MODEL_CHECKPOINT or None,
        device="cpu",  # CPU for Docker deployment
    )
    app.state.encoder = encoder

    # 4. FAISS index
    faiss_index = FAISSIndex()
    if FAISS_INDEX_PATH:
        faiss_index.load_index(FAISS_INDEX_PATH)
    else:
        logger.warning("No FAISS_INDEX_PATH set — visual similarity search disabled")
    app.state.faiss_index = faiss_index

    # 5. Inference pipeline
    pipeline = InferencePipeline(
        encoder=encoder,
        faiss_index=faiss_index,
        brand_registry=registry,
    )
    app.state.pipeline = pipeline

    logger.info("=" * 60)
    logger.info("CryptoPhishEye Backend — Ready")
    logger.info("  Brands: %d | FAISS: %s (%d vectors) | Cache: %s",
                registry.brand_count,
                "loaded" if faiss_index.available else "disabled",
                faiss_index.total_vectors,
                "connected" if cache.available else "disabled")
    logger.info("=" * 60)

    yield  # ── Application runs here ──

    # Shutdown
    logger.info("CryptoPhishEye Backend — Shutting down")
    await cache.disconnect()
    logger.info("Shutdown complete")


# ──────────────────────────────────────────────
#  FastAPI App
# ──────────────────────────────────────────────

app = FastAPI(
    title="CryptoPhishEye API",
    description=(
        "AI-driven visual phishing detection for Web3 & financial sites. "
        "Analyzes webpage screenshots and DOM metadata to detect phishing attacks "
        "targeting crypto wallets, DeFi platforms, and exchanges."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow Chrome extension origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # TODO: restrict to extension ID in production
    allow_credentials=True,
    allow_methods=["POST", "GET", "OPTIONS"],
    allow_headers=["*"],
)

# Mount routers
app.include_router(analyze.router, prefix="/api/v1")


@app.get("/health", tags=["system"])
async def health_check():
    """Root health check endpoint."""
    return {
        "status": "ok",
        "service": "CryptoPhishEye",
        "version": "0.1.0",
    }


@app.get("/", tags=["system"])
async def root():
    """Root endpoint with API info."""
    return {
        "service": "CryptoPhishEye API",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
        "analyze": "/api/v1/analyze",
    }
