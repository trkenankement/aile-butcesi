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
            c.execute("UPDATE accounts SET owner_member_id=2, track_balance=1, opening_date='2000-01-01', opening_balance_minor=100 WHERE id=2")
            c.execute("UPDATE accounts SET is_kasa=1, track_balance=1, opening_date='2000-01-01', opening_balance_minor=100 WHERE id=3")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id,track_balance,opening_date,opening_balance_minor) VALUES(10,'Kart','kredi_karti',2,1,'2000-01-01',-100)")
        def send(source,member,**kw):
            return self.call("POST","/api/transactions", {"title":"Test ödeme","transaction_type":"transfer","transaction_date":date.today().isoformat(),
                "amount_minor":1,"member_id":member,"account_id":source,"target_account_id":10,**kw})[0]
        self.assertEqual(send(1,2),400)
        self.assertEqual(send(1,1,card_payment=True),400)
        self.assertEqual(send(2,2,card_payment=True),201)
        self.assertEqual(send(3,2,card_payment=True),201)
        self.assertEqual(send(1,1),201) # açık ayrı hesap transferi

    def test_dedicated_card_payment_rejects_overpay_and_insufficient_sources(self):
        today = date.today().isoformat()
        with db.database() as c:
            c.execute("UPDATE accounts SET owner_member_id=1, track_balance=1, opening_date='2000-01-01', opening_balance_minor=1000 WHERE id=1")
            c.execute("UPDATE accounts SET owner_member_id=1, track_balance=1, opening_date='2000-01-01', opening_balance_minor=0 WHERE id=2")
            c.execute("UPDATE accounts SET track_balance=1, opening_date='2000-01-01', opening_balance_minor=99 WHERE id=3")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id,track_balance,opening_date,opening_balance_minor) VALUES(10,'Kart','kredi_karti',1,1,'2000-01-01',-1000)")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id) VALUES(11,'İzlenmeyen','nakit',1),(12,'İzlenmeyen kart','kredi_karti',1)")
        def payload(source=1, amount=1, target=10, **kw):
            return {"title":"Kart ödemesi testi","transaction_type":"transfer","transaction_date":today,
                    "member_id":1,"account_id":source,"target_account_id":target,"amount_minor":amount,
                    "card_payment":True,**kw}
        def send(source=1, amount=1, target=10, **kw):
            return self.call("POST","/api/transactions",payload(source,amount,target,**kw))
        def state():
            with db.database() as c:
                get=lambda id:account_balance(c,c.execute("SELECT * FROM accounts WHERE id=?",(id,)).fetchone(),today)
                return (c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],get(1),get(2),get(3),get(10))
        before=state()
        for test in ((1,1001,10),(2,1,10),(3,100,10),(11,1,10),(1,1,12)):
            self.assertEqual(send(*test)[0],400,test)
            self.assertEqual(state(),before)
        # Legitimate partial payments with distinct requests remain supported.
        self.assertEqual(send(amount=300)[0],201)
        self.assertEqual(send(amount=200)[0],201)
        self.assertEqual(state(),(2,500,0,99,-500))
        self.assertEqual(send(amount=501)[0],400)
        self.assertEqual(state(),(2,500,0,99,-500))
        self.assertEqual(send(amount=500)[0],201)
        self.assertEqual(state(),(3,0,0,99,0))
        # A duplicate separate request cannot create credit after the card is paid.
        self.assertEqual(send(source=3,amount=1)[0],400)
        self.assertEqual(state(),(3,0,0,99,0))
        # Explicit generic transfer permits deliberate additional credit independently.
        self.assertEqual(send(source=3,amount=1,card_payment=False)[0],201)
        self.assertEqual(state(),(4,0,0,98,1))
        self.assertEqual(send(source=3,amount=1)[0],400)
        self.assertEqual(state(),(4,0,0,98,1))

    def test_dedicated_card_payment_idempotency_and_dated_balance(self):
        import json
        import http.client
        from concurrent.futures import ThreadPoolExecutor
        today=date.today().isoformat()
        with db.database() as c:
            c.execute("UPDATE accounts SET owner_member_id=1, track_balance=1, opening_date='2000-01-01', opening_balance_minor=1000 WHERE id=1")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id,track_balance,opening_date,opening_balance_minor) VALUES(10,'Kart','kredi_karti',1,1,'2000-01-02',-1000)")
        base={"title":"Kart borcu","transaction_type":"transfer","transaction_date":today,"member_id":1,
              "account_id":1,"target_account_id":10,"amount_minor":100,"card_payment":True}
        self.assertEqual(self.call("POST","/api/transactions",{**base,"transaction_date":"2000-01-01"})[0],400)
        def request(_):
            conn=http.client.HTTPConnection("127.0.0.1",self.port)
            try:
                conn.request("POST","/api/transactions",json.dumps(base),{"Content-Type":"application/json","X-Request-Key":"aaaaaaaa-bbbb-cccc-dddd-eeeeeeee0001"})
                r=conn.getresponse()
                return r.status,json.loads(r.read())
            finally:
                conn.close()
        with ThreadPoolExecutor(max_workers=2) as group:
            result=list(group.map(request,range(2)))
        self.assertEqual(result[0],result[1])
        self.assertEqual(result[0][0],201)
        with db.database() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],1)
            get=lambda id:account_balance(c,c.execute("SELECT * FROM accounts WHERE id=?",(id,)).fetchone(),today)
            self.assertEqual((get(1),get(10)),(900,-900))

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

