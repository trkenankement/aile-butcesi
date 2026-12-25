-- Aile kasasına beklenen aylık katkının geçmişi: tutar değişince önceki aylar eski tutarla karşılaştırılır (0: serbest).
CREATE TABLE kasa_expectations (
    member_id INTEGER NOT NULL REFERENCES members (id) ON DELETE CASCADE,
    effective_month TEXT NOT NULL,
    amount_minor INTEGER NOT NULL CHECK (amount_minor >= 0),
    PRIMARY KEY (member_id, effective_month)
);
INSERT INTO kasa_expectations (member_id, effective_month, amount_minor)
    SELECT id, COALESCE(kasa_expected_from, '2000-01'), kasa_expected_minor FROM members WHERE kasa_expected_minor IS NOT NULL;

-- Ulaşılan hedef "tamamlandı" sayılır; parası harcansa da geçmişte öyle kalır.
ALTER TABLE goals ADD COLUMN completed_date TEXT;
