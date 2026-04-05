"""
CryptoPhishEye — ResNet50 CNN Training Script.
Fine-tunes ResNet50 with Triplet Margin Loss + Cross-Entropy auxiliary head.

Usage:
    python -m training.train_cnn --data_dir data/brand_screenshots --epochs 20

Target metrics: Precision ≥90%, Recall ≥88%, Inference ≤20ms/image
"""

import argparse
import logging
import os
import time
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.ml.encoder import PhishingResNet
from training.dataset import (
    TripletPhishingDataset,
    get_train_transforms,
    get_val_transforms,
    PhishingDataset,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-15s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("cpe.train_cnn")


def parse_args():
    parser = argparse.ArgumentParser(description="Train ResNet50 phishing encoder")
    parser.add_argument("--data_dir", type=str, required=True, help="Path to screenshot dataset")
    parser.add_argument("--output_dir", type=str, default="models", help="Where to save checkpoints")
    parser.add_argument("--epochs", type=int, default=20, help="Number of training epochs")
    parser.add_argument("--batch_size", type=int, default=32, help="Batch size")
    parser.add_argument("--lr", type=float, default=1e-4, help="Learning rate")
    parser.add_argument("--weight_decay", type=float, default=1e-5, help="Weight decay")
    parser.add_argument("--triplet_margin", type=float, default=0.3, help="Triplet loss margin")
    parser.add_argument("--ce_weight", type=float, default=0.5, help="Cross-entropy loss weight")
    parser.add_argument("--device", type=str, default="auto", help="Device: auto/cpu/cuda")
    return parser.parse_args()


def get_device(preference: str) -> torch.device:
    if preference == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(preference)


def train_one_epoch(
    model: PhishingResNet,
    dataloader: DataLoader,
    triplet_loss_fn: nn.TripletMarginLoss,
    ce_loss_fn: nn.CrossEntropyLoss,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
    ce_weight: float,
) -> dict:
    """Train for one epoch, returning aggregated metrics."""
    model.train()
    total_loss = 0.0
    total_triplet = 0.0
    total_ce = 0.0
    correct = 0
    total = 0

    for batch_idx, (anchor, positive, negative, labels) in enumerate(dataloader):
        anchor = anchor.to(device)
        positive = positive.to(device)
        negative = negative.to(device)
        labels = labels.to(device)

        optimizer.zero_grad()

        # Forward pass for all three
        out_anchor = model(anchor)
        out_positive = model(positive)
        out_negative = model(negative)

        # Triplet loss
        t_loss = triplet_loss_fn(
            out_anchor["embedding"],
            out_positive["embedding"],
            out_negative["embedding"],
        )

        # Cross-entropy auxiliary loss (if classifier head exists)
        if "logits" in out_anchor:
            ce_loss = ce_loss_fn(out_anchor["logits"], labels)
            loss = t_loss + ce_weight * ce_loss
            total_ce += ce_loss.item()

            # Accuracy tracking
            preds = out_anchor["logits"].argmax(dim=1)
            correct += (preds == labels).sum().item()
            total += labels.size(0)
        else:
            loss = t_loss

        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()

        total_loss += loss.item()
        total_triplet += t_loss.item()

    n_batches = len(dataloader)
    return {
        "loss": total_loss / max(n_batches, 1),
        "triplet_loss": total_triplet / max(n_batches, 1),
        "ce_loss": total_ce / max(n_batches, 1),
        "accuracy": correct / max(total, 1) if total > 0 else 0.0,
    }


@torch.no_grad()
def validate(
    model: PhishingResNet,
    dataloader: DataLoader,
    device: torch.device,
) -> dict:
    """Validate the model on val set using embedding recall."""
    model.eval()
    all_embeddings = []
    all_labels = []

    for images, labels in dataloader:
        images = images.to(device)
        out = model(images)
        all_embeddings.append(out["embedding"].cpu())
        all_labels.append(labels)

    embeddings = torch.cat(all_embeddings, dim=0)  # (N, 512)
    labels = torch.cat(all_labels, dim=0)  # (N,)

    # Compute pairwise cosine similarity
    sim_matrix = torch.mm(embeddings, embeddings.t())  # (N, N)

    # For each sample, check if the most similar (non-self) is same class
    n = embeddings.size(0)
    sim_matrix.fill_diagonal_(-1)  # Exclude self

    top1_indices = sim_matrix.argmax(dim=1)
    top1_correct = (labels[top1_indices] == labels).float()

    recall_at_1 = top1_correct.mean().item()

    # Precision: of samples predicted as same class, how many are correct
    precision = recall_at_1  # For top-1 retrieval, precision@1 == recall@1

    return {
        "recall@1": recall_at_1,
        "precision@1": precision,
    }


def main():
    args = parse_args()
    device = get_device(args.device)
    logger.info("Training on device: %s", device)

    # Output directory
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ── Dataset ────────────────────────────

    train_dataset = TripletPhishingDataset(
        data_dir=args.data_dir,
        transform=get_train_transforms(),
        split="train",
    )

    val_dataset = PhishingDataset(
        data_dir=args.data_dir,
        transform=get_val_transforms(),
        split="val",
    )

    train_loader = DataLoader(
        train_dataset,
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=4,
        pin_memory=True,
        drop_last=True,
    )

    val_loader = DataLoader(
        val_dataset,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=4,
        pin_memory=True,
    )

    num_classes = train_dataset.num_classes
    logger.info("Classes: %d | Train: %d | Val: %d",
                num_classes, len(train_dataset), len(val_dataset))

    # ── Model ──────────────────────────────

    model = PhishingResNet(embedding_dim=512, num_classes=num_classes)
    model.to(device)

    logger.info(
        "Model parameters: %.2fM",
        sum(p.numel() for p in model.parameters()) / 1e6,
    )

    # ── Loss + Optimizer + Scheduler ──────

    triplet_loss_fn = nn.TripletMarginLoss(margin=args.triplet_margin, p=2)
    ce_loss_fn = nn.CrossEntropyLoss()
    optimizer = AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = CosineAnnealingLR(optimizer, T_max=args.epochs, eta_min=1e-6)

    # ── Training Loop ─────────────────────

    best_recall = 0.0

    for epoch in range(1, args.epochs + 1):
        t_start = time.time()

        # Train
        train_metrics = train_one_epoch(
            model, train_loader, triplet_loss_fn, ce_loss_fn,
            optimizer, device, args.ce_weight,
        )

        # Validate
        val_metrics = validate(model, val_loader, device)

        scheduler.step()

        elapsed = time.time() - t_start

        logger.info(
            "Epoch %02d/%02d | Loss: %.4f (T: %.4f, CE: %.4f) | "
            "Train Acc: %.2f%% | Val R@1: %.2f%% | P@1: %.2f%% | "
            "LR: %.6f | Time: %.1fs",
            epoch, args.epochs,
            train_metrics["loss"],
            train_metrics["triplet_loss"],
            train_metrics["ce_loss"],
            train_metrics["accuracy"] * 100,
            val_metrics["recall@1"] * 100,
            val_metrics["precision@1"] * 100,
            scheduler.get_last_lr()[0],
            elapsed,
        )

        # Save best model by recall
        if val_metrics["recall@1"] > best_recall:
            best_recall = val_metrics["recall@1"]
            checkpoint_path = output_dir / "resnet50_phishing.pt"
            torch.save(
                {
                    "epoch": epoch,
                    "model_state_dict": model.state_dict(),
                    "optimizer_state_dict": optimizer.state_dict(),
                    "recall@1": best_recall,
                    "num_classes": num_classes,
                    "classes": train_dataset.classes,
                },
                checkpoint_path,
            )
            logger.info("  → Saved best checkpoint (R@1: %.2f%%)", best_recall * 100)

    logger.info("Training complete. Best R@1: %.2f%%", best_recall * 100)
    logger.info("Checkpoint: %s", output_dir / "resnet50_phishing.pt")


if __name__ == "__main__":
    main()
