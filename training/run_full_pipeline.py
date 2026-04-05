"""
CryptoPhishEye — Complete Data Collection & Training Pipeline
Runs everything end-to-end:
  1. Scrape brand screenshots (legitimate samples)
  2. Generate synthetic phishing variants
  3. Train ResNet50 encoder
  4. Build FAISS index
  5. Verify with test search

Usage: python training/run_full_pipeline.py
"""

import asyncio
import base64
import io
import json
import logging
import os
import random
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

# Add project root
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("pipeline")

DATA_DIR = Path("data/brand_screenshots")
PHISHING_DIR = Path("data/brand_screenshots/phishing")
MODELS_DIR = Path("models")


# ═══════════════════════════════════════════════
#  STEP 1: Scrape brand screenshots
# ═══════════════════════════════════════════════

async def step1_scrape_brands():
    """Capture screenshots from 10 legitimate brand websites."""
    logger.info("=" * 60)
    logger.info("STEP 1: Scraping brand screenshots")
    logger.info("=" * 60)

    from playwright.async_api import async_playwright

    brands = {
        "binance.com": ["https://www.binance.com/en"],
        "coinbase.com": ["https://www.coinbase.com"],
        "metamask.io": ["https://metamask.io"],
        "uniswap.org": ["https://app.uniswap.org"],
        "opensea.io": ["https://opensea.io"],
        "kraken.com": ["https://www.kraken.com"],
        "okx.com": ["https://www.okx.com"],
        "bybit.com": ["https://www.bybit.com"],
        "trustwallet.com": ["https://trustwallet.com"],
        "phantom.app": ["https://phantom.app"],
    }

    viewports = [
        {"width": 1920, "height": 1080},
        {"width": 1440, "height": 900},
        {"width": 1366, "height": 768},
        {"width": 1280, "height": 720},
        {"width": 1536, "height": 864},
    ]

    total_captured = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        for brand, urls in brands.items():
            brand_dir = DATA_DIR / brand
            brand_dir.mkdir(parents=True, exist_ok=True)

            # Skip if already have enough screenshots
            existing = list(brand_dir.glob("*.png"))
            if len(existing) >= 5:
                logger.info("  [SKIP] %s — already has %d screenshots", brand, len(existing))
                total_captured += len(existing)
                continue

            logger.info("  [SCRAPE] %s ...", brand)

            for i in range(5):
                vp = viewports[i % len(viewports)]
                url = urls[i % len(urls)]

                try:
                    context = await browser.new_context(
                        viewport=vp,
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
                    )
                    page = await context.new_page()
                    await page.goto(url, wait_until="domcontentloaded", timeout=20000)
                    await page.wait_for_timeout(3000)

                    # Try dismissing cookie banners
                    for sel in ["button:has-text('Accept')", "button:has-text('Got it')", "button:has-text('Close')"]:
                        try:
                            btn = page.locator(sel).first
                            if await btn.is_visible(timeout=500):
                                await btn.click()
                                await page.wait_for_timeout(300)
                        except:
                            pass

                    filename = f"{brand}_{i}_{vp['width']}x{vp['height']}.png"
                    await page.screenshot(path=str(brand_dir / filename))
                    total_captured += 1
                    logger.info("    ✓ %s", filename)
                except Exception as e:
                    logger.warning("    ✗ Failed %s: %s", url, str(e)[:80])
                finally:
                    await context.close()

        await browser.close()

    logger.info("  Total screenshots captured: %d", total_captured)
    return total_captured


# ═══════════════════════════════════════════════
#  STEP 1b: Generate fallback screenshots if scraping fails
# ═══════════════════════════════════════════════

