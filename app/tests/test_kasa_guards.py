"""Kasaya katkı ve kart ödeme kaynağı için regresyonlar; tüm kayıtlar geçici test veritabanındadır."""
import unittest
from datetime import date
import test_server
from test_server import db
from balances import account_balance

class TransferGuardTests(unittest.TestCase):
    setUp = test_server.TransactionApiTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown
    call = test_server.PrivacyTests.call

    def test_contribution_ownership_and_available_funds(self):
        today = date.today().isoformat()
        with db.database() as c:
            c.execute("UPDATE accounts SET owner_member_id=1, track_balance=1, opening_date='2000-01-01', opening_balance_minor=100 WHERE id=1")
            c.execute("UPDATE accounts SET owner_member_id=2, track_balance=1, opening_date='2000-01-01', opening_balance_minor=200 WHERE id=2")
            c.execute("UPDATE accounts SET is_kasa=1, track_balance=1, opening_date='2000-01-01' WHERE id=3")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id,track_balance,opening_date) VALUES(10,'Kart','kredi_karti',2,1,'2000-01-01')")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id) VALUES(11,'İzlenmeyen','nakit',2)")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id,track_balance,opening_date,opening_balance_minor) VALUES(12,'Eksi','banka',2,1,'2000-01-01',-1)")
        def send(source, amount, member=2, **kw):
            return self.call("POST","/api/transactions", {"title":"Test katkı","transaction_type":"transfer","transaction_date":today,
                "amount_minor":amount,"member_id":member,"account_id":source,"target_account_id":3,**kw})[:2]
        for source,amount in ((1,1),(10,1),(11,1),(12,1),(2,201)):
            self.assertEqual(send(source,amount)[0],400)
        with db.database() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
        status, created = send(2,200,contribution=True)
        self.assertEqual(status,201)
        self.assertEqual(send(2,1)[0],400)
        edit={"title":"Test katkı","transaction_type":"transfer","transaction_date":today,
              "amount_minor":200,"member_id":2,"account_id":2,"target_account_id":3}
        self.assertEqual(self.call("PUT",f"/api/transactions/{created['id']}",edit)[0],200)
        self.assertEqual(self.call("PUT",f"/api/transactions/{created['id']}",{**edit,"amount_minor":201})[0],400)
        with db.database() as c:
            get=lambda id:account_balance(c,c.execute("SELECT * FROM accounts WHERE id=?",(id,)).fetchone(),today)
            self.assertEqual((get(1),get(2),get(3)),(100,0,200))
        # Historical manual general account transfer is still a separate operation.
        self.assertEqual(self.call("POST","/api/transactions", {"title":"Ayrı transfer","transaction_type":"transfer","transaction_date":today,
                       "amount_minor":1,"member_id":1,"account_id":1,"target_account_id":2})[0],201)

    def test_card_payment_owner_and_explicit_shared_source(self):
        with db.database() as c:
            c.execute("UPDATE accounts SET owner_member_id=1 WHERE id=1")
            c.execute("UPDATE accounts SET owner_member_id=2 WHERE id=2")
            c.execute("UPDATE accounts SET is_kasa=1 WHERE id=3")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id) VALUES(10,'Kart','kredi_karti',2)")
        def send(source,member,**kw):
            return self.call("POST","/api/transactions", {"title":"Test ödeme","transaction_type":"transfer","transaction_date":date.today().isoformat(),
                "amount_minor":1,"member_id":member,"account_id":source,"target_account_id":10,**kw})[0]
        self.assertEqual(send(1,2),400)
        self.assertEqual(send(1,1,card_payment=True),400)
        self.assertEqual(send(2,2,card_payment=True),201)
        self.assertEqual(send(3,2,card_payment=True),201)
        self.assertEqual(send(1,1),201) # açık ayrı hesap transferi

    def test_distribution_checks_total_before_linking_targets(self):
        today=date.today().isoformat()
        with db.database() as c:
            c.execute("UPDATE accounts SET is_kasa=1, track_balance=1, opening_date='2000-01-01', opening_balance_minor=100 WHERE id=3")
            c.execute("INSERT INTO accounts(id,name,kind) VALUES(10,'A','birikim'),(11,'B','birikim')")
            categories=[row[0] for row in c.execute("SELECT id FROM categories WHERE behavior IN ('reserve','investment_allocation')")][:2]
        def send(a,b):
            return self.call("POST","/api/kasa/distribute",{"source_account_id":3,"date":today,
                "items":[{"category_id":categories[0],"account_id":10,"amount_minor":a},{"category_id":categories[1],"account_id":11,"amount_minor":b}]})[0]
        with db.database() as c:
            c.execute("UPDATE accounts SET track_balance=0 WHERE id=3")
        self.assertEqual(send(1,1),400)
        with db.database() as c:
            c.execute("UPDATE accounts SET track_balance=1 WHERE id=3")
        self.assertEqual(send(60,41),400)
        with db.database() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM accounts WHERE saving_category_id IS NOT NULL").fetchone()[0],0)
        self.assertEqual(send(60,40),201)
        self.assertEqual(send(1,1),400)
        with db.database() as c:
            self.assertEqual(account_balance(c,c.execute("SELECT * FROM accounts WHERE id=3").fetchone(),today),0)

if __name__=="__main__":
    unittest.main()
