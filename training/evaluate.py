"""
CryptoPhishEye — Model Evaluation Script.
Computes precision, recall, F1, confusion matrix, and inference latency benchmarks.

Usage:
    python -m training.evaluate \
        --data_dir data/brand_screenshots \
        --checkpoint models/resnet50_phishing.pt \
        --index models/brand_index.faiss
"""

import argparse
import json
import logging
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.ml.encoder import PhishingEncoder
from backend.ml.similarity import FAISSIndex

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-15s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("cpe.evaluate")


def parse_args():
    parser = argparse.ArgumentParser(description="Evaluate phishing detection model")
    parser.add_argument("--data_dir", type=str, required=True, help="Test dataset directory")
    parser.add_argument("--checkpoint", type=str, default="", help="Model checkpoint")
    parser.add_argument("--index", type=str, default="models/brand_index.faiss", help="FAISS index")
    parser.add_argument("--threshold", type=float, default=0.82, help="Similarity threshold for alert")
    parser.add_argument("--device", type=str, default="cpu", help="Inference device")
    return parser.parse_args()


def collect_test_images(data_dir: str) -> Dict[str, List[str]]:
    """Collect test images organized by label (brand domain or 'phishing')."""
    data_path = Path(data_dir)
    result = {}
    for d in sorted(data_path.iterdir()):
        if d.is_dir() and not d.name.startswith("."):
            images = [str(f) for f in d.iterdir() if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}]
            if images:
                result[d.name] = images
    return result


def main():
    args = parse_args()

    # Load encoder
    encoder = PhishingEncoder(checkpoint_path=args.checkpoint or None, device=args.device)

    # Load FAISS index
    faiss_index = FAISSIndex()
    faiss_index.load_index(args.index)

    if not faiss_index.available:
        logger.error("FAISS index not available")
        sys.exit(1)

    # Collect test images
    test_data = collect_test_images(args.data_dir)
    logger.info("Test data: %d classes, %d total images",
                len(test_data), sum(len(v) for v in test_data.values()))

    # ── Run Evaluation ────────────────────

    # Metrics counters
    tp, fp, tn, fn = 0, 0, 0, 0
    per_class_tp = defaultdict(int)
    per_class_fp = defaultdict(int)
    per_class_fn = defaultdict(int)
    latencies = []

    for true_label, image_paths in test_data.items():
        is_phishing = (true_label == "phishing")

        for img_path in image_paths:
            try:
                image = Image.open(img_path).convert("RGB")

                t_start = time.perf_counter()
                embedding = encoder.encode_pil(image)
                results = faiss_index.search(embedding, k=3)
                latency_ms = (time.perf_counter() - t_start) * 1000
                latencies.append(latency_ms)

                if not results:
                    # No match — predict safe
                    if is_phishing:
                        fn += 1
                        per_class_fn[true_label] += 1
                    else:
                        tn += 1
                    continue

                top_sim = results[0]["similarity"]
                top_brand = results[0]["brand_domain"]

                # Detection logic
                if is_phishing:
                    # True phishing — did we detect it?
                    if top_sim > args.threshold:
                        tp += 1  # Correctly detected as phishing
                        per_class_tp[true_label] += 1
                    else:
                        fn += 1  # Missed phishing
                        per_class_fn[true_label] += 1
                else:
                    # Legitimate brand — did we correctly identify it?
                    if top_brand == true_label and top_sim > args.threshold:
                        tn += 1  # Correctly identified as safe (matched to itself)
                    elif top_sim > args.threshold and top_brand != true_label:
                        fp += 1  # False alarm
                        per_class_fp[true_label] += 1
                    else:
                        tn += 1

            except Exception as exc:
                logger.warning("Error processing %s: %s", img_path, exc)

    # ── Compute Metrics ───────────────────

    total = tp + fp + tn + fn
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = 2 * precision * recall / max(precision + recall, 1e-8)
    accuracy = (tp + tn) / max(total, 1)

    logger.info("=" * 60)
    logger.info("EVALUATION RESULTS")
    logger.info("=" * 60)
    logger.info("Total samples: %d", total)
    logger.info("")
    logger.info("Confusion Matrix:")
    logger.info("  TP: %d | FP: %d", tp, fp)
    logger.info("  FN: %d | TN: %d", fn, tn)
    logger.info("")
    logger.info("Metrics:")
    logger.info("  Accuracy:  %.2f%%", accuracy * 100)
    logger.info("  Precision: %.2f%%", precision * 100)
    logger.info("  Recall:    %.2f%%", recall * 100)
    logger.info("  F1 Score:  %.2f%%", f1 * 100)
    logger.info("")
    logger.info("Latency (inference + search):")
    logger.info("  Mean:   %.1fms", np.mean(latencies) if latencies else 0)
    logger.info("  Median: %.1fms", np.median(latencies) if latencies else 0)
    logger.info("  P95:    %.1fms", np.percentile(latencies, 95) if latencies else 0)
    logger.info("  P99:    %.1fms", np.percentile(latencies, 99) if latencies else 0)
    logger.info("=" * 60)

    # Target check
    if precision >= 0.90:
        logger.info("✓ Precision target (≥90%%) MET: %.2f%%", precision * 100)
    else:
        logger.warning("✗ Precision target (≥90%%) NOT MET: %.2f%%", precision * 100)

    if recall >= 0.88:
        logger.info("✓ Recall target (≥88%%) MET: %.2f%%", recall * 100)
    else:
        logger.warning("✗ Recall target (≥88%%) NOT MET: %.2f%%", recall * 100)

    # Save results
    output_path = Path("models/evaluation_results.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    results = {
        "total_samples": total,
        "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "accuracy": round(accuracy, 4),
        "mean_latency_ms": round(float(np.mean(latencies)), 1) if latencies else 0,
        "p95_latency_ms": round(float(np.percentile(latencies, 95)), 1) if latencies else 0,
        "threshold": args.threshold,
    }
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)
    logger.info("Results saved to %s", output_path)


if __name__ == "__main__":
    main()