def step1b_generate_fallback_screenshots():
    """Generate synthetic brand screenshots if scraping failed for any brand."""
    logger.info("Checking for brands with missing screenshots...")

    brand_colors = {
        "binance.com": [(24, 26, 32), (240, 185, 11)],
        "coinbase.com": [(5, 15, 44), (0, 82, 255)],
        "metamask.io": [(22, 22, 22), (245, 133, 36)],
        "uniswap.org": [(13, 17, 28), (255, 0, 122)],
        "opensea.io": [(4, 17, 29), (32, 129, 226)],
        "kraken.com": [(18, 0, 51), (113, 88, 226)],
        "okx.com": [(18, 18, 18), (0, 180, 100)],
        "bybit.com": [(22, 22, 30), (246, 165, 59)],
        "trustwallet.com": [(14, 30, 60), (51, 117, 255)],
        "phantom.app": [(20, 18, 35), (171, 159, 255)],
    }

    generated = 0
    for brand, (bg_color, accent) in brand_colors.items():
        brand_dir = DATA_DIR / brand
        brand_dir.mkdir(parents=True, exist_ok=True)

        existing = list(brand_dir.glob("*.png"))
        if len(existing) >= 5:
            continue

        logger.info("  [GEN] Generating synthetic screenshots for %s (%d existing)", brand, len(existing))

        for i in range(5 - len(existing)):
            img = _create_synthetic_brand_screenshot(brand, bg_color, accent, i)
            filename = f"{brand}_synth_{i}_{random.choice([1920,1440,1366])}x{random.choice([1080,900,768])}.png"
            img.save(brand_dir / filename)
            generated += 1

    logger.info("  Generated %d fallback screenshots", generated)
    return generated


