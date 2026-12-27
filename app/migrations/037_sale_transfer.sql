-- Satış ya da temettü parasının aynı adımda aktarıldığı hesaba giden transfer; satış düzeltilince ya da silinince o da değişir.
ALTER TABLE investment_trades ADD COLUMN transfer_id INTEGER REFERENCES transactions (id) ON DELETE SET NULL;
