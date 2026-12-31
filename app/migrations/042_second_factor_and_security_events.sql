-- İki adımlı giriş: üyenin telefonundaki doğrulama uygulamasıyla paylaşılan anahtar. Yedek kodların yalnız özeti
-- durur. İndirilen yedeğe ve dışa aktarma dosyasına yazılmaz.
CREATE TABLE IF NOT EXISTS second_factors (
    member_id INTEGER PRIMARY KEY REFERENCES members (id) ON DELETE CASCADE,
    secret TEXT NOT NULL,
    -- Son kabul edilen kodun zaman dilimi; aynı kod ikinci kez kullanılamaz.
    last_step INTEGER NOT NULL DEFAULT 0,
    backup_codes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Yöneticinin gördüğü güvenlik kaydı: kim, ne zaman, nereden. Tutar, şifre ve kayıt içeriği yazılmaz.
CREATE TABLE IF NOT EXISTS security_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    happened_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    member TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT '',
    device TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
