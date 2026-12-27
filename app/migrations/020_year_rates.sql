-- Oranlar yıla özel: bir yılda değiştirilen oran o yıldan itibaren geçerlidir, önceki yıllar değişmez.
CREATE TABLE year_rates (
    year INTEGER NOT NULL CHECK (year BETWEEN 2000 AND 2100),
    category_id INTEGER NOT NULL REFERENCES categories (id) ON DELETE CASCADE,
    rate_bp INTEGER NOT NULL CHECK (rate_bp BETWEEN 0 AND 10000),
    PRIMARY KEY (year, category_id)
);
