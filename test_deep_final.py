"""
CryptoPhishEye — Deep System Test (Timeout-Safe Edition)
Senior QA — covers DOM, URL, ML, brands, adversarial, contracts, phishing regression.
"""

import base64, io, json, time, traceback
from pathlib import Path
import httpx
from PIL import Image, ImageDraw

API = "http://127.0.0.1:8000"
ANALYZE = f"{API}/api/v1/analyze"
CLIENT = httpx.Client(timeout=60)  # 60s timeout for CPU inference

PASS = FAIL = WARN = 0
TESTS = []

def test(name, cond, detail="", warn_only=False):
    global PASS, FAIL, WARN
    if cond:
        PASS += 1; TESTS.append(("PASS", name, detail))
        print(f"  ✅ {name}" + (f" — {detail}" if detail else ""))
    elif warn_only:
        WARN += 1; TESTS.append(("WARN", name, detail))
        print(f"  ⚠️  {name}" + (f" — {detail}" if detail else ""))
    else:
        FAIL += 1; TESTS.append(("FAIL", name, detail))
        print(f"  ❌ {name}" + (f" — {detail}" if detail else ""))

def mk(w=224, h=224, c=(30,30,60)):
    img = Image.new("RGB",(w,h),c); buf=io.BytesIO(); img.save(buf,format="PNG")
    return base64.b64encode(buf.getvalue()).decode()

def brand_b64(brand):
    d = Path(f"data/brand_screenshots/{brand}")
    imgs = list(d.glob("*.png"))
    if not imgs: return mk()
    img = Image.open(imgs[0]).convert("RGB").resize((224,224))
    buf = io.BytesIO(); img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()

def req(domain="test.com", **kw):
    p = {"url":f"https://{domain}","domain":domain,"page_title":"Test",
         "external_scripts":[],"form_actions":[],"has_wallet_events":False,
         "screenshot_b64":mk(),"timestamp":"2025-04-04T18:00:00"}
    p.update(kw); return CLIENT.post(ANALYZE, json=p).json()


print("╔══════════════════════════════════════════════════════════╗")
print("║  CryptoPhishEye — Deep System Test (Senior QA, 35 yrs) ║")
print("╚══════════════════════════════════════════════════════════╝")

start = time.time()

# ═══ SUITE A: DOM Analysis ═══════════════════════════════════
print("\n" + "═"*60 + "\nSUITE A: DOM Analysis — 10 Edge Cases\n" + "═"*60)

r = req("binance.com", has_wallet_events=True)
test("A1: Wallet on known brand = dom 0", r["dom_anomaly_score"]==0, f"dom={r['dom_anomaly_score']}")

r = req("random-dex.io", has_wallet_events=True)
test("A2: Wallet on unknown = flagged", r["dom_anomaly_score"]>0, f"dom={r['dom_anomaly_score']}")

r = req("mega-exchange.com", external_scripts=["https://cdn.binance.com/x.js","https://assets.coinbase.com/y.js"], has_wallet_events=True)
test("A3: Multi-brand CDN on fake = flagged", r["dom_anomaly_score"]>=20, f"dom={r['dom_anomaly_score']}")

r = req("binance.com", external_scripts=["https://cdn.binance.com/bundle.js"])
test("A4: Brand CDN on own domain = clean", r["dom_anomaly_score"]==0, f"dom={r['dom_anomaly_score']}")

r = req("coinbase-verify.com", form_actions=["https://steal.xyz/grab"], has_wallet_events=True)
test("A5: External form + wallet = flagged", r["dom_anomaly_score"]>=20, f"dom={r['dom_anomaly_score']}")

r = req("normal-site.com", form_actions=["https://normal-site.com/login"])
test("A6: Same-domain form = low score", r["dom_anomaly_score"]<=10, f"dom={r['dom_anomaly_score']}")

r = req("clean-blog.com")
test("A7: Empty DOM = 0", r["dom_anomaly_score"]==0, f"dom={r['dom_anomaly_score']}")

r = req("app.binance.com", has_wallet_events=True, url="https://app.binance.com")
test("A8: Subdomain of brand = safe", r["dom_anomaly_score"]==0, f"dom={r['dom_anomaly_score']}")

r = req("script-heavy.com", external_scripts=[f"https://cdn{i}.example.com/s{i}.js" for i in range(100)])
test("A9: 100 scripts handled", r is not None, f"dom={r['dom_anomaly_score']}")