def _create_synthetic_brand_screenshot(brand: str, bg_color: tuple, accent: tuple, variant: int) -> Image.Image:
    """Create a realistic-looking synthetic brand page screenshot."""
    width, height = 1920, 1080
    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    # Navigation bar
    nav_color = tuple(min(c + 15, 255) for c in bg_color)
    draw.rectangle([(0, 0), (width, 64)], fill=nav_color)

    # Brand name in nav
    name = brand.split(".")[0].upper()
    try:
        font = ImageFont.truetype("arial.ttf", 24)
        small_font = ImageFont.truetype("arial.ttf", 14)
        hero_font = ImageFont.truetype("arial.ttf", 48)
    except:
        font = ImageFont.load_default()
        small_font = font
        hero_font = font

    draw.text((30, 18), name, fill=accent, font=font)

    # Nav links
    nav_items = ["Trade", "Markets", "Earn", "NFT", "More"]
    for j, item in enumerate(nav_items):
        draw.text((200 + j * 100, 22), item, fill=(180, 180, 200), font=small_font)

    # Login/Signup buttons
    draw.rounded_rectangle([(width - 250, 14), (width - 160, 50)], radius=6, fill=accent)
    draw.text((width - 240, 22), "Log In", fill=bg_color, font=small_font)
    draw.rounded_rectangle([(width - 140, 14), (width - 30, 50)], radius=6, outline=accent)
    draw.text((width - 130, 22), "Sign Up", fill=accent, font=small_font)

    # Hero section variations
    hero_texts = [
        f"Buy & Sell Crypto on {name}",
        f"Welcome to {name}",
        f"Trade Smarter with {name}",
        f"{name} - The World's Exchange",
        f"Connect Your Wallet to {name}",
    ]
    hero_text = hero_texts[variant % len(hero_texts)]
    draw.text((width // 2 - 300, 200), hero_text, fill=(255, 255, 255), font=hero_font)
    draw.text((width // 2 - 200, 280), "Start trading today with the most trusted platform", fill=(140, 140, 160), font=small_font)

    # CTA button
    draw.rounded_rectangle([(width // 2 - 100, 330), (width // 2 + 100, 370)], radius=8, fill=accent)
    draw.text((width // 2 - 60, 342), "Get Started", fill=bg_color, font=small_font)

    # Market ticker area
    y = 450
    draw.rectangle([(0, y), (width, y + 200)], fill=tuple(min(c + 8, 255) for c in bg_color))
    coins = ["BTC", "ETH", "BNB", "SOL", "XRP", "ADA", "DOGE"]
    for k, coin in enumerate(coins):
        cx = 100 + k * 250
        draw.text((cx, y + 30), coin, fill=(220, 220, 240), font=font)
        price = f"${random.randint(1, 65000):,}.{random.randint(10,99)}"
        draw.text((cx, y + 60), price, fill=(180, 180, 200), font=small_font)
        change = f"+{random.uniform(0.5, 8.0):.2f}%"
        draw.text((cx, y + 85), change, fill=(0, 200, 100), font=small_font)

    # Footer
    draw.rectangle([(0, height - 80), (width, height)], fill=nav_color)
    draw.text((30, height - 50), f"© 2025 {name}. All rights reserved.", fill=(100, 100, 120), font=small_font)

    # Add some noise for realism
    img = img.filter(ImageFilter.GaussianBlur(radius=0.3))

    return img


# ═══════════════════════════════════════════════
#  STEP 2: Generate phishing variants
# ═══════════════════════════════════════════════

def step2_generate_phishing_samples():
    """Create phishing variants by modifying legitimate brand screenshots."""
    logger.info("=" * 60)
    logger.info("STEP 2: Generating phishing variants")
    logger.info("=" * 60)

    PHISHING_DIR.mkdir(parents=True, exist_ok=True)

    existing_phishing = list(PHISHING_DIR.glob("*.png"))
    if len(existing_phishing) >= 30:
        logger.info("  [SKIP] Already have %d phishing samples", len(existing_phishing))
        return len(existing_phishing)

    transforms_applied = [
        "color_shift",
        "quality_degrade",
        "slight_resize",
        "add_overlay_text",
        "brightness_change",
        "add_fake_elements",
    ]

    count = 0
    for brand_dir in sorted(DATA_DIR.iterdir()):
        if brand_dir.name == "phishing" or not brand_dir.is_dir():
            continue

        screenshots = list(brand_dir.glob("*.png"))
        if not screenshots:
            continue

        brand = brand_dir.name
        logger.info("  Creating phishing variants for %s (%d sources)", brand, len(screenshots))

        for img_path in screenshots[:3]:  # Use up to 3 screenshots per brand
            try:
                original = Image.open(img_path).convert("RGB")

                for t_name in random.sample(transforms_applied, min(3, len(transforms_applied))):
                    phish_img = _apply_phishing_transform(original.copy(), t_name, brand)
                    filename = f"phish_{brand}_{count}_{t_name}.png"
                    phish_img.save(PHISHING_DIR / filename)
                    count += 1
            except Exception as e:
                logger.warning("    Failed to process %s: %s", img_path.name, e)

    logger.info("  Generated %d phishing samples", count)
    return count


def _apply_phishing_transform(img: Image.Image, transform_name: str, brand: str) -> Image.Image:
    """Apply a phishing-style transformation to a legitimate screenshot."""
    draw = ImageDraw.Draw(img)
    w, h = img.size

    if transform_name == "color_shift":
        # Shift colors slightly — phishing sites often have slightly off colors
        r, g, b = img.split()
        r = r.point(lambda x: min(255, x + random.randint(-15, 15)))
        g = g.point(lambda x: min(255, x + random.randint(-15, 15)))
        img = Image.merge("RGB", (r, g, b))

    elif transform_name == "quality_degrade":
        # Lower quality — phishing sites often have compressed/blurry assets
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=random.randint(30, 55))
        buf.seek(0)
        img = Image.open(buf).convert("RGB")

    elif transform_name == "slight_resize":
        # Slightly wrong dimensions — bad cloning
        new_w = int(w * random.uniform(0.9, 1.1))
        new_h = int(h * random.uniform(0.9, 1.1))
        img = img.resize((new_w, new_h), Image.LANCZOS).resize((w, h), Image.LANCZOS)

    elif transform_name == "add_overlay_text":
        # Add suspicious overlay text phishing sites commonly use
        try:
            font = ImageFont.truetype("arial.ttf", 20)
        except:
            font = ImageFont.load_default()
        texts = [
            "VERIFY YOUR WALLET NOW",
            "CLAIM FREE AIRDROP",
            "URGENT: Confirm Identity",
            "LIMITED TIME OFFER",
            "Connect Wallet to Claim",
        ]
        text = random.choice(texts)
        draw.rectangle([(w//4, h//3), (3*w//4, h//3 + 50)], fill=(200, 30, 30))
        draw.text((w//4 + 20, h//3 + 12), text, fill=(255, 255, 255), font=font)

    elif transform_name == "brightness_change":
        enhancer = ImageEnhance.Brightness(img)
        img = enhancer.enhance(random.uniform(0.7, 1.3))

    elif transform_name == "add_fake_elements":
        # Add fake popup / modal
        modal_x, modal_y = w // 4, h // 4
        modal_w, modal_h = w // 2, h // 3
        draw.rectangle(
            [(modal_x, modal_y), (modal_x + modal_w, modal_y + modal_h)],
            fill=(30, 30, 50),
            outline=(100, 100, 200),
            width=2,
        )
        try:
            font = ImageFont.truetype("arial.ttf", 18)
        except:
            font = ImageFont.load_default()
        draw.text((modal_x + 30, modal_y + 30), "Connect Your Wallet", fill=(255, 255, 255), font=font)
        draw.text((modal_x + 30, modal_y + 70), "Enter your seed phrase below:", fill=(180, 180, 200), font=font)
        draw.rectangle(
            [(modal_x + 30, modal_y + 110), (modal_x + modal_w - 30, modal_y + 150)],
            fill=(50, 50, 70),
            outline=(80, 80, 120),
        )
        draw.rounded_rectangle(
            [(modal_x + modal_w//2 - 60, modal_y + modal_h - 60), (modal_x + modal_w//2 + 60, modal_y + modal_h - 25)],
            radius=6,
            fill=(200, 50, 50),
        )
        draw.text((modal_x + modal_w//2 - 35, modal_y + modal_h - 52), "SUBMIT", fill=(255, 255, 255), font=font)

    return img


# ═══════════════════════════════════════════════
#  STEP 3: Resize all images to 224x224
# ═══════════════════════════════════════════════

def step3_resize_dataset():
    """Resize all screenshots to 224×224 for training."""
    logger.info("=" * 60)
    logger.info("STEP 3: Resizing all images to 224×224")
    logger.info("=" * 60)

    count = 0
    for brand_dir in DATA_DIR.iterdir():
        if not brand_dir.is_dir():
            continue
        for img_path in brand_dir.glob("*.png"):
            try:
                img = Image.open(img_path).convert("RGB")
                if img.size != (224, 224):
                    img = img.resize((224, 224), Image.LANCZOS)
                    img.save(img_path)
                    count += 1
            except Exception as e:
                logger.warning("  Failed to resize %s: %s", img_path.name, e)

    logger.info("  Resized %d images", count)


# ═══════════════════════════════════════════════
#  STEP 4: Train ResNet50
# ═══════════════════════════════════════════════

def step4_train_model():
    """Train ResNet50 with triplet loss + cross-entropy."""
    logger.info("=" * 60)
    logger.info("STEP 4: Training ResNet50 encoder")
    logger.info("=" * 60)

    import torch
    import torch.nn as nn
    from torch.optim import AdamW
    from torch.optim.lr_scheduler import CosineAnnealingLR
    from torch.utils.data import DataLoader

    from backend.ml.encoder import PhishingResNet
    from training.dataset import PhishingDataset, TripletPhishingDataset, get_train_transforms, get_val_transforms

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    logger.info("  Device: %s", device)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    # Dataset
    train_dataset = TripletPhishingDataset(
        data_dir=str(DATA_DIR),
        transform=get_train_transforms(),
        split="train",
    )
    val_dataset = PhishingDataset(
        data_dir=str(DATA_DIR),
        transform=get_val_transforms(),
        split="val",
    )

    num_classes = train_dataset.num_classes
    logger.info("  Classes: %d | Train: %d | Val: %d", num_classes, len(train_dataset), len(val_dataset))
    logger.info("  Class names: %s", train_dataset.classes)

    if len(train_dataset) < 5:
        logger.error("  Not enough training data! Need at least 5 samples.")
        return False

    train_loader = DataLoader(train_dataset, batch_size=min(8, len(train_dataset)), shuffle=True, num_workers=0, drop_last=True)
    val_loader = DataLoader(val_dataset, batch_size=min(8, len(val_dataset)), shuffle=False, num_workers=0)

    # Model
    model = PhishingResNet(embedding_dim=512, num_classes=num_classes).to(device)
    logger.info("  Model params: %.2fM", sum(p.numel() for p in model.parameters()) / 1e6)

    # Loss + Optimizer
    triplet_loss = nn.TripletMarginLoss(margin=0.3, p=2)
    ce_loss = nn.CrossEntropyLoss()
    optimizer = AdamW(model.parameters(), lr=1e-4, weight_decay=1e-5)

    EPOCHS = 10  # Fewer epochs for CPU training
    scheduler = CosineAnnealingLR(optimizer, T_max=EPOCHS, eta_min=1e-6)

    best_loss = float("inf")

    for epoch in range(1, EPOCHS + 1):
        model.train()
        epoch_loss = 0
        n_batches = 0

        for anchor, positive, negative, labels in train_loader:
            anchor, positive, negative = anchor.to(device), positive.to(device), negative.to(device)
            labels = labels.to(device)

            optimizer.zero_grad()

            out_a = model(anchor)
            out_p = model(positive)
            out_n = model(negative)

            t_loss = triplet_loss(out_a["embedding"], out_p["embedding"], out_n["embedding"])

            if "logits" in out_a:
                c_loss = ce_loss(out_a["logits"], labels)
                loss = t_loss + 0.5 * c_loss
            else:
                loss = t_loss

            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()

            epoch_loss += loss.item()
            n_batches += 1

        avg_loss = epoch_loss / max(n_batches, 1)
        scheduler.step()

        logger.info("  Epoch %02d/%02d | Loss: %.4f | LR: %.6f", epoch, EPOCHS, avg_loss, scheduler.get_last_lr()[0])

        # Save best
        if avg_loss < best_loss:
            best_loss = avg_loss
            torch.save({
                "epoch": epoch,
                "model_state_dict": model.state_dict(),
                "num_classes": num_classes,
                "classes": train_dataset.classes,
            }, MODELS_DIR / "resnet50_phishing.pt")

    logger.info("  Training complete! Best loss: %.4f", best_loss)
    logger.info("  Checkpoint saved: models/resnet50_phishing.pt")
    return True


# ═══════════════════════════════════════════════
#  STEP 5: Build FAISS index
# ═══════════════════════════════════════════════

def step5_build_faiss_index():
    """Build FAISS index from brand embeddings."""
    logger.info("=" * 60)
    logger.info("STEP 5: Building FAISS index")
    logger.info("=" * 60)

    from backend.ml.encoder import PhishingEncoder
    from backend.ml.similarity import FAISSIndex

    checkpoint = str(MODELS_DIR / "resnet50_phishing.pt")
    if not Path(checkpoint).exists():
        logger.error("  No checkpoint found! Run training first.")
        return False

    encoder = PhishingEncoder(checkpoint_path=checkpoint, device="cpu")

    all_embeddings = []
    id_to_brand = {}
    idx = 0

    for brand_dir in sorted(DATA_DIR.iterdir()):
        if not brand_dir.is_dir() or brand_dir.name == "phishing":
            continue

        brand = brand_dir.name
        images = list(brand_dir.glob("*.png"))
        logger.info("  Encoding %s (%d images)", brand, len(images))

        for img_path in images:
            try:
                img = Image.open(img_path).convert("RGB")
                emb = encoder.encode_pil(img)
                all_embeddings.append(emb)
                id_to_brand[idx] = brand
                idx += 1
            except Exception as e:
                logger.warning("    Failed: %s — %s", img_path.name, e)

    if not all_embeddings:
        logger.error("  No embeddings generated!")
        return False

    embeddings = np.stack(all_embeddings).astype(np.float32)
    logger.info("  Total embeddings: %d (shape: %s)", len(all_embeddings), embeddings.shape)

    output = str(MODELS_DIR / "brand_index.faiss")
    FAISSIndex.build_index(embeddings, id_to_brand, output)

    # Verify
    index = FAISSIndex()
    index.load_index(output)
    logger.info("  Index verified: %d vectors", index.total_vectors)

    # Quick test search
    results = index.search(embeddings[0], k=3)
    logger.info("  Test search (first vector):")
    for r in results:
        logger.info("    → %s (similarity: %.4f)", r["brand_domain"], r["similarity"])

    return True


# ═══════════════════════════════════════════════
#  STEP 6: Full end-to-end test
# ═══════════════════════════════════════════════

def step6_test_everything():
    """Run an end-to-end test with the trained model."""
    logger.info("=" * 60)
    logger.info("STEP 6: End-to-end verification")
    logger.info("=" * 60)

    from backend.ml.encoder import PhishingEncoder
    from backend.ml.similarity import FAISSIndex

    checkpoint = str(MODELS_DIR / "resnet50_phishing.pt")
    index_path = str(MODELS_DIR / "brand_index.faiss")

    encoder = PhishingEncoder(checkpoint_path=checkpoint, device="cpu")
    faiss_index = FAISSIndex()
    faiss_index.load_index(index_path)

    # Test with a brand screenshot
    logger.info("  Test 1: Brand screenshot → should match itself")
    brand_dirs = [d for d in DATA_DIR.iterdir() if d.is_dir() and d.name != "phishing"]
    if brand_dirs:
        test_brand = brand_dirs[0]
        test_img_path = list(test_brand.glob("*.png"))[0]
        test_img = Image.open(test_img_path).convert("RGB")
        emb = encoder.encode_pil(test_img)
        results = faiss_index.search(emb, k=3)
        logger.info("    Source: %s", test_brand.name)
        for r in results:
            logger.info("    → Match: %s (sim: %.4f)", r["brand_domain"], r["similarity"])

    # Test with a phishing screenshot
    logger.info("  Test 2: Phishing screenshot → should match source brand")
    phishing_imgs = list(PHISHING_DIR.glob("*.png"))
    if phishing_imgs:
        test_phish = random.choice(phishing_imgs)
        test_img = Image.open(test_phish).convert("RGB")
        emb = encoder.encode_pil(test_img)
        results = faiss_index.search(emb, k=3)
        logger.info("    Source: %s", test_phish.name)
        for r in results:
            logger.info("    → Match: %s (sim: %.4f)", r["brand_domain"], r["similarity"])

    logger.info("")
    logger.info("=" * 60)
    logger.info("PIPELINE COMPLETE!")
    logger.info("=" * 60)
    logger.info("  Checkpoint: models/resnet50_phishing.pt")
    logger.info("  FAISS index: models/brand_index.faiss")
    logger.info("")
    logger.info("  Next: Restart the API server with these env vars:")
    logger.info("    MODEL_CHECKPOINT_PATH=./models/resnet50_phishing.pt")
    logger.info("    FAISS_INDEX_PATH=./models/brand_index.faiss")


# ═══════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════

async def main():
    start = time.time()
    logger.info("CryptoPhishEye — Full Training Pipeline")
    logger.info("=" * 60)

    # Step 1: Scrape brands
    try:
        await step1_scrape_brands()
    except Exception as e:
        logger.warning("Scraping had issues: %s", e)

    # Step 1b: Fill gaps with synthetic screenshots
    step1b_generate_fallback_screenshots()

    # Step 2: Generate phishing variants
    step2_generate_phishing_samples()

    # Step 3: Resize everything
    step3_resize_dataset()

    # Step 4: Train
    success = step4_train_model()
    if not success:
        logger.error("Training failed — aborting")
        return

    # Step 5: Build index
    success = step5_build_faiss_index()
    if not success:
        logger.error("Index build failed — aborting")
        return

    # Step 6: Verify
    step6_test_everything()

    elapsed = time.time() - start
    logger.info("Total time: %.1f minutes", elapsed / 60)


if __name__ == "__main__":
    asyncio.run(main())
