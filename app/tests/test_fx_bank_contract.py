"""Inactive private FX transfer write contract (not attached to routes)."""
import sqlite3
import unittest
from pathlib import Path
from datetime import date
from unittest.mock import patch

from test_gaps import db
from access import ApiError
from currency_ledger import check_candidate_ledger, quote_movement
from currency_projection import tracked_balance
from account_currency import DatedRate
from fx_bank_contract import preview_bank_transfer
from ledger import validate_transaction
from writes import insert

SQL=Path(__file__).resolve().parents[2]/"docs"/"hesap-para-birimleri-goc-taslak.sql"
DAY="2026-01-01"


class PrivateBankTransferCandidateTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:",isolation_level=None)
        self.c.row_factory=sqlite3.Row
        self.addCleanup(self.c.close)
        db.apply_migrations(self.c,upto=40)
        self.c.execute("INSERT INTO members(id,name) VALUES(1,'Synthetic QA'),(2,'Other QA')")
        self.c.execute("INSERT INTO accounts(id,name,kind,track_balance,owner_member_id,opening_date,opening_balance_minor) "
                       "VALUES(1,'QA USD bank','banka',1,1,'2020-01-01',10000),"
                       "(2,'QA TRY bank','banka',1,1,'2020-01-01',0),"
                       "(3,'QA other bank','banka',1,2,'2020-01-01',10000)")
        self.c.executescript(SQL.read_text(encoding="utf8"))
        self.c.execute("UPDATE accounts SET currency='USD' WHERE id=1")
        self.c.execute("INSERT INTO fx_rates(currency,rate_date,rate_micro,source) VALUES('USD','2020-01-01',32000000,'elle')")
        self.mock=patch("clock.today",return_value=date(2026,1,31))
        self.mock.start();self.addCleanup(self.mock.stop)

    def account(self,id):
        return dict(self.c.execute("SELECT * FROM accounts WHERE id=?",(id,)).fetchone())

    def payload(self, **overrides):
        return {**dict(title="QA virtual transfer",transaction_type="transfer",transaction_date=DAY,member_id=1,
                       account_id=1,target_account_id=2,amount_minor=160000,source_native_minor=5000,
                       target_native_minor=160000,transfer_rate_micro=32000000,transfer_rate_date=DAY,
                       source_reporting_rate_micro=32000000,source_reporting_rate_date=DAY),**overrides}

    def preview(self, **overrides):
        return preview_bank_transfer(self.c,self.payload(**overrides),self.account(1),self.account(2))

    def post(self, **overrides):
        payload=self.payload(**overrides)
        ordinary=validate_transaction(self.c,payload)
        metadata=self.preview(**overrides)
        return insert(self.c,"transactions",{**ordinary,**metadata})

    def test_two_legs_written_with_existing_validation_and_transaction(self):
        self.c.execute("BEGIN")
        id=self.post()
        self.c.execute("COMMIT")
        self.assertEqual(tracked_balance(self.c,self.account(1),DAY),5000)
        self.assertEqual(tracked_balance(self.c,self.account(2),DAY),160000)
        check_candidate_ledger(self.c)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM transactions WHERE id=?",(id,)).fetchone()[0],1)
        with self.assertRaises(ApiError):
            self.preview(source_native_minor=5001,target_native_minor=160032,amount_minor=160032)

    def test_mismatches_and_unsupported_patterns(self):
        variants=({"target_native_minor":159999},{"amount_minor":159999},{"source_native_minor":0},
                  {"transfer_rate_date":"2026-01-02"},{"source_reporting_rate_micro":None},
                  {"member_id":2},{"account_id":3},{"target_account_id":3},{"repeat":"monthly"},
                  {"transaction_date":"2026-02-01"},{"transaction_type":"expense"})
        for changes in variants:
            with self.subTest(changes=changes),self.assertRaises(ApiError):
                self.preview(**changes)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)

    def test_missing_rate_and_unsupported_accounts(self):
        self.c.execute("DELETE FROM fx_rates")
        with self.assertRaises(ApiError):
            self.preview()
        self.c.execute("INSERT INTO fx_rates(currency,rate_date,rate_micro,source) VALUES('USD','2020-01-01',32000000,'elle')")
        for clause in ("owner_member_id=2","kind='kredi_karti'","is_kasa=1","track_balance=0","active=0"):
            with self.subTest(clause=clause):
                self.c.execute("SAVEPOINT x")
                try:
                    self.c.execute("UPDATE accounts SET "+clause+" WHERE id=2")
                    with self.assertRaises(ApiError):self.preview()
                finally:
                    self.c.execute("ROLLBACK TO x");self.c.execute("RELEASE x")
        self.c.execute("INSERT INTO goals(name,target_minor,account_id) VALUES('QA',123,2)")
        with self.assertRaises(ApiError):self.preview()

    def test_backdated_transfer_refused_when_subsequent_day_overdraws(self):
        expense=quote_movement(kind="expense",source_currency="USD",reporting_currency="TRY",day="2026-01-05",
                               native_minor=8000,reporting_rate=DatedRate(32000000,"2026-01-05")).row()
        income=quote_movement(kind="income",source_currency="USD",reporting_currency="TRY",day="2026-01-10",
                              native_minor=8000,reporting_rate=DatedRate(32000000,"2026-01-10")).row()
        for kind,day,values in (("expense","2026-01-05",expense),("income","2026-01-10",income)):
            insert(self.c,"transactions",dict(title="QA",category="QA",member_name="QA",account_name="QA",
                   transaction_type=kind,transaction_date=day,account_id=1,member_id=1,**values))
        self.assertEqual(tracked_balance(self.c,self.account(1),"2026-01-31"),10000)
        with self.assertRaises(ApiError):
            self.preview()
        self.assertEqual(self.preview(source_native_minor=2000,target_native_minor=64000,
                                      amount_minor=64000)["source_native_minor"],2000)
