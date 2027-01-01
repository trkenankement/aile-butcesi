"""Synthetic opt-in interest estimate regression tests; no ledger postings."""

from datetime import date, timedelta
import sqlite3

from test_gaps import DirectCase, db
import access
import backup
import family
import interest
from writes import apply_write


class InterestEstimateTests(DirectCase):
    def rule(self, kind="term_deposit", **extra):
        return {"kind": kind, "principal_minor": 100_000, "annual_rate_bp": 1200,
                "start_date": "2026-11-15", "end_date": "2027-01-15", "day_basis": 360,
                "withholding_bp": 1500 if kind == "term_deposit" else 0, **extra}

    def account(self, connection, rule=None, kind="banka", **extra):
        owner = self.add(connection, "members", name="Fixture owner", sharing=False)
        return self.add(connection, "accounts", name="Fixture account", kind=kind, owner_member_id=owner,
                        track_balance=True, opening_date="2026-01-01", opening_balance_minor=-100_000 if kind == "kredi_karti" else 100_000,
                        interest=rule, **({"statement_day":20,"payment_day":1} if kind == "kredi_karti" else {}), **extra)

    def row(self, connection, account_id, viewer=None):
        return next(row for row in family.load_settings(connection, viewer)["accounts"] if row["id"] == account_id)

    def test_card_estimate_uses_fixed_principal_without_posting(self):
        with db.database() as connection:
            account = self.account(connection, self.rule("card_late"), kind="kredi_karti")
            first = self.row(connection, account)
            second = self.row(connection, account)
            self.assertEqual(first["interest"], second["interest"])
            self.assertEqual((first["interest"]["elapsed_days"], first["interest"]["net_minor"]), (30, 1000))
            self.assertEqual(first["balance_minor"], -100_000)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 0)
            self.assertNotIn("interest_rule", first)

    def test_deposit_interest_tax_and_maturity(self):
        with db.database() as connection:
            account = self.account(connection, self.rule())
            value = self.row(connection, account)["interest"]
            self.assertEqual((value["gross_minor"], value["withholding_minor"], value["net_minor"]), (1000, 150, 850))
            self.today = date(2026, 11, 15)
            self.assertEqual(self.row(connection, account)["interest"]["gross_minor"], 0)
            self.today = date(2026, 11, 14)
            self.assertEqual(self.row(connection, account)["interest"]["elapsed_days"], 0)
            self.today = date(2027, 1, 15)
            matured = self.row(connection, account)["interest"]
            self.assertTrue(matured["matured"])
            self.assertEqual(matured["elapsed_days"], 61)
            self.today = date(2027, 2, 15)
            later = self.row(connection, account)["interest"]
            self.assertEqual(later["gross_minor"], matured["gross_minor"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 0)

    def test_day_basis_and_small_amount_rounding(self):
        for basis, expected in ((360, 1000), (365, 986), (366, 984)):
            rule = self.rule(day_basis=basis, withholding_bp=0)
            self.assertEqual(interest.estimate(rule, self.today)["gross_minor"], expected)
        rule = self.rule(principal_minor=180, annual_rate_bp=10_000, start_date="2026-12-14", withholding_bp=5000)
        amount = interest.estimate(rule, self.today)
        self.assertEqual((amount["gross_minor"], amount["withholding_minor"], amount["net_minor"]), (1, 1, 0))

    def test_off_by_default_preserve_then_disable(self):
        with db.database() as connection:
            account = self.account(connection)
            self.assertIsNone(self.row(connection, account)["interest"])
            apply_write(connection, "PUT", "accounts", account, {"interest": self.rule()})
            apply_write(connection, "PUT", "accounts", account, {"name": "Fixture renamed"})
            self.assertIsNotNone(self.row(connection, account)["interest"])
            with self.assertRaises(access.ApiError):
                apply_write(connection, "PUT", "accounts", account, {"track_balance": False})
            apply_write(connection, "PUT", "accounts", account, {"track_balance": False, "interest": None})
            self.assertIsNone(self.row(connection, account)["interest"])

    def test_invalid_rule_rejected(self):
        invalid = [
            {"annual_rate_bp": None}, {"annual_rate_bp": True}, {"annual_rate_bp": -1},
            {"principal_minor": 0}, {"day_basis": "360"}, {"day_basis": True}, {"day_basis": 367},
            {"start_date": "2025-12-31"}, {"end_date": "2026-11-15"}, {"withholding_bp": 10_001},
            {"extra_field": 0}, {"kind": "card_late"}, {"principal_minor": 10**12, "annual_rate_bp": 100_000},
        ]
        for overrides in invalid:
            with self.subTest(overrides=overrides), self.assertRaises(access.ApiError):
                interest.validate_rule(self.rule(**overrides), "banka", True, "2026-01-01")
        for kind, tracked, rule in (("nakit", True, self.rule()), ("banka", False, self.rule()),
                                    ("kredi_karti", True, self.rule("card_late", withholding_bp=1))):
            with self.subTest(kind=kind, tracked=tracked), self.assertRaises(access.ApiError):
                interest.validate_rule(rule, kind, tracked, "2026-01-01")

    def test_private_rule_hidden_from_other_members(self):
        with db.database() as connection:
            account = self.account(connection, self.rule())
            owner = connection.execute("SELECT owner_member_id FROM accounts WHERE id=?", (account,)).fetchone()[0]
            other = self.add(connection, "members", name="Fixture other")
            other_view = access.Viewer(connection, other)
            self.assertFalse(other_view.sees_account(account))
            self.assertNotIn("interest", self.row(connection, account, other_view))
            self.assertIsNotNone(self.row(connection, account, access.Viewer(connection, owner))["interest"])
            with self.assertRaises(access.ApiError):
                apply_write(connection, "PUT", "accounts", account, {"interest": None}, other_view)

    def test_export_restores_rule_and_old_schema_defaults_to_off(self):
        with db.database() as connection:
            account = self.account(connection, self.rule())
            data = backup.export_data(connection)
            with sqlite3.connect(":memory:", isolation_level=None) as work:
                backup.build_from_export(data, work)
                backup.check_restored(work)
                raw = work.execute("SELECT interest_rule FROM accounts WHERE id=?", (account,)).fetchone()[0]
                self.assertEqual(interest.decode_rule(raw, "banka", True, "2026-01-01"), self.rule())
            data["schema_version"] = 40
            for row in data["tables"]["accounts"]:
                row.pop("currency", None)
            for row in data["tables"]["transactions"]:
                for key in ('source_currency', 'target_currency', 'reporting_currency', 'source_native_minor', 'target_native_minor', 'transfer_rate_micro', 'transfer_rate_date', 'source_reporting_rate_micro', 'source_reporting_rate_date', 'target_reporting_rate_micro', 'target_reporting_rate_date', 'target_reporting_minor'):
                    row.pop(key, None)

            data["tables"].pop("interest_postings")
            data["tables"].pop("account_activity")
            for row in data["tables"]["accounts"]:
                row.pop("interest_rule")
            with sqlite3.connect(":memory:", isolation_level=None) as work:
                backup.build_from_export(data, work)
                backup.check_restored(work)
                self.assertIsNone(work.execute("SELECT interest_rule FROM accounts WHERE id=?", (account,)).fetchone()[0])

    def test_invalid_import_rule_is_refused(self):
        with db.database() as connection:
            self.account(connection, self.rule())
            data = backup.export_data(connection)
            data["tables"]["accounts"][-1]["interest_rule"] = "{}"
            with sqlite3.connect(":memory:", isolation_level=None) as work:
                backup.build_from_export(data, work)
                with self.assertRaises(access.ApiError):
                    backup.check_restored(work)


    def category(self, connection, kind):
        if kind=="expense":
            return connection.execute("SELECT id FROM categories WHERE behavior='expense' AND active=1").fetchone()[0]
        return connection.execute("SELECT id FROM categories WHERE behavior='income' AND active=1 AND is_regular=0").fetchone()[0]

    def quote(self, connection, account, kind="income", viewer=None):
        return interest.quote(connection,viewer,{"account_id":account,"category_id":self.category(connection,kind)})

    def approve(self, connection, q, viewer=None, **extra):
        return interest.post(connection,viewer,{"account_id":q["account_id"],"category_id":q["category_id"],"fingerprint":q["fingerprint"],"confirmed":True,**extra})

    def test_term_deposit_post_once_and_protect_ledger(self):
        with db.database() as connection:
            account=self.account(connection,self.rule())
            q=self.quote(connection,account)
            self.assertEqual((q["gross_minor"],q["withholding_minor"],q["net_minor"]),(1000,150,850))
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
            status,saved=self.approve(connection,q)
            self.assertEqual(status,201)
            self.assertEqual(self.approve(connection,q)[0],200)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],1)
            self.assertEqual(self.row(connection,account)["balance_minor"],100850)
            self.assertTrue(self.row(connection,account)["interest"]["posted"])
            with self.assertRaises(access.ApiError):
                apply_write(connection,"DELETE","transactions",saved["transaction_id"],None)
            with self.assertRaises(access.ApiError):
                apply_write(connection,"PUT","transactions",saved["transaction_id"],{"amount_minor":1})
            backup.check_restored(connection)

    def test_card_payment_refund_reduce_fixed_principal(self):
        with db.database() as connection:
            account=self.account(connection,self.rule("card_late"),kind="kredi_karti")
            owner=connection.execute("SELECT owner_member_id FROM accounts WHERE id=?",(account,)).fetchone()[0]
            bank=self.add(connection,"accounts",name="Fixture funding",kind="banka",owner_member_id=owner,track_balance=True,
                          opening_date="2026-01-01",opening_balance_minor=100000)
            cat=self.category(connection,"expense")
            charge=self.add(connection,"transactions",title="Fixture purchase",transaction_type="expense",amount_minor=10000,
                            transaction_date="2026-11-20",member_id=owner,account_id=account,category_id=cat)
            self.add(connection,"transactions",title="Fixture repayment",transaction_type="transfer",amount_minor=20000,
                     transaction_date="2026-11-25",member_id=owner,account_id=bank,target_account_id=account)
            self.add(connection,"transactions",title="Fixture refund",transaction_type="refund",amount_minor=5000,
                     transaction_date="2026-12-05",member_id=owner,account_id=account,category_id=cat,refund_of=charge)
            q=self.quote(connection,account,"expense")
            self.assertEqual(q["principal_days"],10*100000+10*80000+10*75000)
            self.assertEqual(q["net_minor"],850)
            self.assertEqual(self.approve(connection,q)[0],201)
            self.assertEqual(self.approve(connection,q)[0],200)
            self.assertEqual(self.row(connection,account)["balance_minor"],-85850)

    def test_term_shortfall_rejected_and_payment_stale_quote(self):
        with db.database() as connection:
            account=self.account(connection,self.rule())
            q=self.quote(connection,account)
            member=connection.execute("SELECT owner_member_id FROM accounts WHERE id=?",(account,)).fetchone()[0]
            self.add(connection,"transactions",title="Fixture change",transaction_type="expense",amount_minor=1,
                     transaction_date="2026-12-01",member_id=member,account_id=account,category_id=self.category(connection,"expense"))
            with self.assertRaises(access.ApiError):
                self.approve(connection,q)
            self.assertFalse(self.row(connection,account)["interest"]["eligible"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],0)

    def test_closed_year_role_and_explicit_confirmation(self):
        with db.database() as connection:
            account=self.account(connection,self.rule())
            owner=connection.execute("SELECT owner_member_id FROM accounts WHERE id=?",(account,)).fetchone()[0]
            other=self.add(connection,"members",name="Fixture nonowner")
            with self.assertRaises(access.ApiError):
                self.quote(connection,account,viewer=access.Viewer(connection,other))
            q=self.quote(connection,account,viewer=access.Viewer(connection,owner))
            with self.assertRaises(access.ApiError):
                interest.post(connection,access.Viewer(connection,owner),{"account_id":account,"category_id":q["category_id"],"fingerprint":q["fingerprint"]})
            with self.assertRaises(access.ApiError):
                self.approve(connection,q,viewer=access.Viewer(connection,other))
            from writes import close_and_move
            self.today=date(2026,12,31)
            close_and_move(connection,2026,{},None)
            with self.assertRaises(access.ApiError):
                self.quote(connection,account,viewer=access.Viewer(connection,owner))
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],0)

    def test_period_started_in_closed_year_posts_to_open_posting_year(self):
        from writes import close_and_move
        with db.database() as connection:
            account=self.account(connection,self.rule())
            self.today=date(2026,12,31)
            close_and_move(connection,2026,{},None)
            closed=tuple(connection.execute("SELECT * FROM year_closings WHERE year=2026").fetchone())
            self.today=date(2027,1,15)
            q=self.quote(connection,account)
            self.assertEqual((q["posted_date"],q["period_start"] if "period_start" in q else q["start_date"]),("2027-01-15","2026-11-15"))
            self.assertEqual(self.approve(connection,q)[0],201)
            self.assertEqual([tuple(row) for row in connection.execute("SELECT transaction_date,amount_minor FROM transactions")],
                             [("2027-01-15",q["net_minor"])])
            self.assertEqual(tuple(connection.execute("SELECT * FROM year_closings WHERE year=2026").fetchone()),closed)
            with self.assertRaises(access.ApiError):
                self.quote(connection,account)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],1)

    def test_principal_shortfall_message_names_the_balance(self):
        with db.database() as connection:
            account=self.account(connection,self.rule(principal_minor=100_001))
            with self.assertRaisesRegex(access.ApiError,"hesaptaki para, yazdığınız faiz anaparasından az kalıyor"):
                self.quote(connection,account)

    def test_quote_fingerprint_recalculates_on_rule_change_and_overlap(self):
        with db.database() as connection:
            account=self.account(connection,self.rule())
            q=self.quote(connection,account)
            apply_write(connection,"PUT","accounts",account,{"interest":self.rule(annual_rate_bp=1000)})
            with self.assertRaises(access.ApiError):
                self.approve(connection,q)
            q2=self.quote(connection,account)
            self.assertEqual(self.approve(connection,q2)[0],201)
            self.today=date(2027,1,1)
            apply_write(connection,"PUT","accounts",account,{"interest":self.rule(start_date="2026-12-01")})
            with self.assertRaises(access.ApiError):
                self.quote(connection,account)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],1)

    def test_posted_backup_roundtrip_and_tamper(self):
        with db.database() as connection:
            account=self.account(connection,self.rule())
            q=self.quote(connection,account)
            self.approve(connection,q)
            data=backup.export_data(connection)
            with sqlite3.connect(":memory:",isolation_level=None) as work:
                backup.build_from_export(data,work)
                backup.check_restored(work)
                self.assertEqual(work.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],1)
                work.execute("UPDATE transactions SET amount_minor=amount_minor+1")
                with self.assertRaises(access.ApiError):
                    backup.check_restored(work)


    def test_due_day_boundary_zero_rate_and_currency_guard(self):
        with db.database() as connection:
            member=self.add(connection,"members",name="Fixture due owner")
            account=self.add(connection,"accounts",name="Fixture due card",kind="kredi_karti",owner_member_id=member,
                          track_balance=True,opening_date="2026-01-01",opening_balance_minor=0,
                          statement_day=20,payment_day=1)
            self.add(connection,"transactions",title="Fixture due purchase",transaction_type="expense",amount_minor=100000,
                     transaction_date="2026-11-10",member_id=member,account_id=account,category_id=self.category(connection,"expense"))
            apply_write(connection,"PUT","accounts",account,{"interest":self.rule("card_late",start_date="2026-12-01")})
            self.assertFalse(self.row(connection,account)["interest"]["eligible"])
            with self.assertRaises(access.ApiError):
                self.quote(connection,account,"expense")
            apply_write(connection,"PUT","accounts",account,{"interest":self.rule("card_late",start_date="2026-12-02")})
            self.assertEqual(self.quote(connection,account,"expense")["elapsed_days"],13)
            with self.assertRaises(access.ApiError):
                family.change_currency(connection,"TRY","EUR")
            apply_write(connection,"PUT","accounts",account,{"interest":self.rule("card_late",start_date="2026-12-02",annual_rate_bp=0)})
            self.assertEqual(self.row(connection,account)["interest"]["net_minor"],0)
            with self.assertRaises(access.ApiError):
                self.quote(connection,account,"expense")

    def test_nonoverlapping_new_period_requires_new_confirmation(self):
        with db.database() as connection:
            account=self.account(connection,self.rule())
            q=self.quote(connection,account)
            self.approve(connection,q)
            self.today=date(2027,1,15)
            apply_write(connection,"PUT","accounts",account,{"interest":self.rule(start_date="2026-12-15")})
            q2=self.quote(connection,account)
            self.assertEqual(q2["elapsed_days"],31)
            self.assertNotEqual(q["fingerprint"],q2["fingerprint"])
            self.assertEqual(self.approve(connection,q2)[0],201)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],2)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],2)
            backup.check_restored(connection)


    def test_card_nonoverlapping_period_excludes_only_due_interest(self):
        with db.database() as c:
            account = self.account(c, self.rule("card_late", end_date="2026-12-15"), kind="kredi_karti")
            self.today = date(2026,12,15)
            first = self.quote(c,account,"expense")
            self.assertEqual((first["principal_days"],first["net_minor"]),(3_000_000,1000))
            self.assertEqual(self.approve(c,first)[0],201)
            for start,end,rate,net in (("2026-12-16","2027-01-15",1800,1500),
                                        ("2027-01-16","2027-02-15",2400,2000),
                                        ("2027-02-16","2027-03-18",1200,1000)):
                self.today=date.fromisoformat(start)
                apply_write(c,"PUT","accounts",account,{"interest":self.rule("card_late",start_date=start,end_date=end,annual_rate_bp=rate)})
                self.today=date.fromisoformat(start)+timedelta(days=1)
                early=self.quote(c,account,"expense")
                self.assertEqual(early["principal_days"],100_000)
                apply_write(c,"PUT","accounts",account,{"interest":self.rule("card_late",start_date=start,end_date=end,annual_rate_bp=rate,principal_minor=100001)})
                with self.assertRaises(access.ApiError):
                    self.quote(c,account,"expense")
                apply_write(c,"PUT","accounts",account,{"interest":self.rule("card_late",start_date=start,end_date=end,annual_rate_bp=rate)})
                self.today=date.fromisoformat(end)
                q=self.quote(c,account,"expense")
                self.assertEqual((q["principal_days"],q["net_minor"]),(3_000_000,net))
                self.assertEqual(self.approve(c,q)[0],201)
                self.assertEqual(self.approve(c,q)[0],200)
            self.assertEqual([r[0] for r in c.execute("SELECT net_minor FROM interest_postings ORDER BY id")],[1000,1500,2000,1000])
            self.assertEqual(self.row(c,account)["balance_minor"],-105500)
            backup.check_restored(c)

    def test_card_prior_interest_at_statement_due_boundary(self):
        for start,end in (("2027-01-01","2027-01-31"),("2027-01-02","2027-02-01")):
            with self.subTest(start=start), db.database() as c:
                owner=self.add(c,"members",name="Boundary owner "+start,sharing=False)
                a=self.add(c,"accounts",name="Boundary card "+start,kind="kredi_karti",owner_member_id=owner,
                    track_balance=True,opening_date="2026-01-01",opening_balance_minor=-100000,statement_day=20,payment_day=1,
                    interest=self.rule("card_late",end_date="2026-12-15"))
                self.today=date(2026,12,15)
                q=self.quote(c,a,"expense");self.assertEqual(self.approve(c,q)[0],201)
                self.today=date.fromisoformat(end)
                apply_write(c,"PUT","accounts",a,{"interest":self.rule("card_late",start_date=start,end_date=end,annual_rate_bp=1800)})
                q=self.quote(c,a,"expense")
                self.assertEqual((q["principal_days"],q["net_minor"]),(3_000_000,1500))
                self.assertEqual(self.approve(c,q)[0],201)

    def test_card_open_prior_interest_partial_credit_and_no_new_spend_principal(self):
        with db.database() as c:
            a=self.account(c,self.rule("card_late",end_date="2026-12-15"),kind="kredi_karti")
            owner=c.execute("SELECT owner_member_id FROM accounts WHERE id=?",(a,)).fetchone()[0]
            bank=self.add(c,"accounts",name="Fixture funding",kind="banka",owner_member_id=owner,
                          track_balance=True,opening_date="2026-01-01",opening_balance_minor=100000)
            cat=self.category(c,"expense")
            self.today=date(2026,12,15)
            self.assertEqual(self.approve(c,self.quote(c,a,"expense"))[0],201)
            self.today=date(2027,1,16)
            self.add(c,"transactions",title="New spend",transaction_type="expense",amount_minor=10000,
                transaction_date="2026-12-16",member_id=owner,account_id=a,category_id=cat)
            for day,amount in (("2026-12-16",20000),("2026-12-27",10000)):
                self.add(c,"transactions",title="Fixture repayment",transaction_type="transfer",amount_minor=amount,
                    transaction_date=day,member_id=owner,account_id=bank,target_account_id=a)
            apply_write(c,"PUT","accounts",a,{"interest":self.rule("card_late",principal_minor=80000,
                start_date="2026-12-17",end_date="2027-01-16",annual_rate_bp=1800)})
            q=self.quote(c,a,"expense")
            self.assertEqual((q["principal_days"],q["net_minor"]),(2_200_000,1100))
            self.assertEqual(self.approve(c,q)[0],201)
            self.assertEqual(self.row(c,a)["balance_minor"],-82100)


