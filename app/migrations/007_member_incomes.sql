-- Üyenin düzenli geliri ay bazında geçerlilikle tutulur; zam sonrası geçmiş ayların beklenen geliri değişmez.
CREATE TABLE member_incomes (
    member_id INTEGER NOT NULL REFERENCES members (id) ON DELETE CASCADE,
    effective_month TEXT NOT NULL CHECK (effective_month GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' AND substr(effective_month, 6, 2) BETWEEN '01' AND '12'),
    monthly_income_minor INTEGER NOT NULL CHECK (monthly_income_minor >= 0),
    PRIMARY KEY (member_id, effective_month)
);

-- Var olan gelirler her ay için geçerli kabul edilir.
INSERT INTO member_incomes (member_id, effective_month, monthly_income_minor)
SELECT id, '2000-01', monthly_income_minor FROM members;
