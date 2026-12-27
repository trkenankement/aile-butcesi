-- Yıllık planda yalnız eklenen yıllar görünür; yeni yıl, bir önceki yılın oranlarıyla "Yıl ekle"den açılır.
CREATE TABLE plan_years (
    year INTEGER PRIMARY KEY CHECK (year BETWEEN 2000 AND 2100)
);
INSERT OR IGNORE INTO plan_years (year)
    SELECT DISTINCT CAST(substr(transaction_date, 1, 4) AS INTEGER) FROM transactions
    WHERE substr(transaction_date, 1, 4) BETWEEN '2000' AND strftime('%Y', 'now', 'localtime');
INSERT OR IGNORE INTO plan_years (year) SELECT DISTINCT year FROM year_rates;
INSERT OR IGNORE INTO plan_years (year) SELECT year FROM year_closings WHERE year BETWEEN 2000 AND 2100;
INSERT OR IGNORE INTO plan_years (year) VALUES (CAST(strftime('%Y', 'now', 'localtime') AS INTEGER));

-- Maaş gibi beklenen gelirle karşılaştırılan tür; adı değiştirilebilsin diye işaretle tanınır.
ALTER TABLE categories ADD COLUMN is_regular INTEGER NOT NULL DEFAULT 0 CHECK (is_regular IN (0, 1));
UPDATE categories SET is_regular = 1 WHERE behavior = 'income' AND name = 'Düzenli gelir';

UPDATE categories SET name = 'Evcil Hayvan'
    WHERE name = 'Kedi' AND NOT EXISTS (SELECT 1 FROM categories WHERE lower(name) = 'evcil hayvan');

-- Özel Hedefler artık kişinin kendisi için yaptığı harcamadır: aile kasasında kutusu olmaz.
-- Bağlı hesaplar ve içlerindeki para olduğu gibi kalır.
UPDATE accounts SET saving_category_id = NULL
    WHERE saving_category_id IN (SELECT id FROM categories WHERE behavior = 'personal_goal');
UPDATE categories SET group_name = 'İstekler' WHERE behavior = 'personal_goal' AND group_name = 'Yatırım';

-- Kategori ya aileye aittir ya kişiseldir; kişisel kategorinin bütçesi üyelere eşit bölünür.
UPDATE categories SET is_family = CASE behavior
    WHEN 'reserve' THEN 1 WHEN 'investment_allocation' THEN 1
    WHEN 'personal_goal' THEN 0 WHEN 'income' THEN 0 ELSE is_family END;

-- Nakit: yatırım hesabında varlığa dönmeden tutulan para (birim fiyatı hep 1 TL).
ALTER TABLE assets ADD COLUMN is_cash INTEGER NOT NULL DEFAULT 0 CHECK (is_cash IN (0, 1));
