-- Yönetici bir aile üyesi olabilir: "Yönetici" rolündeki üyeler bütün kayıtları görür ve kullanıcıları yönetir.
-- Birden fazla üye bu rolü alabilir (örneğin eşler). Rolün izinleri değiştirilemez.
ALTER TABLE roles ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1));
UPDATE roles SET name = name || ' (eski)' WHERE name = 'Yönetici';
INSERT INTO roles (name, see_budget, see_kasa, see_investments, manage_settings, is_admin)
VALUES ('Yönetici', 1, 1, 1, 1, 1);
-- Giriş PIN mi (4-8 rakam) şifre mi: giriş ekranı klavyeyi ve alanı buna göre kurar.
ALTER TABLE members ADD COLUMN has_password INTEGER NOT NULL DEFAULT 0 CHECK (has_password IN (0, 1));
