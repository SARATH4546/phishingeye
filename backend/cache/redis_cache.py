"""
CryptoPhishEye — Redis caching layer.
Caches AnalyzeResponse per domain with 10-minute TTL.
Phishing verdicts are NEVER cached to ensure real-time re-analysis.
"""

import hashlib
import json
import logging
from typing import Optional

import redis.asyncio as redis

from backend.models.schemas import AnalyzeResponse

logger = logging.getLogger("cpe.cache")

DEFAULT_TTL = 600  # 10 minutes


class RedisCache:
    """Async Redis cache for domain analysis results."""

    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self._redis_url = redis_url
        self._client: Optional[redis.Redis] = None

    async def connect(self) -> None:
        """Establish connection to Redis."""
        try:
            self._client = redis.from_url(
                self._redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_timeout=2.0,
                socket_connect_timeout=2.0,
            )
            await self._client.ping()
            logger.info("Redis connected at %s", self._redis_url)
        except Exception as exc:
            logger.warning("Redis connection failed: %s — running without cache", exc)
            self._client = None

    async def disconnect(self) -> None:
        """Close Redis connection gracefully."""
        if self._client:
            await self._client.aclose()
            self._client = None
            logger.info("Redis disconnected")

    @staticmethod
    def _key(domain: str) -> str:
        """Build cache key: cpe:domain:{sha256(domain)}"""
        domain_hash = hashlib.sha256(domain.lower().encode()).hexdigest()[:16]
        return f"cpe:domain:{domain_hash}"

    async def get(self, domain: str) -> Optional[AnalyzeResponse]:
        """
        Retrieve cached analysis for a domain.
        Returns None on miss or if Redis is unavailable.
        """
        if not self._client:
            return None
        try:
            key = self._key(domain)
            raw = await self._client.get(key)
            if raw is None:
                logger.debug("Cache MISS for %s", domain)
                return None
            data = json.loads(raw)
            response = AnalyzeResponse(**data)
            response.cached = True
            logger.debug("Cache HIT for %s (score=%d)", domain, response.risk_score)
            return response
        except Exception as exc:
            logger.warning("Cache GET error for %s: %s", domain, exc)
            return None

    async def set(
        self,
        domain: str,
        response: AnalyzeResponse,
        ttl: int = DEFAULT_TTL,
    ) -> None:
        """
        Cache an analysis response.
        NEVER caches phishing verdicts — they must always be re-analyzed fresh.
        """
        if not self._client:
            return
        if response.verdict == "phishing":
            logger.debug("Skipping cache for phishing verdict on %s", domain)
            return
        try:
            key = self._key(domain)
            payload = response.model_dump_json()
            await self._client.setex(key, ttl, payload)
            logger.debug("Cache SET for %s (ttl=%ds)", domain, ttl)
        except Exception as exc:
            logger.warning("Cache SET error for %s: %s", domain, exc)

    @property
    def available(self) -> bool:
        """Check if Redis client is connected."""
        return self._client is not None
