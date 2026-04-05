"""
CryptoPhishEye — Build FAISS Index.
Encodes all brand screenshots into embeddings and builds an IVF-PQ index.

Usage:
    python -m training.build_faiss_index \
        --data_dir data/brand_screenshots \
        --checkpoint models/resnet50_phishing.pt \
        --output models/brand_index.faiss
"""

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.ml.encoder import PhishingEncoder
from backend.ml.similarity import FAISSIndex

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-15s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("cpe.build_index")


def parse_args():
    parser = argparse.ArgumentParser(description="Build FAISS brand index")
    parser.add_argument("--data_dir", type=str, required=True, help="Brand screenshots directory")
    parser.add_argument("--checkpoint", type=str, default="", help="ResNet50 checkpoint path")
    parser.add_argument("--output", type=str, default="models/brand_index.faiss", help="Output index path")
    parser.add_argument("--device", type=str, default="cpu", help="Inference device")
    return parser.parse_args()


def collect_brand_images(data_dir: str) -> dict:
    """
    Scan data directory for brand screenshots.

    Expected structure:
        data_dir/
            binance.com/
                binance.com_0_1920x1080.png
                ...
            coinbase.com/
                ...

    Returns:
        Dict[brand_domain, List[image_paths]]
    """
    data_path = Path(data_dir)
    brand_images = {}

    if not data_path.exists():
        logger.error("Data directory does not exist: %s", data_dir)
        return brand_images

    for brand_dir in sorted(data_path.iterdir()):
        if not brand_dir.is_dir() or brand_dir.name.startswith("."):
            continue

        brand_domain = brand_dir.name
        images = []

        for img_file in sorted(brand_dir.iterdir()):
            if img_file.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                images.append(str(img_file))

        if images:
            brand_images[brand_domain] = images
            logger.info("  %s: %d images", brand_domain, len(images))

    logger.info("Total: %d brands, %d images",
                len(brand_images),
                sum(len(v) for v in brand_images.values()))

    return brand_images


def main():
    args = parse_args()

    # 1. Collect images
    logger.info("Scanning for brand screenshots in %s", args.data_dir)
    brand_images = collect_brand_images(args.data_dir)

    if not brand_images:
        logger.error("No brand images found. Run the scraper first:")
        logger.error("  python -m backend.brand_db.scraper")
        sys.exit(1)

    # 2. Initialize encoder
    logger.info("Loading encoder (checkpoint: %s)", args.checkpoint or "pretrained")
    encoder = PhishingEncoder(
        checkpoint_path=args.checkpoint or None,
        device=args.device,
    )

    # 3. Encode all images
    logger.info("Encoding brand screenshots...")
    all_embeddings = []
    id_to_brand = {}
    current_id = 0

    for brand_domain, image_paths in brand_images.items():
        for img_path in image_paths:
            try:
                image = Image.open(img_path).convert("RGB")
                embedding = encoder.encode_pil(image)
                all_embeddings.append(embedding)
                id_to_brand[current_id] = brand_domain
                current_id += 1
            except Exception as exc:
                logger.warning("Failed to encode %s: %s", img_path, exc)

    if not all_embeddings:
        logger.error("No embeddings generated!")
        sys.exit(1)

    embeddings = np.stack(all_embeddings, axis=0).astype(np.float32)
    logger.info("Encoded %d images → embeddings shape: %s", len(all_embeddings), embeddings.shape)

    # 4. Build FAISS index
    logger.info("Building FAISS IVF-PQ index...")
    FAISSIndex.build_index(
        embeddings=embeddings,
        id_to_brand=id_to_brand,
        save_path=args.output,
    )

    # 5. Verify
    logger.info("Verifying index...")
    index = FAISSIndex()
    index.load_index(args.output)
    logger.info("Index verified: %d vectors loaded", index.total_vectors)

    # Test search with first embedding
    results = index.search(embeddings[0], k=3)
    logger.info("Test search results:")
    for r in results:
        logger.info("  Brand: %s | Similarity: %.4f | ID: %d",
                     r["brand_domain"], r["similarity"], r["faiss_id"])

    logger.info("Done! Index saved to %s", args.output)


if __name__ == "__main__":
    main()