r = req("evil.com", url="https://binance.com/fake")
test("A10: URL/domain mismatch handled", r is not None, f"score={r['risk_score']}")


# ═══ SUITE B: Homograph & Punycode ═══════════════════════════
print("\n" + "═"*60 + "\nSUITE B: Homograph / Punycode / Brand Impersonation\n" + "═"*60)

r = req("xn--binance-9s5a.com")
test("B1: Punycode xn-- detected", r["url_heuristic_score"]>=15, f"url={r['url_heuristic_score']}")

for dom, label in [("b1nance.com","b1nance"),("c0inbase.com","c0inbase"),("metamask.l0","metamask.l0"),("un1swap.org","un1swap"),("0pensea.io","0pensea")]:
    r = req(dom, has_wallet_events=True)
    test(f"B2: {label} char-sub detected", r["url_heuristic_score"]>=10, f"url={r['url_heuristic_score']}")

for dom in ["binance-login.com","coinbase-wallet-verify.com","metamask-connect.io","uniswap-swap-now.org","opensea-nft-claim.com"]:
    r = req(dom, has_wallet_events=True)
    test(f"B3: {dom} hyphen-impersonation", r["url_heuristic_score"]>=15, f"url={r['url_heuristic_score']}")

for dom in ["binance.com","coinbase.com","metamask.io","uniswap.org","opensea.io"]:
    r = req(dom)
    test(f"B4: {dom} NOT false-flagged", r["url_heuristic_score"]==0, f"url={r['url_heuristic_score']}")


# ═══ SUITE C: URL Heuristic Completeness ══════════════════════
print("\n" + "═"*60 + "\nSUITE C: URL Heuristic — All 10 Checks\n" + "═"*60)

r = req("sketchy.com", url="https://sketchy.com" + "/a"*200)
test("C1: Long URL (400+ chars)", r["url_heuristic_score"]>=5, f"url={r['url_heuristic_score']}")

r = req("http-only.com", url="http://http-only.com/login")
test("C2: HTTP no HTTPS", r["url_heuristic_score"]>=10, f"url={r['url_heuristic_score']}")

r = req("192.168.1.100", url="http://192.168.1.100/wallet")
test("C3: IP as domain", r["url_heuristic_score"]>=20, f"url={r['url_heuristic_score']}")

for tld in [".xyz",".tk",".ml",".ga",".cf",".gq",".pw",".top",".work",".click"]:
    r = req(f"site{tld}")
    test(f"C4: TLD {tld} flagged", r["url_heuristic_score"]>=5, f"url={r['url_heuristic_score']}")

for kw in ["login","verify","secure","confirm","wallet","connect","airdrop","claim"]:
    r = req("unknown.com", url=f"https://unknown.com/{kw}")
    test(f"C5: Path /{kw}", r["url_heuristic_score"]>=5, f"url={r['url_heuristic_score']}")

r = req("google.com")
test("C6: Clean .com = 0", r["url_heuristic_score"]==0, f"url={r['url_heuristic_score']}")

r = req("a.b.c.d.e.f.evil.com")
test("C7: Deep subdomain", r["url_heuristic_score"]>=10, f"url={r['url_heuristic_score']}")


# ═══ SUITE D: Score Boundaries ═════════════════════════════════
print("\n" + "═"*60 + "\nSUITE D: Score Boundaries & Verdict Mapping\n" + "═"*60)

for dom in ["binance.com","evil.xyz","google.com","metamask-verify.tk"]:
    r = req(dom, has_wallet_events=(dom!="google.com"))
    test(f"D1: {dom} score in [0,100]", 0<=r["risk_score"]<=100, f"score={r['risk_score']}")
    test(f"D2: {dom} valid verdict", r["verdict"] in ("safe","suspicious","phishing"), f"v={r['verdict']}")

r = req("check.com", has_wallet_events=True)
test("D3: url_score >= 0", r["url_heuristic_score"]>=0)
test("D4: dom_score >= 0", r["dom_anomaly_score"]>=0)
test("D5: ml_score >= 0", r["ml_visual_score"]>=0)
test("D6: similarity in [0,1]", 0<=r["visual_similarity"]<=1.0)
test("D7: latency > 0", r["latency_ms"]>0)


# ═══ SUITE E: ML Visual — All 10 Brands ═══════════════════════
print("\n" + "═"*60 + "\nSUITE E: ML Visual — All 10 Brands Self-Match & Impersonation\n" + "═"*60)

