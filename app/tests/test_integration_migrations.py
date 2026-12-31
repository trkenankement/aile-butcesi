"""Birleşik şema göçü: yalnız sentetik eski kayıtlar ve taşınabilir dosyalar."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import test_server
from test_server import config, db
from test_review import ReviewCase
import backup


class IntegratedMigrationTests(ReviewCase):
    def verify_legacy_schema(self, version: int) -> None:
        path = config.DATA_DIR / f"synthetic-old-{version}.sqlite3"
        with closing(sqlite3.connect(path, isolation_level=None)) as connection:
            connection.row_factory = sqlite3.Row
            db.apply_migrations(connection, upto=40)
            role = connection.execute("SELECT id FROM roles WHERE is_admin=1").fetchone()[0]
            member = connection.execute("INSERT INTO members(name,role_id,monthly_income_minor) VALUES('QA Migration',?,12345)", (role,)).lastrowid
            account = connection.execute(
                "INSERT INTO accounts(name,kind,owner_member_id,track_balance,opening_date,opening_balance_minor) "
                "VALUES('QA Migration Bank','banka',?,1,'2025-01-01',10001)", (member,)).lastrowid
            if version == 41:
                # Bu özel geliştirme şemasındaki güvenlik tabloları yayımlanan 042 ile aynı biçimdedir.
                private_schema = next(p for number,p in db.migration_files() if number == 42)
                connection.executescript(private_schema.read_text(encoding="utf-8") + "\nPRAGMA user_version=41;")
                connection.execute("INSERT INTO second_factors(member_id,secret,last_step) VALUES(?,?,?)",
                                   (member, "QA_SENTINEL_NOT_A_REAL_SECRET", 123))
                connection.execute("INSERT INTO security_events(happened_at,kind,member) VALUES('2026-01-01T00:00:00','qa','QA Migration')")
            tables = {}
            for table in config.DATA_TABLES:
                if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    tables[table] = [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]
            old_json = {"app":"aile-butcesi", "format":1, "schema_version":version, "tables":tables}
            db.apply_migrations(connection)
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], db.latest_version())
            for table in ("interest_postings","account_activity","second_factors","security_events"):
                self.assertIsNotNone(connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
            self.assertEqual(tuple(connection.execute("SELECT opening_balance_minor,interest_rule FROM accounts WHERE id=?", (account,)).fetchone()), (10001,None))
            self.assertEqual(connection.execute("SELECT monthly_income_minor FROM members WHERE id=?", (member,)).fetchone()[0], 12345)
            self.assertEqual(connection.execute("SELECT currency FROM accounts WHERE id=?", (account,)).fetchone()[0],"TRY")
            if version == 41:
                self.assertEqual(connection.execute("SELECT last_step FROM second_factors WHERE member_id=?", (member,)).fetchone()[0], 123)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM security_events").fetchone()[0], 1)
            self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            backup.check_restored(connection)
            exported = backup.export_data(connection)
            self.assertNotIn("second_factors", exported["tables"])
            self.assertNotIn("security_events", exported["tables"])
            self.assertNotIn("QA_SENTINEL", json.dumps(exported))
        for name, payload in (("legacy", old_json), ("current", exported)):
            work = backup.prepare_restore("json", json.dumps(payload).encode(), config.DATA_DIR / f"restored-{version}-{name}.sqlite3")
            try:
                self.assertEqual(work.execute("PRAGMA user_version").fetchone()[0], db.latest_version())
                self.assertEqual(work.execute("SELECT opening_balance_minor FROM accounts WHERE id=?", (account,)).fetchone()[0], 10001)
                for table in ("second_factors","security_events"):
                    self.assertEqual(work.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)
                self.assertEqual(work.execute("PRAGMA foreign_key_check").fetchall(), [])
            finally:
                work.close()

    def test_base40_upgrade_preserves_records_and_roundtrips(self):
        self.verify_legacy_schema(40)

    def test_local41_upgrade_preserves_private_state_but_never_exports_it(self):
        self.verify_legacy_schema(41)