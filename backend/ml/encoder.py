"""
CryptoPhishEye — CNN Encoder (ResNet50).
Encodes 224×224 screenshots into 512-dim L2-normalized embeddings.
Target inference latency: ≤20ms per image on CPU.
"""

import base64
import io
import logging
import time
from pathlib import Path
from typing import Optional

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from PIL import Image
from torchvision import models, transforms

logger = logging.getLogger("cpe.encoder")

# ImageNet normalization constants
IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


class PhishingResNet(nn.Module):
    """
    ResNet50 with replaced final layer for 512-dim embedding extraction.
    Output is always L2-normalized for cosine similarity via FAISS inner product.
    """

    def __init__(self, embedding_dim: int = 512, num_classes: int = 0):
        super().__init__()

        # Load pretrained ResNet50 backbone
        backbone = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)

        # Remove original FC layer, keep everything up to avgpool
        self.features = nn.Sequential(*list(backbone.children())[:-1])  # output: (B, 2048, 1, 1)

        # Embedding projection head
        self.embed_fc = nn.Linear(2048, embedding_dim)

        # Optional classification head for auxiliary CE loss during training
        self.num_classes = num_classes
        if num_classes > 0:
            self.classifier = nn.Linear(embedding_dim, num_classes)

    def forward(self, x: torch.Tensor) -> dict:
        """
        Forward pass.

        Args:
            x: (B, 3, 224, 224) input tensor

        Returns:
            dict with:
                - 'embedding': (B, 512) L2-normalized embedding
                - 'logits': (B, num_classes) if classifier head is present
        """
        feat = self.features(x)  # (B, 2048, 1, 1)
        feat = feat.flatten(1)  # (B, 2048)

        embedding = self.embed_fc(feat)  # (B, 512)
        embedding = F.normalize(embedding, p=2, dim=1)  # L2-normalize

        result = {"embedding": embedding}

        if self.num_classes > 0 and hasattr(self, "classifier"):
            result["logits"] = self.classifier(embedding)

        return result


class PhishingEncoder:
    """
    High-level encoder that wraps PhishingResNet for inference.
    Handles image preprocessing, model loading, and GPU/CPU auto-detection.
    """

    def __init__(self, checkpoint_path: Optional[str] = None, device: Optional[str] = None):
        # Device selection
        if device:
            self._device = torch.device(device)
        elif torch.cuda.is_available():
            self._device = torch.device("cuda")
        else:
            self._device = torch.device("cpu")

        logger.info("Encoder using device: %s", self._device)

        # Initialize model
        self._model = PhishingResNet(embedding_dim=512, num_classes=0)

        # Load fine-tuned checkpoint if available
        if checkpoint_path and Path(checkpoint_path).exists():
            self._load_checkpoint(checkpoint_path)
        else:
            logger.warning(
                "No checkpoint loaded — using ImageNet-pretrained weights. "
                "Embeddings will NOT be optimized for phishing detection."
            )

        self._model.to(self._device)
        self._model.eval()

        # Preprocessing pipeline — must match training exactly
        self._transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
        ])

    def _load_checkpoint(self, path: str) -> None:
        """Load fine-tuned model weights from checkpoint file."""
        try:
            checkpoint = torch.load(path, map_location=self._device, weights_only=True)
            if "model_state_dict" in checkpoint:
                self._model.load_state_dict(checkpoint["model_state_dict"], strict=False)
            else:
                self._model.load_state_dict(checkpoint, strict=False)
            logger.info("Loaded checkpoint from %s", path)
        except Exception as exc:
            logger.error("Failed to load checkpoint %s: %s", path, exc)
            raise

    def encode(self, image_b64: str) -> np.ndarray:
        """
        Encode a base64 screenshot into a 512-dim L2-normalized embedding.

        Args:
            image_b64: Base64-encoded PNG/JPEG image string

        Returns:
            np.ndarray of shape (512,), L2-normalized

        Raises:
            ValueError: If the image cannot be decoded or processed
        """
        t_start = time.perf_counter()

        try:
            # Decode base64 → PIL Image
            image_bytes = base64.b64decode(image_b64)
            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        except Exception as exc:
            raise ValueError(f"Failed to decode base64 image: {exc}") from exc

        # Preprocess
        tensor = self._transform(image).unsqueeze(0).to(self._device)  # (1, 3, 224, 224)

        # Inference — no gradients needed
        with torch.no_grad():
            output = self._model(tensor)
            embedding = output["embedding"].cpu().numpy().squeeze(0)  # (512,)

        elapsed_ms = (time.perf_counter() - t_start) * 1000
        logger.debug("Encoding completed in %.1fms", elapsed_ms)

        return embedding

    def encode_pil(self, image: Image.Image) -> np.ndarray:
        """
        Encode a PIL Image directly (used during index building).

        Args:
            image: PIL Image (any size, will be resized)

        Returns:
            np.ndarray of shape (512,), L2-normalized
        """
        image = image.convert("RGB")
        tensor = self._transform(image).unsqueeze(0).to(self._device)

        with torch.no_grad():
            output = self._model(tensor)
            embedding = output["embedding"].cpu().numpy().squeeze(0)

        return embedding

    @property
    def device(self) -> torch.device:
        return self._device

    @property
    def embedding_dim(self) -> int:
        return 512
