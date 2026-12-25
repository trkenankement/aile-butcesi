-- Giriş kodunun verildiği gün: kod birkaç gün sonra geçersiz olur. Önceden verilmiş kodların süresi bugün başlar.
ALTER TABLE members ADD COLUMN login_code_date TEXT;
UPDATE members SET login_code_date = date('now') WHERE login_code_hash IS NOT NULL;
-- "Pasifleştir" düğmesiyle ayrılan üyelerin geliri, ayrıldıkları aydan sonra beklenen gelirde sayılmaz.
INSERT INTO member_incomes (member_id, effective_month, monthly_income_minor)
    SELECT id, COALESCE(inactive_from, strftime('%Y-%m', 'now', 'start of month', '+1 month')), 0
    FROM members WHERE active = 0
    ON CONFLICT (member_id, effective_month) DO UPDATE SET monthly_income_minor = 0;
DELETE FROM member_incomes WHERE monthly_income_minor > 0 AND EXISTS (
    SELECT 1 FROM members WHERE members.id = member_incomes.member_id AND members.active = 0
        AND member_incomes.effective_month > COALESCE(members.inactive_from, strftime('%Y-%m', 'now', 'start of month', '+1 month')));
