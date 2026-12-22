-- Tekrar eden işlemler (kira, aidat, fatura, abonelik, maaş). Uygulama kendiliğinden
-- kayıt atmaz: vadesi gelen işlem kullanıcı "Kaydet" dediğinde işlemlere eklenir.
CREATE TABLE recurring (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('income', 'expense', 'transfer')),
    amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
    member_id INTEGER NOT NULL REFERENCES members (id),
    account_id INTEGER NOT NULL REFERENCES accounts (id),
    target_account_id INTEGER REFERENCES accounts (id),
    category_id INTEGER REFERENCES categories (id),
    frequency TEXT NOT NULL CHECK (frequency IN ('weekly', 'monthly', 'yearly')),
    anchor_day INTEGER NOT NULL CHECK (anchor_day BETWEEN 1 AND 31),
    next_date TEXT NOT NULL,
    end_date TEXT,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE transactions ADD COLUMN recurring_id INTEGER REFERENCES recurring (id);
CREATE INDEX idx_recurring_next ON recurring (active, next_date);
CREATE INDEX idx_transactions_recurring ON transactions (recurring_id);
