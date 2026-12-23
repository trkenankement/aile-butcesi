-- Yıllık plan: kapatılan yılın oranları dondurulur, kalan tutar sonraki yılın yatırım tahsisine aktarılır.
CREATE TABLE year_closings (
    year INTEGER PRIMARY KEY CHECK (year BETWEEN 2000 AND 2100),
    closed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    income_minor INTEGER NOT NULL,
    allocated_minor INTEGER NOT NULL,
    spent_minor INTEGER NOT NULL,
    leftover_minor INTEGER NOT NULL,
    transfer_minor INTEGER NOT NULL CHECK (transfer_minor >= 0),
    target_category_id INTEGER REFERENCES categories (id)
);

CREATE TABLE plan_rates (
    year INTEGER NOT NULL REFERENCES year_closings (year) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories (id),
    rate_bp INTEGER NOT NULL CHECK (rate_bp BETWEEN 0 AND 10000),
    PRIMARY KEY (year, category_id)
);
