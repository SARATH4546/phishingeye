/**
 * CryptoPhishEye — Content Script
 * Runs on every page at document_idle.
 *
 * 1. Extracts DOM metadata via DOMExtractor
 * 2. Notifies service worker that page is loaded
 * 3. Listens for overlay injection commands
 */

(function () {
  'use strict';

  // Guard against double-injection
  if (window.__CPE_CONTENT_LOADED__) return;
  window.__CPE_CONTENT_LOADED__ = true;

  // ── 1. Extract DOM data and notify service worker ──
  const pageData = DOMExtractor.extractPageData();

  chrome.runtime.sendMessage(
    {
      type: 'PAGE_LOADED',
      payload: pageData,
    },
    (response) => {
      if (chrome.runtime.lastError) {
        console.warn('[CPE] Service worker message failed:', chrome.runtime.lastError.message);
        return;
      }
      if (response && response.status === 'received') {
        console.log('[CPE] Page data sent to service worker');
      }
    }
  );

  // ── 2. Listen for commands from service worker ──
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    switch (message.type) {
      case 'EXTRACT_DOM':
        // Re-extract fresh DOM data on demand
        const freshData = DOMExtractor.extractPageData();
        sendResponse({ status: 'ok', payload: freshData });
        break;

      case 'INJECT_OVERLAY':
        // Inject risk overlay into page
        _injectOverlay(message.payload);
        sendResponse({ status: 'ok' });
        break;

      case 'INJECT_WALLET_HOOKS':
        // Inject wallet transaction interceptor
        _injectWalletHooks(message.riskScore);
        sendResponse({ status: 'ok' });
        break;

      case 'GET_STATUS':
        sendResponse({
          status: 'ok',
          loaded: true,
          url: window.location.href,
        });
        break;

      default:
        sendResponse({ status: 'unknown_command' });
    }
    return true; // Keep message channel open for async responses
  });

  // ── 3. Overlay Injection ──
  function _injectOverlay(analysisResult) {
    // Remove existing overlay if present
    const existing = document.getElementById('cpe-risk-overlay');
    if (existing) existing.remove();

    const { risk_score, verdict, matched_brand, explanation } = analysisResult;

    const overlay = document.createElement('div');
    overlay.id = 'cpe-risk-overlay';

    // Style based on verdict
    let bgColor, textColor, icon, message;

    switch (verdict) {
      case 'safe':
        bgColor = 'linear-gradient(135deg, #0d9488, #10b981)';
        textColor = '#ffffff';
        icon = '✓';
        message = matched_brand
          ? `Site verified — matches ${matched_brand} brand profile`
          : 'No suspicious patterns detected';
        break;

      case 'suspicious':
        bgColor = 'linear-gradient(135deg, #d97706, #f59e0b)';
        textColor = '#ffffff';
        icon = '⚠';
        message = 'Suspicious — visual similarity detected. Verify URL before proceeding.';
        break;

      case 'phishing':
        bgColor = 'linear-gradient(135deg, #dc2626, #ef4444)';
        textColor = '#ffffff';
        icon = '🚨';
        message = 'PHISHING DETECTED — Wallet connection BLOCKED. Do not interact.';
        break;
    }

    overlay.innerHTML = `
      <div style="
        position: fixed;
        top: 0;
        left: 0;
        right: 0;
        z-index: 2147483647;
        background: ${bgColor};
        color: ${textColor};
        padding: 12px 20px;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        font-size: 14px;
        font-weight: 600;
        display: flex;
        align-items: center;
        justify-content: space-between;
        box-shadow: 0 4px 20px rgba(0,0,0,0.3);
        animation: cpe-slide-down 0.3s ease-out;
      ">
        <div style="display: flex; align-items: center; gap: 10px;">
          <span style="font-size: 20px;">${icon}</span>
          <span>${message}</span>
          <span style="
            background: rgba(255,255,255,0.2);
            padding: 2px 8px;
            border-radius: 10px;
            font-size: 12px;
            margin-left: 8px;
          ">Score: ${risk_score}/100</span>
        </div>
        <button id="cpe-dismiss-btn" style="
          background: rgba(255,255,255,0.2);
          border: 1px solid rgba(255,255,255,0.4);
          color: ${textColor};
          padding: 4px 12px;
          border-radius: 4px;
          cursor: pointer;
          font-size: 12px;
          font-weight: 600;
        ">✕</button>
      </div>
      <style>
        @keyframes cpe-slide-down {
          from { transform: translateY(-100%); opacity: 0; }
          to { transform: translateY(0); opacity: 1; }
        }
      </style>
    `;

    document.body.prepend(overlay);

    // Dismiss button
    document.getElementById('cpe-dismiss-btn').addEventListener('click', () => {
      if (verdict === 'phishing') {
        // Phishing: require explicit acknowledgment
        _showPhishingAck(overlay);
      } else {
        overlay.remove();
      }
    });

    // Phishing: inject blocking overlay
    if (verdict === 'phishing') {
      _injectPhishingBlocker();
    }
  }

  function _injectPhishingBlocker() {
    const blocker = document.createElement('div');
    blocker.id = 'cpe-phishing-blocker';
    blocker.innerHTML = `
      <div style="
        position: fixed;
        top: 0; left: 0; right: 0; bottom: 0;
        z-index: 2147483646;
        background: rgba(0, 0, 0, 0.85);
        display: flex;
        align-items: center;
        justify-content: center;
        backdrop-filter: blur(5px);
      ">
        <div style="
          background: #1a1a2e;
          border: 2px solid #dc2626;
          border-radius: 16px;
          padding: 40px;
          max-width: 500px;
          text-align: center;
          font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
          color: #ffffff;
          box-shadow: 0 0 60px rgba(220, 38, 38, 0.3);
        ">
          <div style="font-size: 64px; margin-bottom: 16px;">🚨</div>
          <h2 style="margin: 0 0 12px; font-size: 24px; color: #ef4444;">Phishing Site Detected</h2>
          <p style="margin: 0 0 24px; font-size: 14px; color: #a0a0b0; line-height: 1.6;">
            CryptoPhishEye has detected that this website is attempting to impersonate
            a legitimate crypto platform. <strong>Wallet connections have been blocked</strong>
            to protect your assets.
          </p>
          <button id="cpe-ack-phishing" style="
            background: linear-gradient(135deg, #dc2626, #b91c1c);
            color: white;
            border: none;
            padding: 12px 32px;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 700;
            cursor: pointer;
            text-transform: uppercase;
            letter-spacing: 1px;
          ">I understand the risk — continue anyway</button>
          <p style="margin: 16px 0 0; font-size: 11px; color: #666;">
            Warning: Proceeding may expose your wallet to theft.
          </p>
        </div>
      </div>
    `;
    document.body.appendChild(blocker);

    document.getElementById('cpe-ack-phishing').addEventListener('click', () => {
      blocker.remove();
      // Don't remove the red banner — user acknowledged risk
    });
  }

  function _showPhishingAck(overlay) {
    // Replace dismiss button with acknowledgment
    const btn = overlay.querySelector('#cpe-dismiss-btn');
    if (btn) {
      btn.textContent = 'I understand the risk';
      btn.style.background = 'rgba(255,255,255,0.3)';
      btn.addEventListener('click', () => overlay.remove(), { once: true });
    }
  }

  // ── 4. Wallet Hooks Injection ──
  function _injectWalletHooks(riskScore) {
    if (riskScore < 75) return; // Only hook for phishing-level risk

    const script = document.createElement('script');
    script.src = chrome.runtime.getURL('utils/wallet_hooks.js');
    script.dataset.cpeRiskScore = riskScore;
    (document.head || document.documentElement).appendChild(script);
  }

  console.log('[CPE] Content script loaded for', window.location.hostname);
})();
