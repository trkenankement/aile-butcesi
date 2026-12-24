-- Aileden bağımsız yönetici hesabı, katılma istekleri ve üye yetkisi.
CREATE TABLE admin_account (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL
);

CREATE TABLE join_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Üye aile ayarlarını (kategoriler, bütçe oranları, ortak hesaplar, senaryolar) değiştirebilir mi.
ALTER TABLE members ADD COLUMN can_manage INTEGER NOT NULL DEFAULT 1 CHECK (can_manage IN (0, 1));

-- Beklenen kasa katkısı bu aydan itibaren geçerlidir; önceki aylar "eksik" sayılmaz (boşsa bütün aylar).
ALTER TABLE members ADD COLUMN kasa_expected_from TEXT;
