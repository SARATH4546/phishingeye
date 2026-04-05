"""
CryptoPhishEye — Brand UI Fingerprint Scraper.
Uses Playwright to capture screenshots of legitimate brand websites
for building the FAISS visual similarity index.
"""

import asyncio
import logging
import random
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger("cpe.scraper")

# Randomized viewports for diversity
VIEWPORTS = [
    {"width": 1920, "height": 1080},
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
    {"width": 1280, "height": 720},
    {"width": 1536, "height": 864},
]

# Extra paths to capture per brand (beyond homepage)
BRAND_PATHS = {
    "binance.com": ["/en", "/en/trade/BTC_USDT", "/en/login", "/en/register"],
    "coinbase.com": ["/", "/signin", "/signup", "/price/bitcoin"],
    "metamask.io": ["/", "/download", "/portfolio"],
    "uniswap.org": ["/", "/swap", "/pool"],
    "opensea.io": ["/", "/login", "/explore"],
    "kraken.com": ["/", "/sign-in", "/sign-up"],
    "okx.com": ["/", "/trade-spot/btc-usdt", "/account/login"],
    "bybit.com": ["/", "/login", "/register"],
    "trustwallet.com": ["/", "/download", "/browser-extension"],
    "phantom.app": ["/", "/download", "/ul/v1/connect"],
}


async def scrape_brand(
    domain: str,
    output_dir: str,
    num_screenshots: int = 5,
    headless: bool = True,
) -> List[str]:
    """
    Capture multiple screenshots of a brand website for FAISS indexing.

    Args:
        domain: Brand domain (e.g. 'binance.com')
        output_dir: Directory to save screenshots
        num_screenshots: Number of screenshots to capture
        headless: Run browser in headless mode

    Returns:
        List of paths to saved screenshot files
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.error("Playwright not installed. Run: pip install playwright && playwright install")
        return []

    output_path = Path(output_dir) / domain
    output_path.mkdir(parents=True, exist_ok=True)

    saved_paths: List[str] = []
    paths = BRAND_PATHS.get(domain, ["/"])

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)

        for i in range(num_screenshots):
            viewport = random.choice(VIEWPORTS)
            context = await browser.new_context(
                viewport=viewport,
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            )
            page = await context.new_page()

            url_path = paths[i % len(paths)] if paths else "/"
            url = f"https://{domain}{url_path}"

            try:
                await page.goto(url, wait_until="networkidle", timeout=30000)
                await page.wait_for_timeout(2000)  # Let dynamic content render

                # Dismiss cookie banners / modals
                for selector in [
                    "button:has-text('Accept')",
                    "button:has-text('Got it')",
                    "button:has-text('Close')",
                    "[class*='cookie'] button",
                ]:
                    try:
                        btn = page.locator(selector).first
                        if await btn.is_visible(timeout=1000):
                            await btn.click()
                            await page.wait_for_timeout(500)
                    except Exception:
                        pass

                # Capture screenshot
                filename = f"{domain}_{i}_{viewport['width']}x{viewport['height']}.png"
                filepath = output_path / filename
                await page.screenshot(path=str(filepath), full_page=False)

                saved_paths.append(str(filepath))
                logger.info("Captured: %s (%dx%d)", url, viewport["width"], viewport["height"])

            except Exception as exc:
                logger.warning("Failed to capture %s: %s", url, exc)
            finally:
                await context.close()

        await browser.close()

    logger.info("Scraped %d screenshots for %s", len(saved_paths), domain)
    return saved_paths


async def scrape_all_brands(
    brands: List[str],
    output_dir: str = "data/brand_screenshots",
    num_screenshots: int = 5,
    headless: bool = True,
) -> dict:
    """
    Scrape screenshots for all brands sequentially.

    Args:
        brands: List of brand domains
        output_dir: Root directory for screenshots
        num_screenshots: Screenshots per brand
        headless: Headless mode

    Returns:
        Dict mapping brand domain → list of screenshot paths
    """
    results = {}
    for brand in brands:
        logger.info("Scraping brand %d/%d: %s", brands.index(brand) + 1, len(brands), brand)
        paths = await scrape_brand(brand, output_dir, num_screenshots, headless)
        results[brand] = paths

    total = sum(len(v) for v in results.values())
    logger.info("Total screenshots captured: %d across %d brands", total, len(brands))
    return results


if __name__ == "__main__":
    """Run standalone to capture brand screenshots."""
    from backend.brand_db.registry import SEED_BRANDS

    brand_domains = [b.domain for b in SEED_BRANDS]

    asyncio.run(
        scrape_all_brands(
            brands=brand_domains,
            output_dir="data/brand_screenshots",
            num_screenshots=5,
            headless=True,
        )
    )
