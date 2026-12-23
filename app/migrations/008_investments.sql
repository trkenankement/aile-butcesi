-- Yatırım kayıtları: varlık, alım/satım/temettü/masraf işlemleri, elle girilen fiyat ve döviz kuru.
-- Adetler milyonda bir hassasiyetle (adet × 1.000.000), tutarlar varlığın para biriminde kuruş/sent olarak tutulur.
CREATE TABLE assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    symbol TEXT,
    asset_type TEXT NOT NULL CHECK (asset_type IN ('hisse', 'fon', 'etf', 'altin', 'doviz', 'kripto', 'tahvil', 'diger')),
    currency TEXT NOT NULL DEFAULT 'TRY' CHECK (currency IN ('TRY', 'USD', 'EUR', 'GBP')),
    owner_member_id INTEGER REFERENCES members (id),
    account_id INTEGER REFERENCES accounts (id),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE investment_trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL REFERENCES assets (id),
    trade_type TEXT NOT NULL CHECK (trade_type IN ('buy', 'sell', 'dividend', 'fee')),
    trade_date TEXT NOT NULL,
    quantity_micro INTEGER NOT NULL DEFAULT 0 CHECK (quantity_micro >= 0),
    price_minor INTEGER NOT NULL DEFAULT 0 CHECK (price_minor >= 0),
    amount_minor INTEGER NOT NULL DEFAULT 0 CHECK (amount_minor >= 0),
    fee_minor INTEGER NOT NULL DEFAULT 0 CHECK (fee_minor >= 0),
    fx_rate_micro INTEGER NOT NULL DEFAULT 1000000 CHECK (fx_rate_micro > 0),
    note TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_trades_asset ON investment_trades (asset_id, trade_date, id);

CREATE TABLE asset_prices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL REFERENCES assets (id) ON DELETE CASCADE,
    price_date TEXT NOT NULL,
    price_minor INTEGER NOT NULL CHECK (price_minor > 0),
    source TEXT NOT NULL DEFAULT 'elle',
    UNIQUE (asset_id, price_date)
);

CREATE TABLE fx_rates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'EUR', 'GBP')),
    rate_date TEXT NOT NULL,
    rate_micro INTEGER NOT NULL CHECK (rate_micro > 0),
    source TEXT NOT NULL DEFAULT 'elle',
    UNIQUE (currency, rate_date)
);
