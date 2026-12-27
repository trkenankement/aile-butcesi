-- Ayarlar ekranı: gizlenen sayfalar ve oturum süresi (dakika). Üyenin ilk girişi yöneticinin verdiği kodla yapılır.
ALTER TABLE household ADD COLUMN hidden_pages TEXT NOT NULL DEFAULT '';
ALTER TABLE household ADD COLUMN session_minutes INTEGER NOT NULL DEFAULT 720 CHECK (session_minutes BETWEEN 5 AND 43200);
ALTER TABLE members ADD COLUMN login_code_hash TEXT;
