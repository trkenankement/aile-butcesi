-- Explicit local owner consent. Restores never re-arm an automatic payment.
CREATE TABLE interest_auto_rules (
    account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
    owner_member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    rule_fingerprint TEXT NOT NULL CHECK (length(rule_fingerprint)=64),
    category_fingerprint TEXT NOT NULL CHECK (length(category_fingerprint)=64),
    enabled_date TEXT NOT NULL,
    maturity_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('scheduled','completed','blocked','expired','revoked')),
    error TEXT,
    CHECK (enabled_date < maturity_date)
);
CREATE INDEX idx_interest_auto_due ON interest_auto_rules(status,maturity_date);
ALTER TABLE interest_postings ADD COLUMN posting_mode TEXT NOT NULL DEFAULT 'manual' CHECK (posting_mode IN ('manual','automatic'));
ALTER TABLE interest_postings ADD COLUMN authorized_member_id INTEGER REFERENCES members(id) ON DELETE RESTRICT;
ALTER TABLE interest_postings ADD COLUMN authorized_date TEXT;
