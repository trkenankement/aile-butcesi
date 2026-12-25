-- Pasifleştirilen kategorinin payı hangi yıldan başlayarak düştüğü; önceki yılların planı değişmez.
ALTER TABLE categories ADD COLUMN inactive_from INTEGER;
