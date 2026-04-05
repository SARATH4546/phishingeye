/**
 * CryptoPhishEye — Risk Overlay Utility
 * Standalone overlay injection module (used when injecting via chrome.scripting.executeScript).
 * This is a simplified version — the full overlay logic lives in content_script.js.
 */

(function () {
  'use strict';

  /**
   * Inject a risk overlay banner into the current page.
   * @param {Object} result - AnalyzeResponse from the API
   */
  function injectRiskOverlay(result) {
    // Remove existing
    const existing = document.getElementById('cpe-risk-overlay-standalone');
    if (existing) existing.remove();

    const { risk_score, verdict, matched_brand } = result;

    let bgColor, icon, message;

    if (verdict === 'safe') {
      bgColor = '#0d9488';
      icon = '✓';
      message = matched_brand
        ? `Site verified — matches ${matched_brand}`
        : 'No suspicious patterns detected';
    } else if (verdict === 'suspicious') {
      bgColor = '#d97706';
      icon = '⚠';
      message = 'Suspicious — verify URL before proceeding';
    } else {
      bgColor = '#dc2626';
      icon = '🚨';
      message = 'PHISHING DETECTED — Do not interact';
    }

    const banner = document.createElement('div');
    banner.id = 'cpe-risk-overlay-standalone';
    banner.style.cssText = `
      position: fixed; top: 0; left: 0; right: 0; z-index: 2147483647;
      background: ${bgColor}; color: white; padding: 10px 20px;
      font-family: -apple-system, sans-serif; font-size: 14px; font-weight: 600;
      display: flex; align-items: center; gap: 8px;
      box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    `;
    banner.innerHTML = `<span>${icon}</span><span>${message}</span><span style="margin-left:auto;opacity:0.7;font-size:12px;">Score: ${risk_score}</span>`;

    document.body.prepend(banner);
  }

  // Expose globally for chrome.scripting.executeScript
  window.__CPE_injectOverlay = injectRiskOverlay;
})();
