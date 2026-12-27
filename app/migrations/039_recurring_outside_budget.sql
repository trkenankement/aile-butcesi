-- Bütçe dışı tek seferlik gelir tekrar ediyorsa sonraki aylarda da bütçe dışında kalır.
ALTER TABLE recurring ADD COLUMN outside_budget INTEGER NOT NULL DEFAULT 0 CHECK (outside_budget IN (0, 1));

-- Eskiden işaret kurala geçmiyordu; kuralı başlatan ilk kayıttan alınır.
UPDATE recurring SET outside_budget = 1 WHERE transaction_type = 'income' AND 1 = (
    SELECT t.outside_budget FROM transactions t WHERE t.recurring_id = recurring.id ORDER BY t.id LIMIT 1);
