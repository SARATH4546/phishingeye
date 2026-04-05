/**
 * CryptoPhishEye — Background Service Worker (MV3)
 *
 * Responsibilities:
 * 1. Receive PAGE_LOADED from content script
 * 2. Capture screenshot via chrome.tabs.captureVisibleTab
 * 3. Resize to 224×224 via OffscreenDocument
 * 4. Check local cache (chrome.storage.local)
 * 5. POST to /analyze API
 * 6. Inject risk overlay + wallet hooks via content script
 */

const API_BASE_URL = 'http://127.0.0.1:8000/api/v1';
const CACHE_TTL_MS = 10 * 60 * 1000; // 10 minutes

// ── Message Handler ──────────────────────────

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === 'PAGE_LOADED') {
    handlePageLoaded(message.payload, sender.tab)
      .then(() => sendResponse({ status: 'received' }))
      .catch((err) => {
        console.error('[CPE:SW] Error handling page:', err);
        sendResponse({ status: 'error', error: err.message });
      });
    return true; // Async response
  }

  if (message.type === 'RESCAN') {
    handleRescan(message.tabId)
      .then((result) => sendResponse({ status: 'ok', result }))
      .catch((err) => sendResponse({ status: 'error', error: err.message }));
    return true;
  }

  if (message.type === 'GET_RESULT') {
    getResultForTab(message.tabId)
      .then((result) => sendResponse({ status: 'ok', result }))
      .catch((err) => sendResponse({ status: 'error', error: err.message }));
    return true;
  }
});

// ── Core Analysis Flow ───────────────────────

async function handlePageLoaded(pageData, tab) {
  if (!tab || !tab.id) {
    console.warn('[CPE:SW] No tab info — skipping');
    return;
  }

  const domain = pageData.domain;

  // Skip non-http pages
  if (!pageData.url.startsWith('http')) {
    console.log('[CPE:SW] Skipping non-http:', pageData.url);
    return;
  }

  // Skip extension/chrome pages
  if (domain === '' || pageData.url.startsWith('chrome') || pageData.url.startsWith('chrome-extension')) {
    return;
  }

  console.log('[CPE:SW] Analyzing:', domain);

  // 1. Check cache
  const cached = await getCachedResult(domain);
  if (cached) {
    console.log('[CPE:SW] Cache HIT for', domain, '→ score:', cached.risk_score);
    await applyResult(tab.id, cached);
    return;
  }

  // 2. Capture screenshot (optional — URL/DOM analysis works without it)
  let screenshotB64;
  try {
    screenshotB64 = await captureAndResize(tab.id);
  } catch (err) {
    console.warn('[CPE:SW] Screenshot skipped:', err.message);
    // Create a tiny 1x1 blank PNG as fallback — backend will still do URL+DOM analysis
    screenshotB64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==';
  }

  // 3. Build request payload
  const payload = {
    url: pageData.url,
    domain: pageData.domain,
    page_title: pageData.page_title,
    favicon_url: pageData.favicon_url,
    external_scripts: pageData.external_scripts || [],
    form_actions: pageData.form_actions || [],
    has_wallet_events: pageData.has_wallet_events || false,
    screenshot_b64: screenshotB64,
    timestamp: pageData.timestamp || new Date().toISOString(),
  };

  // 4. Call API
  let result;
  try {
    result = await callAnalyzeAPI(payload);
  } catch (err) {
    console.error('[CPE:SW] API call failed:', err.message);
    // Retry once
    try {
      await new Promise((r) => setTimeout(r, 1000));
      result = await callAnalyzeAPI(payload);
    } catch (retryErr) {
      console.error('[CPE:SW] Retry failed:', retryErr.message);
      return;
    }
  }

  // 5. Cache result
  await cacheResult(domain, result);

  // 6. Apply result (overlay + hooks)
  await applyResult(tab.id, result);

  // 7. Store for popup
  await storeTabResult(tab.id, result);
}

// ── Screenshot Capture ───────────────────────

async function captureAndResize(tabId) {
  // Capture visible tab as JPEG (much smaller than PNG)
  const dataUrl = await chrome.tabs.captureVisibleTab(null, {
    format: 'jpeg',
    quality: 50,
  });

  // Extract raw base64 (strip data:image/jpeg;base64, prefix)
  const b64 = dataUrl.split(',')[1];
  console.log('[CPE:SW] Screenshot captured, size:', Math.round(b64.length / 1024), 'KB');
  return b64;
}

// ── API Call ──────────────────────────────────

async function callAnalyzeAPI(payload) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 15000); // 15s timeout

  try {
    const response = await fetch(`${API_BASE_URL}/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(`API error ${response.status}: ${errorText}`);
    }

    return await response.json();
  } catch (err) {
    clearTimeout(timeoutId);
    throw err;
  }
}

// ── Cache (chrome.storage.local) ─────────────

async function getCachedResult(domain) {
  const key = `cpe:${domain}`;
  const data = await chrome.storage.local.get(key);

  if (data[key]) {
    const cached = data[key];
    const age = Date.now() - cached._cachedAt;

    if (age < CACHE_TTL_MS) {
      return cached;
    }

    // Expired — remove
    await chrome.storage.local.remove(key);
  }

  return null;
}

async function cacheResult(domain, result) {
  // Never cache phishing verdicts
  if (result.verdict === 'phishing') return;

  const key = `cpe:${domain}`;
  await chrome.storage.local.set({
    [key]: { ...result, _cachedAt: Date.now() },
  });
}

async function storeTabResult(tabId, result) {
  await chrome.storage.local.set({
    [`cpe:tab:${tabId}`]: { ...result, _storedAt: Date.now() },
  });
}

async function getResultForTab(tabId) {
  const key = `cpe:tab:${tabId}`;
  const data = await chrome.storage.local.get(key);
  return data[key] || null;
}

// ── Apply Result (Overlay + Hooks) ───────────

async function applyResult(tabId, result) {
  try {
    // Inject overlay
    await chrome.tabs.sendMessage(tabId, {
      type: 'INJECT_OVERLAY',
      payload: result,
    });

    // Inject wallet hooks if phishing
    if (result.risk_score >= 75) {
      await chrome.tabs.sendMessage(tabId, {
        type: 'INJECT_WALLET_HOOKS',
        riskScore: result.risk_score,
      });
    }
  } catch (err) {
    console.warn('[CPE:SW] Failed to inject overlay:', err.message);
  }
}

// ── Rescan ───────────────────────────────────

async function handleRescan(tabId) {
  // Clear cache for this tab's domain
  const tab = await chrome.tabs.get(tabId);
  const url = new URL(tab.url);
  const domain = url.hostname;

  await chrome.storage.local.remove(`cpe:${domain}`);
  await chrome.storage.local.remove(`cpe:tab:${tabId}`);

  // Re-extract DOM
  const response = await chrome.tabs.sendMessage(tabId, { type: 'EXTRACT_DOM' });
  if (response && response.payload) {
    await handlePageLoaded(response.payload, tab);
    return getResultForTab(tabId);
  }

  return null;
}

console.log('[CPE:SW] Service worker initialized');
