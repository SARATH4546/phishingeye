# CryptoPhishEye Backend — Multi-stage Docker Build
# Stage 1: Install dependencies
# Stage 2: Production image with minimal footprint

# ── Stage 1: Builder ──────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

# Install build dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc g++ curl && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Install Python deps (CPU-only PyTorch)
RUN pip install --no-cache-dir --prefix=/install \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements.txt

# ── Stage 2: Production ──────────────────
FROM python:3.11-slim

WORKDIR /app

# Install runtime deps only
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application code
COPY . /app/backend/

# Create directories for models and data
RUN mkdir -p /app/models /app/data

# Set Python path so imports work as `from backend.xxx import yyy`
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

# Run with Uvicorn
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--log-level", "info"]
