-- Birikim kutuları: bir aile hesabı hangi birikim kategorisinin (sağlık, yatırım, hedef) parasını tutuyor.
ALTER TABLE accounts ADD COLUMN saving_category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL;
