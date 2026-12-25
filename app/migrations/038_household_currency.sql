-- Ailenin para birimi: tutarlar bu birimdedir, öteki para birimlerindeki varlıklar kurla buna çevrilir.
ALTER TABLE household ADD COLUMN currency TEXT NOT NULL DEFAULT 'TRY' CHECK (currency IN ('TRY', 'USD', 'EUR', 'GBP'));

-- Aile parası TL değilse TL de kuru tutulan bir para birimidir.
CREATE TABLE fx_rates_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    currency TEXT NOT NULL CHECK (currency IN ('TRY', 'USD', 'EUR', 'GBP')),
    rate_date TEXT NOT NULL,
    rate_micro INTEGER NOT NULL CHECK (rate_micro > 0),
    source TEXT NOT NULL DEFAULT 'elle',
    UNIQUE (currency, rate_date)
);
INSERT INTO fx_rates_new SELECT id, currency, rate_date, rate_micro, source FROM fx_rates;
DROP TABLE fx_rates;
ALTER TABLE fx_rates_new RENAME TO fx_rates;
