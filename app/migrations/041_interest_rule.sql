-- İsteğe bağlı faiz tahmini; eski hesaplarda kapalı.
ALTER TABLE accounts ADD COLUMN interest_rule TEXT DEFAULT NULL CHECK (interest_rule IS NULL OR length(interest_rule) BETWEEN 2 AND 400);
