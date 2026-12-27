-- İkramiye, miras, satış gibi tek seferlik gelir: hesaba girer ama aylık bütçeyi ve kişisel sınırları büyütmez.
ALTER TABLE transactions ADD COLUMN outside_budget INTEGER NOT NULL DEFAULT 0 CHECK (outside_budget IN (0, 1));

-- Yılın, önceki yıla göre ortalama enflasyonu; raporda önceki yıl bu yılın parasıyla da gösterilir.
CREATE TABLE inflation_rates (
    year INTEGER PRIMARY KEY CHECK (year BETWEEN 2000 AND 2100),
    rate_bp INTEGER NOT NULL CHECK (rate_bp BETWEEN -5000 AND 100000)
);
