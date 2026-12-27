-- Aile kasası: kasa sayılan hesaplar (ortak hesaplar baştan işaretli) ve isteğe bağlı aylık beklenen katkı.
ALTER TABLE accounts ADD COLUMN is_kasa INTEGER NOT NULL DEFAULT 0 CHECK (is_kasa IN (0, 1));
UPDATE accounts SET is_kasa = 1 WHERE kind = 'ortak';
ALTER TABLE members ADD COLUMN kasa_expected_minor INTEGER CHECK (kasa_expected_minor IS NULL OR kasa_expected_minor >= 0);
