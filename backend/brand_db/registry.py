"""
CryptoPhishEye — Brand Registry.
Manages brand profiles for DOM cross-checking and FAISS identity mapping.
Backed by PostgreSQL with an in-memory cache for fast lookups.
"""

import logging
from typing import Dict, List, Optional

from backend.models.schemas import BrandProfile

logger = logging.getLogger("cpe.brand_registry")

# ──────────────────────────────────────────────
#  MVP Seed Data — 10 brands
# ──────────────────────────────────────────────

SEED_BRANDS: List[BrandProfile] = [
    BrandProfile(
        domain="binance.com",
        display_name="Binance",
        category="exchange",
        official_script_origins=[
            "bin.bnbstatic.com",
            "static.binance.com",
            "cdn.binance.com",
        ],
        official_form_actions=["accounts.binance.com", "www.binance.com"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="coinbase.com",
        display_name="Coinbase",
        category="exchange",
        official_script_origins=[
            "static-assets.coinbase.com",
            "assets.coinbase.com",
            "cdn.coinbase.com",
        ],
        official_form_actions=["login.coinbase.com", "www.coinbase.com"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="metamask.io",
        display_name="MetaMask",
        category="wallet",
        official_script_origins=[
            "cdn.metamask.io",
            "portfolio.metamask.io",
        ],
        official_form_actions=["metamask.io", "portfolio.metamask.io"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="uniswap.org",
        display_name="Uniswap",
        category="dex",
        official_script_origins=[
            "app.uniswap.org",
            "cdn.uniswap.org",
        ],
        official_form_actions=["app.uniswap.org"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="opensea.io",
        display_name="OpenSea",
        category="exchange",
        official_script_origins=[
            "static.opensea.io",
            "cdn.opensea.io",
        ],
        official_form_actions=["opensea.io", "api.opensea.io"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="kraken.com",
        display_name="Kraken",
        category="exchange",
        official_script_origins=[
            "assets-cms.kraken.com",
            "static.kraken.com",
        ],
        official_form_actions=["www.kraken.com", "api.kraken.com"],
        wallet_events_expected=False,
    ),
    BrandProfile(
        domain="okx.com",
        display_name="OKX",
        category="exchange",
        official_script_origins=[
            "static.okx.com",
            "cdn.okx.com",
        ],
        official_form_actions=["www.okx.com", "okx.com"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="bybit.com",
        display_name="Bybit",
        category="exchange",
        official_script_origins=[
            "s1.bybit.com",
            "assets.bybit.com",
        ],
        official_form_actions=["www.bybit.com", "api2.bybit.com"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="trustwallet.com",
        display_name="Trust Wallet",
        category="wallet",
        official_script_origins=[
            "cdn.trustwallet.com",
            "assets.trustwallet.com",
        ],
        official_form_actions=["trustwallet.com"],
        wallet_events_expected=True,
    ),
    BrandProfile(
        domain="phantom.app",
        display_name="Phantom",
        category="wallet",
        official_script_origins=[
            "cdn.phantom.app",
            "static.phantom.app",
        ],
        official_form_actions=["phantom.app"],
        wallet_events_expected=True,
    ),
]


class BrandRegistry:
    """
    In-memory brand profile store with PostgreSQL persistence.
    For Phase 1 MVP, operates in memory-only mode with seed data.
    PostgreSQL integration will be added when Docker stack is live.
    """

    def __init__(self) -> None:
        self._brands: Dict[str, BrandProfile] = {}
        self._loaded = False

    async def initialize(self, database_url: Optional[str] = None) -> None:
        """
        Load brands from database or seed data.
        Phase 1: in-memory seed only. Phase 2: PostgreSQL.
        """
        if database_url:
            await self._load_from_db(database_url)
        else:
            self._load_seed_data()
        self._loaded = True
        logger.info("Brand registry initialized with %d brands", len(self._brands))

    def _load_seed_data(self) -> None:
        """Load MVP seed data into memory."""
        for brand in SEED_BRANDS:
            self._brands[brand.domain.lower()] = brand
        logger.info("Loaded %d seed brands", len(SEED_BRANDS))

    async def _load_from_db(self, database_url: str) -> None:
        """
        Load brands from PostgreSQL.
        Falls back to seed data if DB is unavailable.
        """
        try:
            import asyncpg

            conn = await asyncpg.connect(database_url, timeout=5.0)
            rows = await conn.fetch("SELECT * FROM brands ORDER BY domain")
            await conn.close()

            for row in rows:
                brand = BrandProfile(
                    id=str(row["id"]),
                    domain=row["domain"],
                    display_name=row["display_name"],
                    category=row["category"],
                    official_script_origins=row["official_script_origins"] or [],
                    official_form_actions=row["official_form_actions"] or [],
                    wallet_events_expected=row["wallet_events_expected"],
                    faiss_index_ids=row["faiss_index_ids"] or [],
                    last_scraped=row["last_scraped"],
                    created_at=row["created_at"],
                )
                self._brands[brand.domain.lower()] = brand

            if not self._brands:
                logger.warning("DB returned 0 brands — falling back to seed data")
                self._load_seed_data()
            else:
                logger.info("Loaded %d brands from database", len(self._brands))

        except Exception as exc:
            logger.warning("DB load failed: %s — using seed data", exc)
            self._load_seed_data()

    def get_brand(self, domain: str) -> Optional[BrandProfile]:
        """
        Look up a brand by domain.
        Handles subdomain matching: e.g. 'app.uniswap.org' matches 'uniswap.org'.
        """
        domain = domain.lower().strip()

        # Exact match first
        if domain in self._brands:
            return self._brands[domain]

        # Subdomain match: try stripping subdomains
        parts = domain.split(".")
        for i in range(1, len(parts) - 1):
            parent = ".".join(parts[i:])
            if parent in self._brands:
                return self._brands[parent]

        return None

    def get_all_brands(self) -> List[BrandProfile]:
        """Return all registered brand profiles."""
        return list(self._brands.values())

    def get_all_domains(self) -> List[str]:
        """Return all registered brand domains."""
        return list(self._brands.keys())

    def is_known_brand(self, domain: str) -> bool:
        """Check if a domain belongs to a known brand."""
        return self.get_brand(domain) is not None

    @property
    def brand_count(self) -> int:
        return len(self._brands)
