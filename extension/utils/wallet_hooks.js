/**
 * CryptoPhishEye — Wallet Transaction Hooks
 * Intercepts MetaMask and WalletConnect calls when on a phishing site.
 *
 * IMPORTANT: This script runs in the PAGE context (not content script),
 * injected as a web_accessible_resource via <script> tag.
 * It can intercept window.ethereum.request() calls.
 */

(function () {
  'use strict';

  const riskScore = parseInt(
    document.currentScript?.dataset?.cpeRiskScore || '0',
    10
  );

  if (riskScore < 75) return; // Only intercept for phishing-level risk

  console.warn('[CPE:WalletHooks] Phishing protection active — risk score:', riskScore);

  // ── MetaMask Interception ──────────────────

  const DANGEROUS_METHODS = [
    'eth_sendTransaction',
    'personal_sign',
    'eth_signTypedData',
    'eth_signTypedData_v3',
    'eth_signTypedData_v4',
    'eth_sign',
    'wallet_addEthereumChain',
    'wallet_switchEthereumChain',
  ];

  function interceptEthereum() {
    if (typeof window.ethereum === 'undefined') return;

    const originalRequest = window.ethereum.request.bind(window.ethereum);

    window.ethereum.request = async function (args) {
      const method = args?.method || '';

      if (DANGEROUS_METHODS.includes(method)) {
        console.warn(`[CPE:WalletHooks] Blocked: ${method}`);

        // Show blocking modal
        const proceed = await showBlockingModal(method, args);

        if (!proceed) {
          throw new Error(
            'CryptoPhishEye blocked this transaction — phishing site detected'
          );
        }
      }

      return originalRequest(args);
    };

    console.log('[CPE:WalletHooks] MetaMask request interceptor installed');
  }

  // ── WalletConnect Interception ─────────────

  function interceptWalletConnect() {
    // Intercept wc: URI handling
    const originalOpen = window.open;
    window.open = function (url, ...args) {
      if (typeof url === 'string' && url.startsWith('wc:')) {
        console.warn('[CPE:WalletHooks] Blocked WalletConnect URI:', url);
        showBlockingModal('WalletConnect', { uri: url });
        return null;
      }
      return originalOpen.call(this, url, ...args);
    };

    // Intercept link clicks with wc: protocol
    document.addEventListener(
      'click',
      (e) => {
        const link = e.target.closest('a[href^="wc:"]');
        if (link) {
          e.preventDefault();
          e.stopPropagation();
          console.warn('[CPE:WalletHooks] Blocked WalletConnect link');
          showBlockingModal('WalletConnect', { uri: link.href });
        }
      },
      true
    );
  }

  // ── Blocking Modal ─────────────────────────

  function showBlockingModal(method, args) {
    return new Promise((resolve) => {
      // Remove existing modal if any
      const existingModal = document.getElementById('cpe-wallet-block-modal');
      if (existingModal) existingModal.remove();

      const modal = document.createElement('div');
      modal.id = 'cpe-wallet-block-modal';
      modal.innerHTML = `
        <div style="
          position: fixed;
          top: 0; left: 0; right: 0; bottom: 0;
          z-index: 2147483647;
          background: rgba(0, 0, 0, 0.9);
          display: flex;
          align-items: center;
          justify-content: center;
          backdrop-filter: blur(8px);
          animation: cpe-fade-in 0.2s ease-out;
        ">
          <div style="
            background: linear-gradient(145deg, #1a1a2e, #16213e);
            border: 2px solid #ff3333;
            border-radius: 20px;
            padding: 40px;
            max-width: 480px;
            width: 90%;
            text-align: center;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            color: #ffffff;
            box-shadow: 0 0 80px rgba(255, 51, 51, 0.25);
          ">
            <div style="font-size: 56px; margin-bottom: 16px;">🛡️</div>
            <h2 style="margin: 0 0 8px; font-size: 22px; color: #ff4444;">
              Transaction Blocked
            </h2>
            <p style="margin: 0 0 8px; font-size: 13px; color: #ff8888; font-weight: 600;">
              Method: ${method}
            </p>
            <p style="margin: 0 0 24px; font-size: 14px; color: #a0a0b8; line-height: 1.6;">
              CryptoPhishEye has detected this is a <strong style="color: #ff4444;">phishing website</strong>.
              This transaction has been blocked to protect your wallet.
              <br><br>
              <strong>Do not sign any transactions on this site.</strong>
            </p>
            <div style="display: flex; gap: 12px; justify-content: center;">
              <button id="cpe-block-cancel" style="
                background: linear-gradient(135deg, #10b981, #059669);
                color: white;
                border: none;
                padding: 12px 28px;
                border-radius: 10px;
                font-size: 14px;
                font-weight: 700;
                cursor: pointer;
                flex: 1;
              ">✓ Block Transaction (Safe)</button>
              <button id="cpe-block-proceed" style="
                background: transparent;
                color: #666;
                border: 1px solid #333;
                padding: 12px 20px;
                border-radius: 10px;
                font-size: 12px;
                cursor: pointer;
              ">Proceed Anyway</button>
            </div>
          </div>
        </div>
        <style>
          @keyframes cpe-fade-in {
            from { opacity: 0; }
            to { opacity: 1; }
          }
        </style>
      `;

      document.body.appendChild(modal);

      document.getElementById('cpe-block-cancel').addEventListener('click', () => {
        modal.remove();
        resolve(false); // Block the transaction
      });

      document.getElementById('cpe-block-proceed').addEventListener('click', () => {
        modal.remove();
        resolve(true); // Allow (user's choice)
      });
    });
  }

  // ── Initialize ─────────────────────────────

  // Wait for ethereum to be injected
  if (window.ethereum) {
    interceptEthereum();
  } else {
    // MetaMask injects window.ethereum asynchronously
    Object.defineProperty(window, 'ethereum', {
      configurable: true,
      set(provider) {
        Object.defineProperty(window, 'ethereum', {
          value: provider,
          writable: true,
          configurable: true,
        });
        interceptEthereum();
      },
    });
  }

  interceptWalletConnect();

  console.log('[CPE:WalletHooks] Wallet protection hooks active');
})();
