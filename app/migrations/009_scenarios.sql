-- Gelir düşüşü senaryoları: aile gelirinin ne kadar düşeceği, varsa ek gelir (ör. işsizlik maaşı)
-- ve her kategori için kesinti oranı. Kesinti 0 ise kategori korunur, 10000 (%100) ise durdurulur.
CREATE TABLE scenarios (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
    income_drop_bp INTEGER NOT NULL DEFAULT 5000 CHECK (income_drop_bp BETWEEN 0 AND 10000),
    extra_income_minor INTEGER NOT NULL DEFAULT 0 CHECK (extra_income_minor >= 0),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE scenario_rules (
    scenario_id INTEGER NOT NULL REFERENCES scenarios (id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories (id) ON DELETE CASCADE,
    cut_bp INTEGER NOT NULL CHECK (cut_bp BETWEEN 1 AND 10000),
    PRIMARY KEY (scenario_id, category_id)
);

-- Önceki sürümdeki örnek senaryo kayıtlı senaryoya dönüşür (yalnız kategoriler varsa).
INSERT INTO scenarios (name, income_drop_bp, note)
SELECT 'İşsizlik', 5000, 'Örnek: aile gelirinde %50 düşüş'
WHERE EXISTS (SELECT 1 FROM categories WHERE behavior <> 'income');

INSERT INTO scenario_rules (scenario_id, category_id, cut_bp)
SELECT s.id, c.id, CASE c.name WHEN 'Tatil ve Eğlence' THEN 10000 ELSE 5000 END
FROM scenarios s JOIN categories c
WHERE s.name = 'İşsizlik'
  AND c.name IN ('Tatil ve Eğlence', 'Dışarda Yemek', 'Hobi/Spor Aktiviteleri', 'Yatırım', 'Özel Hedefler');
