-- Varlık fiyatlarının TEFAS, Yahoo Finance ya da CoinGecko'dan alınması.
ALTER TABLE assets ADD COLUMN price_source TEXT NOT NULL DEFAULT 'elle' CHECK (price_source IN ('elle', 'tefas', 'yahoo', 'coingecko'));
ALTER TABLE assets ADD COLUMN price_code TEXT;
-- Otomatik alınan fiyat birim × 10^10 olarak saklanır (fonlarda 6, kriptoda daha çok ondalık); boşsa price_minor kullanılır.
ALTER TABLE asset_prices ADD COLUMN price_e10 INTEGER CHECK (price_e10 IS NULL OR price_e10 > 0);