ALL_BRANDS = ["binance.com","bybit.com","coinbase.com","kraken.com","metamask.io",
              "okx.com","opensea.io","phantom.app","trustwallet.com","uniswap.org"]

for brand in ALL_BRANDS:
    b = brand_b64(brand)
    r = req(brand, screenshot_b64=b, has_wallet_events=True)
    test(f"E1: {brand} on own domain → ml=0", r["ml_visual_score"]==0, f"ml={r['ml_visual_score']}")

for brand in ALL_BRANDS[:5]:
    b = brand_b64(brand)
    fake = f"{brand.split('.')[0]}-fake.xyz"
    r = req(fake, screenshot_b64=b, has_wallet_events=True)
    test(f"E2: {brand} on {fake} → detected", r["ml_visual_score"]>0, f"ml={r['ml_visual_score']}, matched={r.get('matched_brand')}")

for c in [(0,0,0),(255,255,255),(128,128,128)]:
    r = req(f"solid-{c[0]}.com", screenshot_b64=mk(c=c))
    test(f"E3: Solid {c} no false alarm", r["ml_visual_score"]<=60, f"ml={r['ml_visual_score']}")


# ═══ SUITE F: All 10 Brands Registry ═══════════════════════════
print("\n" + "═"*60 + "\nSUITE F: All 10 Brands Known-Safe\n" + "═"*60)

for brand in ALL_BRANDS:
    r = req(brand, has_wallet_events=True)
    test(f"F: {brand} = safe", r["verdict"]=="safe" and r["risk_score"]==0, f"score={r['risk_score']}")


# ═══ SUITE G: Adversarial Inputs ═══════════════════════════════
print("\n" + "═"*60 + "\nSUITE G: Adversarial & Malformed Inputs\n" + "═"*60)

r = req("unicode-tëst.com")
test("G1: Unicode domain OK", r is not None)

r = req("a"*60+".com")
test("G2: Long domain (63 chars) OK", r is not None)

r = req("test.com", page_title="")
test("G3: Empty page title OK", r is not None)

r = req("test.com", page_title="X"*1000)
test("G4: Long title (1000 chars) OK", r is not None)

r = req("test.com", external_scripts=["https://evil.com/<script>alert(1)</script>"])
test("G5: XSS in script URL OK", r is not None)

r = req("test.com", form_actions=["javascript:alert(document.cookie)"])
test("G6: javascript: form action OK", r is not None)

r = req("test-uri.com", screenshot_b64=f"data:image/png;base64,{mk()}")
test("G7: data: URI prefix stripped", r is not None and r.get("risk_score") is not None)

big = [f"https://cdn{i}.evil.com/s{i}.js" for i in range(500)]
r = req("big-scripts.com", external_scripts=big)
test("G8: 500 scripts handled", r is not None)

p = {"url":"https://null.com","domain":"null.com","page_title":"Null","external_scripts":[],
     "form_actions":[],"has_wallet_events":False,"screenshot_b64":mk(),
     "timestamp":"2025-04-04T18:00:00","favicon_url":None}
r = CLIENT.post(ANALYZE, json=p).json()
test("G9: null favicon_url OK", r is not None)

# Validation tests
status = CLIENT.post(ANALYZE, json={"url":"https://test.com"}).status_code
test("G10: Missing fields = 422", status==422)

status = CLIENT.post(ANALYZE, json={}).status_code
test("G11: Empty body = 422", status==422)

status = CLIENT.post(ANALYZE, json={"url":"x","domain":"x","page_title":"x","screenshot_b64":"abc","timestamp":"x"}).status_code
test("G12: Short screenshot = 422", status==422)


# ═══ SUITE H: Response Contract ════════════════════════════════
print("\n" + "═"*60 + "\nSUITE H: Response Contract Validation\n" + "═"*60)

r = req("contract.com", has_wallet_events=True)
for f in ["risk_score","verdict","matched_brand","visual_similarity","url_heuristic_score","dom_anomaly_score","ml_visual_score","explanation","latency_ms","cached"]:
    test(f"H: Field '{f}' present", f in r)

test("H: verdict in valid set", r["verdict"] in ("safe","suspicious","phishing"))
test("H: explanation non-empty", len(r.get("explanation",""))>0)
test("H: risk_score is int", isinstance(r["risk_score"], int))
test("H: cached is bool", isinstance(r["cached"], bool))


