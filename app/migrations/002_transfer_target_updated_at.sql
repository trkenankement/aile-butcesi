-- Transferin hedef hesabı, son düzenleme zamanı ve tarih sıralaması için indeks.
ALTER TABLE transactions ADD COLUMN target_account_name TEXT;
ALTER TABLE transactions ADD COLUMN updated_at TEXT;
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions (transaction_date DESC, id DESC);
