-- AMANAH Lite database schema (SQLite)
-- All money amounts are stored as INTEGER Rupiah (no decimals) to avoid rounding errors.

CREATE TABLE IF NOT EXISTS companies (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    name                 TEXT    NOT NULL,
    industry             TEXT    NOT NULL,
    year_established     INTEGER NOT NULL,
    business_description TEXT,
    created_at           TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS financing_applications (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id           INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    requested_amount     INTEGER NOT NULL CHECK (requested_amount > 0),
    akad                 TEXT    NOT NULL CHECK (akad IN ('Murabahah', 'Musyarakah', 'Mudharabah', 'Ijarah')),
    purpose              TEXT    NOT NULL,
    asset_description    TEXT,              -- required for Murabahah / Ijarah (asset-based contracts)
    tenor_months         INTEGER NOT NULL CHECK (tenor_months BETWEEN 1 AND 360),
    expected_margin_pct  REAL,              -- annual margin (Murabahah) or ujrah-equivalent (Ijarah)
    bank_nisbah_pct      REAL,              -- bank's profit-sharing ratio (Musyarakah / Mudharabah)
    status               TEXT    NOT NULL DEFAULT 'Draft',
    created_at           TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS financial_statements (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id           INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    year                 INTEGER NOT NULL,
    -- Income statement
    revenue              INTEGER NOT NULL,
    cogs                 INTEGER,
    operating_expenses   INTEGER,
    net_profit           INTEGER NOT NULL,
    -- Balance sheet
    current_assets       INTEGER,
    current_liabilities  INTEGER,
    total_assets         INTEGER,
    total_liabilities    INTEGER,
    equity               INTEGER,
    UNIQUE (company_id, year)
);

CREATE TABLE IF NOT EXISTS projections (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id           INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    year                 INTEGER NOT NULL,
    revenue              INTEGER NOT NULL,
    expenses             INTEGER,              -- total projected costs (COGS + operating)
    net_profit           INTEGER NOT NULL,
    assumptions          TEXT,                 -- the company's stated reason for the numbers
    UNIQUE (company_id, year)
);

-- Officer decisions on risk flags. Append-only: a new row for every decision.
CREATE TABLE IF NOT EXISTS flag_reviews (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id       INTEGER NOT NULL REFERENCES financing_applications(id) ON DELETE CASCADE,
    flag_key             TEXT    NOT NULL,
    flag_title           TEXT    NOT NULL,
    severity             TEXT    NOT NULL,
    evidence             TEXT    NOT NULL,     -- snapshot of what the officer saw
    decision             TEXT    NOT NULL CHECK (decision IN ('Accepted', 'Needs follow-up', 'Dismissed')),
    reason               TEXT    NOT NULL,
    reviewer             TEXT    NOT NULL,
    created_at           TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Every AI call (live or saved example), with the exact input and output.
CREATE TABLE IF NOT EXISTS ai_logs (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id       INTEGER NOT NULL REFERENCES financing_applications(id) ON DELETE CASCADE,
    source               TEXT    NOT NULL,     -- 'live' or 'example'
    model                TEXT    NOT NULL,
    language             TEXT    NOT NULL,
    facts_sheet          TEXT    NOT NULL,     -- exactly what the AI was given
    output               TEXT,                 -- JSON, null if the call failed
    checks               TEXT,                 -- JSON results of the post-checks
    error                TEXT,
    created_at           TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
