-- Hazır kategorinin adındaki yazım hatası; kullanıcının değiştirdiği ada dokunulmaz.
UPDATE categories SET name = 'Dışarıda Yemek'
WHERE name = 'Dışarda Yemek' AND NOT EXISTS (SELECT 1 FROM categories WHERE name = 'Dışarıda Yemek');

-- Hesaba gelen aktarmalar bütün satırlar gezilmeden bulunsun.
CREATE INDEX IF NOT EXISTS idx_transactions_target ON transactions(target_account_id) WHERE target_account_id IS NOT NULL;