class InterestHttpTests(DirectCase):
    def test_concurrent_real_http_confirmation_is_idempotent(self):
        import concurrent.futures, threading, http.client, json
        import server, web
        from pathlib import Path
        with db.database() as connection:
            member=self.add(connection,"members",name="Fixture HTTP owner")
            account=self.add(connection,"accounts",name="Fixture HTTP deposit",kind="banka",owner_member_id=member,
                 track_balance=True,opening_date="2026-01-01",opening_balance_minor=100_000,interest={
                     "kind":"term_deposit","principal_minor":100000,"annual_rate_bp":1200,
                     "start_date":"2026-11-15","end_date":"2027-01-15","day_basis":360,"withholding_bp":1500})
            category=connection.execute("SELECT id FROM categories WHERE behavior='income' AND is_regular=0 AND active=1").fetchone()[0]
        service=server.Server(("127.0.0.1",0),web.RequestHandler)
        thread=threading.Thread(target=service.serve_forever,daemon=True)
        thread.start()
        port=service.server_address[1]
        try:
            def call(path,body):
                conn=http.client.HTTPConnection("127.0.0.1",port,timeout=20)
                conn.request("POST",path,json.dumps(body),{"Content-Type":"application/json","Origin":f"http://127.0.0.1:{port}"})
                response=conn.getresponse()
                status,payload=response.status,json.loads(response.read())
                conn.close()
                return status,payload
            status,q=call("/api/interest/quote",{"account_id":account,"category_id":category})
            self.assertEqual(status,200,q)
            self.assertEqual(q["net_minor"],850)
            posting={"account_id":account,"category_id":category,"fingerprint":q["fingerprint"],"confirmed":True}
            barrier=threading.Barrier(2)
            def confirm():
                barrier.wait()
                return call("/api/interest/post",posting)
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(confirm) for _ in range(2)]
                replies=[f.result() for f in futures]
            self.assertEqual(sorted(status for status,_ in replies),[200,201],replies)
            self.assertEqual(replies[0][1]["transaction_id"],replies[1][1]["transaction_id"])
            self.assertEqual(call("/api/interest/post",posting)[0],200)
            with db.database() as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],1)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],1)
                backup.check_restored(connection)
        finally:
            service.shutdown();service.server_close();thread.join()
