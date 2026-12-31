"""Isolated inactive dual-leg candidate tests; no production migration activation."""
from __future__ import annotations

import json
import sqlite3
import unittest
from pathlib import Path

from test_gaps import db
from account_currency import DatedRate, quote_transfer
from access import ApiError
from currency_ledger import check_candidate_ledger, quote_movement, transfer_row, native_movements, validate_row

SQL = Path(__file__).resolve().parents[2] / "docs" / "hesap-para-birimleri-goc-taslak.sql"
DAY = "2026-06-01"


class CurrencyLedgerCandidateTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:", isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        db.apply_migrations(self.conn, upto=40)
        self.conn.execute("UPDATE household SET currency='TRY'")
        self.conn.execute("INSERT INTO members(id,name) VALUES(1,'Synthetic QA')")
        for id_, kind in ((1, "banka"), (2, "banka"), (3, "kredi_karti"), (4, "banka")):
            self.conn.execute("INSERT INTO accounts (id,name,kind,track_balance,opening_date,opening_balance_minor) "
                              "VALUES(?,?,?,1,'2016-01-01',0)", (id_, str(id_), kind))
        self.conn.executescript(SQL.read_text(encoding="utf-8"))
        self.conn.execute("UPDATE accounts SET currency='USD' WHERE id IN (2,3)")
        self.conn.execute("UPDATE accounts SET currency='EUR' WHERE id=4")

    def quote(self, day=DAY, amount=10_000, target=320_000):
        return transfer_row(quote_transfer(source_currency="USD", target_currency="TRY", reporting_currency="TRY",
                           transaction_date=day, source_minor=amount, target_minor=target,
                           transfer_rate=DatedRate(32_000_000, day), source_reporting_rate=DatedRate(32_000_000, day)))

    def insert(self, *, kind, source, target=None, day=DAY, values):
        values = dict(title="Synthetic QA", category="Synthetic QA", member_name="Synthetic QA", account_name=str(source),
                      transaction_type=kind, transaction_date=day, account_id=source, target_account_id=target,
                      member_id=1, **values)
        columns = list(values)
        return self.conn.execute(f"INSERT INTO transactions ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
                                 [values[k] for k in columns]).lastrowid

    def row(self, key):
        return dict(self.conn.execute("SELECT * FROM transactions WHERE id=?", (key,)).fetchone())

    def test_120_month_cross_currency_balance_conservation(self):
        for i in range(120):
            day = f"{2016 + i // 12}-{i % 12 + 1:02d}-01"
            # Independent synthetic source deposit $100, then $50->1600 TRY.
            income = quote_movement(kind="income", source_currency="USD", reporting_currency="TRY",
                                    day=day, native_minor=10_000,
                                    reporting_rate=DatedRate(32_000_000, day)).row()
            self.insert(kind="income", source=2, day=day, values=income)
            self.insert(kind="transfer", source=2, target=1, day=day, values=self.quote(day, 5000, 160000))
            last = f"{2016 + i // 12}-{i % 12 + 1:02d}-28"
            self.assertEqual(native_movements(self.conn, 2, "2016-01-01", last), (i + 1) * 5000)
            self.assertEqual(native_movements(self.conn, 1, "2016-01-01", last), (i + 1) * 160000)
        self.assertEqual(self.conn.execute("SELECT SUM(amount_minor) FROM transactions WHERE transaction_type='income'").fetchone()[0], 38_400_000)
        self.assertEqual(native_movements(self.conn, 2, "2026-01-01", "2026-12-31"), 0)
        check_candidate_ledger(self.conn)

    def test_same_foreign_card_and_refund_native_effects(self):
        rate = DatedRate(32_000_000, DAY)
        expense = quote_movement(kind="expense", source_currency="USD", reporting_currency="TRY", day=DAY,
                                 native_minor=5000, reporting_rate=rate).row()
        refund = quote_movement(kind="expense", source_currency="USD", reporting_currency="TRY", day=DAY,
                                native_minor=-1500, reporting_rate=rate).row()
        self.insert(kind="expense", source=3, values=expense)
        self.insert(kind="expense", source=3, values=refund)
        payment = transfer_row(quote_transfer(source_currency="USD", target_currency="USD", reporting_currency="TRY",
                                transaction_date=DAY, source_minor=3500, source_reporting_rate=rate))
        self.insert(kind="transfer", source=2, target=3, values=payment)
        self.assertEqual(native_movements(self.conn, 3, DAY, DAY), 0)
        self.assertEqual(native_movements(self.conn, 2, DAY, DAY), -3500)
        self.assertEqual(refund["amount_minor"], -48000)
        check_candidate_ledger(self.conn)

    def test_metadata_mismatches_report_and_native(self):
        key = self.insert(kind="transfer", source=2, target=1, values=self.quote())
        before = self.row(key)
        for column, new in (("source_native_minor",9999), ("target_native_minor",319999),
                            ("target_reporting_minor",319999), ("amount_minor",319999),
                            ("target_reporting_rate_micro",999999), ("source_reporting_rate_date","2026-06-02"),
                            ("reporting_currency","EUR"), ("target_currency","USD"), ("source_currency","EUR")):
            with self.subTest(column=column):
                self.conn.execute("BEGIN")
                self.conn.execute(f"UPDATE transactions SET {column}=? WHERE id=?", (new,key))
                with self.assertRaises(ApiError):
                    check_candidate_ledger(self.conn)
                self.conn.execute("ROLLBACK")
                self.assertEqual(self.row(key), before)
        check_candidate_ledger(self.conn)

    def test_delete_restore_and_atomic_rollback(self):
        key = self.insert(kind="transfer", source=2, target=1, values=self.quote())
        before = self.row(key)
        # Simulate source row + target leg as one row: partial deletion is impossible.
        self.conn.execute("BEGIN")
        self.conn.execute("DELETE FROM transactions WHERE id=?", (key,))
        self.assertEqual(native_movements(self.conn, 1, DAY, DAY), 0)
        self.assertEqual(native_movements(self.conn, 2, DAY, DAY), 0)
        self.conn.execute("ROLLBACK")
        self.assertEqual(self.row(key), before)
        self.conn.execute("DELETE FROM transactions WHERE id=?", (key,))
        restored = json.loads(json.dumps(before))
        cols = list(restored)
        self.conn.execute(f"INSERT INTO transactions ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",
                          [restored[k] for k in cols])
        self.assertEqual(self.row(key), before)
        self.assertEqual(native_movements(self.conn,1,DAY,DAY), 320000)
        self.assertEqual(native_movements(self.conn,2,DAY,DAY), -10000)
        check_candidate_ledger(self.conn)

    def test_explicit_quote_rejects_tiny_and_future_rates(self):
        for native in (0, True, 1.2, -1):
            with self.subTest(native=native), self.assertRaises(ApiError):
                quote_movement(kind="income", source_currency="USD", reporting_currency="TRY", day=DAY,
                               native_minor=native, reporting_rate=DatedRate(32_000_000, DAY))
        for kind in ("income", "expense"):
            with self.assertRaises(ApiError):
                quote_movement(kind=kind, source_currency="TRY", reporting_currency="USD", day=DAY,
                               native_minor=1, reporting_rate=DatedRate(10_000, DAY))
        with self.assertRaises(ApiError):
            quote_movement(kind="income", source_currency="USD", reporting_currency="TRY", day=DAY,
                           native_minor=10, reporting_rate=DatedRate(32_000_000, "2026-06-02"))
        q = quote_transfer(source_currency="TRY", target_currency="EUR", reporting_currency="USD",
                           transaction_date=DAY, source_minor=100, target_minor=1,
                           transfer_rate=DatedRate(10_000, DAY),
                           source_reporting_rate=DatedRate(30_000,DAY),
                           target_reporting_rate=DatedRate(100_000,DAY))
        with self.assertRaises(ApiError):
            transfer_row(q)

    def test_nontransfer_target_fields_and_sign_rejected(self):
        income = quote_movement(kind="income", source_currency="USD", reporting_currency="TRY", day=DAY,
                                native_minor=1000, reporting_rate=DatedRate(32_000_000,DAY)).row()
        key = self.insert(kind="income", source=2, values=income)
        source = dict(self.conn.execute("SELECT * FROM accounts WHERE id=2").fetchone())
        for overrides in ({"target_currency":"TRY"}, {"target_native_minor":1},
                          {"source_native_minor":-1000}, {"source_reporting_rate_micro":0}):
            with self.subTest(overrides=overrides), self.assertRaises(ApiError):
                validate_row({**self.row(key), **overrides},source,None,"TRY")
        check_candidate_ledger(self.conn)
