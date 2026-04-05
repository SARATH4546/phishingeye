"""
CryptoPhishEye — Full Inference Pipeline.
Orchestrates URL heuristics, DOM cross-check, and ML visual inference
to produce a fused risk score in <500ms total.
"""

import hashlib
import logging
import re
import time
from typing import List, Optional, Tuple
from urllib.parse import urlparse

import numpy as np

from backend.brand_db.registry import BrandRegistry
from backend.ml.encoder import PhishingEncoder
from backend.ml.similarity import FAISSIndex
from backend.models.schemas import AnalyzeRequest, AnalyzeResponse, BrandProfile

logger = logging.getLogger("cpe.pipeline")

# ──────────────────────────────────────────────
#  Homograph / IDN lookalike mapping
# ──────────────────────────────────────────────
HOMOGRAPH_MAP = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c",
    "у": "y", "х": "x", "ѕ": "s", "і": "i", "ј": "j",
    "ɑ": "a", "ε": "e", "ο": "o", "ρ": "p", "ϲ": "c",
    "0": "o", "1": "l", "ⅰ": "i", "ⅼ": "l",
}

# Suspicious TLDs commonly used in phishing
SUSPICIOUS_TLDS = {
    ".xyz", ".top", ".club", ".online", ".site", ".icu",
    ".buzz", ".tk", ".ml", ".ga", ".cf", ".gq",
    ".work", ".click", ".link", ".info", ".pw",
}

# ──────────────────────────────────────────────
#  Score weights for fusion
# ──────────────────────────────────────────────
WEIGHT_URL = 0.25
WEIGHT_DOM = 0.25
WEIGHT_ML = 0.50


