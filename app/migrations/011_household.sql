-- Hane bilgisi: aile adı, kurulumu yapan kişi ve ilk kurulumun bitip bitmediği (tek satır).
CREATE TABLE household (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    owner_name TEXT NOT NULL DEFAULT '',
    setup_completed INTEGER NOT NULL DEFAULT 0 CHECK (setup_completed IN (0, 1)),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Kaydı olan veritabanında kurulum tamamlanmış sayılır; boş veritabanında ilk açılışta kurulum sorulur.
INSERT INTO household (id, name, setup_completed)
SELECT 1, 'Bizim Aile',
       CASE WHEN EXISTS (SELECT 1 FROM members) OR EXISTS (SELECT 1 FROM transactions) OR EXISTS (SELECT 1 FROM accounts) THEN 1 ELSE 0 END;
