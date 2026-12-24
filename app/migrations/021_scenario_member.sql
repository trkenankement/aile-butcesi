-- Senaryo tek üyenin gelirini de düşürebilir; active_since doluysa senaryo devrededir.
ALTER TABLE scenarios ADD COLUMN member_id INTEGER REFERENCES members (id) ON DELETE SET NULL;
ALTER TABLE scenarios ADD COLUMN active_since TEXT;
