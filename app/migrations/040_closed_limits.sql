-- Kapatılan yılın kişisel harcama sınırları kapanışta saklanır; kategori "aile" yapılınca ya da yeni üye eklenince değişmez.
-- member_id boşsa eşit pay, doluysa o üyenin sabit sınırıdır.
CREATE TABLE plan_limits (
    year INTEGER NOT NULL REFERENCES year_closings(year) ON DELETE CASCADE,
    limit_month TEXT NOT NULL,
    member_id INTEGER REFERENCES members(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    amount_minor INTEGER NOT NULL CHECK (amount_minor >= 0)
);

CREATE INDEX idx_plan_limits_year ON plan_limits (year);
