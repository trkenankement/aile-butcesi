"""Candidate date-specific valuation tests: no runtime feature activation."""
import sqlite3
import unittest
from pathlib import Path

from test_gaps import db
from access import ApiError
from currency_projection import BalanceValue, reporting_total, tracked_value, valuation

SQL=Path(__file__).resolve().parents[2]/"docs"/"hesap-para-birimleri-goc-taslak.sql"


class CurrencyProjectionTests(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:",isolation_level=None)
        self.c.row_factory=sqlite3.Row
        self.addCleanup(self.c.close)
        db.apply_migrations(self.c,upto=40)
        self.c.execute("INSERT INTO accounts(id,name,kind,track_balance,opening_date,opening_balance_minor) "
                       "VALUES(1,'Synthetic foreign','banka',1,'2016-01-01',10000)")
        self.c.executescript(SQL.read_text(encoding="utf8"))
        self.c.execute("UPDATE accounts SET currency='USD' WHERE id=1")

    def account(self):
        return dict(self.c.execute("SELECT * FROM accounts WHERE id=1").fetchone())

    def rate(self,code,day,micro):
        self.c.execute("INSERT INTO fx_rates(currency,rate_date,rate_micro,source) VALUES(?,?,?,'elle')",
                       (code,day,micro))

    def test_date_specific_120_month_values_independently_reconcile(self):
        for i in range(120):
            day=f"{2016+i//12}-{i%12+1:02d}-01"
            self.rate("USD",day,30_000_000+i*100_000)
        for i in reversed(range(120)):
            day=f"{2016+i//12}-{i%12+1:02d}-28"
            got=tracked_value(self.c,self.account(),day)
            self.assertEqual(got.native_minor,10000)
            expected=300000+i*1000
            self.assertEqual(got.reporting_minor,expected)
            self.assertEqual(got.rate_date,day[:7]+"-01")
        self.assertEqual(tracked_value(self.c,self.account(),"2015-12-31").native_minor,0)

    def test_missing_quote_is_not_zero_and_subtotal_is_labeled(self):
        self.rate("USD","2026-02-01",32_000_000)
        before=tracked_value(self.c,self.account(),"2026-01-31")
        self.assertIsNone(before.reporting_minor)
        base=valuation(self.c,10000,"TRY","2026-01-31")
        total=reporting_total((before,base),"TRY")
        self.assertEqual(total["known_subtotal_minor"],10000)
        self.assertIsNone(total["reporting_total_minor"])
        self.assertEqual(total["native_totals"],{"USD":10000,"TRY":10000})
        self.assertEqual(total["missing_currencies"],["USD"])
        self.assertFalse(total["complete"])
        zero=valuation(self.c,0,"EUR","2026-01-31")
        self.assertEqual(zero.reporting_minor,0)

    def test_multiple_units_and_negative_balance(self):
        self.rate("USD","2026-01-01",32_000_000)
        self.rate("EUR","2026-01-01",35_000_000)
        rows=[valuation(self.c,10000,"USD","2026-01-31"),valuation(self.c,-5000,"EUR","2026-01-31"),
              valuation(self.c,25000,"TRY","2026-01-31")]
        total=reporting_total(rows,"TRY")
        self.assertTrue(total["complete"])
        self.assertEqual(total["reporting_total_minor"],170000)
        self.assertEqual(total["native_totals"],{"USD":10000,"EUR":-5000,"TRY":25000})

    def test_no_rate_from_future_or_wrong_reporting_base(self):
        self.rate("USD","2026-02-01",32_000_000)
        self.assertIsNone(valuation(self.c,100,"USD","2026-01-01").reporting_minor)
        with self.assertRaises(ApiError):
            reporting_total([BalanceValue("USD",10,"EUR",8,800000,"2026-01-01")],"TRY")
        self.assertEqual(valuation(self.c,100,"USD","2026-02-01").reporting_minor,3200)

    def test_nontracked_and_unimplemented_trade_are_not_guessed(self):
        account=self.account()
        self.assertIsNone(tracked_value(self.c,{**account,"track_balance":0},"2026-01-01"))
        self.c.execute("INSERT INTO assets(id,name,asset_type,currency,account_id) VALUES(1,'QA asset','fon','USD',1)")
        self.c.execute("INSERT INTO investment_trades(asset_id,trade_type,trade_date,quantity_micro,price_minor,fx_rate_micro) "
                       "VALUES(1,'buy','2026-01-01',1000000,100,32000000)")
        with self.assertRaises(ApiError):
            tracked_value(self.c,account,"2026-01-01")

    def test_missing_native_metadata_is_explicit_failure(self):
        self.c.execute("INSERT INTO members(id,name) VALUES(1,'QA')")
        self.c.execute("INSERT INTO transactions(title,category,member_name,account_name,transaction_date,transaction_type,amount_minor,member_id,account_id) "
                       "VALUES('QA','QA','QA','QA','2026-01-01','income',100,1,1)")
        with self.assertRaises(ApiError):
            tracked_value(self.c,self.account(),"2026-01-31")
