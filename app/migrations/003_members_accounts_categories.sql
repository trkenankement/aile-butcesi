-- Üye, hesap ve kategori tabloları. İşlemler bu tablolara kimlikle bağlanır;
-- eski metin sütunları kayıt anındaki adı saklamak için korunur.
CREATE TABLE members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    monthly_income_minor INTEGER NOT NULL DEFAULT 0 CHECK (monthly_income_minor >= 0),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL DEFAULT 'banka' CHECK (kind IN ('nakit', 'banka', 'ortak', 'kredi_karti', 'birikim', 'yatirim')),
    owner_member_id INTEGER REFERENCES members (id),
    payment_day INTEGER CHECK (payment_day IS NULL OR payment_day BETWEEN 1 AND 31),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    group_name TEXT NOT NULL,
    behavior TEXT NOT NULL CHECK (behavior IN ('expense', 'donation', 'reserve', 'investment_allocation', 'personal_goal', 'income')),
    rate_bp INTEGER NOT NULL DEFAULT 0 CHECK (rate_bp BETWEEN 0 AND 10000),
    sort_order INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Gereksinimlerdeki başlangıç kategorileri; oranlar baz puan (yüzde × 100).
INSERT INTO categories (name, group_name, behavior, rate_bp, sort_order) VALUES
    ('Kira ve Aidat', 'Temel İhtiyaçlar', 'expense', 2000, 10),
    ('Mutfak', 'Temel İhtiyaçlar', 'expense', 1200, 20),
    ('Ev İçi Diğer Giderler', 'Temel İhtiyaçlar', 'expense', 500, 30),
    ('Faturalar', 'Temel İhtiyaçlar', 'expense', 800, 40),
    ('Ulaşım ve Araç', 'Temel İhtiyaçlar', 'expense', 600, 50),
    ('Eğitim', 'Temel İhtiyaçlar', 'expense', 200, 60),
    ('Kedi', 'Temel İhtiyaçlar', 'expense', 200, 70),
    ('Harçlık', 'Temel İhtiyaçlar', 'expense', 300, 80),
    ('Kişisel Bakım', 'İstekler', 'expense', 300, 90),
    ('Tatil ve Eğlence', 'İstekler', 'expense', 500, 100),
    ('Dışarda Yemek', 'İstekler', 'expense', 300, 110),
    ('Hobi/Spor Aktiviteleri', 'İstekler', 'expense', 300, 120),
    ('Burs', 'İstekler', 'donation', 200, 130),
    ('Sağlık ve Acil Durum', 'Yatırım', 'reserve', 800, 140),
    ('Yatırım', 'Yatırım', 'investment_allocation', 1200, 150),
    ('Özel Hedefler', 'Yatırım', 'personal_goal', 600, 160),
    ('Düzenli gelir', 'Gelir', 'income', 0, 900),
    ('Ek gelir', 'Gelir', 'income', 0, 910);

-- Var olan işlemlerdeki adlardan üye, hesap ve eksik gider kategorilerini oluştur.
INSERT OR IGNORE INTO members (name)
    SELECT DISTINCT member_name FROM transactions;

INSERT OR IGNORE INTO accounts (name, kind)
    SELECT name,
        CASE
            WHEN name LIKE '%kart%' THEN 'kredi_karti'
            WHEN name LIKE '%akit%' THEN 'nakit'
            WHEN name LIKE '%ortak%' OR name LIKE '%Ortak%' OR name LIKE '%kasa%' OR name LIKE '%Kasa%' THEN 'ortak'
            WHEN name LIKE '%birikim%' OR name LIKE '%acil%' OR name LIKE '%vadeli%' THEN 'birikim'
            WHEN name LIKE '%yatırım%' OR name LIKE '%Yatırım%' THEN 'yatirim'
            ELSE 'banka'
        END
    FROM (
        SELECT account_name AS name FROM transactions
        UNION
        SELECT target_account_name FROM transactions WHERE target_account_name IS NOT NULL AND target_account_name <> ''
    );

INSERT OR IGNORE INTO categories (name, group_name, behavior, rate_bp, sort_order)
    SELECT DISTINCT category, 'Diğer', 'expense', 0, 500
    FROM transactions WHERE transaction_type = 'expense';

INSERT OR IGNORE INTO categories (name, group_name, behavior, rate_bp, sort_order)
    SELECT DISTINCT category, 'Gelir', 'income', 0, 950
    FROM transactions WHERE transaction_type = 'income';

ALTER TABLE transactions ADD COLUMN member_id INTEGER REFERENCES members (id);
ALTER TABLE transactions ADD COLUMN account_id INTEGER REFERENCES accounts (id);
ALTER TABLE transactions ADD COLUMN target_account_id INTEGER REFERENCES accounts (id);
ALTER TABLE transactions ADD COLUMN category_id INTEGER REFERENCES categories (id);

UPDATE transactions SET
    member_id = (SELECT id FROM members WHERE members.name = transactions.member_name),
    account_id = (SELECT id FROM accounts WHERE accounts.name = transactions.account_name),
    target_account_id = (SELECT id FROM accounts WHERE accounts.name = transactions.target_account_name),
    category_id = CASE WHEN transaction_type = 'transfer' THEN NULL
        ELSE (SELECT id FROM categories WHERE categories.name = transactions.category) END;

CREATE INDEX idx_transactions_member ON transactions (member_id);
CREATE INDEX idx_transactions_account ON transactions (account_id);
CREATE INDEX idx_transactions_category ON transactions (category_id);