# ═══ SUITE I: Real Phishing Regression ══════════════════════════
print("\n" + "═"*60 + "\nSUITE I: Real-World Phishing Regression\n" + "═"*60)

r = CLIENT.post(ANALYZE, json={
    "url":"https://binance-airdrop-claim.xyz/connect","domain":"binance-airdrop-claim.xyz",
    "page_title":"Claim 5 BTC","external_scripts":["https://cdn.binance.com/sdk.js"],
    "form_actions":["https://evil-drain.com/steal"],"has_wallet_events":True,
    "screenshot_b64":brand_b64("binance.com"),"timestamp":"2025-04-04T18:00:00"
}).json()
test("I1: Airdrop scam score >= 40", r["risk_score"]>=40, f"score={r['risk_score']}, v={r['verdict']}")
test("I1b: ML matched binance", r.get("matched_brand")=="binance.com", f"matched={r.get('matched_brand')}")

r = CLIENT.post(ANALYZE, json={
    "url":"https://metamask-update.tk/verify","domain":"metamask-update.tk",
    "page_title":"MetaMask Update","external_scripts":[],
    "form_actions":["https://drain.xyz/submit"],"has_wallet_events":True,
    "screenshot_b64":brand_b64("metamask.io"),"timestamp":"2025-04-04T18:00:00"
}).json()
test("I2: Fake MetaMask update score >= 40", r["risk_score"]>=40, f"score={r['risk_score']}, v={r['verdict']}")

r = CLIENT.post(ANALYZE, json={
    "url":"http://blnance.com/wallet/connect","domain":"blnance.com",
    "page_title":"Binance","external_scripts":["https://cdn.binance.com/app.js"],
    "form_actions":["https://evil.xyz/drain"],"has_wallet_events":True,
    "screenshot_b64":brand_b64("binance.com"),"timestamp":"2025-04-04T18:00:00"
}).json()
test("I3: Typosquat blnance all signals", r["risk_score"]>=30, f"score={r['risk_score']}, url={r['url_heuristic_score']}, dom={r['dom_anomaly_score']}, ml={r['ml_visual_score']}")

r = CLIENT.post(ANALYZE, json={
    "url":"https://www.google.com/search?q=binance","domain":"www.google.com",
    "page_title":"binance - Google Search","external_scripts":["https://gstatic.com/app.js"],
    "form_actions":["https://www.google.com/search"],"has_wallet_events":False,
    "screenshot_b64":mk(),"timestamp":"2025-04-04T18:00:00"
}).json()
test("I4: Google search for 'binance' = safe", r["verdict"]=="safe", f"score={r['risk_score']}")


# ═══ SUITE J: Cache Deep Behavior ══════════════════════════════
print("\n" + "═"*60 + "\nSUITE J: Cache Behavior\n" + "═"*60)

uid = f"cache-{int(time.time())}.com"
r1 = req(uid)
test("J1: First req not cached", r1["cached"]==False)

r2 = req(uid)
test("J2: Second req cached", r2["cached"]==True)
test("J3: Cached score matches", r1["risk_score"]==r2["risk_score"])

# Swagger
status = CLIENT.get(f"{API}/docs").status_code
test("J4: Swagger docs accessible", status==200)

status = CLIENT.get(f"{API}/openapi.json").status_code
test("J5: OpenAPI schema accessible", status==200)


# ═══ FINAL REPORT ══════════════════════════════════════════════
elapsed = time.time() - start
total = PASS + FAIL + WARN
print()
print("═"*60)
print("FINAL DEEP TEST RESULTS")
print("═"*60)
print(f"  Total:   {total}")
print(f"  ✅ Pass:  {PASS}")
print(f"  ❌ Fail:  {FAIL}")
print(f"  ⚠️  Warn:  {WARN}")
print(f"  Rate:    {PASS / max(PASS + FAIL, 1) * 100:.1f}%")
print(f"  Time:    {elapsed:.1f}s")
print()
if FAIL > 0:
    print("FAILED TESTS:")
    for s, n, d in TESTS:
        if s == "FAIL": print(f"  ❌ {n} — {d}")
    print()
if WARN > 0:
    print("WARNINGS:")
    for s, n, d in TESTS:
        if s == "WARN": print(f"  ⚠️  {n} — {d}")
    print()
if FAIL == 0:
    print("🎉 ALL CRITICAL TESTS PASSED! System is production-ready.")
print("═"*60)
