-- Merkez Bankası kurlarının her gün kendiliğinden alınması (varsayılan açık; Yatırımlar sayfasından kapatılır).
ALTER TABLE household ADD COLUMN auto_fx INTEGER NOT NULL DEFAULT 1 CHECK (auto_fx IN (0, 1));