class TransferUndoGuardTests(unittest.TestCase):
    setUp = test_server.TransactionApiTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown
    call = test_server.PrivacyTests.call

    def prepare(self, cash=2000):
        self.today = date.today().isoformat()
        with db.database() as c:
            c.execute("UPDATE accounts SET owner_member_id=1,track_balance=1,opening_date='2000-01-01',opening_balance_minor=? WHERE id=1", (cash,))
            c.execute("UPDATE accounts SET owner_member_id=2,track_balance=1,opening_date='2000-01-01',opening_balance_minor=1000 WHERE id=2")
            c.execute("UPDATE accounts SET is_kasa=1,track_balance=1,opening_date='2000-01-01',opening_balance_minor=0 WHERE id=3")
            c.execute("INSERT INTO accounts(id,name,kind,owner_member_id,track_balance,opening_date,opening_balance_minor) VALUES(10,'Test card','kredi_karti',1,1,'2000-01-01',-1000)")
            self.cat = c.execute("SELECT id FROM categories WHERE behavior='expense' LIMIT 1").fetchone()[0]

    def state(self):
        with db.database() as c:
            balances = tuple(account_balance(c, c.execute("SELECT * FROM accounts WHERE id=?", (i,)).fetchone(), self.today) for i in (1, 3, 10))
            n = c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        return balances, n

    def transfer(self, target=10, amount=1000, cookie=None, when=None, **extra):
        status, result, _ = self.call("POST", "/api/transactions", {
            "title": "Test transfer", "transaction_type": "transfer", "transaction_date": when or self.today,
            "amount_minor": amount, "member_id": 1, "account_id": 1, "target_account_id": target, **extra}, cookie)
        self.assertEqual(status, 201, result)
        return result["id"]

    def delete(self, id, cookie=None):
        status, response, _ = self.call("DELETE", f"/api/transactions/{id}", None, cookie)
        self.assertEqual(status, 200, response)
        return response["undo"]

    def undo(self, token, cookie=None):
        return self.call("POST", "/api/transactions/undo", {"undo": token}, cookie)[:2]

    def expense(self, amount):
        status, result, _ = self.call("POST", "/api/transactions", {
            "title": "Ordinary expense", "transaction_type": "expense", "transaction_date": self.today,
            "amount_minor": amount, "member_id": 1, "account_id": 1, "category_id": self.cat})
        self.assertEqual(status, 201, result)

    def test_repayment_undo_rechecks_debt_and_can_retry_after_correction(self):
        self.prepare()
        first = self.transfer(card_payment=True)
        token = self.delete(first)
        replacement = self.transfer(card_payment=True)
        before = self.state()
        self.assertEqual(before, ((1000, 0, 0), 1))
        self.assertEqual(self.undo(token)[0], 409)
        self.assertEqual(self.state(), before)
        self.delete(replacement)
        self.assertEqual(self.undo(token)[0], 200)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.undo(token)[0], 410)

    def test_repayment_and_contribution_undo_recheck_released_cash(self):
        self.prepare(cash=1000)
        for target, flag in ((10, "card_payment"), (3, "contribution")):
            with db.database() as c:
                c.execute("DELETE FROM transactions")
            token = self.delete(self.transfer(target=target, **{flag: True}))
            self.expense(1000)
            before = self.state()
            self.assertEqual(self.undo(token)[0], 409)
            self.assertEqual(self.state(), before)
            # An ordinary expense remains a lawful accounting entry, even negative.
            self.expense(1)
            self.assertEqual(self.state()[0][0], -1)

    def test_existing_generic_card_credit_and_negative_history_restore_exactly(self):
        self.prepare(cash=1000)
        token = self.delete(self.transfer(amount=1100))  # explicitly general transfer
        self.assertEqual(self.undo(token)[0], 200)
        self.assertEqual(self.state(), ((-100, 0, 100), 1))
        with db.database() as c:
            record = c.execute("SELECT id FROM transactions").fetchone()[0]
        token = self.delete(record)
        self.expense(1)
        before = self.state()
        self.assertEqual(self.undo(token)[0], 409)
        self.assertEqual(self.state(), before)

    def test_valid_contribution_undo_and_closed_year_remain_atomic(self):
        self.prepare(cash=1000)
        token = self.delete(self.transfer(target=3, contribution=True))
        self.assertEqual(self.undo(token)[0], 200)
        self.assertEqual(self.state(), ((0, 1000, -1000), 1))
        with db.database() as c:
            c.execute("DELETE FROM transactions")
        from plan import close_year
        year = date.today().year - 1
        token = self.delete(self.transfer(card_payment=True, when=f"{year}-12-31"))
        with db.database() as c:
            close_year(c, year)
        before = self.state()
        self.assertGreaterEqual(self.undo(token)[0], 400)
        self.assertEqual(self.state(), before)

    def test_token_owner_and_changed_account_block_restore(self):
        self.prepare(cash=1000)
        # Distinct real synthetic member sessions. The original owner can undo,
        # another member cannot use their token, and account owner changes fail.
        from access import SESSIONS
        self.addCleanup(SESSIONS.clear)
        from test_server import config
        with db.database() as c:
            c.execute("UPDATE members SET role_id=(SELECT id FROM roles WHERE is_admin=0 LIMIT 1) WHERE id IN (1,2)")
        first = f"ab_oturum_{config.PORT}=" + SESSIONS.create(1)
        other = f"ab_oturum_{config.PORT}=" + SESSIONS.create(2)
        token = self.delete(self.transfer(card_payment=True, cookie=first), first)
        self.assertEqual(self.undo(token, other)[0], 410)
        self.assertEqual(self.undo(token, first)[0], 200)
        with db.database() as c:
            id = c.execute("SELECT id FROM transactions").fetchone()[0]
        token = self.delete(id, first)
        with db.database() as c:
            c.execute("UPDATE accounts SET owner_member_id=2 WHERE id=1")
        before = self.state()
        self.assertGreaterEqual(self.undo(token, first)[0], 400)
        self.assertEqual(self.state(), before)


if __name__=="__main__":
    unittest.main()
