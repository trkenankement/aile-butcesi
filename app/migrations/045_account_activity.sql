-- Hesabın etkinlik değişiklikleri yerel günle kaydedilir; eski kayıtlara tarih uydurulmaz.
CREATE TABLE IF NOT EXISTS account_activity (
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    effective_date TEXT NOT NULL CHECK (length(effective_date) = 10 AND date(effective_date) IS NOT NULL AND date(effective_date) = effective_date),
    active INTEGER NOT NULL CHECK (active IN (0, 1)),
    prior_visible INTEGER NOT NULL CHECK (prior_visible IN (0, 1)),
    PRIMARY KEY (account_id, effective_date)
);
