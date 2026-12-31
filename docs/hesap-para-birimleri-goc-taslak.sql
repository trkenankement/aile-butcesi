-- 046_account_currency.sql göçünün aday kopyası; yalnız testler okur, app/migrations altına taşımayın.
-- Testte schema 40 üzerinde uygulanır, mevcut tutarların hiçbirini değiştirmez.
ALTER TABLE accounts ADD COLUMN currency TEXT CHECK (currency IN ('TRY', 'USD', 'EUR', 'GBP'));
UPDATE accounts SET currency = COALESCE((SELECT currency FROM household WHERE id = 1), 'TRY');

ALTER TABLE transactions ADD COLUMN source_currency TEXT CHECK (source_currency IN ('TRY', 'USD', 'EUR', 'GBP'));
ALTER TABLE transactions ADD COLUMN target_currency TEXT CHECK (target_currency IN ('TRY', 'USD', 'EUR', 'GBP'));
ALTER TABLE transactions ADD COLUMN reporting_currency TEXT CHECK (reporting_currency IN ('TRY', 'USD', 'EUR', 'GBP'));
ALTER TABLE transactions ADD COLUMN source_native_minor INTEGER;
ALTER TABLE transactions ADD COLUMN target_native_minor INTEGER CHECK (target_native_minor > 0);
ALTER TABLE transactions ADD COLUMN transfer_rate_micro INTEGER CHECK (transfer_rate_micro > 0);
ALTER TABLE transactions ADD COLUMN transfer_rate_date TEXT;
ALTER TABLE transactions ADD COLUMN source_reporting_rate_micro INTEGER CHECK (source_reporting_rate_micro > 0);
ALTER TABLE transactions ADD COLUMN source_reporting_rate_date TEXT;
ALTER TABLE transactions ADD COLUMN target_reporting_rate_micro INTEGER CHECK (target_reporting_rate_micro > 0);
ALTER TABLE transactions ADD COLUMN target_reporting_rate_date TEXT;
ALTER TABLE transactions ADD COLUMN target_reporting_minor INTEGER CHECK (target_reporting_minor > 0);

UPDATE transactions SET
    source_currency = COALESCE((SELECT currency FROM household WHERE id = 1), 'TRY'),
    reporting_currency = COALESCE((SELECT currency FROM household WHERE id = 1), 'TRY'),
    source_native_minor = amount_minor,
    source_reporting_rate_micro = 1000000,
    source_reporting_rate_date = transaction_date;
UPDATE transactions SET
    target_currency = reporting_currency,
    target_native_minor = amount_minor,
    transfer_rate_micro = 1000000,
    transfer_rate_date = transaction_date,
    target_reporting_rate_micro = 1000000,
    target_reporting_rate_date = transaction_date,
    target_reporting_minor = amount_minor
WHERE transaction_type = 'transfer';
