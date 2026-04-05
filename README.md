# 🛡️ CryptoPhishEye

> **AI-Driven Visual Phishing Detection for Web3 & Crypto Platforms**  
> Chrome Extension + ResNet50 ML Backend + Real-Time Wallet Protection  
> Team: Mā kadāpi tyaja · VIIT Autonomous · 2025–26

---

## 🎯 What It Does

CryptoPhishEye protects crypto users from phishing attacks by combining **three detection signals**:

| Signal | Method | Weight |
|--------|--------|--------|
| 🔗 **URL Heuristics** | Homograph detection, suspicious TLDs, brand impersonation in subdomains | 25% |
| 🧬 **DOM Analysis** | Script origin cross-check, form action validation, wallet event anomalies | 25% |
| 🧠 **ML Visual Detection** | ResNet50 screenshot embeddings + FAISS cosine similarity search | **50%** |

**Verdict Thresholds:** `0-40 = Safe` · `41-74 = Suspicious` · `75-100 = Phishing`

### Key Features
- **Real-time page analysis** — Automatic screenshot + DOM extraction on every page load
- **Visual clone detection** — ML model detects pixel-level brand impersonation (99.9% similarity detection)
- **Wallet transaction blocking** — Intercepts `eth_sendTransaction` and `personal_sign` on phishing sites
- **Sub-500ms inference** — Avg 221ms server-side latency, 4ms for cached results
- **10 protected brands** — Binance, Coinbase, MetaMask, Uniswap, OpenSea, Kraken, OKX, Bybit, Trust Wallet, Phantom

---

## 📁 Project Structure

```
CryptoPhishEye/
├── backend/                  # FastAPI Python Backend
│   ├── main.py               # App entry point with lifespan management
│   ├── Dockerfile            # Multi-stage production Docker build
│   ├── requirements.txt      # Pinned dependencies
│   ├── routers/              # POST /api/v1/analyze endpoint
│   │   └── analyze.py        # Request handling + Redis cache check
│   ├── ml/                   # ML Inference Engine
│   │   ├── encoder.py        # ResNet50 → 512-dim L2-normalized embeddings
│   │   ├── similarity.py     # FAISS index wrapper (IVF-PQ)
│   │   └── pipeline.py       # Score fusion: URL + DOM + ML → verdict
│   ├── brand_db/             # Brand Registry
│   │   ├── registry.py       # 10 seed brands with subdomain matching
│   │   └── scraper.py        # Playwright-based screenshot collector
│   ├── cache/                # Caching Layer
│   │   └── redis_cache.py    # Async Redis with SHA256 keys, 10-min TTL
│   └── models/               # Pydantic Schemas
│       └── schemas.py        # AnalyzeRequest/Response contracts
├── extension/                # Chrome MV3 Extension
│   ├── manifest.json         # MV3 config with permissions
│   ├── background/           # Service Worker
│   │   └── service_worker.js # Screenshot capture, API calls, caching
│   ├── content/              # Content Script
│   │   └── content_script.js # DOM extraction, overlay injection
│   ├── popup/                # Extension Popup UI
│   │   ├── popup.html        # Risk score ring + verdict badge
│   │   ├── popup.css         # Dark glassmorphism design
│   │   └── popup.js          # Score animation + rescan
│   ├── utils/                # Shared Utilities
│   │   ├── dom_extractor.js  # Page metadata extraction
│   │   └── wallet_hooks.js   # MetaMask/WalletConnect interceptor
│   └── icons/                # Extension icons (16/48/128px)
├── training/                 # ML Training Pipeline
│   ├── dataset.py            # Triplet + classification dataset loaders
│   ├── train_cnn.py          # ResNet50 fine-tuning (triplet margin loss)
│   ├── build_faiss_index.py  # FAISS index builder from brand screenshots
│   ├── evaluate.py           # Precision/recall/F1 + latency benchmarks
│   └── run_full_pipeline.py  # End-to-end training automation
├── models/                   # Trained Model Artifacts
│   ├── resnet50_phishing.pt  # Fine-tuned ResNet50 checkpoint (98MB)
│   ├── brand_index.faiss     # FAISS index (50 vectors, 512-dim)
│   └── brand_index.mapping.json  # FAISS ID → brand domain mapping
├── data/                     # Training Data
│   └── brand_screenshots/    # 5 screenshots × 10 brands
├── db/                       # Database
│   └── init.sql              # PostgreSQL schema + seed data
├── demo/                     # Demo Payloads
│   ├── payload_phishing.json # Ready-to-paste Swagger test (phishing)
│   └── payload_safe.json     # Ready-to-paste Swagger test (safe)
├── test_api.py               # API integration tests
├── test_ml.py                # ML visual detection test
├── test_deep_final.py        # Comprehensive 126-test validation suite
├── docker-compose.yml        # Full stack: API + Redis + PostgreSQL
├── .env                      # Environment configuration
└── .gitignore
```

