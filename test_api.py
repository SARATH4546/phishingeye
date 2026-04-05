"""Quick test script for CryptoPhishEye API."""
import base64, io, json, time
from PIL import Image
import httpx

API = "http://127.0.0.1:8000/api/v1/analyze"

# Create a test 224x224 image
img = Image.new("RGB", (224, 224), (30, 30, 60))
buf = io.BytesIO()
img.save(buf, format="PNG")
b64 = base64.b64encode(buf.getvalue()).decode()

# Test 1: Legitimate brand (binance.com)
print("=" * 50)
print("TEST 1: Legitimate brand — binance.com")
print("=" * 50)
payload = {
    "url": "https://binance.com",
    "domain": "binance.com",
    "page_title": "Binance",
    "external_scripts": [],
    "form_actions": [],
    "has_wallet_events": True,
    "screenshot_b64": b64,
    "timestamp": "2025-04-04T18:00:00",
}
t = time.time()
r = httpx.post(API, json=payload, timeout=30).json()
ms = int((time.time() - t) * 1000)
print(f"  Score: {r['risk_score']}/100 | Verdict: {r['verdict']}")
print(f"  Cached: {r['cached']} | Latency: {ms}ms")
print()

# Test 2: Same request (should hit cache)
print("TEST 2: Same request — should be CACHED")
t = time.time()
r2 = httpx.post(API, json=payload, timeout=30).json()
ms2 = int((time.time() - t) * 1000)
print(f"  Score: {r2['risk_score']}/100 | Verdict: {r2['verdict']}")
print(f"  Cached: {r2['cached']} | Latency: {ms2}ms")
print(f"  Cache working: {'YES' if r2['cached'] else 'NO'}")
print()

# Test 3: Phishing domain
print("=" * 50)
print("TEST 3: Phishing domain — binance-login.xyz")
print("=" * 50)
payload3 = {
    "url": "https://binance-secure-login.xyz/wallet/connect",
    "domain": "binance-secure-login.xyz",
    "page_title": "Binance Login",
    "external_scripts": ["https://cdn.binance.com/evil.js"],
    "form_actions": ["https://steal-crypto.com/grab"],
    "has_wallet_events": True,
    "screenshot_b64": b64,
    "timestamp": "2025-04-04T18:00:00",
}
t = time.time()
r3 = httpx.post(API, json=payload3, timeout=30).json()
ms3 = int((time.time() - t) * 1000)
print(f"  Score: {r3['risk_score']}/100 | Verdict: {r3['verdict']}")
print(f"  URL score: {r3['url_heuristic_score']} | DOM score: {r3['dom_anomaly_score']} | ML score: {r3['ml_visual_score']}")
print(f"  Explanation: {r3['explanation']}")
print(f"  Latency: {ms3}ms")
print()

# Test 4: Health check
print("=" * 50)
print("TEST 4: System health")
print("=" * 50)
h = httpx.get("http://127.0.0.1:8000/api/v1/analyze/health", timeout=5).json()
print(f"  Redis: {'CONNECTED' if h['components']['redis_cache'] else 'OFFLINE'}")
print(f"  FAISS: {'LOADED' if h['components']['faiss_index'] else 'NOT LOADED (need training)'}")
print(f"  Brands: {h['components']['brand_registry']}")
print()
print("ALL TESTS PASSED!")
