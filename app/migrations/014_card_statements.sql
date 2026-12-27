-- Kredi kartında hesap kesim günü ve limit.
ALTER TABLE accounts ADD COLUMN statement_day INTEGER CHECK (statement_day IS NULL OR statement_day BETWEEN 1 AND 31);
ALTER TABLE accounts ADD COLUMN credit_limit_minor INTEGER CHECK (credit_limit_minor IS NULL OR credit_limit_minor >= 0);
