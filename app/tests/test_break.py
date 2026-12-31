"""Hatalı girdiler ve kesintiler karşısında veri tutarlılığı."""

from __future__ import annotations

import io
import json
import socket
import sqlite3
import time
import unittest
from contextlib import closing
from unittest import mock

import test_server
from test_review import ReviewCase
from test_server import clock, config, db

import fields
import web


class BreakTests(ReviewCase):
    def raw_restore(self, body: bytes) -> int:
        return test_server.TransactionApiTests.raw(self, "POST", "/api/restore", body, "application/vnd.sqlite3")[0]

    def backup_file(self) -> bytes:
        self.request("POST", "/api/backups")
        return db.backup_files()[0].read_bytes()

    def test_thousands_of_largest_amounts_do_not_lock_the_app(self) -> None:
        largest = fields.MAX_AMOUNT_MINOR
        entry = self.add("transactions", self.valid_transaction(amount_minor=largest, transaction_date="2025-06-01"))["id"]
        self.add("transactions", self.valid_transaction(amount_minor=largest + 1), 400)
        with db.database() as connection:
            columns = ", ".join(c for c in db.columns(connection, "transactions") if c != "id")
            connection.execute(f"WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 5000)"
                               f" INSERT INTO transactions ({columns}) SELECT {columns} FROM transactions, n WHERE id = ?", (entry,))
        for path in ("/api/settings", "/api/reports/2025", "/api/net-worth", "/api/years/2025/close"):
            self.assertEqual(self.request("GET", path)[0], 200, path)
        self.assertEqual(self.json_request("GET", "/api/reports/2025")[1]["expense_minor"], 5001 * largest)

    def test_largest_trade_is_bounded_in_household_currency(self) -> None:
        asset = self.add("assets", {"name": "Dev", "asset_type": "hisse", "currency": "USD"})["id"]
        trade = {"asset_id": asset, "trade_type": "buy", "trade_date": "2026-01-05", "quantity_micro": 10**9, "price_minor": 10**9, "fx_rate_micro": 10**6}
        self.add("trades", trade)
        for change in ({"fx_rate_micro": 10**9}, {"quantity_micro": 10**15}, {"fee_minor": 10**12, "fx_rate_micro": 2 * 10**6}):
            self.assertIn("üst sınırı", self.add("trades", {**trade, **change}, 400)["error"])

    def test_file_whose_totals_overflow_is_refused(self) -> None:
        self.add("transactions", self.valid_transaction())
        data = json.loads(self.request("GET", "/api/export")[1])
        row = data["tables"]["transactions"][0]
        data["tables"]["transactions"] = [{**row, "id": number, "amount_minor": 9 * 10**18} for number in (1, 2)]
        self.assertEqual(self.request("POST", "/api/restore", data)[0], 400)
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 1)

    def close_with_limits(self) -> tuple[dict, dict]:
        self.add("transactions", {**self.valid_transaction(amount_minor=5_000_000, transaction_type="income", transaction_date="2025-03-05"),
                                  "category": "Düzenli gelir"})
        member = self.settings()["members"][0]["id"]
        self.change(f"members/{member}", {"limits": {str(self.named("categories", "Harçlık")["id"]): 7000}})
        self.assertEqual(self.json_request("POST", "/api/years/2025/close", {})[0], 200)
        return self.of_2025()

    def of_2025(self) -> tuple[dict, dict]:
        settings = self.settings()
        return tuple({month: value for month, value in settings[key].items() if month.startswith("2025")} for key in ("limits", "fixed_limits"))

    def test_closed_year_keeps_its_personal_limits(self) -> None:
        before = self.close_with_limits()
        self.assertTrue(any(before[0].values()))
        self.change(f"categories/{self.named('categories', 'Kişisel Bakım')['id']}", {"is_family": True})
        self.assertEqual(self.of_2025(), before)
        self.change(f"categories/{self.named('categories', 'Mutfak')['id']}", {"is_family": False})
        self.assertEqual(self.of_2025(), before)
        self.add("members", {"name": "Sonradan"})
        self.assertEqual(self.of_2025(), before)
        # Dosyadan geri yüklenince de aynıdır; yeniden açılan yıl bugünkü kuralla hesaplanır.
        data = json.loads(self.request("GET", "/api/export")[1])
        self.assertEqual(self.request("POST", "/api/restore", data)[0], 200)
        self.assertEqual(self.of_2025(), before)
        self.assertEqual(self.request("DELETE", "/api/years/2025/close")[0], 200)
        self.assertNotEqual(self.of_2025(), before)

    def test_year_closed_on_its_last_day_does_not_change_the_next_day(self) -> None:
        self.add("transactions", {**self.valid_transaction(amount_minor=900_000, transaction_type="income", transaction_date="2025-12-05"),
                                  "category": "Düzenli gelir"})
        with mock.patch.object(clock, "today", lambda: fields.date(2025, 12, 31)):
            before = self.close_with_limits()
        self.assertEqual(self.of_2025(), before)

    def test_years_closed_before_the_update_are_kept_too(self) -> None:
        before = self.close_with_limits()
        with closing(sqlite3.connect(config.DATABASE_PATH)) as old:
            old.executescript("ALTER TABLE accounts DROP COLUMN currency; ALTER TABLE transactions DROP COLUMN source_currency; ALTER TABLE transactions DROP COLUMN target_currency; ALTER TABLE transactions DROP COLUMN reporting_currency; ALTER TABLE transactions DROP COLUMN source_native_minor; ALTER TABLE transactions DROP COLUMN target_native_minor; ALTER TABLE transactions DROP COLUMN transfer_rate_micro; ALTER TABLE transactions DROP COLUMN transfer_rate_date; ALTER TABLE transactions DROP COLUMN source_reporting_rate_micro; ALTER TABLE transactions DROP COLUMN source_reporting_rate_date; ALTER TABLE transactions DROP COLUMN target_reporting_rate_micro; ALTER TABLE transactions DROP COLUMN target_reporting_rate_date; ALTER TABLE transactions DROP COLUMN target_reporting_minor; DROP TABLE interest_auto_rules; DROP TABLE interest_postings; ALTER TABLE accounts DROP COLUMN interest_rule; DROP TABLE plan_limits; PRAGMA user_version = 39;")
        old_file = config.DATABASE_PATH.read_bytes()
        db.initialize_database()
        self.change(f"categories/{self.named('categories', 'Mutfak')['id']}", {"is_family": False})
        self.assertEqual(self.of_2025(), before)
        self.assertEqual(self.raw_restore(old_file), 200)
        self.change(f"categories/{self.named('categories', 'Mutfak')['id']}", {"is_family": False})
        self.assertEqual(self.of_2025(), before)

    def test_backup_with_a_damaged_table_definition_is_refused(self) -> None:
        self.add("transactions", self.valid_transaction())
        body = self.backup_file()
        for old, new in ((b"sort_order INTEGER", b"sort_ordxr INTEGER"), (b"monthly_income_minor INTEGER", b"monthly_income_min\xffr INTEGER")):
            with self.subTest(new=new):
                self.assertIn(old, body)
                self.assertEqual(self.raw_restore(body.replace(old, new)), 400)
                self.assertEqual(self.request("GET", "/api/settings")[0], 200)
        with closing(sqlite3.connect(config.DATA_DIR / "tur.sqlite3")) as copy:
            copy.deserialize(body)
            copy.execute("UPDATE accounts SET opening_balance_minor = 'bozuk'")
            copy.commit()
            self.assertEqual(self.raw_restore(copy.serialize()), 400)
        self.assertEqual(self.raw_restore(body), 200)

    def test_full_disk_is_explained(self) -> None:
        def full(*args: object) -> None:
            raise sqlite3.OperationalError("database or disk is full")
        with mock.patch.object(web, "apply_write", full):
            status, body = self.json_request("POST", "/api/transactions", self.valid_transaction())
        self.assertEqual((status, "diskte yer" in body["error"]), (507, True))
        self.assertEqual(self.json_request("GET", "/api/transactions")[1], [])

    def test_unreadable_request_line_leaves_no_trace_in_the_log(self) -> None:
        with mock.patch("sys.stderr", new_callable=io.StringIO) as errors, socket.create_connection(("127.0.0.1", self.port)) as link:
            link.sendall(b"GET / HTTP/9.9\r\n\r\n")
            # Hata sayfasının uzunluğu Python sürümüne göre değişir; yanıt bağlantı kapanana kadar okunur.
            link.settimeout(5)
            answer = b"".join(iter(lambda: link.recv(4096), b""))
        self.assertIn(b"505", answer)
        self.assertNotIn("Traceback", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
