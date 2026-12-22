-- İlk şema: elle girilen gelir, gider ve transfer kayıtları.
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    member_name TEXT NOT NULL,
    account_name TEXT NOT NULL,
    transaction_date TEXT NOT NULL,
    amount_minor INTEGER NOT NULL,
    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('income', 'expense', 'transfer')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