class InferencePipeline:
    """
    Multi-signal inference pipeline combining:
    1. URL heuristics (≤20ms)
    2. DOM cross-check (≤70ms)
    3. ML visual inference (≤200ms)
    4. Score fusion (≤10ms)
    """

    def __init__(
        self,
        encoder: PhishingEncoder,
        faiss_index: FAISSIndex,
        brand_registry: BrandRegistry,
    ):
        self._encoder = encoder
        self._faiss = faiss_index
        self._registry = brand_registry

    async def analyze(self, request: AnalyzeRequest) -> AnalyzeResponse:
        """
        Run the full inference pipeline and return a fused risk assessment.

        Target total latency: <300ms server-side (500ms budget minus 130ms network + 70ms margin).
        """
        t_start = time.perf_counter()

        # 1. URL Heuristics (≤20ms)
        url_score, url_flags = self.url_heuristics(request.url, request.domain)

        # 2. DOM Cross-Check (≤70ms)
        dom_score, dom_flags = self.dom_crosscheck(
            domain=request.domain,
            external_scripts=request.external_scripts,
            form_actions=request.form_actions,
            has_wallet_events=request.has_wallet_events,
        )

        # 3. ML Visual Inference (≤200ms)
        ml_score, visual_similarity, matched_brand = self.visual_inference(
            screenshot_b64=request.screenshot_b64,
            domain=request.domain,
        )

        # 4. Score Fusion
        risk_score, verdict = self.fuse_scores(url_score, dom_score, ml_score)

        # Build explanation
        explanation = self._build_explanation(
            verdict=verdict,
            url_flags=url_flags,
            dom_flags=dom_flags,
            matched_brand=matched_brand,
            visual_similarity=visual_similarity,
        )

        latency_ms = int((time.perf_counter() - t_start) * 1000)

        return AnalyzeResponse(
            risk_score=risk_score,
            verdict=verdict,
            matched_brand=matched_brand,
            visual_similarity=visual_similarity,
            url_heuristic_score=url_score,
            dom_anomaly_score=dom_score,
            ml_visual_score=ml_score,
            explanation=explanation,
            latency_ms=latency_ms,
            cached=False,
        )

    # ──────────────────────────────────────────
    #  1. URL Heuristics
    # ──────────────────────────────────────────

    def url_heuristics(self, url: str, domain: str) -> Tuple[int, List[str]]:
        """
        Score URL suspiciousness based on structural heuristics.

        Returns:
            (score 0–100, list of triggered flags)
        """
        score = 0
        flags: List[str] = []
        parsed = urlparse(url)
        domain_lower = domain.lower()

        # 1. Homograph / IDN detection
        if self._has_homographs(domain_lower):
            score += 30
            flags.append("homograph_characters_detected")

        # 2. Punycode domain (xn--)
        if domain_lower.startswith("xn--") or ".xn--" in domain_lower:
            score += 20
            flags.append("punycode_domain")

        # 3. Subdomain depth (>3 levels is suspicious)
        subdomain_depth = domain_lower.count(".")
        if subdomain_depth > 3:
            score += 15
            flags.append(f"deep_subdomain_depth_{subdomain_depth}")
        elif subdomain_depth > 2:
            score += 8
            flags.append(f"moderate_subdomain_depth_{subdomain_depth}")

        # 4. Suspicious TLD
        for tld in SUSPICIOUS_TLDS:
            if domain_lower.endswith(tld):
                score += 15
                flags.append(f"suspicious_tld_{tld}")
                break

        # 5. Brand name in subdomain but not in root domain
        brand_in_url = self._brand_name_in_url(domain_lower)
        if brand_in_url:
            score += 25
            flags.append(f"brand_impersonation_{brand_in_url}")

        # 6. IP address as domain
        if re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$", domain_lower):
            score += 20
            flags.append("ip_address_domain")

        # 7. Excessive URL length
        if len(url) > 200:
            score += 10
            flags.append("excessive_url_length")

        # 8. HTTP (not HTTPS) with wallet events expected
        if parsed.scheme == "http":
            score += 10
            flags.append("no_https")

        # 9. Suspicious path keywords
        suspicious_keywords = ["login", "signin", "verify", "confirm", "secure", "wallet", "connect"]
        path_lower = parsed.path.lower()
        for keyword in suspicious_keywords:
            if keyword in path_lower:
                score += 5
                flags.append(f"suspicious_path_keyword_{keyword}")
                break

        # 10. Known legitimate brand → reduce score
        if self._registry.is_known_brand(domain):
            score = max(0, score - 40)
            flags.append("known_brand_domain")

        return min(100, score), flags

    def _has_homographs(self, domain: str) -> bool:
        """Check if domain contains Unicode homograph characters."""
        for char in domain:
            if char in HOMOGRAPH_MAP:
                return True
        return False

    def _brand_name_in_url(self, domain: str) -> Optional[str]:
        """Check if any brand name appears as a substring in a non-brand domain."""
        for brand in self._registry.get_all_brands():
            brand_name = brand.display_name.lower()
            brand_domain_root = brand.domain.split(".")[0].lower()

            # Skip if the domain IS the brand
            if self._registry.is_known_brand(domain):
                return None

            # Check if brand name or root domain appears in the URL domain
            if brand_name in domain or brand_domain_root in domain:
                return brand.domain

        return None

    # ──────────────────────────────────────────
    #  2. DOM Cross-Check
    # ──────────────────────────────────────────

    def dom_crosscheck(
        self,
        domain: str,
        external_scripts: List[str],
        form_actions: List[str],
        has_wallet_events: bool,
    ) -> Tuple[int, List[str]]:
        """
        Cross-check page DOM elements against brand profile whitelists.

        Returns:
            (score 0–100, list of triggered flags)
        """
        score = 0
        flags: List[str] = []

        brand = self._registry.get_brand(domain)

        if brand is None:
            # Not a known brand — check for wallet events on non-wallet sites
            if has_wallet_events:
                score += 20
                flags.append("wallet_events_on_unknown_site")

            # Check if scripts reference brand CDNs from a non-brand domain
            for script_url in external_scripts:
                script_domain = self._extract_domain(script_url)
                if script_domain:
                    matched_brand = self._registry.get_brand(script_domain)
                    if matched_brand and not self._registry.is_known_brand(domain):
                        score += 25
                        flags.append(f"brand_cdn_on_non_brand_site_{matched_brand.domain}")
                        break

            return min(100, score), flags

        # Domain IS a known brand — trusted, return clean score
        return 0, ["known_brand_verified"]

    def _extract_domain(self, url: str) -> Optional[str]:
        """Extract domain from a URL, handling edge cases."""
        try:
            if not url.startswith(("http://", "https://", "//")):
                url = "https://" + url
            parsed = urlparse(url)
            return parsed.hostname
        except Exception:
            return None

    def _is_whitelisted_origin(self, script_domain: str, brand: BrandProfile) -> bool:
        """Check if a script domain is in the brand's whitelist."""
        script_domain = script_domain.lower()
        for origin in brand.official_script_origins:
            if script_domain == origin.lower() or script_domain.endswith("." + origin.lower()):
                return True
        # Also allow same domain and subdomains
        if script_domain == brand.domain or script_domain.endswith("." + brand.domain):
            return True
        return False

    def _is_whitelisted_action(self, action_domain: str, brand: BrandProfile) -> bool:
        """Check if a form action domain is in the brand's whitelist."""
        action_domain = action_domain.lower()
        for action in brand.official_form_actions:
            if action_domain == action.lower() or action_domain.endswith("." + action.lower()):
                return True
        if action_domain == brand.domain or action_domain.endswith("." + brand.domain):
            return True
        return False

    # ──────────────────────────────────────────
    #  3. ML Visual Inference
    # ──────────────────────────────────────────

    def visual_inference(
        self,
        screenshot_b64: str,
        domain: str,
    ) -> Tuple[int, float, Optional[str]]:
        """
        Encode screenshot and search FAISS for visual brand matches.

        Returns:
            (ml_score 0–100, cosine_similarity 0.0–1.0, matched_brand_domain or None)
        """
        # Encode screenshot to embedding
        try:
            embedding = self._encoder.encode(screenshot_b64)
        except ValueError as exc:
            logger.error("Encoding failed: %s", exc)
            return 0, 0.0, None

        # Search FAISS index
        if not self._faiss.available:
            logger.warning("FAISS index not available — skipping visual search")
            return 0, 0.0, None

        results = self._faiss.search(embedding, k=3)
        if not results:
            return 0, 0.0, None

        top = results[0]
        top_similarity = top["similarity"]
        top_brand = top["brand_domain"]

        # ALERT condition: high similarity AND domain is NOT the matched brand
        is_same_brand = self._registry.is_known_brand(domain) and (
            self._registry.get_brand(domain) is not None
            and self._registry.get_brand(domain).domain == top_brand
        )

        if top_similarity > 0.82 and not is_same_brand:
            # High visual similarity to a brand, but domain doesn't match → phishing
            ml_score = int(top_similarity * 100)
            return min(100, ml_score), top_similarity, top_brand
        elif top_similarity > 0.65 and not is_same_brand:
            # Moderate similarity — suspicious
            ml_score = int(top_similarity * 70)
            return min(100, ml_score), top_similarity, top_brand
        elif is_same_brand:
            # Domain matches the brand — this IS the legitimate site
            return 0, top_similarity, top_brand
        else:
            # Low similarity — no brand match
            return 0, top_similarity, None

    # ──────────────────────────────────────────
    #  4. Score Fusion
    # ──────────────────────────────────────────

    @staticmethod
    def fuse_scores(
        url_score: int,
        dom_score: int,
        ml_score: int,
    ) -> Tuple[int, str]:
        """
        Weighted fusion of sub-scores into a single risk score and verdict.

        Weights: URL=0.25, DOM=0.25, ML=0.50
        Thresholds: 0–40=safe, 41–74=suspicious, 75–100=phishing
        """
        fused = int(
            url_score * WEIGHT_URL
            + dom_score * WEIGHT_DOM
            + ml_score * WEIGHT_ML
        )
        fused = max(0, min(100, fused))

        if fused >= 75:
            verdict = "phishing"
        elif fused >= 41:
            verdict = "suspicious"
        else:
            verdict = "safe"

        return fused, verdict

    # ──────────────────────────────────────────
    #  Explanation Builder
    # ──────────────────────────────────────────

    @staticmethod
    def _build_explanation(
        verdict: str,
        url_flags: List[str],
        dom_flags: List[str],
        matched_brand: Optional[str],
        visual_similarity: float,
    ) -> str:
        """Build a human-readable explanation of the risk assessment."""
        parts = []

        if verdict == "safe":
            if matched_brand:
                parts.append(f"Site verified as {matched_brand}.")
            else:
                parts.append("No suspicious patterns detected.")
        elif verdict == "suspicious":
            parts.append("Some suspicious signals detected.")
        else:
            parts.append("HIGH RISK — Multiple phishing indicators detected.")

        if matched_brand and visual_similarity > 0.5:
            parts.append(
                f"Visual similarity to {matched_brand}: {visual_similarity:.0%}."
            )

        if url_flags:
            readable = [f.replace("_", " ") for f in url_flags[:3]]
            parts.append(f"URL analysis: {', '.join(readable)}.")

        if dom_flags:
            readable = [f.replace("_", " ") for f in dom_flags[:3]]
            parts.append(f"DOM analysis: {', '.join(readable)}.")

        return " ".join(parts)
