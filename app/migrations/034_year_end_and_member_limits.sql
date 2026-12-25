-- Yıl kapanışında bir sonraki yıla tutar geçmez; harcanmayan ve ayrılmamış para kapanan yılın birikimine aktarılır.
-- Eski kapanışların `transfer_minor` alanı sonraki yıla devreden bütçeydi; artık kullanılmaz.
ALTER TABLE year_closings ADD COLUMN moved_minor INTEGER NOT NULL DEFAULT 0 CHECK (moved_minor >= 0);

-- Bir üyenin kişisel kategorideki sabit aylık sınırı; satır, sonraki değişikliğe kadar geçerlidir. NULL: yeniden eşit pay.
CREATE TABLE member_limits (
    member_id INTEGER NOT NULL REFERENCES members (id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories (id) ON DELETE CASCADE,
    effective_month TEXT NOT NULL CHECK (effective_month GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' AND substr(effective_month, 6, 2) BETWEEN '01' AND '12'),
    amount_minor INTEGER CHECK (amount_minor >= 0),
    PRIMARY KEY (member_id, category_id, effective_month)
);
