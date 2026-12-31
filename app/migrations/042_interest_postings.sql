-- Onaylanmış tahakkuk dönemi; aynı hesapta çakışan dönemler API'de reddedilir.
CREATE TABLE interest_postings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE RESTRICT,
    transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id) ON DELETE RESTRICT,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE RESTRICT,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    posted_date TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('card_late', 'term_deposit')),
    currency TEXT NOT NULL,
    principal_minor INTEGER NOT NULL CHECK (principal_minor > 0),
    annual_rate_bp INTEGER NOT NULL CHECK (annual_rate_bp >= 0),
    day_basis INTEGER NOT NULL CHECK (day_basis IN (360,365,366)),
    withholding_bp INTEGER NOT NULL CHECK (withholding_bp BETWEEN 0 AND 10000),
    principal_days INTEGER NOT NULL CHECK (principal_days >= 0),
    gross_minor INTEGER NOT NULL CHECK (gross_minor > 0),
    withholding_minor INTEGER NOT NULL CHECK (withholding_minor >= 0),
    net_minor INTEGER NOT NULL CHECK (net_minor > 0 AND net_minor = gross_minor - withholding_minor),
    fingerprint TEXT NOT NULL UNIQUE CHECK (length(fingerprint) = 64),
    UNIQUE(account_id,period_start,period_end),
    CHECK(period_start < period_end AND period_end <= posted_date)
);
CREATE INDEX idx_interest_postings_period ON interest_postings(account_id,period_start,period_end);
