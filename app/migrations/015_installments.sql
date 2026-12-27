-- Taksitli alışveriş: her ayın taksiti ayrı bir giderdir; aynı alışverişin satırları
-- installment_group değerini (ilk taksitin kimliği) taşır.
ALTER TABLE transactions ADD COLUMN installment_group INTEGER;
ALTER TABLE transactions ADD COLUMN installment_no INTEGER CHECK (installment_no IS NULL OR installment_no >= 1);
ALTER TABLE transactions ADD COLUMN installment_count INTEGER CHECK (installment_count IS NULL OR installment_count BETWEEN 2 AND 36);
CREATE INDEX idx_transactions_installment ON transactions (installment_group) WHERE installment_group IS NOT NULL;
