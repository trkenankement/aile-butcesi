"""Regression tests for explicit one-shot local automatic interest consent."""
from datetime import date
from unittest import mock
from test_gaps import DirectCase, db
import access
import backup
import interest
import family
from writes import apply_write

class AutoInterestTests(DirectCase):
    def fixture(self, c, kind="term_deposit", **extra):
        member=self.add(c,"members",name="Fixture owner "+str(c.execute("SELECT COUNT(*) FROM members").fetchone()[0]),sharing=False)
        rule={"kind":kind,"principal_minor":100000,"annual_rate_bp":1200,
              "start_date":"2026-11-15","end_date":"2026-12-20","day_basis":360,
              "withholding_bp":1500 if kind=="term_deposit" else 0,**extra}
        is_card=kind=="card_late"
        account=self.add(c,"accounts",name="Fixture account "+str(member),kind="kredi_karti" if is_card else "banka",
                        owner_member_id=member,track_balance=True,opening_date="2026-01-01",
                        opening_balance_minor=-100000 if is_card else 100000,interest=rule,
                        **({"statement_day":20,"payment_day":1} if is_card else {}))
        cat=c.execute("SELECT id FROM categories WHERE behavior=? AND is_regular=0 AND active=1",
                      ("expense" if is_card else "income",)).fetchone()[0]
        viewer=access.Viewer(c,member)
        return account,viewer,cat
    def enable(self,c,a,v,cat,**extra):
        status=interest.auto_status(c,a,v)
        return interest.configure_auto(c,v,{"account_id":a,"enabled":True,"confirmed":True,
            "category_id":cat,"rule_fingerprint":status["rule_fingerprint"],**extra})
    def test_default_off_explicit_owner_and_once(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            self.assertEqual(interest.auto_status(c,a,v)["status"],"off")
            self.assertEqual(interest.run_due(c),[])
            with self.assertRaises(access.ApiError):
                self.enable(c,a,v,cat,confirmed=False)
            with self.assertRaises(access.ApiError):
                self.enable(c,a,v,cat,rule_fingerprint="0"*64)
            self.assertEqual(self.enable(c,a,v,cat)[1]["status"],"scheduled")
            self.assertEqual(interest.run_due(c),[])
        self.today=date(2026,12,20)
        with db.database() as c:
            self.assertEqual(len(interest.run_due(c)),1)
            self.assertEqual(interest.run_due(c),[])
            p=c.execute("SELECT * FROM interest_postings").fetchone()
            self.assertEqual((p["gross_minor"],p["withholding_minor"],p["net_minor"]),(1167,175,992))
            self.assertEqual((p["posting_mode"],p["authorized_member_id"],p["authorized_date"],p["posted_date"]),
                             ("automatic",v.id,"2026-12-15","2026-12-20"))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],1)
            self.assertEqual(interest.auto_status(c,a,v)["status"],"completed")
            backup.check_restored(c)
    def test_cutoff_and_no_backdate(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            b,w,other=self.fixture(c,end_date="2026-12-19")
            self.enable(c,a,v,cat)
            self.enable(c,b,w,other)
        self.today=date(2026,12,27)
        with db.database() as c:
            self.assertEqual(len(interest.run_due(c)),1)
            self.assertEqual(interest.auto_status(c,b,w)["status"],"expired")
            self.assertEqual(c.execute("SELECT posted_date FROM interest_postings").fetchone()[0],"2026-12-27")
            with self.assertRaises(access.ApiError):
                self.enable(c,b,w,other)
    def test_start_year_closed_still_posts_once_at_maturity(self):
        from writes import close_and_move
        with db.database() as c:
            a,v,cat=self.fixture(c,end_date="2027-01-10")
            self.enable(c,a,v,cat)
            self.today=date(2026,12,31)
            close_and_move(c,2026,{},None)
        self.today=date(2027,1,9)
        with db.database() as c:
            self.assertEqual(interest.run_due(c),[])
            # Onay, başlangıç yılı kapalıyken de yeniden verilebilir.
            interest.configure_auto(c,v,{"account_id":a,"enabled":False})
            self.assertEqual(self.enable(c,a,v,cat)[1]["status"],"scheduled")
        self.today=date(2027,1,10)
        with db.database() as c:
            self.assertEqual(len(interest.run_due(c)),1)
            self.assertEqual(interest.run_due(c),[])
            self.assertEqual(c.execute("SELECT posted_date FROM interest_postings").fetchone()[0],"2027-01-10")
    def test_closed_posting_year_waits_then_posts_once_or_expires(self):
        from writes import close_and_move
        with db.database() as c:
            a,v,cat=self.fixture(c,end_date="2026-12-31")
            self.enable(c,a,v,cat)
            self.today=date(2026,12,31)
            close_and_move(c,2026,{},None)
            self.assertEqual(interest.run_due(c),[])
            status=interest.auto_status(c,a,v)
            self.assertEqual(status["status"],"scheduled")
            self.assertIn("2026 yılı kapatıldı",status["error"])
            c.execute("DELETE FROM year_closings WHERE year=2026")
            self.assertEqual(len(interest.run_due(c)),1)
            self.assertEqual(interest.run_due(c),[])
            self.assertEqual(interest.auto_status(c,a,v)["status"],"completed")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],1)
    def test_finished_status_does_not_carry_over_to_a_new_period(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            b,w,other=self.fixture(c,annual_rate_bp=0)
            self.enable(c,a,v,cat)
            self.enable(c,b,w,other)
        self.today=date(2026,12,20)
        with db.database() as c:
            interest.run_due(c)
            for account,viewer,category,finished in ((a,v,cat,"completed"),(b,w,other,"blocked")):
                self.assertEqual(interest.auto_status(c,account,viewer)["status"],finished)
                rule={"kind":"term_deposit","principal_minor":100000,"annual_rate_bp":1200,"start_date":"2026-12-20",
                      "end_date":"2027-03-20","day_basis":360,"withholding_bp":1500}
                apply_write(c,"PUT","accounts",account,{"interest":rule})
                status=interest.auto_status(c,account,viewer)
                self.assertEqual((status["status"],status["enabled"],status["error"],status["end_date"]),("off",False,None,"2027-03-20"))
                self.assertEqual(self.enable(c,account,viewer,category)[1]["status"],"scheduled")
    def test_disable_edits_and_zero_net(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            b,w,other=self.fixture(c,annual_rate_bp=0)
            self.enable(c,a,v,cat)
            self.enable(c,b,w,other)
            apply_write(c,"PUT","accounts",a,{"name":"Edited fixture"})
            self.assertEqual(interest.auto_status(c,a,v)["status"],"revoked")
            self.enable(c,a,v,cat)
            interest.configure_auto(c,v,{"account_id":a,"enabled":False})
            self.assertEqual(interest.auto_status(c,a,v)["status"],"off")
        self.today=date(2026,12,20)
        with db.database() as c:
            self.assertEqual(interest.run_due(c),[])
            self.assertEqual(interest.auto_status(c,b,w)["status"],"blocked")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
    def test_card_partial_payment_and_refund(self):
        with db.database() as c:
            a,v,cat=self.fixture(c,"card_late")
            bank=self.add(c,"accounts",name="Fixture bank",kind="banka",owner_member_id=v.id,
                          track_balance=True,opening_date="2026-01-01",opening_balance_minor=100000)
            charge=self.add(c,"transactions",title="Fixture purchase",transaction_type="expense",amount_minor=10000,
                            transaction_date="2026-11-20",member_id=v.id,account_id=a,category_id=cat)
            self.add(c,"transactions",title="Fixture repayment",transaction_type="transfer",amount_minor=20000,
                     transaction_date="2026-11-25",member_id=v.id,account_id=bank,target_account_id=a)
            self.add(c,"transactions",title="Fixture refund",transaction_type="refund",amount_minor=5000,
                     transaction_date="2026-12-05",member_id=v.id,account_id=a,category_id=cat,refund_of=charge)
            self.enable(c,a,v,cat)
        self.today=date(2026,12,20)
        with db.database() as c:
            self.assertEqual(len(interest.run_due(c)),1)
            p=c.execute("SELECT * FROM interest_postings").fetchone()
            self.assertEqual((p["principal_days"],p["net_minor"]),(2925000,975))
            self.assertEqual(p["posting_mode"],"automatic")
    def test_manual_first_cancels_schedule(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            self.enable(c,a,v,cat)
        self.today=date(2026,12,20)
        with db.database() as c:
            q=interest.quote(c,v,{"account_id":a,"category_id":cat})
            self.assertEqual(interest.post(c,v,{"account_id":a,"category_id":cat,
                "confirmed":True,"fingerprint":q["fingerprint"]})[0],201)
            self.assertEqual(interest.run_due(c),[])
            self.assertEqual(c.execute("SELECT posting_mode FROM interest_postings").fetchone()[0],"manual")
            self.assertEqual(interest.auto_status(c,a,v)["status"],"completed")
    def test_anonymous_and_other_owner_refused(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            _,w,_=self.fixture(c)
            payload={"account_id":a,"enabled":True,"confirmed":True,"category_id":cat,
                     "rule_fingerprint":interest.auto_status(c,a,v)["rule_fingerprint"]}
            for viewer in (None,w):
                with self.assertRaises(access.ApiError):
                    interest.configure_auto(c,viewer,payload)
            self.assertIsNone(interest.auto_status(c,a,w))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM interest_auto_rules").fetchone()[0],0)

    def test_role_change_disarms_and_rejects_stale_consent(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            r=c.execute("SELECT role_id FROM members WHERE id=?",(v.id,)).fetchone()[0]
            old=interest.auto_status(c,a,v)["rule_fingerprint"]
            self.enable(c,a,v,cat)
            apply_write(c,"PUT","roles",r,{"name":"Edited fixture role"})
            self.assertEqual(interest.auto_status(c,a,v)["status"],"revoked")
            with self.assertRaises(access.ApiError):
                self.enable(c,a,v,cat,rule_fingerprint=old)
    def test_salary_change_keeps_consent_role_change_revokes(self):
        with db.database() as c:
            a,v,cat=self.fixture(c)
            self.enable(c,a,v,cat)
            apply_write(c,"PUT","members",v.id,{"name":"Renamed owner","monthly_income_minor":4300000})
            self.assertEqual(interest.auto_status(c,a,v)["status"],"scheduled")
            role=self.add(c,"roles",name="Other fixture role",see_budget=True,see_kasa=True,see_investments=True,manage_settings=False)
            apply_write(c,"PUT","members",v.id,{"role_id":role})
            self.assertEqual(interest.auto_status(c,a,v)["status"],"revoked")
    def test_json_backup_preserves_posting_not_authorization(self):
        import json
        from pathlib import Path
        from test_gaps import config
        with db.database() as c:
            a,v,cat=self.fixture(c)
            b,w,other=self.fixture(c,end_date="2026-12-21")
            self.enable(c,a,v,cat)
            self.enable(c,b,w,other)
        self.today=date(2026,12,20)
        with db.database() as c:
            self.assertEqual(len(interest.run_due(c)),1)
            payload=backup.export_data(c)
            self.assertNotIn("interest_auto_rules",payload["tables"])
            self.assertEqual(len(payload["tables"]["interest_postings"]),1)
            work=backup.prepare_restore("json",json.dumps(payload).encode(),Path(config.DATA_DIR)/"fixture-restore.sqlite3")
            try:
                self.assertEqual(work.execute("SELECT COUNT(*) FROM interest_auto_rules").fetchone()[0],0)
                p=work.execute("SELECT posting_mode,authorized_member_id,authorized_date FROM interest_postings").fetchone()
                self.assertEqual(tuple(p),("automatic",v.id,"2026-12-15"))
                self.assertEqual(interest.run_due(work),[])
            finally:
                work.close()

    def test_raw_local_recovery_disarms_before_scheduler_can_write(self):
        import recovery
        from test_gaps import config
        with db.database() as c:
            a,v,cat=self.fixture(c)
            self.enable(c,a,v,cat)
        saved=db.create_backup("elle")
        self.today=date(2026,12,20)
        config.DATABASE_PATH.write_bytes(b"broken synthetic test data")
        def restart():
            self.assertTrue(recovery.auto_disarm_pending())
            # Even if recovery's HTTP state cleared, the persistent marker blocks scheduler.
            with mock.patch.object(recovery,"problem",None):
                self.assertEqual(interest.run_automatic(),[])
            recovery.disarm_restored_interest()
        with mock.patch.object(recovery,"problem",recovery.BROKEN), mock.patch.object(recovery,"offer_backups",True), mock.patch.object(recovery,"code",""), mock.patch.object(recovery,"restart",restart):
            recovery.return_to(saved.name)
        self.assertFalse(recovery.auto_disarm_pending())
        with db.database() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM interest_auto_rules").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM interest_postings").fetchone()[0],0)
        self.assertEqual(interest.run_automatic(),[])
