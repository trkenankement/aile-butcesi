-- Giriş (isteğe bağlı PIN), paylaşım tercihi ve "aile harcaması" işareti.
ALTER TABLE members ADD COLUMN pin_hash TEXT;
ALTER TABLE members ADD COLUMN share_details TEXT NOT NULL DEFAULT 'none' CHECK (share_details IN ('none', 'categories', 'all'));
ALTER TABLE members ADD COLUMN share_wealth INTEGER NOT NULL DEFAULT 0 CHECK (share_wealth IN (0, 1));

-- share_details = 'categories' iken satır ayrıntısı açılan kategoriler.
CREATE TABLE member_shares (
    member_id INTEGER NOT NULL REFERENCES members (id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories (id) ON DELETE CASCADE,
    PRIMARY KEY (member_id, category_id)
);

-- Aile harcamasını herkes görür. Kategorideki değer yeni işlemin varsayılanıdır.
ALTER TABLE categories ADD COLUMN is_family INTEGER NOT NULL DEFAULT 0 CHECK (is_family IN (0, 1));
ALTER TABLE transactions ADD COLUMN is_family INTEGER NOT NULL DEFAULT 0 CHECK (is_family IN (0, 1));
ALTER TABLE recurring ADD COLUMN is_family INTEGER NOT NULL DEFAULT 0 CHECK (is_family IN (0, 1));

UPDATE categories SET is_family = 1
    WHERE behavior IN ('expense', 'donation') AND group_name = 'Temel İhtiyaçlar' AND name NOT LIKE 'Harçlık%';
UPDATE transactions SET is_family = 1 WHERE transaction_type = 'expense'
    AND (account_id IN (SELECT id FROM accounts WHERE is_kasa = 1) OR category_id IN (SELECT id FROM categories WHERE is_family = 1));
UPDATE recurring SET is_family = 1 WHERE transaction_type = 'expense'
    AND (account_id IN (SELECT id FROM accounts WHERE is_kasa = 1) OR category_id IN (SELECT id FROM categories WHERE is_family = 1));
