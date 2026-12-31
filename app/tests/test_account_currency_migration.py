"""Aday geçiş SQL'i, canlı göç listesi dışında izole şema 40 üzerinde denenir."""
from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path

from test_gaps import db
from backup import build_from_export, export_data
from config import DATA_TABLES

CANDIDATE_SQL = Path(__file__).resolve().parents[2] / "docs" / "hesap-para-birimleri-goc-taslak.sql"


class AccountCurrencyMigrationTests(unittest.TestCase):
    def fixture(self, currency=None):
        connection = sqlite3.connect(":memory:", isolation_level=None)
        connection.row_factory = sqlite3.Row
        self.addCleanup(connection.close)
        db.apply_migrations(connection, upto=40)
        if currency is None:
            return connection
        connection.execute("UPDATE household SET currency=?", (currency,))
        connection.execute("INSERT INTO members(id,name) VALUES(1,'QA')")
        connection.execute("INSERT INTO accounts(id,name,kind,track_balance,opening_date,opening_balance_minor) "
                           "VALUES(1,'QA bank','banka',1,'2025-01-01',123456),"
                           "(2,'QA card','kredi_karti',1,'2025-01-01',-10000)")
        connection.execute("UPDATE accounts SET credit_limit_minor=50000 WHERE id=2")
        for id_, kind, amount in ((1, "income", 12345), (2, "expense", 2345), (3, "expense", -345), (4, "transfer", 456)):
            connection.execute("INSERT INTO transactions(id,title,category,member_name,account_name,transaction_date,"
                               "transaction_type,amount_minor,member_id,account_id,target_account_id) "
                               "VALUES(?,?,'QA','QA','QA bank','2025-03-01',?,?,1,1,?)",
                               (id_, kind, kind, amount, 2 if kind == "transfer" else None))
        return connection

    def run_candidate(self, connection):
        present={row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        before = {table: [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                  for table in DATA_TABLES if table in present}
        connection.executescript("BEGIN;\n" + CANDIDATE_SQL.read_text(encoding="utf-8") + "\nCOMMIT;")
        for table, old in before.items():
            new = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid")]
            self.assertEqual(len(new), len(old), table)
            self.assertEqual([{key: n[key] for key in o} for o, n in zip(old, new)], old, table)
        self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    def assert_metadata(self, connection, currency):
        self.assertEqual([row[0] for row in connection.execute("SELECT currency FROM accounts ORDER BY id")], [currency] * 2)
        for row in connection.execute("SELECT * FROM transactions ORDER BY id"):
            self.assertEqual((row["source_currency"], row["reporting_currency"]), (currency, currency))
            self.assertEqual(row["source_native_minor"], row["amount_minor"])
            self.assertEqual(row["source_reporting_rate_micro"], 1_000_000)
            self.assertEqual(row["source_reporting_rate_date"], row["transaction_date"])
            if row["transaction_type"] == "transfer":
                self.assertEqual(row["target_currency"], currency)
                self.assertEqual(row["target_native_minor"], row["amount_minor"])
                self.assertEqual(row["target_reporting_minor"], row["amount_minor"])
                self.assertEqual(row["target_reporting_rate_micro"], 1_000_000)
                self.assertEqual(row["target_reporting_rate_date"], row["transaction_date"])
                self.assertEqual(row["transfer_rate_micro"], 1_000_000)
                self.assertEqual(row["transfer_rate_date"], row["transaction_date"])
            else:
                for key in ("target_currency", "target_native_minor", "target_reporting_minor",
                            "target_reporting_rate_micro", "target_reporting_rate_date", "transfer_rate_micro", "transfer_rate_date"):
                    self.assertIsNone(row[key])

    def test_old_households_keep_all_old_values(self):
        for currency in ("TRY", "USD", "EUR", "GBP"):
            with self.subTest(currency=currency):
                connection = self.fixture(currency)
                self.run_candidate(connection)
                self.assert_metadata(connection, currency)

    def test_empty_schema_and_legacy_default(self):
        connection = self.fixture()
        self.run_candidate(connection)
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM accounts").fetchone()[0], 0)
        connection = self.fixture("USD")
        connection.execute("DELETE FROM household")
        self.run_candidate(connection)
        self.assert_metadata(connection, "TRY")

    def test_old_json_restore_then_candidate_migration(self):
        legacy = self.fixture("EUR")
        present={row[0] for row in legacy.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        from config import EXPORT_FORMAT
        exported={"app":"aile-butcesi","format":EXPORT_FORMAT,"schema_version":40,
                  "tables":{table:[dict(row) for row in legacy.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                            for table in DATA_TABLES if table in present}}
        exported["tables"].setdefault("admin_account",[])
        restored = sqlite3.connect(":memory:", isolation_level=None)
        restored.row_factory = sqlite3.Row
        self.addCleanup(restored.close)
        build_from_export(exported, restored)
        if "currency" not in db.columns(restored,"accounts"):
            self.run_candidate(restored)
        self.assert_metadata(restored, "EUR")

    def test_candidate_not_a_live_migration(self):
        self.assertNotIn(CANDIDATE_SQL, [path for _, path in db.migration_files()])
