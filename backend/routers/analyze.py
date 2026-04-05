"""
CryptoPhishEye — POST /analyze router.
Accepts DOM payload + screenshot from the Chrome extension,
runs the inference pipeline, and returns a risk assessment.
"""

import logging
import time

from fastapi import APIRouter, HTTPException, Request

from backend.models.schemas import AnalyzeRequest, AnalyzeResponse

logger = logging.getLogger("cpe.router.analyze")

router = APIRouter(prefix="/analyze", tags=["analysis"])


@router.post(
    "",
    response_model=AnalyzeResponse,
    summary="Analyze a webpage for phishing indicators",
    description=(
        "Receives DOM metadata + base64 screenshot from the Chrome extension, "
        "runs URL heuristics, DOM cross-check, and ML visual inference, "
        "and returns a fused risk score with verdict."
    ),
)
async def analyze(payload: AnalyzeRequest, request: Request) -> AnalyzeResponse:
    """
    POST /analyze — Main analysis endpoint.

    Flow:
    1. Check Redis cache for cached result
    2. If miss → run full inference pipeline
    3. Cache result (unless phishing)
    4. Return AnalyzeResponse
    """
    t_start = time.perf_counter()

    # Access shared app state
    cache = request.app.state.cache
    pipeline = request.app.state.pipeline

    # ── 1. Cache check ──────────────────────
    try:
        cached = await cache.get(payload.domain)
        if cached is not None:
            logger.info(
                "Cache HIT for %s → score=%d verdict=%s",
                payload.domain,
                cached.risk_score,
                cached.verdict,
            )
            return cached
    except Exception as exc:
        logger.warning("Cache check failed: %s", exc)

    # ── 2. Run inference pipeline ───────────
    try:
        response = await pipeline.analyze(payload)
    except Exception as exc:
        logger.error("Pipeline failed for %s: %s", payload.url, exc, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Analysis pipeline error: {str(exc)}",
        ) from exc

    # ── 3. Cache result ─────────────────────
    try:
        await cache.set(payload.domain, response)
    except Exception as exc:
        logger.warning("Cache write failed: %s", exc)

    total_ms = int((time.perf_counter() - t_start) * 1000)
    logger.info(
        "Analyzed %s → score=%d verdict=%s brand=%s latency=%dms",
        payload.domain,
        response.risk_score,
        response.verdict,
        response.matched_brand or "none",
        total_ms,
    )

    return response


@router.get(
    "/health",
    summary="Analysis subsystem health check",
)
async def analyze_health(request: Request) -> dict:
    """Return health status of the analysis subsystem components."""
    cache = request.app.state.cache
    faiss_index = request.app.state.faiss_index
    registry = request.app.state.brand_registry

    return {
        "status": "ok",
        "components": {
            "redis_cache": cache.available,
            "faiss_index": faiss_index.available,
            "faiss_vectors": faiss_index.total_vectors,
            "brand_registry": registry.brand_count,
        },
    }
