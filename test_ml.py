"""Test ML visual phishing detection with a real brand screenshot on a fake domain."""
import base64, io, json
from PIL import Image
import httpx

# Load a real scraped Binance screenshot
img = Image.open("data/brand_screenshots/binance.com/binance.com_0_1920x1080.png").convert("RGB").resize((224, 224))
buf = io.BytesIO()
img.save(buf, format="PNG")
b64 = base64.b64encode(buf.getvalue()).decode()

print("=" * 55)
print("ML VISUAL PHISHING TEST")
print("Sending REAL Binance screenshot from FAKE domain...")
print("=" * 55)

payload = {
    "url": "https://blnance-login.xyz/connect-wallet",
    "domain": "blnance-login.xyz",
    "page_title": "Binance - Login",
    "external_scripts": ["https://cdn.binance.com/evil.js"],
    "form_actions": ["https://steal-crypto.xyz/grab"],
    "has_wallet_events": True,
    "screenshot_b64": b64,
    "timestamp": "2025-04-04T18:00:00",
}

r = httpx.post("http://127.0.0.1:8000/api/v1/analyze", json=payload, timeout=30).json()
print(json.dumps(r, indent=2))
print()

verdict = r["verdict"]
print(f"VERDICT:       {verdict.upper()}")
print(f"  URL score:   {r['url_heuristic_score']}/100")
print(f"  DOM score:   {r['dom_anomaly_score']}/100")
print(f"  ML visual:   {r['ml_visual_score']}/100  <-- TRAINED MODEL")
print(f"  FINAL SCORE: {r['risk_score']}/100")

if r.get("matched_brand"):
    sim = r["visual_similarity"]
    print(f"  Matched:     {r['matched_brand']} ({sim:.1%} similarity)")
print(f"  Explanation: {r['explanation']}")
