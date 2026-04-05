/**
 * CryptoPhishEye — Popup Script
 * Displays analysis results for the current tab.
 */

document.addEventListener('DOMContentLoaded', async () => {
  const scoreValue = document.getElementById('cpe-score-value');
  const ringProgress = document.getElementById('cpe-ring-progress');
  const verdictBadge = document.getElementById('cpe-verdict-badge');
  const verdictIcon = document.getElementById('cpe-verdict-icon');
  const verdictText = document.getElementById('cpe-verdict-text');
  const explanation = document.getElementById('cpe-explanation');
  const statusCard = document.getElementById('cpe-status-card');
  const detailsSection = document.getElementById('cpe-details');
  const rescanBtn = document.getElementById('cpe-rescan-btn');
  const settingsBtn = document.getElementById('cpe-settings-btn');

  // Detail elements
  const domainEl = document.getElementById('cpe-domain');
  const matchedBrandEl = document.getElementById('cpe-matched-brand');
  const visualSimEl = document.getElementById('cpe-visual-sim');
  const urlScoreEl = document.getElementById('cpe-url-score');
  const domScoreEl = document.getElementById('cpe-dom-score');
  const mlScoreEl = document.getElementById('cpe-ml-score');
  const latencyEl = document.getElementById('cpe-latency');

  // ── Get current tab's result ──────────────

  let currentTabId;

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    currentTabId = tab.id;

    // Show domain immediately
    const url = new URL(tab.url);
    domainEl.textContent = url.hostname;

    // Get stored result
    const response = await chrome.runtime.sendMessage({
      type: 'GET_RESULT',
      tabId: tab.id,
    });

    if (response && response.status === 'ok' && response.result) {
      displayResult(response.result);
    } else {
      showNoResult();
    }
  } catch (err) {
    console.error('[CPE:Popup] Error:', err);
    showError(err.message);
  }

  // ── Display Result ─────────────────────────

  function displayResult(result) {
    const { risk_score, verdict, matched_brand, visual_similarity,
            url_heuristic_score, dom_anomaly_score, ml_visual_score,
            explanation: explText, latency_ms } = result;

    // Score ring
    scoreValue.textContent = risk_score;
    const circumference = 2 * Math.PI * 42; // 264
    const offset = circumference - (risk_score / 100) * circumference;
    ringProgress.style.strokeDashoffset = offset;

    // Color based on verdict
    let color;
    switch (verdict) {
      case 'safe':
        color = '#10b981';
        verdictIcon.textContent = '✓';
        verdictText.textContent = 'Safe';
        verdictBadge.className = 'cpe-verdict-badge cpe-verdict-badge--safe';
        statusCard.className = 'cpe-card cpe-card--safe';
        break;
      case 'suspicious':
        color = '#f59e0b';
        verdictIcon.textContent = '⚠';
        verdictText.textContent = 'Suspicious';
        verdictBadge.className = 'cpe-verdict-badge cpe-verdict-badge--suspicious';
        statusCard.className = 'cpe-card cpe-card--suspicious';
        break;
      case 'phishing':
        color = '#ef4444';
        verdictIcon.textContent = '🚨';
        verdictText.textContent = 'Phishing';
        verdictBadge.className = 'cpe-verdict-badge cpe-verdict-badge--phishing';
        statusCard.className = 'cpe-card cpe-card--phishing';
        break;
    }

    ringProgress.style.stroke = color;
    scoreValue.style.color = color;

    // Explanation
    explanation.textContent = explText || 'Analysis complete.';

    // Details
    matchedBrandEl.textContent = matched_brand || 'None';
    visualSimEl.textContent = visual_similarity != null
      ? `${(visual_similarity * 100).toFixed(1)}%`
      : '—';
    urlScoreEl.textContent = url_heuristic_score ?? '—';
    domScoreEl.textContent = dom_anomaly_score ?? '—';
    mlScoreEl.textContent = ml_visual_score ?? '—';
    latencyEl.textContent = latency_ms != null ? `${latency_ms}ms` : '—';

    // Color sub-scores
    colorScore(urlScoreEl, url_heuristic_score);
    colorScore(domScoreEl, dom_anomaly_score);
    colorScore(mlScoreEl, ml_visual_score);

    detailsSection.style.display = 'flex';
  }

  function colorScore(el, score) {
    if (score == null) return;
    if (score >= 75) el.style.color = '#ef4444';
    else if (score >= 41) el.style.color = '#f59e0b';
    else el.style.color = '#10b981';
  }

  function showNoResult() {
    scoreValue.textContent = '—';
    verdictIcon.textContent = '🔍';
    verdictText.textContent = 'No Data';
    explanation.textContent = 'Navigate to a webpage to start analysis.';
    statusCard.className = 'cpe-card';
  }

  function showError(msg) {
    scoreValue.textContent = '!';
    verdictIcon.textContent = '❌';
    verdictText.textContent = 'Error';
    explanation.textContent = msg || 'An error occurred.';
    statusCard.className = 'cpe-card';
  }

  // ── Rescan Button ──────────────────────────

  rescanBtn.addEventListener('click', async () => {
    if (!currentTabId) return;

    rescanBtn.disabled = true;
    rescanBtn.innerHTML = '<span>⏳</span> Scanning...';

    try {
      const response = await chrome.runtime.sendMessage({
        type: 'RESCAN',
        tabId: currentTabId,
      });

      if (response && response.status === 'ok' && response.result) {
        displayResult(response.result);
      } else {
        showError('Rescan failed — no result returned');
      }
    } catch (err) {
      showError(err.message);
    } finally {
      rescanBtn.disabled = false;
      rescanBtn.innerHTML = '<span>🔄</span> Re-scan Page';
    }
  });

  // ── Settings Button (placeholder) ──────────

  settingsBtn.addEventListener('click', () => {
    // TODO: Open settings page for API URL configuration
    chrome.tabs.create({ url: 'chrome://extensions' });
  });
});
