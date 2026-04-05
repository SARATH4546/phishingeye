/**
 * CryptoPhishEye — DOM Extractor
 * Extracts page metadata for phishing analysis:
 *   - Page title, favicon, external scripts, form actions
 *   - Wallet event listener detection (MetaMask / WalletConnect)
 *
 * Runs in content script context (has DOM access).
 */

// eslint-disable-next-line no-unused-vars
const DOMExtractor = (() => {
  'use strict';

  /**
   * Extract all page data needed for analysis.
   * @returns {Object} Structured page metadata
   */
  function extractPageData() {
    return {
      url: window.location.href,
      domain: window.location.hostname,
      page_title: document.title || '',
      favicon_url: _getFaviconUrl(),
      external_scripts: _getExternalScripts(),
      form_actions: _getFormActions(),
      has_wallet_events: _detectWalletEvents(),
      timestamp: new Date().toISOString(),
    };
  }

  /**
   * Get the page's favicon URL.
   */
  function _getFaviconUrl() {
    // Check <link rel="icon"> tags
    const iconLinks = document.querySelectorAll(
      'link[rel="icon"], link[rel="shortcut icon"], link[rel="apple-touch-icon"]'
    );
    for (const link of iconLinks) {
      if (link.href) return link.href;
    }
    // Fallback to /favicon.ico
    return `${window.location.origin}/favicon.ico`;
  }

  /**
   * Get all external script source URLs.
   */
  function _getExternalScripts() {
    const scripts = document.querySelectorAll('script[src]');
    const urls = [];
    scripts.forEach((script) => {
      try {
        const url = new URL(script.src, window.location.origin);
        // Only include cross-origin scripts
        if (url.origin !== window.location.origin) {
          urls.push(url.href);
        }
      } catch (e) {
        // Skip malformed URLs
      }
    });
    return urls;
  }

  /**
   * Get all form action URLs.
   */
  function _getFormActions() {
    const forms = document.querySelectorAll('form[action]');
    const actions = [];
    forms.forEach((form) => {
      try {
        const action = form.getAttribute('action');
        if (action && action !== '#' && action !== '') {
          const url = new URL(action, window.location.origin);
          actions.push(url.href);
        }
      } catch (e) {
        // Skip malformed URLs
      }
    });
    return actions;
  }

  /**
   * Detect if the page has wallet-related event listeners or objects.
   * Checks for MetaMask (window.ethereum) and WalletConnect.
   */
  function _detectWalletEvents() {
    // Check for MetaMask / injected Web3 provider
    if (typeof window.ethereum !== 'undefined') {
      return true;
    }

    // Check for WalletConnect modal or scripts
    if (document.querySelector('[class*="walletconnect"]')) {
      return true;
    }

    // Check for wallet-related script sources
    const scripts = document.querySelectorAll('script[src]');
    for (const script of scripts) {
      const src = (script.src || '').toLowerCase();
      if (
        src.includes('walletconnect') ||
        src.includes('web3modal') ||
        src.includes('ethers') ||
        src.includes('web3.min')
      ) {
        return true;
      }
    }

    // Check for wallet connect buttons
    const walletButtons = document.querySelectorAll(
      'button[class*="connect"], button[class*="wallet"], [data-testid*="wallet"]'
    );
    if (walletButtons.length > 0) {
      return true;
    }

    return false;
  }

  return { extractPageData };
})();
