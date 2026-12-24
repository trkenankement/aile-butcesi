-- Roller: yönetici, kimin ailenin hangi bilgisini göreceğini ve ayarları değiştireceğini rolle belirler.
-- Ayarları değiştirebilen rol aile bilgilerinin hepsini görür.
CREATE TABLE roles (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    see_budget INTEGER NOT NULL DEFAULT 1 CHECK (see_budget IN (0, 1)),
    see_kasa INTEGER NOT NULL DEFAULT 1 CHECK (see_kasa IN (0, 1)),
    see_investments INTEGER NOT NULL DEFAULT 1 CHECK (see_investments IN (0, 1)),
    manage_settings INTEGER NOT NULL DEFAULT 0 CHECK (manage_settings IN (0, 1)),
    CHECK (manage_settings = 0 OR (see_budget = 1 AND see_kasa = 1 AND see_investments = 1))
);
INSERT INTO roles (id, name, see_budget, see_kasa, see_investments, manage_settings) VALUES
    (1, 'Tam yetkili', 1, 1, 1, 1),
    (2, 'Üye', 1, 1, 1, 0),
    (3, 'Sınırlı üye', 0, 0, 0, 0);
ALTER TABLE members ADD COLUMN role_id INTEGER NOT NULL DEFAULT 1;
UPDATE members SET role_id = 2 WHERE can_manage = 0;
ALTER TABLE members DROP COLUMN can_manage;
