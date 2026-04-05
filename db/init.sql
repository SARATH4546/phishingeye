-- CryptoPhishEye — Database Initialization Script
-- Run automatically by PostgreSQL Docker container on first start

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── Brands Table ─────────────────────────
CREATE TABLE IF NOT EXISTS brands (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    domain VARCHAR(255) UNIQUE NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    category VARCHAR(50) NOT NULL CHECK (category IN ('exchange', 'dex', 'wallet', 'defi', 'bank')),
    official_script_origins JSONB DEFAULT '[]'::jsonb,
    official_form_actions JSONB DEFAULT '[]'::jsonb,
    wallet_events_expected BOOLEAN DEFAULT false,
    faiss_index_ids JSONB DEFAULT '[]'::jsonb,
    last_scraped TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ── Seed Data: 10 MVP Brands ─────────────
INSERT INTO brands (domain, display_name, category, official_script_origins, official_form_actions, wallet_events_expected)
VALUES
    ('binance.com', 'Binance', 'exchange',
     '["bin.bnbstatic.com", "static.binance.com", "cdn.binance.com"]'::jsonb,
     '["accounts.binance.com", "www.binance.com"]'::jsonb,
     true),
    ('coinbase.com', 'Coinbase', 'exchange',
     '["static-assets.coinbase.com", "assets.coinbase.com", "cdn.coinbase.com"]'::jsonb,
     '["login.coinbase.com", "www.coinbase.com"]'::jsonb,
     true),
    ('metamask.io', 'MetaMask', 'wallet',
     '["cdn.metamask.io", "portfolio.metamask.io"]'::jsonb,
     '["metamask.io", "portfolio.metamask.io"]'::jsonb,
     true),
    ('uniswap.org', 'Uniswap', 'dex',
     '["app.uniswap.org", "cdn.uniswap.org"]'::jsonb,
     '["app.uniswap.org"]'::jsonb,
     true),
    ('opensea.io', 'OpenSea', 'exchange',
     '["static.opensea.io", "cdn.opensea.io"]'::jsonb,
     '["opensea.io", "api.opensea.io"]'::jsonb,
     true),
    ('kraken.com', 'Kraken', 'exchange',
     '["assets-cms.kraken.com", "static.kraken.com"]'::jsonb,
     '["www.kraken.com", "api.kraken.com"]'::jsonb,
     false),
    ('okx.com', 'OKX', 'exchange',
     '["static.okx.com", "cdn.okx.com"]'::jsonb,
     '["www.okx.com", "okx.com"]'::jsonb,
     true),
    ('bybit.com', 'Bybit', 'exchange',
     '["s1.bybit.com", "assets.bybit.com"]'::jsonb,
     '["www.bybit.com", "api2.bybit.com"]'::jsonb,
     true),
    ('trustwallet.com', 'Trust Wallet', 'wallet',
     '["cdn.trustwallet.com", "assets.trustwallet.com"]'::jsonb,
     '["trustwallet.com"]'::jsonb,
     true),
    ('phantom.app', 'Phantom', 'wallet',
     '["cdn.phantom.app", "static.phantom.app"]'::jsonb,
     '["phantom.app"]'::jsonb,
     true)
ON CONFLICT (domain) DO NOTHING;

-- ── Analysis Log Table (for metrics) ─────
CREATE TABLE IF NOT EXISTS analysis_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    domain VARCHAR(255) NOT NULL,
    url TEXT NOT NULL,
    risk_score INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    verdict VARCHAR(20) NOT NULL CHECK (verdict IN ('safe', 'suspicious', 'phishing')),
    matched_brand VARCHAR(255),
    visual_similarity REAL,
    latency_ms INTEGER,
    analyzed_at TIMESTAMP DEFAULT NOW()
);

-- Index for common queries
CREATE INDEX IF NOT EXISTS idx_analysis_log_domain ON analysis_log(domain);
CREATE INDEX IF NOT EXISTS idx_analysis_log_verdict ON analysis_log(verdict);
CREATE INDEX IF NOT EXISTS idx_analysis_log_analyzed_at ON analysis_log(analyzed_at DESC);

-- ── Done ─────────────────────────────────
SELECT 'CryptoPhishEye database initialized with ' || COUNT(*) || ' brands' AS status FROM brands;
