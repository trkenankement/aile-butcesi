-- Paylaşım tek anahtar: üye kayıtlarını ailesiyle ya paylaşır ya paylaşmaz.
-- Yalnız her şeyi açmış olan üye "paylaşıyor" sayılır; kimsenin açtığından fazlası görünür olmaz.
ALTER TABLE members ADD COLUMN sharing INTEGER NOT NULL DEFAULT 0 CHECK (sharing IN (0, 1));
UPDATE members SET sharing = 1 WHERE share_details = 'all' AND share_wealth = 1;
DROP TABLE member_shares;
ALTER TABLE members DROP COLUMN share_details;
ALTER TABLE members DROP COLUMN share_wealth;
