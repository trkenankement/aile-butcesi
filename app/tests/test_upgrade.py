"""Para birimi alanı bulunan alternatif şemanın yükseltilmesi."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

SERVER_DIR = Path(__file__).resolve().parents[1] / "src" / "server"
sys.path.insert(0, str(SERVER_DIR))

import backup
import config
import db


def unpublished_database(path: Path) -> None:
    """36'ya kadar göç, ardından o sürümdeki 37. adım (bugünkü 038 dosyası)."""
    with closing(sqlite3.connect(path, isolation_level=None)) as old:
        db.apply_migrations(old, upto=36)
        currency = (config.MIGRATIONS_DIR / "038_household_currency.sql").read_text(encoding="utf-8")
        old.executescript("BEGIN;\n" + currency + "\nPRAGMA user_version = 37;\nCOMMIT;")
        old.execute("INSERT OR REPLACE INTO household (id, name, setup_completed, currency) VALUES (1, 'Deneme', 1, 'EUR')")
        old.execute("INSERT INTO fx_rates (currency, rate_date, rate_micro) VALUES ('TRY', '2026-01-02', 27000)")


class UnpublishedUpgradeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original = config.DATA_DIR, config.DATABASE_PATH
        config.DATA_DIR = Path(self.temp_dir.name)
        config.DATABASE_PATH = config.DATA_DIR / "eski.sqlite3"

    def tearDown(self) -> None:
        config.DATA_DIR, config.DATABASE_PATH = self.original
        self.temp_dir.cleanup()

    def check(self, connection) -> None:
        self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], db.latest_version())
        self.assertIn("transfer_id", db.columns(connection, "investment_trades"))
        self.assertEqual(connection.execute("SELECT currency FROM household").fetchone()[0], "EUR")
        self.assertEqual(connection.execute("SELECT rate_micro FROM fx_rates WHERE currency = 'TRY'").fetchone()[0], 27000)

    def test_database_gets_the_missing_step_after_a_backup(self) -> None:
        unpublished_database(config.DATABASE_PATH)
        db.initialize_database()
        with db.database() as connection:
            self.check(connection)
        self.assertEqual([p.name.split("-", 4)[-1] for p in db.backup_files()], ["goc-oncesi-v37.sqlite3"])
        db.initialize_database()
        self.assertEqual(len(db.backup_files()), 1)

    def test_export_file_from_that_build_can_be_loaded(self) -> None:
        unpublished_database(config.DATABASE_PATH)
        with closing(sqlite3.connect(config.DATABASE_PATH)) as old:
            old.row_factory = sqlite3.Row
            with mock.patch.object(backup, "DATA_TABLES", tuple(t for t in config.DATA_TABLES if t not in {"plan_limits", "account_activity", "interest_postings"})):
                data = backup.export_data(old)
        self.assertEqual(data["schema_version"], 37)
        with closing(sqlite3.connect(config.DATA_DIR / "yeni.sqlite3", isolation_level=None)) as work:
            backup.build_from_export(data, work)
            self.check(work)


if __name__ == "__main__":
    unittest.main()
