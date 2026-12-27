-- Alım satımda kuruştan küçük birim fiyat (fon, kripto) ve bedelsiz / bölünme ile birleştirme.
CREATE TABLE investment_trades_new (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id INTEGER NOT NULL REFERENCES assets (id),
    trade_type TEXT NOT NULL CHECK (trade_type IN ('buy', 'sell', 'dividend', 'fee', 'bonus', 'merge')),
    trade_date TEXT NOT NULL,
    quantity_micro INTEGER NOT NULL DEFAULT 0 CHECK (quantity_micro >= 0),
    price_minor INTEGER NOT NULL DEFAULT 0 CHECK (price_minor >= 0),
    amount_minor INTEGER NOT NULL DEFAULT 0 CHECK (amount_minor >= 0),
    fee_minor INTEGER NOT NULL DEFAULT 0 CHECK (fee_minor >= 0),
    fx_rate_micro INTEGER NOT NULL DEFAULT 1000000 CHECK (fx_rate_micro > 0),
    note TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    -- Birim fiyat × 10^10; boşsa price_minor kullanılır.
    price_e10 INTEGER CHECK (price_e10 IS NULL OR price_e10 > 0)
);
INSERT INTO investment_trades_new (id, asset_id, trade_type, trade_date, quantity_micro, price_minor, amount_minor, fee_minor, fx_rate_micro, note, created_at)
SELECT id, asset_id, trade_type, trade_date, quantity_micro, price_minor, amount_minor, fee_minor, fx_rate_micro, note, created_at FROM investment_trades;
DROP TABLE investment_trades;
ALTER TABLE investment_trades_new RENAME TO investment_trades;
CREATE INDEX idx_trades_asset ON investment_trades (asset_id, trade_date, id);
