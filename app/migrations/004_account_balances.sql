-- Hesap bakiyesi takibi: isteğe bağlı açılış bakiyesi. Bakiyesi izlenmeyen hesap için
-- uygulama bakiye ya da kart borcu hesapladığını iddia etmez.
ALTER TABLE accounts ADD COLUMN track_balance INTEGER NOT NULL DEFAULT 0 CHECK (track_balance IN (0, 1));
ALTER TABLE accounts ADD COLUMN opening_balance_minor INTEGER NOT NULL DEFAULT 0;
ALTER TABLE accounts ADD COLUMN opening_date TEXT;
