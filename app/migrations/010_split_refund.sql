-- Bölünmüş işlem: aynı ödemenin parçaları aynı split_group değerini (ilk parçanın kimliği) taşır.
-- İade: eksi tutarlı gider kaydıdır; kategori harcamasını düşürür, parayı hesaba geri koyar.
-- refund_of, iadesi yapılan harcamayı gösterir (isteğe bağlı).
ALTER TABLE transactions ADD COLUMN split_group INTEGER;
ALTER TABLE transactions ADD COLUMN refund_of INTEGER REFERENCES transactions (id) ON DELETE SET NULL;
CREATE INDEX idx_transactions_split ON transactions (split_group) WHERE split_group IS NOT NULL;
CREATE INDEX idx_transactions_refund ON transactions (refund_of) WHERE refund_of IS NOT NULL;
