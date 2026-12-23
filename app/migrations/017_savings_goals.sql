-- Birikim hedefleri. member_id boşsa aile hedefidir. account_id doluysa ilerleme hesabın bakiyesinden,
-- boşsa goal_entries kayıtlarının toplamından hesaplanır (bu kayıtlar para hareketi oluşturmaz).
CREATE TABLE goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    member_id INTEGER REFERENCES members (id),
    target_minor INTEGER NOT NULL CHECK (target_minor > 0),
    target_date TEXT,
    account_id INTEGER REFERENCES accounts (id),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE goal_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id INTEGER NOT NULL REFERENCES goals (id) ON DELETE CASCADE,
    entry_date TEXT NOT NULL,
    amount_minor INTEGER NOT NULL CHECK (amount_minor <> 0),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_goal_entries_goal ON goal_entries (goal_id, entry_date);
