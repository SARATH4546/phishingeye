"""
CryptoPhishEye — FAISS Similarity Search.
Uses IVF-PQ index for fast approximate nearest-neighbor search
over 512-dim L2-normalized brand embeddings (cosine similarity via inner product).
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger("cpe.similarity")

try:
    import faiss

    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    logger.warning("FAISS not installed — similarity search will be unavailable")


class FAISSIndex:
    """
    FAISS-based approximate nearest-neighbor index for brand screenshot embeddings.

    Index type: IndexIVFPQ
    - 512 dimensions
    - 100 centroids (IVF)
    - 8 sub-quantizers, 8 bits each (PQ)
    - Inner product metric on L2-normalized vectors = cosine similarity
    """

    EMBEDDING_DIM = 512
    N_CENTROIDS = 100
    N_SUB_QUANTIZERS = 8
    N_BITS = 8

    def __init__(self):
        self._index: Optional[object] = None  # faiss.Index
        self._id_to_brand: Dict[int, str] = {}  # FAISS ID → brand domain
        self._loaded = False

    def load_index(self, index_path: str, mapping_path: Optional[str] = None) -> None:
        """
        Load a pre-built FAISS index from disk.

        Args:
            index_path: Path to the .faiss index file
            mapping_path: Path to the JSON id-to-brand mapping file.
                          If None, inferred as {index_path}.mapping.json
        """
        if not FAISS_AVAILABLE:
            logger.error("Cannot load index — FAISS is not installed")
            return

        index_file = Path(index_path)
        if not index_file.exists():
            logger.warning("FAISS index not found at %s — similarity search disabled", index_path)
            return

        try:
            self._index = faiss.read_index(str(index_file))
            logger.info(
                "FAISS index loaded: %d vectors, %d dims",
                self._index.ntotal,
                self._index.d,
            )
        except Exception as exc:
            logger.error("Failed to load FAISS index: %s", exc)
            return

        # Load ID-to-brand mapping
        if mapping_path is None:
            mapping_path = str(index_file.with_suffix(".mapping.json"))

        mapping_file = Path(mapping_path)
        if mapping_file.exists():
            try:
                with open(mapping_file, "r") as f:
                    raw = json.load(f)
                    # JSON keys are strings; convert to int
                    self._id_to_brand = {int(k): v for k, v in raw.items()}
                logger.info("Loaded %d ID-to-brand mappings", len(self._id_to_brand))
            except Exception as exc:
                logger.error("Failed to load ID-to-brand mapping: %s", exc)
        else:
            logger.warning("No mapping file found at %s", mapping_path)

        self._loaded = True

    def search(
        self,
        embedding: np.ndarray,
        k: int = 3,
    ) -> List[dict]:
        """
        Search the FAISS index for the k nearest brand embeddings.

        Args:
            embedding: (512,) L2-normalized query vector
            k: Number of nearest neighbors to return

        Returns:
            List of dicts with keys: brand_domain, similarity, faiss_id
            Sorted by similarity descending.
            Returns empty list if index is not loaded.
        """
        if not self._loaded or self._index is None:
            logger.warning("FAISS index not loaded — returning empty results")
            return []

        # Reshape to (1, 512) for FAISS
        query = np.ascontiguousarray(embedding.reshape(1, -1).astype(np.float32))

        # Search — inner product on L2-normalized vectors = cosine similarity
        actual_k = min(k, self._index.ntotal)
        if actual_k == 0:
            return []

        similarities, indices = self._index.search(query, actual_k)

        results = []
        for i in range(actual_k):
            faiss_id = int(indices[0][i])
            sim = float(similarities[0][i])

            if faiss_id < 0:
                continue  # FAISS returns -1 for missing results

            brand_domain = self._id_to_brand.get(faiss_id, "unknown")
            results.append({
                "brand_domain": brand_domain,
                "similarity": max(0.0, min(1.0, sim)),  # clamp to [0,1]
                "faiss_id": faiss_id,
            })

        # Sort by similarity descending
        results.sort(key=lambda x: x["similarity"], reverse=True)

        return results

    @staticmethod
    def build_index(
        embeddings: np.ndarray,
        id_to_brand: Dict[int, str],
        save_path: str,
    ) -> None:
        """
        Build and save a new FAISS IVF-PQ index from brand embeddings.

        Args:
            embeddings: (N, 512) array of L2-normalized brand embeddings
            id_to_brand: Mapping from row index → brand domain
            save_path: Where to save the .faiss file
        """
        if not FAISS_AVAILABLE:
            raise RuntimeError("FAISS is required to build an index")

        n_vectors, dim = embeddings.shape
        assert dim == FAISSIndex.EMBEDDING_DIM, f"Expected {FAISSIndex.EMBEDDING_DIM} dims, got {dim}"

        embeddings = np.ascontiguousarray(embeddings.astype(np.float32))

        # Adjust centroids if we have fewer vectors than centroids
        n_centroids = min(FAISSIndex.N_CENTROIDS, n_vectors)

        logger.info(
            "Building IVF-PQ index: %d vectors, %d dims, %d centroids",
            n_vectors, dim, n_centroids,
        )

        # Build quantizer + IVF-PQ index
        quantizer = faiss.IndexFlatIP(dim)  # Inner product for cosine sim
        index = faiss.IndexIVFPQ(
            quantizer,
            dim,
            n_centroids,
            FAISSIndex.N_SUB_QUANTIZERS,
            FAISSIndex.N_BITS,
            faiss.METRIC_INNER_PRODUCT,
        )

        # Train the index
        index.train(embeddings)

        # Add vectors with sequential IDs
        index.add(embeddings)

        # Set nprobe for search speed/accuracy tradeoff
        index.nprobe = min(10, n_centroids)

        # Save index
        save_file = Path(save_path)
        save_file.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(index, str(save_file))

        # Save mapping
        mapping_path = save_file.with_suffix(".mapping.json")
        with open(mapping_path, "w") as f:
            json.dump({str(k): v for k, v in id_to_brand.items()}, f, indent=2)

        logger.info(
            "FAISS index saved: %s (%d vectors), mapping: %s",
            save_path, index.ntotal, mapping_path,
        )

    @property
    def available(self) -> bool:
        return self._loaded and self._index is not None

    @property
    def total_vectors(self) -> int:
        if self._index is not None:
            return self._index.ntotal
        return 0
