-- Aileden ayrılan üyenin sayılmadığı ilk ay (YYYY-AA). Kişi başına düşen sınır, geçmiş aylarda o ayın üye sayısıyla kalır.
ALTER TABLE members ADD COLUMN inactive_from TEXT;
UPDATE members SET inactive_from = (
    SELECT MAX(effective_month) FROM member_incomes
    WHERE member_incomes.member_id = members.id AND member_incomes.monthly_income_minor = 0)
WHERE active = 0;
