"""
CryptoPhishEye — Training Dataset.
Handles phishing/legitimate screenshot dataset loading, triplet generation,
and augmentation for ResNet50 contrastive learning.
"""

import logging
import os
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import torch
from PIL import Image
from torch.utils.data import Dataset
from torchvision import transforms

logger = logging.getLogger("cpe.dataset")

# ImageNet normalization
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def get_train_transforms() -> transforms.Compose:
    """Augmentation pipeline for training. NO vertical flip for UI screenshots."""
    return transforms.Compose([
        transforms.Resize((256, 256)),
        transforms.RandomCrop(224),
        transforms.RandomHorizontalFlip(p=0.3),
        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.1, hue=0.05),
        transforms.RandomGrayscale(p=0.05),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])


def get_val_transforms() -> transforms.Compose:
    """Validation/test transforms — no augmentation."""
    return transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])


class PhishingDataset(Dataset):
    """
    Standard image classification dataset for phishing detection.

    Directory structure:
        data_dir/
            brand_1.com/
                screenshot_001.png
                screenshot_002.png
                ...
            brand_2.com/
                ...
            phishing/
                phish_001.png
                ...

    Labels:
        - Each brand subfolder gets a unique class ID
        - 'phishing' folder gets the phishing class ID
    """

    def __init__(
        self,
        data_dir: str,
        transform: Optional[transforms.Compose] = None,
        split: str = "train",
        split_ratio: Tuple[float, float, float] = (0.7, 0.15, 0.15),
        seed: int = 42,
    ):
        self.data_dir = Path(data_dir)
        self.transform = transform or get_val_transforms()
        self.split = split

        # Discover classes
        self.classes: List[str] = sorted([
            d.name for d in self.data_dir.iterdir()
            if d.is_dir() and not d.name.startswith(".")
        ])
        self.class_to_idx: Dict[str, int] = {c: i for i, c in enumerate(self.classes)}

        # Collect all samples
        all_samples: List[Tuple[str, int]] = []
        for cls_name in self.classes:
            cls_dir = self.data_dir / cls_name
            for img_file in cls_dir.iterdir():
                if img_file.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    all_samples.append((str(img_file), self.class_to_idx[cls_name]))

        # Stratified split
        random.seed(seed)
        random.shuffle(all_samples)

        # Group by class for stratified split
        class_samples: Dict[int, List[Tuple[str, int]]] = {}
        for path, label in all_samples:
            class_samples.setdefault(label, []).append((path, label))

        train_ratio, val_ratio, test_ratio = split_ratio
        train_samples, val_samples, test_samples = [], [], []

        for label, samples in class_samples.items():
            n = len(samples)
            n_train = int(n * train_ratio)
            n_val = int(n * val_ratio)

            train_samples.extend(samples[:n_train])
            val_samples.extend(samples[n_train:n_train + n_val])
            test_samples.extend(samples[n_train + n_val:])

        if split == "train":
            self.samples = train_samples
        elif split == "val":
            self.samples = val_samples
        elif split == "test":
            self.samples = test_samples
        else:
            self.samples = all_samples

        logger.info(
            "Dataset [%s]: %d samples, %d classes",
            split, len(self.samples), len(self.classes),
        )

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, int]:
        path, label = self.samples[idx]
        image = Image.open(path).convert("RGB")

        if self.transform:
            image = self.transform(image)

        return image, label

    @property
    def num_classes(self) -> int:
        return len(self.classes)


class TripletPhishingDataset(Dataset):
    """
    Triplet dataset for contrastive learning.
    Generates (anchor, positive, negative) tuples per sample.

    - Anchor + Positive: same brand/class
    - Negative: different brand/class
    """

    def __init__(
        self,
        data_dir: str,
        transform: Optional[transforms.Compose] = None,
        split: str = "train",
        seed: int = 42,
    ):
        self.base_dataset = PhishingDataset(
            data_dir=data_dir,
            transform=transform or get_train_transforms(),
            split=split,
            seed=seed,
        )
        self.transform = self.base_dataset.transform

        # Group samples by class for efficient triplet mining
        self._class_indices: Dict[int, List[int]] = {}
        for idx, (_, label) in enumerate(self.base_dataset.samples):
            self._class_indices.setdefault(label, []).append(idx)

        self._all_labels = list(self._class_indices.keys())

    def __len__(self) -> int:
        return len(self.base_dataset)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor, int]:
        """
        Returns:
            (anchor, positive, negative, label)
        """
        anchor_path, anchor_label = self.base_dataset.samples[idx]

        # Positive: same class, different sample
        pos_indices = self._class_indices[anchor_label]
        pos_idx = idx
        while pos_idx == idx and len(pos_indices) > 1:
            pos_idx = random.choice(pos_indices)
        pos_path, _ = self.base_dataset.samples[pos_idx]

        # Negative: different class
        neg_label = anchor_label
        while neg_label == anchor_label:
            neg_label = random.choice(self._all_labels)
        neg_idx = random.choice(self._class_indices[neg_label])
        neg_path, _ = self.base_dataset.samples[neg_idx]

        # Load and transform
        anchor = self.transform(Image.open(anchor_path).convert("RGB"))
        positive = self.transform(Image.open(pos_path).convert("RGB"))
        negative = self.transform(Image.open(neg_path).convert("RGB"))

        return anchor, positive, negative, anchor_label

    @property
    def num_classes(self) -> int:
        return self.base_dataset.num_classes

    @property
    def classes(self) -> List[str]:
        return self.base_dataset.classes