---

## 📋 Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| **Python** | 3.11+ | Backend + ML inference |
| **Docker Desktop** | Latest | Redis + PostgreSQL containers |
| **Google Chrome** | Latest | Extension host |
| **Git** | Latest | Version control |

---

## 🚀 Setup Guide

### 1. Clone & Install

```bash
cd d:\supsus\CryptoPhishEye
python -m venv venv
venv\Scripts\activate          # Windows
pip install -r backend/requirements.txt
```

> ⚠️ PyTorch CPU-only is ~2GB. First install takes 5-10 minutes.

### 2. Start Redis (Docker)

```bash
docker-compose up redis -d
```

> 💡 **No Docker?** The backend works without Redis — just no response caching.

### 3. Start the API

```powershell
$env:REDIS_URL="redis://localhost:6379/0"
$env:MODEL_CHECKPOINT_PATH="./models/resnet50_phishing.pt"
$env:FAISS_INDEX_PATH="./models/brand_index.faiss"
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

You should see:
```
CryptoPhishEye Backend — Ready
  Brands: 10 | FAISS: loaded (50 vectors) | Cache: connected
```

### 4. Verify API

Open **http://127.0.0.1:8000/docs** — interactive Swagger UI.

```bash
curl http://127.0.0.1:8000/health
# {"status": "ok", "service": "CryptoPhishEye", "version": "0.1.0"}
```

### 5. Load Chrome Extension

1. Open `chrome://extensions/`
2. Toggle **Developer mode** ON (top-right)
3. Click **Load unpacked** → select `extension/` folder
4. Pin the 🛡️ CryptoPhishEye icon to toolbar

### 6. Test It!

1. Visit **https://binance.com**
2. A **green banner** appears: *"Site verified — matches binance.com"* · Score: 0/100
3. Click the extension icon → popup shows animated risk score ring

---

## 🧪 Testing

### Quick Tests
```bash
python test_api.py     # API health, caching, phishing detection
python test_ml.py      # ML visual similarity scoring
```

### Full Test Suite (126 tests)
```bash
python test_deep_final.py
```

Covers: URL heuristics, DOM analysis, ML visual inference, score fusion, caching, homograph attacks, adversarial inputs, and edge cases.

---

## 🧠 ML Architecture

```
Input (224×224 JPEG) → ResNet50 Backbone → 2048-dim features
    → Linear projection → 512-dim embedding → L2 normalize
    → FAISS cosine similarity search (50 brand vectors)
    → Match score 0.0–1.0 → ML risk score 0–100
```

- **Model:** ResNet50 fine-tuned with Triplet Margin Loss
- **Embeddings:** 512-dimensional, L2-normalized
- **Index:** FAISS IVF-PQ for sub-millisecond search
- **Brands:** 10 brands × 5 screenshots = 50 reference vectors

### Score Fusion

```
risk_score = 0.25 × URL_score + 0.25 × DOM_score + 0.50 × ML_score
```

Safety rule: Known brand domains always get **score 0** — legitimate sites are never flagged.

---

## 🐳 Docker (Full Stack)

```bash
docker-compose up --build
```

Runs API + Redis + PostgreSQL. API at `http://localhost:8000`.

---

## ⚡ Quick Reference

| Action | Command |
|--------|---------|
| Start Redis | `docker-compose up redis -d` |
| Start API | `python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000` |
| API Docs | http://127.0.0.1:8000/docs |
| Load Extension | `chrome://extensions/` → Load unpacked → `extension/` |
| Run tests | `python test_api.py` · `python test_ml.py` |
| Full test suite | `python test_deep_final.py` |
| Train model | `python -m training.train_cnn --data_dir data/brand_screenshots` |
| Build FAISS index | `python -m training.build_faiss_index --data_dir data/brand_screenshots` |

---

## 🔒 Security Design

- **Phishing verdicts are never cached** — every suspicious site gets fresh analysis
- **Wallet hooks block** `eth_sendTransaction` and `personal_sign` when risk ≥ 75
- **Phishing blocker overlay** — full-page dark overlay with explicit risk acknowledgment required
- **Content Security** — wallet hooks injected via `web_accessible_resources` to avoid CSP violations

---

*CryptoPhishEye · Team: Mā kadāpi tyaja · VIIT Autonomous · 2025–26*
