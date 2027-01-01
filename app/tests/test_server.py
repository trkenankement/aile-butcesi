from __future__ import annotations

import http.client
import io
import json
import re
import socket
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, date, timedelta
import sys
import tempfile
import threading
import unittest
import urllib.error
from unittest import mock
from pathlib import Path
from http.server import ThreadingHTTPServer

SERVER_DIR = Path(__file__).resolve().parents[1] / "src" / "server"
sys.path.insert(0, str(SERVER_DIR))

import access
import balances
import clock
import config
import db
import encryption
import fields
import market
import server
import vault
import web
import seed_demo_data
from fixture_data import new_database, seed_demo_data as seed_fixture


def source_now() -> datetime:
    """Kur ve fiyat kaynağının "şimdi"si: sunucunun bugünü, Türkiye saatiyle öğle. Makine UTC'deyken gece yarısından
    sonra iki ülkenin günü farklıdır; testler bu yüzden saate göre sonuç vermesin."""
    return datetime.combine(date.today(), datetime.min.time().replace(hour=12), market.TURKEY_TZ)


class TransactionApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_data_dir = config.DATA_DIR
        self.original_database_path = config.DATABASE_PATH
        config.DATA_DIR = Path(self.temp_dir.name)
        config.DATABASE_PATH = config.DATA_DIR / "test.sqlite3"
        new_database()
        with db.database() as connection:
            connection.executemany("INSERT INTO members (name, monthly_income_minor) VALUES (?, ?)", [("Elif", 4750000), ("Mert", 5300000)])
            connection.executemany("INSERT INTO accounts (name, kind) VALUES (?, ?)", [("Banka hesabı", "banka"), ("Elif vadesiz", "banka"), ("Ortak hesap", "ortak")])
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.RequestHandler)
        # Wait for post-response writes before resetting globals or removing the test DB.
        self.httpd.daemon_threads = False
        self.thread = threading.Thread(target=self.httpd.serve_forever, args=(0.02,), daemon=True)
        self.thread.start()
        self.port = self.httpd.server_address[1]

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        config.DATA_DIR = self.original_data_dir
        config.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    def request(self, method: str, path: str, payload: object | None = None, headers: dict[str, str] | None = None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request_headers = dict(headers or {})
        if body is not None:
            request_headers.setdefault("Content-Type", "application/json")
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        response_body = response.read()
        connection.close()
        return response.status, response_body

    @staticmethod
    def valid_transaction(**overrides: object) -> dict[str, object]:
        payload: dict[str, object] = {
            "title": "Market alışverişi",
            "category": "Mutfak",
            "member_name": "Elif",
            "account_name": "Banka hesabı",
            "transaction_date": "2026-12-12",
            "amount_minor": 12345,
            "transaction_type": "expense",
        }
        payload.update(overrides)
        return payload

    def test_create_list_and_delete_transaction(self) -> None:
        status, body = self.request("POST", "/api/transactions", self.valid_transaction())
        self.assertEqual(status, 201)
        transaction_id = json.loads(body)["id"]

        status, body = self.request("GET", "/api/transactions")
        rows = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount_minor"], 12345)
        self.assertEqual(rows[0]["transaction_date"], "2026-12-12")

        status, _ = self.request("DELETE", f"/api/transactions/{transaction_id}")
        self.assertEqual(status, 200)
        status, body = self.request("GET", "/api/transactions")
        self.assertEqual(json.loads(body), [])

    def test_lost_answer_does_not_save_the_same_entry_twice(self) -> None:
        """Yanıt yolda kaybolunca tarayıcı aynı isteği aynı anahtarla yollar; kayıt tek kalır."""
        key = {"X-Request-Key": "0123456789abcdef0123456789abcdef"}
        first = self.request("POST", "/api/transactions", self.valid_transaction(), key)
        self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(), key), first)
        self.assertEqual(len(json.loads(self.request("GET", "/api/transactions")[1])), 1)
        # Yeni anahtar ya da anahtarsız istek yeni kayıttır; geri çevrilen istek anahtarı harcamaz.
        self.request("POST", "/api/transactions", self.valid_transaction(), {"X-Request-Key": "f" * 32})
        self.request("POST", "/api/transactions", self.valid_transaction())
        retry = {"X-Request-Key": "a" * 32}
        self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(amount_minor=0), retry)[0], 400)
        with mock.patch.object(web, "apply_write", side_effect=RuntimeError):
            self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(), retry)[0], 500)
        with mock.patch.object(web, "database", self.failing_commit):
            self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(), retry)[0], 507)
        self.assertEqual(len(json.loads(self.request("GET", "/api/transactions")[1])), 3)
        self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(), retry)[0], 201)
        self.assertEqual(len(json.loads(self.request("GET", "/api/transactions")[1])), 4)

    @staticmethod
    @contextmanager
    def failing_commit():
        """Kayıt yazıldıktan sonra diske işlenemeyen istek."""
        with db.database() as connection:
            yield connection
            raise OSError("disk dolu")

    def test_log_cannot_be_forged_with_control_characters(self) -> None:
        with mock.patch("sys.stdout", new_callable=io.StringIO) as output, socket.create_connection(("127.0.0.1", self.port)) as link:
            link.sendall(b"GET /api/\x1b[2Jtemiz\x07 HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n")
            while link.recv(4096):
                pass
        self.assertIn(r"\x1b[2Jtemiz\x07", output.getvalue())
        self.assertNotIn("\x1b", output.getvalue())

    def test_rejects_invalid_payloads(self) -> None:
        invalid_payloads = [
            self.valid_transaction(amount_minor=0),
            self.valid_transaction(amount_minor=12.34),
            self.valid_transaction(transaction_type="unknown"),
            self.valid_transaction(transaction_date="not-a-date"),
            self.valid_transaction(transaction_date="2026-02-30"),
            self.valid_transaction(title=""),
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                status, _ = self.request("POST", "/api/transactions", payload)
                self.assertEqual(status, 400)

    def test_requires_json_and_limits_request_size(self) -> None:
        body = json.dumps(self.valid_transaction()).encode("utf-8")
        status, _ = self.request("POST", "/api/transactions", headers={"Content-Type": "text/plain"})
        self.assertEqual(status, 415)

        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request(
            "POST",
            "/api/transactions",
            body=body + b" " * (config.MAX_REQUEST_BYTES + 1 - len(body)),
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        response.read()
        connection.close()
        self.assertEqual(response.status, 413)

    def test_update_transaction(self) -> None:
        status, body = self.request("POST", "/api/transactions", self.valid_transaction())
        transaction_id = json.loads(body)["id"]
        status, _ = self.request("PUT", f"/api/transactions/{transaction_id}", self.valid_transaction(amount_minor=999, title="Düzeltilmiş"))
        self.assertEqual(status, 200)
        rows = json.loads(self.request("GET", "/api/transactions")[1])
        self.assertEqual((rows[0]["title"], rows[0]["amount_minor"]), ("Düzeltilmiş", 999))
        status, _ = self.request("PUT", "/api/transactions/999", self.valid_transaction())
        self.assertEqual(status, 404)
        status, _ = self.request("PUT", f"/api/transactions/{transaction_id}", self.valid_transaction(amount_minor=-5))
        self.assertEqual(status, 400)

    def test_lists_newest_date_first(self) -> None:
        self.request("POST", "/api/transactions", self.valid_transaction(transaction_date="2026-12-21", title="Yeni"))
        self.request("POST", "/api/transactions", self.valid_transaction(transaction_date="2026-12-02", title="Geriye tarihli"))
        rows = json.loads(self.request("GET", "/api/transactions")[1])
        self.assertEqual([row["title"] for row in rows], ["Yeni", "Geriye tarihli"])

    def test_transfer_requires_distinct_target_account(self) -> None:
        transfer = self.valid_transaction(transaction_type="transfer", category="Transfer", account_name="Elif vadesiz")
        self.assertEqual(self.request("POST", "/api/transactions", transfer)[0], 400)
        self.assertEqual(self.request("POST", "/api/transactions", {**transfer, "target_account_name": "elif VADESİZ"})[0], 400)
        status, body = self.request("POST", "/api/transactions", {**transfer, "target_account_name": "Ortak hesap"})
        self.assertEqual(status, 201)
        rows = json.loads(self.request("GET", "/api/transactions")[1])
        self.assertEqual(rows[0]["target_account_name"], "Ortak hesap")
        self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(target_account_name="Ortak hesap"))[0], 400)

    def test_rejects_dates_outside_supported_range(self) -> None:
        for value in ("1999-12-31", "2101-01-01"):
            with self.subTest(value=value):
                self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(transaction_date=value))[0], 400)

    def test_rejects_unknown_host_header(self) -> None:
        status, _ = self.request("GET", "/api/transactions", headers={"Host": "evil.example"})
        self.assertEqual(status, 421)
        status, _ = self.request("GET", "/api/transactions", headers={"Host": f"localhost:{self.port}"})
        self.assertEqual(status, 200)

    def test_migrates_database_created_by_first_version(self) -> None:
        old_path = config.DATA_DIR / "eski.sqlite3"
        connection = sqlite3.connect(old_path)
        connection.executescript((config.MIGRATIONS_DIR / "001_transactions.sql").read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO transactions (title, category, member_name, account_name, transaction_date, amount_minor, transaction_type) "
            "VALUES ('Eski', 'Mutfak', 'Elif', 'Nakit', '2026-12-01', 100, 'expense')"
        )
        connection.commit()
        connection.close()
        config.DATABASE_PATH = old_path
        db.initialize_database()
        db.initialize_database()
        connection = sqlite3.connect(old_path)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(transactions)")}
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        count = connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        connection.close()
        self.assertIn("target_account_name", columns)
        self.assertEqual((version, count), (db.latest_version(), 1))
        connection = sqlite3.connect(old_path)
        linked = connection.execute(
            "SELECT m.name, a.name, c.name FROM transactions t JOIN members m ON m.id = t.member_id "
            "JOIN accounts a ON a.id = t.account_id JOIN categories c ON c.id = t.category_id"
        ).fetchone()
        connection.close()
        self.assertEqual(linked, ("Elif", "Nakit", "Mutfak"))

    def test_delete_returns_not_found_for_unknown_id(self) -> None:
        status, _ = self.request("DELETE", "/api/transactions/999")
        self.assertEqual(status, 404)

    def json_request(self, method: str, path: str, payload: object | None = None):
        status, body = self.request(method, path, payload)
        return status, json.loads(body) if body else None

    def test_settings_lists_default_categories(self) -> None:
        status, settings = self.json_request("GET", "/api/settings")
        self.assertEqual(status, 200)
        spending = [c for c in settings["categories"] if c["behavior"] != "income"]
        self.assertEqual(len(spending), 16)
        self.assertEqual(sum(c["rate_bp"] for c in spending), 10000)
        self.assertEqual({c["name"] for c in settings["categories"] if c["behavior"] == "income"}, {"Düzenli gelir", "Ek gelir"})
        self.assertEqual([m["name"] for m in settings["members"]], ["Elif", "Mert"])

    def test_member_crud_rename_and_deactivate(self) -> None:
        status, created = self.json_request("POST", "/api/members", {"name": "Deniz", "monthly_income_minor": 1000000})
        self.assertEqual(status, 201)
        self.assertEqual(self.json_request("POST", "/api/members", {"name": "deniz"})[0], 409)
        status, tx = self.json_request("POST", "/api/transactions", self.valid_transaction(member_name=None, member_id=created["id"]))
        self.assertEqual(status, 201)
        self.assertEqual(self.json_request("PUT", f"/api/members/{created['id']}", {"name": "Deniz Y."})[0], 200)
        rows = self.json_request("GET", "/api/transactions")[1]
        self.assertEqual(rows[0]["member_name"], "Deniz Y.")
        status, body = self.json_request("DELETE", f"/api/members/{created['id']}")
        self.assertEqual((status, body.get("deactivated")), (200, True))
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction(member_name=None, member_id=created["id"]))[0], 400)
        edit = self.valid_transaction(member_name=None, member_id=created["id"], amount_minor=500)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{tx['id']}", edit)[0], 200)
        status, unused = self.json_request("POST", "/api/members", {"name": "Geçici"})
        self.assertEqual(self.json_request("DELETE", f"/api/members/{unused['id']}")[1], {"deleted_id": unused["id"]})

    def test_account_validation(self) -> None:
        self.assertEqual(self.json_request("POST", "/api/accounts", {"name": "Kart", "kind": "bilinmeyen"})[0], 400)
        status, card = self.json_request("POST", "/api/accounts", {"name": "Bonus Kart", "kind": "kredi_karti", "payment_day": 15, "owner_member_id": 1})
        self.assertEqual(status, 201)
        account = [a for a in self.json_request("GET", "/api/settings")[1]["accounts"] if a["id"] == card["id"]][0]
        self.assertEqual((account["payment_day"], account["owner_member_id"]), (15, 1))
        self.assertEqual(self.json_request("POST", "/api/accounts", {"name": "Kart 2", "kind": "kredi_karti", "payment_day": 32})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/accounts", {"name": "Kart 3", "owner_member_id": 999})[0], 400)

    def test_category_rates_cannot_exceed_hundred_percent(self) -> None:
        status, error = self.json_request("POST", "/api/categories", {"name": "Yeni", "group_name": "Diğer", "rate_bp": 1})
        self.assertEqual(status, 400)
        self.assertIn("%100,01", error["error"])
        status, created = self.json_request("POST", "/api/categories", {"name": "Yeni", "group_name": "Diğer", "rate_bp": 0})
        self.assertEqual(status, 201)
        mutfak = [c for c in self.json_request("GET", "/api/settings")[1]["categories"] if c["name"] == "Mutfak"][0]
        self.assertEqual(self.json_request("PUT", f"/api/categories/{mutfak['id']}", {"rate_bp": 1000})[0], 200)
        self.assertEqual(self.json_request("PUT", f"/api/categories/{created['id']}", {"rate_bp": 200})[0], 200)
        self.assertEqual(self.json_request("PUT", f"/api/categories/{created['id']}", {"rate_bp": 201})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/categories", {"name": "transfer", "group_name": "X"})[0], 400)

    def test_category_must_match_transaction_type(self) -> None:
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_type="income"))[0], 400)
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction(category="Yatırım"))[0], 400)
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_type="income", category="Ek gelir"))[0], 201)
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction(member_name="Bilinmeyen"))[0], 400)

    def test_account_balance_tracking(self) -> None:
        status, main = self.json_request("POST", "/api/accounts", {"name": "Takipli", "kind": "banka", "track_balance": True,
                                                                  "opening_balance_minor": 100000, "opening_date": "2026-12-01"})
        self.assertEqual(status, 201)
        status, card = self.json_request("POST", "/api/accounts", {"name": "Kart", "kind": "kredi_karti", "track_balance": True, "opening_date": "2026-12-01"})
        base = {"member_name": "Elif", "title": "x"}
        rows = [
            {"transaction_type": "income", "category": "Ek gelir", "account_id": main["id"], "transaction_date": "2026-12-02", "amount_minor": 50000},
            {"transaction_type": "expense", "category": "Mutfak", "account_id": main["id"], "transaction_date": "2026-12-03", "amount_minor": 20000},
            {"transaction_type": "transfer", "account_id": main["id"], "target_account_name": "Ortak hesap", "transaction_date": "2026-12-04", "amount_minor": 10000},
            {"transaction_type": "transfer", "account_name": "Ortak hesap", "target_account_id": main["id"], "transaction_date": "2026-12-05", "amount_minor": 5000},
            {"transaction_type": "expense", "category": "Mutfak", "account_id": main["id"], "transaction_date": "2026-11-30", "amount_minor": 99900},
            {"transaction_type": "expense", "category": "Mutfak", "account_id": main["id"], "transaction_date": "2099-01-01", "amount_minor": 88800},
            {"transaction_type": "expense", "category": "Mutfak", "account_id": card["id"], "transaction_date": "2026-12-06", "amount_minor": 30000},
            {"transaction_type": "transfer", "account_id": main["id"], "target_account_id": card["id"], "transaction_date": "2026-12-07", "amount_minor": 25000},
        ]
        for row in rows:
            self.assertEqual(self.json_request("POST", "/api/transactions", {**base, **row})[0], 201, row)
        accounts = {a["name"]: a for a in self.json_request("GET", "/api/settings")[1]["accounts"]}
        self.assertEqual(accounts["Takipli"]["balance_minor"], 100000 + 50000 - 20000 - 10000 + 5000 - 25000)
        self.assertEqual(accounts["Kart"]["balance_minor"], -30000 + 25000)
        self.assertIsNone(accounts["Ortak hesap"]["balance_minor"])
        self.assertEqual(self.json_request("PUT", f"/api/accounts/{main['id']}", {"opening_date": "2026-13-01"})[0], 400)
        status, auto = self.json_request("POST", "/api/accounts", {"name": "Bugünden", "track_balance": True})
        created = [a for a in self.json_request("GET", "/api/settings")[1]["accounts"] if a["id"] == auto["id"]][0]
        self.assertEqual(created["opening_date"], date.today().isoformat())

    def test_month_end_shift(self) -> None:
        self.assertEqual(fields.shift_date(date(2027, 1, 31), "monthly", 31), date(2027, 2, 28))
        self.assertEqual(fields.shift_date(date(2027, 2, 28), "monthly", 31), date(2027, 3, 31))
        self.assertEqual(fields.shift_date(date(2028, 1, 31), "monthly", 31), date(2028, 2, 29))
        self.assertEqual(fields.shift_date(date(2026, 12, 15), "monthly", 15), date(2027, 1, 15))
        self.assertEqual(fields.shift_date(date(2028, 2, 29), "yearly", 29), date(2029, 2, 28))
        self.assertEqual(fields.shift_date(date(2026, 12, 29), "weekly", 29), date(2027, 1, 5))

    def test_transaction_with_repeat_creates_rule_and_posting_advances(self) -> None:
        rent = self.valid_transaction(title="Kira", category="Kira ve Aidat", transaction_date="2026-10-31", amount_minor=2250000, repeat="monthly")
        status, created = self.json_request("POST", "/api/transactions", rent)
        self.assertEqual(status, 201)
        rule_id = created["recurring_id"]
        rules = self.json_request("GET", "/api/settings")[1]["recurring"]
        self.assertEqual((rules[0]["next_date"], rules[0]["anchor_day"], rules[0]["due"]), ("2026-11-30", 31, True))
        status, posted = self.json_request("POST", f"/api/recurring/{rule_id}/post")
        self.assertEqual((status, posted["occurrence"], posted["next_date"]), (201, "2026-11-30", "2026-12-31"))
        status, skipped = self.json_request("POST", f"/api/recurring/{rule_id}/skip")
        self.assertEqual((status, skipped["next_date"]), (200, "2027-01-31"))
        snapshot = next(r for r in self.json_request("GET", "/api/settings")[1]["recurring"] if r["id"] == rule_id)
        status, posted = self.json_request("POST", f"/api/recurring/{rule_id}/post", {"amount_minor": 2300000, "transaction_date": "2027-02-01",
                                                                                     "version": snapshot["version"]})
        self.assertEqual(posted["next_date"], "2027-02-28")
        rows = [r for r in self.json_request("GET", "/api/transactions")[1] if r["recurring_id"] == rule_id]
        self.assertEqual(sorted((r["transaction_date"], r["amount_minor"]) for r in rows),
                         [("2026-10-31", 2250000), ("2026-11-30", 2250000), ("2027-02-01", 2300000)])
        self.assertEqual(self.json_request("POST", "/api/transactions", {**rent, "repeat": "daily"})[0], 400)

    def test_recurring_crud_end_date_and_deactivation(self) -> None:
        rule = {"title": "Netflix", "transaction_type": "expense", "amount_minor": 22999, "member_name": "Elif",
                "account_name": "Banka hesabı", "category": "Tatil ve Eğlence", "frequency": "monthly",
                "next_date": "2026-12-08", "end_date": "2027-01-08"}
        status, created = self.json_request("POST", "/api/recurring", rule)
        self.assertEqual(status, 201)
        self.assertEqual(self.json_request("POST", "/api/recurring", {**rule, "frequency": "daily"})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/recurring", {**rule, "end_date": "2026-12-01"})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/recurring", {**rule, "category": "Ek gelir"})[0], 400)
        self.assertEqual(self.json_request("PUT", f"/api/recurring/{created['id']}", {"amount_minor": 24999})[0], 200)
        self.assertEqual(self.json_request("POST", f"/api/recurring/{created['id']}/post")[1]["active"], True)
        done = self.json_request("POST", f"/api/recurring/{created['id']}/post")[1]
        self.assertEqual((done["next_date"], done["active"]), ("2027-02-08", False))
        self.assertEqual(self.json_request("POST", f"/api/recurring/{created['id']}/post")[0], 400)
        status, body = self.json_request("DELETE", f"/api/recurring/{created['id']}")
        self.assertEqual(body.get("deactivated"), True)
        status, unused = self.json_request("POST", "/api/recurring", rule)
        self.assertIn("deleted_id", self.json_request("DELETE", f"/api/recurring/{unused['id']}")[1])
        self.assertEqual(self.json_request("PUT", f"/api/recurring/{created['id']}/post", {})[0], 405)
        member = [m for m in self.json_request("GET", "/api/settings")[1]["members"] if m["name"] == "Elif"][0]
        self.assertTrue(member["used"])

    def raw(self, method: str, path: str, body: bytes = b"", content_type: str | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        headers = {"Content-Type": content_type} if content_type else {}
        connection.request(method, path, body=body or None, headers=headers)
        response = connection.getresponse()
        data = response.read()
        result = (response.status, data, dict(response.getheaders()))
        connection.close()
        return result

    def test_home_screen_icon_files_are_served(self) -> None:
        status, body, headers = self.raw("GET", "/manifest.webmanifest")
        self.assertEqual((status, headers["Content-Type"].split(";")[0]), (200, "application/manifest+json"))
        for icon in json.loads(body)["icons"]:
            status, image, headers = self.raw("GET", "/" + icon["src"].lstrip("./"))
            self.assertEqual((status, headers["Content-Type"], image[:4]), (200, "image/png", b"\x89PNG"))

    def test_export_and_json_restore_round_trip(self) -> None:
        seed_fixture()
        self.json_request("POST", "/api/transactions", self.valid_transaction(repeat="monthly"))
        status, exported, headers = self.raw("GET", "/api/export")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        data = json.loads(exported)
        self.assertEqual((data["app"], data["format"], data["schema_version"]), ("aile-butcesi", 1, db.latest_version()))
        self.assertEqual(len(data["tables"]["transactions"]), 27)
        self.assertEqual(len(data["tables"]["recurring"]), 1)
        before = self.json_request("GET", "/api/transactions")[1]
        # Veriyi değiştir, sonra dosyadan geri yükle.
        self.json_request("DELETE", f"/api/transactions/{before[0]['id']}")
        self.json_request("POST", "/api/members", {"name": "Geçici", "monthly_income_minor": 0})
        status, _, _ = self.raw("POST", "/api/restore?dry_run=1", exported, "application/json")
        self.assertEqual(status, 200)
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 26, "deneme geri yükleme veriye dokunmamalı")
        status, body, _ = self.raw("POST", "/api/restore", exported, "application/json")
        result = json.loads(body)
        self.assertEqual(status, 200, result)
        self.assertEqual(result["counts"]["transactions"], 27)
        self.assertTrue(result["backup"].endswith("-geri-yukleme-oncesi.sqlite3"))
        self.assertEqual(self.json_request("GET", "/api/transactions")[1], before)
        self.assertNotIn("Geçici", [m["name"] for m in self.json_request("GET", "/api/settings")[1]["members"]])
        # Geri yüklemeden önceki hal yedekte duruyor.
        with closing(sqlite3.connect(db.backup_dir() / result["backup"])) as old:
            self.assertEqual(old.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 26)
        # Geri yüklenen veriye yeni kayıt eklenebiliyor (kimlik sırası bozulmadı).
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction())[0], 201)

    def test_sqlite_backup_download_and_restore(self) -> None:
        seed_fixture()
        status, body, _ = self.raw("POST", "/api/backups")
        self.assertEqual(status, 201)
        name = json.loads(body)["name"]
        self.assertTrue(name.endswith("-elle.sqlite3"))
        listed = self.json_request("GET", "/api/backups")[1]
        self.assertEqual([b["name"] for b in listed], [name])
        self.assertTrue(listed[0]["manual"])
        status, file_body, headers = self.raw("GET", f"/api/backups/{name}")
        self.assertEqual(status, 200)
        self.assertTrue(file_body.startswith(b"SQLite format 3"))
        self.json_request("POST", "/api/transactions", self.valid_transaction(title="Yedekten sonra"))
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 27)
        status, body, _ = self.raw("POST", f"/api/backups/{name}/restore")
        self.assertEqual(status, 200, body)
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 26)
        # İndirilen dosya yüklenerek de geri yüklenebilir.
        self.json_request("POST", "/api/transactions", self.valid_transaction(title="İkinci kez"))
        status, body, _ = self.raw("POST", "/api/restore", file_body, "application/vnd.sqlite3")
        self.assertEqual(status, 200, body)
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 26)
        # Elle alınan yedek listeden silinir; geri yüklemeden önce alınan otomatik yedek silinmez.
        self.assertEqual(self.request("DELETE", f"/api/backups/{name}", None, {"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertEqual(self.json_request("DELETE", f"/api/backups/{name}"), (200, {"deleted": 1}))
        left = self.json_request("GET", "/api/backups")[1]
        self.assertTrue(left and not any(b["manual"] for b in left))
        self.assertEqual(self.json_request("DELETE", f"/api/backups/{left[0]['name']}")[0], 409)
        self.assertEqual(self.json_request("DELETE", "/api/backups/..%2Faile-butcesi.sqlite3")[0], 404)
        self.assertEqual(self.json_request("GET", "/api/backups")[1], left)
        # Liste ya da dosya okunurken silinen yedek hata sayılmaz ("diskte yer kalmamış" denmez).
        gone = config.DATA_DIR / "yedekler" / "aile-butcesi-20260101-010101-elle.sqlite3"
        self.assertEqual(db.size_of(gone), 0)
        with mock.patch.object(web, "backup_files", return_value=[gone]):
            self.assertEqual(self.json_request("GET", "/api/backups"), (200, []))
        with mock.patch.object(Path, "is_file", return_value=True):
            self.assertEqual(self.json_request("GET", f"/api/backups/{gone.name}")[0], 404)
            self.assertEqual(self.json_request("POST", f"/api/backups/{gone.name}/restore")[0], 404)
        (config.DATA_DIR / "acilamayan-20260101-010101.sqlite3").write_bytes(b"x")
        self.assertEqual(self.json_request("DELETE", "/api/unreadable-files"), (200, {"deleted": 1}))

    def test_restore_rejects_bad_files_without_touching_data(self) -> None:
        seed_fixture()
        exported = json.loads(self.raw("GET", "/api/export")[1])
        before = self.json_request("GET", "/api/transactions")[1]

        def broken(change) -> bytes:
            copy = json.loads(json.dumps(exported))
            change(copy)
            return json.dumps(copy).encode()

        cases = [
            broken(lambda d: d.update(app="baska")),
            broken(lambda d: d.update(schema_version=99)),
            broken(lambda d: d["tables"]["transactions"][0].update(member_id=999)),
            broken(lambda d: d["tables"]["transactions"][0].update(amount_minor="çok")),
            broken(lambda d: d["tables"]["transactions"][0].update(transaction_date="dün")),
            broken(lambda d: d["tables"]["transactions"][0].update(bilinmeyen=1)),
            broken(lambda d: d["tables"]["transactions"].append(dict(d["tables"]["transactions"][0]))),
            broken(lambda d: d["tables"]["categories"][0].update(behavior="hediye")),
            b"{bozuk",
        ]
        for body in cases:
            status, response, _ = self.raw("POST", "/api/restore", body, "application/json")
            self.assertEqual(status, 400, response)
        self.assertEqual(self.raw("POST", "/api/restore", b"merhaba", "application/vnd.sqlite3")[0], 400)
        self.assertEqual(self.raw("POST", "/api/restore", b"SQLite format 3\x00" + b"0" * 200, "application/vnd.sqlite3")[0], 400)
        self.assertEqual(self.raw("POST", "/api/restore", b"x", "text/plain")[0], 415)
        self.assertEqual(self.raw("POST", "/api/backups/..%2Faile.sqlite3/restore")[0], 404)
        self.assertEqual(self.raw("GET", "/api/backups/aile-butcesi.sqlite3")[0], 404)
        self.assertEqual(self.json_request("GET", "/api/transactions")[1], before)
        self.assertEqual(db.backup_files(), [], "reddedilen dosya yedek de üretmemeli")

    def test_migration_takes_backup_first_and_prunes_automatic_only(self) -> None:
        old_path = config.DATA_DIR / "eski.sqlite3"
        with closing(sqlite3.connect(old_path, isolation_level=None)) as old:
            db.apply_migrations(old, upto=4)
            old.execute("INSERT INTO members (name) VALUES ('Elif')")
        config.DATABASE_PATH = old_path
        db.initialize_database()
        names = [p.name for p in db.backup_files()]
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].endswith("-goc-oncesi-v4.sqlite3"))
        with closing(sqlite3.connect(db.backup_dir() / names[0])) as backup:
            self.assertEqual(backup.execute("PRAGMA user_version").fetchone()[0], 4)
        with db.database() as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], db.latest_version())
        db.initialize_database()
        self.assertEqual(len(db.backup_files()), 1, "güncel şemada tekrar yedek alınmaz")
        db.create_backup("elle")
        for _ in range(3):
            db.create_backup("gunluk")
        with mock.patch.dict(config.AUTO_BACKUP_KEEP, {"gunluk": 2}):
            for _ in range(3):
                db.create_backup("gunluk")
        files = db.backup_files()
        self.assertEqual(sum(1 for p in files if p.name.endswith("-elle.sqlite3")), 1)
        self.assertEqual(sum(1 for p in files if p.name.endswith("-gunluk.sqlite3")), 3, "son iki yedek ve ayın ilk yedeği")
        self.assertEqual(sum(1 for p in files if "goc-oncesi" in p.name), 1, "sınır tür başınadır")

    def test_year_close_transfers_leftover_freezes_rates_and_locks_year(self) -> None:
        def add(kind: str, category: str, amount: int, day: str, title: str = "Kayıt") -> int:
            status, body = self.json_request("POST", "/api/transactions", self.valid_transaction(
                title=title, transaction_type=kind, category=category, amount_minor=amount, transaction_date=day))
            self.assertEqual(status, 201, body)
            return body["id"]

        add("income", "Düzenli gelir", 10_000_000, "2025-01-15")
        add("income", "Ek gelir", 2_000_000, "2025-06-10")
        add("expense", "Kira ve Aidat", 2_500_000, "2025-03-01")   # tahsis %20 = 2.400.000 → 100.000 aşım
        add("expense", "Mutfak", 1_000_000, "2025-04-01")          # tahsis %12 = 1.440.000 → 440.000 kalan
        tx_2026 = add("expense", "Mutfak", 50_000, "2026-01-05")
        settings = self.json_request("GET", "/api/settings")[1]
        spending = [c for c in settings["categories"] if c["behavior"] in ("expense", "donation") and c["active"]]
        rate_total = sum(c["rate_bp"] for c in spending)
        status, preview = self.json_request("GET", "/api/years/2025/close")
        self.assertEqual(status, 200)
        self.assertFalse(preview["closed"])
        self.assertEqual(preview["income_minor"], 12_000_000)
        self.assertEqual(preview["allocated_minor"], sum(round(12_000_000 * c["rate_bp"] / 10000) for c in spending))
        self.assertEqual(preview["spent_minor"], 3_500_000)
        self.assertEqual(preview["leftover_minor"], preview["allocated_minor"] - 3_500_000)
        kira = next(r for r in preview["categories"] if r["name"] == "Kira ve Aidat")
        self.assertEqual(kira["leftover_minor"], 12_000_000 * 2000 // 10000 - 2_500_000)
        self.assertEqual(preview["target"]["name"], "Yatırım")
        self.assertGreater(rate_total, 0)

        status, closed = self.json_request("POST", "/api/years/2025/close")
        self.assertEqual(status, 200, closed)
        self.assertTrue(closed["closed"])
        self.assertEqual((closed["moved_minor"], closed["remaining"]), (0, []))
        self.assertEqual(self.json_request("POST", "/api/years/2025/close")[0], 409)

        # Kapalı yıl kilitli: ekleme, düzenleme, silme ve kapalı yıla taşıma reddedilir.
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_date="2025-12-31"))[0], 409)
        tx_2025 = [t for t in self.json_request("GET", "/api/transactions")[1] if t["transaction_date"].startswith("2025")][0]
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{tx_2025['id']}", self.valid_transaction(transaction_date="2025-03-02"))[0], 409)
        self.assertEqual(self.json_request("DELETE", f"/api/transactions/{tx_2025['id']}")[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{tx_2026}", self.valid_transaction(transaction_date="2025-05-05"))[0], 409)

        # Oran değişikliği kapalı yılın rakamlarını değiştirmez.
        mutfak = next(c for c in settings["categories"] if c["name"] == "Mutfak")
        self.assertEqual(self.json_request("PUT", f"/api/categories/{mutfak['id']}", {"rate_bp": 500})[0], 200)
        again = self.json_request("GET", "/api/years/2025/close")[1]
        self.assertEqual((again["allocated_minor"], again["leftover_minor"]), (closed["allocated_minor"], closed["leftover_minor"]))
        frozen = self.json_request("GET", "/api/settings")[1]["plan_rates"]["2025"]
        self.assertEqual(frozen[str(mutfak["id"])], mutfak["rate_bp"])

        # Kapanış ve dondurulmuş oranlar dışa aktarılıp geri yüklenir.
        exported = self.request("GET", "/api/export")[1]
        status, body = self.request("POST", "/api/restore", json.loads(exported))
        self.assertEqual(status, 200, body)
        self.assertTrue(self.json_request("GET", "/api/years/2025/close")[1]["closed"])

        # Yeniden açınca kilit kalkar. Yıllar arasında tutar geçmediği için sıra aranmaz.
        self.assertEqual(self.json_request("DELETE", "/api/years/2023/close")[0], 404)
        self.assertEqual(self.json_request("POST", "/api/years/2024/close")[0], 200)
        self.assertEqual(self.json_request("DELETE", "/api/years/2024/close")[0], 200)
        self.assertEqual(self.json_request("POST", "/api/years/2024/close")[0], 200)
        self.assertEqual(self.json_request("DELETE", "/api/years/2025/close")[0], 200)
        self.assertEqual(self.json_request("POST", "/api/years/2025/close")[0], 200)
        self.assertEqual(self.json_request("DELETE", "/api/years/2025/close")[0], 200)
        reopened = self.json_request("DELETE", "/api/years/2024/close")[1]
        self.assertFalse(reopened["closed"])
        reopened = self.json_request("GET", "/api/years/2025/close")[1]
        self.assertFalse(reopened["closed"])
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["plan_rates"], {})
        self.assertEqual(self.json_request("DELETE", f"/api/transactions/{tx_2025['id']}")[0], 200)
        self.assertEqual(self.json_request("POST", f"/api/years/{date.today().year + 1}/close")[0], 400)
        if date.today() < date(date.today().year, 12, 31):
            self.assertEqual(self.json_request("POST", f"/api/years/{date.today().year}/close")[0], 400)

    def test_year_close_with_overspending_transfers_nothing(self) -> None:
        self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_type="income", category="Düzenli gelir", amount_minor=100_000, transaction_date="2024-02-01"))
        self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_type="expense", category="Mutfak", amount_minor=500_000, transaction_date="2024-02-02"))
        rows = self.json_request("GET", "/api/years/2024/close")[1]["remaining"]
        invest = next(row for row in rows if row["name"] == "Yatırım")
        self.assertLess(invest["leftover_minor"], 0)
        self.assertEqual(invest["amount_minor"], 0)  # aşım, yatırıma ayrılacak parayı tüketti
        closed = self.json_request("POST", "/api/years/2024/close")[1]
        self.assertLess(closed["leftover_minor"], 0)

    def test_inactive_category_and_recurring_in_closed_year(self) -> None:
        self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_type="income", category="Düzenli gelir", amount_minor=1_000_000, transaction_date="2025-03-01"))
        settings = self.json_request("GET", "/api/settings")[1]
        tatil = next(c for c in settings["categories"] if c["name"] == "Tatil ve Eğlence")
        before = self.json_request("GET", "/api/years/2025/close")[1]
        # Kategori 2025'te pasifleştirildi; sonraki yıllarda pasifleştirilseydi 2025'in payı değişmezdi.
        with mock.patch.object(clock, "today", return_value=date(2025, 12, 1)):
            self.assertEqual(self.json_request("PUT", f"/api/categories/{tatil['id']}", {"active": False})[0], 200)
        after = self.json_request("GET", "/api/years/2025/close")[1]
        self.assertEqual(after["allocated_minor"], before["allocated_minor"] - round(1_000_000 * tatil["rate_bp"] / 10000))
        self.assertNotIn("Tatil ve Eğlence", [r["name"] for r in after["categories"]])
        status, rule = self.json_request("POST", "/api/recurring", {
            "title": "Aidat", "transaction_type": "expense", "amount_minor": 1000, "member_name": "Elif",
            "account_name": "Banka hesabı", "category": "Kira ve Aidat", "frequency": "monthly", "next_date": "2025-12-20"})
        self.assertEqual(status, 201, rule)
        self.assertEqual(self.json_request("GET", "/api/years/2025/close")[1]["due_recurring"], 1)
        closed = self.json_request("POST", "/api/years/2025/close")[1]
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["plan_rates"]["2025"][str(tatil["id"])], 0)
        self.assertEqual(closed["allocated_minor"], after["allocated_minor"])
        # Kapalı yılda tarihi olan kural düzenlenebilir ve pasifleştirilebilir, ama kaydedilemez.
        self.assertEqual(self.json_request("PUT", f"/api/recurring/{rule['id']}", {"amount_minor": 2000})[0], 200)
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule['id']}/post")[0], 409)
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule['id']}/skip")[0], 200)

    def test_cross_site_requests_are_refused(self) -> None:
        evil = {"Origin": "https://kotu.example", "Content-Type": "application/json"}
        body = json.dumps(self.valid_transaction()).encode()
        for method, path, payload in (("POST", "/api/transactions", body), ("POST", "/api/years/2024/close", b""),
                                      ("POST", "/api/backups", b""), ("DELETE", "/api/years/2024/close", b"")):
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request(method, path, body=payload or None, headers=evil)
            response = connection.getresponse(); response.read(); connection.close()
            self.assertEqual(response.status, 403, path)
        status, _ = self.request("POST", "/api/transactions", self.valid_transaction(), {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        status, _ = self.request("POST", "/api/transactions", self.valid_transaction(), {"Origin": f"http://127.0.0.1:{self.port}", "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(status, 201)
        self.assertEqual(db.backup_files(), [])

    def test_member_income_history_by_month(self) -> None:
        this_month = date.today().strftime("%Y-%m")
        next_year = f"{date.today().year + 1}-01"
        status, created = self.json_request("POST", "/api/members", {"name": "Deniz", "monthly_income_minor": 3_000_000})
        self.assertEqual(status, 201)
        history = lambda: [(r["effective_month"], r["monthly_income_minor"]) for r in self.json_request("GET", "/api/settings")[1]["member_incomes"] if r["member_id"] == created["id"]]
        member = lambda: next(m for m in self.json_request("GET", "/api/settings")[1]["members"] if m["id"] == created["id"])
        self.assertEqual(history(), [("2000-01", 3_000_000)])
        # Gelecek aydan geçerli zam bugünkü geliri değiştirmez.
        self.assertEqual(self.json_request("PUT", f"/api/members/{created['id']}", {"monthly_income_minor": 3_600_000, "income_from": next_year})[0], 200)
        self.assertEqual(history(), [("2000-01", 3_000_000), (next_year, 3_600_000)])
        self.assertEqual(member()["monthly_income_minor"], 3_000_000)
        # Varsayılan geçerlilik bu ay; ad değişikliği gelir geçmişine dokunmaz.
        self.assertEqual(self.json_request("PUT", f"/api/members/{created['id']}", {"monthly_income_minor": 3_200_000})[0], 200)
        self.assertEqual(member()["monthly_income_minor"], 3_200_000)
        self.assertIn((this_month, 3_200_000), history())
        self.assertEqual(self.json_request("PUT", f"/api/members/{created['id']}", {"name": "Deniz K."})[0], 200)
        self.assertEqual(len(history()), 3)
        for bad in ("2026-13", "26-01", "1999-12", 202601):
            self.assertEqual(self.json_request("PUT", f"/api/members/{created['id']}", {"monthly_income_minor": 1, "income_from": bad})[0], 400, bad)
        # Kullanılmamış üye silinince gelir geçmişi de silinir.
        self.assertIn("deleted_id", self.json_request("DELETE", f"/api/members/{created['id']}")[1])
        self.assertEqual(history(), [])

    def test_kasa_months_split_contributions_spending_and_withdrawals(self) -> None:
        first = date.today().replace(day=1)
        start = (first - timedelta(days=1)).replace(day=1)
        day = lambda number: start.replace(day=number).isoformat()
        members = {m["name"]: m["id"] for m in self.json_request("GET", "/api/settings")[1]["members"]}
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["kasa"], [])

        def account(name: str, kind: str, owner: str | None = None, **extra: object) -> int:
            body = {"name": name, "kind": kind, "owner_member_id": members.get(owner), **extra}
            status, created = self.json_request("POST", "/api/accounts", body)
            self.assertEqual(status, 201, created)
            return created["id"]

        pot = account("Ev kasası", "ortak", track_balance=True, opening_balance_minor=10_000, opening_date=start.isoformat())
        tracked = {"track_balance": True, "opening_balance_minor": 10_000, "opening_date": start.isoformat()}
        elif_bank = account("E banka", "banka", "Elif", **tracked)
        mert_bank = account("M banka", "banka", "Mert", **tracked)
        card, cash, savings = account("Kart", "kredi_karti", is_kasa=True), account("Cüzdan", "nakit"), account("Kenar", "birikim")

        def add(kind: str, amount: int, source: int, target: int | None = None, member: str = "Elif", when: str = day(5)) -> int:
            body = self.valid_transaction(transaction_type=kind, amount_minor=amount, account_id=source, member_id=members[member],
                                          target_account_id=target, transaction_date=when)
            body.pop("member_name"), body.pop("account_name")
            if kind == "income":
                body["category"] = "Ek gelir"
            status, created = self.json_request("POST", "/api/transactions", body)
            self.assertEqual(status, 201, created)
            return created["id"]

        # Katkı kaydı ve kaynak hesabın sahibi aynı üye olmalı; eski sessiz yanlış atıf engellenir.
        add("transfer", 1_000, elif_bank, pot, member="Elif")
        add("transfer", 2_000, mert_bank, pot, member="Mert")
        add("income", 300, pot, member="Mert")
        add("transfer", 50, cash, pot)
        expense = add("expense", 400, pot)
        refund = self.valid_transaction(transaction_type="refund", amount_minor=100, account_id=pot, refund_of=expense,
                                        transaction_date=day(6))
        refund.pop("account_name")
        self.assertEqual(self.request("POST", "/api/transactions", refund)[0], 201)
        add("transfer", 200, pot, card)
        add("transfer", 150, pot, elif_bank)
        add("transfer", 500, pot, savings)
        add("expense", 999, pot, when=(date.today() + timedelta(days=1)).isoformat())

        months = {m["month"]: m for m in self.json_request("GET", "/api/settings")[1]["kasa"]}
        self.assertEqual(sorted(months), [start.strftime("%Y-%m"), first.strftime("%Y-%m")])
        month = months[start.strftime("%Y-%m")]
        self.assertEqual(month["contributions"], {str(members["Elif"]): 1_050, str(members["Mert"]): 2_300})
        self.assertEqual(month["withdrawals"], {str(members["Elif"]): 150})
        self.assertEqual((month["spent_minor"], month["card_paid_minor"], month["moved_minor"]), (300, 200, 500))
        self.assertEqual(month["categories"], {"Mutfak": 300})
        self.assertEqual(month["balance_minor"], 12_500 - 300)
        self.assertEqual(months[first.strftime("%Y-%m")]["balance_minor"], 12_200)
        self.assertEqual(months[first.strftime("%Y-%m")]["contributions"], {})

        # Birikim hesabı da kasa sayılınca aradaki transfer iç hareket olur ve bakiyeye dahildir.
        self.assertEqual(self.json_request("PUT", f"/api/accounts/{savings}", {"is_kasa": True, "track_balance": True,
                                                                              "opening_date": start.isoformat()})[0], 200)
        settings = self.json_request("GET", "/api/settings")[1]
        month = settings["kasa"][0]
        self.assertEqual((month["moved_minor"], month["balance_minor"]), (0, 12_700))
        flags = {a["name"]: a["is_kasa"] for a in settings["accounts"]}
        self.assertEqual((flags["Ev kasası"], flags["Kart"], flags["Kenar"], flags["E banka"]), (True, False, True, False))

    def test_goal_progress_from_entries_and_monthly_need(self) -> None:
        today = date.today()
        target = balances.day_of_month(today.year, today.month + 4, 15).isoformat()
        status, goal = self.json_request("POST", "/api/goals", {"name": "Tatil", "target_minor": 100_000, "target_date": target})
        self.assertEqual(status, 201, goal)
        row = lambda: next(g for g in self.json_request("GET", "/api/settings")[1]["goals"] if g["id"] == goal["id"])

        def entry(amount: int, when: str = today.isoformat()) -> tuple[int, dict]:
            return self.json_request("POST", "/api/goal_entries", {"goal_id": goal["id"], "amount_minor": amount, "entry_date": when})

        self.assertEqual(entry(50_001)[0], 201)
        status, withdrawal = entry(-20_000)
        self.assertEqual(status, 201)
        self.assertEqual((row()["saved_minor"], row()["remaining_minor"], row()["months_left"], row()["monthly_needed_minor"]),
                         (30_001, 69_999, 4, 17_500))
        for amount, when in ((-30_002, today.isoformat()), (0, today.isoformat()),
                             (100, (today + timedelta(days=1)).isoformat())):
            self.assertEqual(entry(amount, when)[0], 400, (amount, when))
        self.assertEqual(self.request("DELETE", f"/api/goal_entries/{withdrawal['id']}")[0], 200)
        self.assertEqual(row()["saved_minor"], 50_001)
        self.assertEqual(self.json_request("PUT", f"/api/goals/{goal['id']}", {"target_minor": 50_000})[0], 200)
        self.assertEqual((row()["remaining_minor"], row()["monthly_needed_minor"]), (0, None))
        self.assertEqual(self.json_request("PUT", f"/api/goals/{goal['id']}", {"target_minor": 90_000, "target_date": "2020-01-01"})[0], 200)
        self.assertEqual((row()["overdue"], row()["monthly_needed_minor"]), (True, None))
        # Kaydı olan hedef silinmez, pasifleştirilir.
        self.assertTrue(self.json_request("DELETE", f"/api/goals/{goal['id']}")[1]["deactivated"])
        self.assertFalse(row()["active"])

    def test_goal_linked_to_account_reads_its_balance_once(self) -> None:
        def account(name: str, kind: str = "birikim", **extra: object) -> int:
            return self.json_request("POST", "/api/accounts", {"name": name, "kind": kind, **extra})[1]["id"]

        savings = account("Kenar", track_balance=True, opening_balance_minor=10_000, opening_date="2026-01-01")
        untracked = account("İzlenmeyen")
        card = account("Kart", "kredi_karti", track_balance=True, opening_balance_minor=-500, opening_date="2026-01-01")
        for bad in (untracked, card, 999):
            self.assertEqual(self.json_request("POST", "/api/goals", {"name": "X", "target_minor": 1, "account_id": bad})[0], 400, bad)
        status, goal = self.json_request("POST", "/api/goals", {"name": "Fon", "target_minor": 40_000, "account_id": savings})
        self.assertEqual(status, 201, goal)
        row = self.json_request("GET", "/api/settings")[1]["goals"][0]
        self.assertEqual((row["saved_minor"], row["remaining_minor"], row["monthly_needed_minor"]), (10_000, 30_000, None))
        self.assertEqual(self.json_request("POST", "/api/goals", {"name": "İkinci", "target_minor": 1, "account_id": savings})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/goal_entries",
                                           {"goal_id": goal["id"], "amount_minor": 1, "entry_date": "2026-01-02"})[0], 400)
        self.assertTrue(self.json_request("DELETE", f"/api/accounts/{savings}")[1]["deactivated"])
        self.assertTrue(self.json_request("DELETE", f"/api/goals/{goal['id']}")[1]["deleted_id"])

    def test_member_expected_kasa_contribution_is_optional(self) -> None:
        member = self.json_request("GET", "/api/settings")[1]["members"][0]["id"]
        value = lambda: self.json_request("GET", "/api/settings")[1]["members"][0]["kasa_expected_minor"]
        self.assertIsNone(value())
        self.assertEqual(self.json_request("PUT", f"/api/members/{member}", {"kasa_expected_minor": 250_000})[0], 200)
        self.assertEqual(value(), 250_000)
        self.assertEqual(self.json_request("PUT", f"/api/members/{member}", {"name": "Elif K."})[0], 200)
        self.assertEqual(value(), 250_000)
        self.assertEqual(self.json_request("PUT", f"/api/members/{member}", {"kasa_expected_minor": -1})[0], 400)
        self.assertEqual(self.json_request("PUT", f"/api/members/{member}", {"kasa_expected_minor": None})[0], 200)
        self.assertIsNone(value())

    def test_migration_to_one_switch_never_opens_more_than_before(self) -> None:
        old_path = config.DATA_DIR / "eski-paylasim.sqlite3"
        with closing(sqlite3.connect(old_path, isolation_level=None)) as old:
            db.apply_migrations(old, upto=22)
            for name, details, wealth in (("Hepsi", "all", 1), ("Yalnız satır", "all", 0), ("Yalnız varlık", "none", 1),
                                          ("Bazı kategoriler", "categories", 1), ("Kapalı", "none", 0)):
                old.execute("INSERT INTO members (name, share_details, share_wealth) VALUES (?, ?, ?)", (name, details, wealth))
            category = old.execute("SELECT id FROM categories LIMIT 1").fetchone()[0]
            old.execute("INSERT INTO member_shares (member_id, category_id) VALUES (4, ?)", (category,))
            present = {row[0] for row in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            tables = {name: None for name in config.IMPORT_TABLES if name in present}
            old.row_factory = sqlite3.Row
            for name in tables:
                tables[name] = [dict(row) for row in old.execute(f"SELECT * FROM {name}")]
        exported = {"app": "aile-butcesi", "format": config.EXPORT_FORMAT, "schema_version": 22, "tables": tables}
        expected = [("Hepsi", 1), ("Yalnız satır", 0), ("Yalnız varlık", 0), ("Bazı kategoriler", 0), ("Kapalı", 0)]

        def shared() -> list[tuple[str, int]]:
            with db.database() as connection:
                return [(r[0], r[1]) for r in connection.execute("SELECT name, sharing FROM members ORDER BY id")]

        # Veritabanı yerinde güncellenirken
        current_path = config.DATABASE_PATH
        config.DATABASE_PATH = old_path
        db.initialize_database()
        self.assertEqual(shared(), expected)
        config.DATABASE_PATH = current_path
        # ve eski dışa aktarma dosyası yüklenirken aynı kural uygulanır.
        status, body = self.request("POST", "/api/restore", exported)
        self.assertEqual(status, 200, body)
        self.assertEqual(shared(), expected)

    def test_hidden_amounts_are_spread_without_revealing_days(self) -> None:
        daily = {"2026-03-02": 1_000, "2026-03-09": 2, "2026-02-14": 280, "2026-03-20": 500, "2026-04-05": 90}
        spread = access.spread_evenly(daily, "2026-03-10")
        self.assertEqual([spread[f"2026-03-{day:02d}"] for day in range(1, 11)], [101, 101, 100, 100, 100, 100, 100, 100, 100, 100])
        self.assertEqual({v for d, v in spread.items() if d.startswith("2026-02")}, {10})
        self.assertEqual((spread["2026-03-31"], spread["2026-04-30"]), (500, 90))
        self.assertEqual(sum(spread.values()), sum(daily.values()))

    def test_restore_of_older_export_seeds_income_history(self) -> None:
        seed_fixture()
        data = json.loads(self.request("GET", "/api/export")[1])
        data["schema_version"] = 6
        for row in data["tables"]["accounts"]:
            row.pop("currency", None)
        for row in data["tables"]["transactions"]:
            for key in ('source_currency', 'target_currency', 'reporting_currency', 'source_native_minor', 'target_native_minor', 'transfer_rate_micro', 'transfer_rate_date', 'source_reporting_rate_micro', 'source_reporting_rate_date', 'target_reporting_rate_micro', 'target_reporting_rate_date', 'target_reporting_minor'):
                row.pop(key, None)

        for table in ("member_incomes", "assets", "investment_trades", "asset_prices", "fx_rates", "scenarios", "scenario_rules", "household",
                      "goals", "goal_entries", "plan_years", "year_rates", "admin_account", "roles", "member_limits", "kasa_expectations", "inflation_rates"):
            data["tables"].pop(table)
        for row in data["tables"]["transactions"]:
            row.pop("outside_budget")
            row.pop("split_group"), row.pop("refund_of")
            row.pop("installment_group"), row.pop("installment_no"), row.pop("installment_count")
        data["tables"].pop("plan_limits")
        data["tables"].pop("account_activity")
        data["tables"].pop("interest_postings")
        for table in ("transactions", "categories", "recurring"):
            for row in data["tables"][table]:
                row.pop("is_family")
        for row in data["tables"]["categories"]:
            row.pop("is_regular"), row.pop("inactive_from")
            # O sürümlerde hazır kategorinin adı yanlış yazılmıştı.
            row["name"] = row["name"].replace("Dışarıda Yemek", "Dışarda Yemek")
        for row in data["tables"]["accounts"]:
            row.pop("statement_day"), row.pop("credit_limit_minor"), row.pop("is_kasa"), row.pop("saving_category_id"), row.pop("interest_rule")
        for row in data["tables"]["members"]:
            row.pop("kasa_expected_minor"), row.pop("pin_hash"), row.pop("login_code_hash"), row.pop("sharing"), row.pop("role_id"), row.pop("kasa_expected_from")
            row.pop("has_password"), row.pop("inactive_from"), row.pop("login_code_date")
        for rows in data["tables"].values():
            for row in rows:
                row.pop("version", None)
        status, body = self.request("POST", "/api/restore", data)
        self.assertEqual(status, 200, body)
        # Eski dosyada senaryo yoktu; göç örnek senaryoyu dosyadaki kategorilerle kurar.
        scenarios = self.json_request("GET", "/api/settings")[1]["scenarios"]
        self.assertEqual([s["name"] for s in scenarios], ["İşsizlik"])
        self.assertEqual(len(scenarios[0]["rules"]), 5)
        self.assertIn("Dışarıda Yemek", [c["name"] for c in self.json_request("GET", "/api/settings")[1]["categories"]])
        # Eski dosyadaki ortak hesap aile kasası sayılır.
        accounts = self.json_request("GET", "/api/settings")[1]["accounts"]
        self.assertEqual({a["kind"] == "ortak" for a in accounts if a["is_kasa"]}, {True})
        # Kaydı olan eski dosyada ilk kurulum tamamlanmış sayılır.
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["household"], {"name": "Bizim Aile", "owner_name": "", "setup_completed": True, "auto_fx": True, "hidden_pages": [], "session_minutes": 720, "currency": "TRY"})
        incomes = self.json_request("GET", "/api/settings")[1]["member_incomes"]
        self.assertEqual(sorted((r["effective_month"], r["monthly_income_minor"]) for r in incomes), [("2000-01", 4750000), ("2000-01", 5300000)])

    def test_member_income_edge_cases(self) -> None:
        settings = self.json_request("GET", "/api/settings")[1]
        elif_ = next(m for m in settings["members"] if m["name"] == "Elif")
        # Doğrudan eklenmiş (geçmişi olmayan) üyede ad değişikliği geliri sıfırlamaz.
        self.assertEqual(self.json_request("PUT", f"/api/members/{elif_['id']}", {"name": "Elif A."})[0], 200)
        after = next(m for m in self.json_request("GET", "/api/settings")[1]["members"] if m["id"] == elif_["id"])
        self.assertEqual(after["monthly_income_minor"], 4750000)
        history = lambda: [(r["effective_month"], r["monthly_income_minor"]) for r in self.json_request("GET", "/api/settings")[1]["member_incomes"] if r["member_id"] == elif_["id"]]
        self.assertEqual(history(), [("2000-01", 4750000)])
        # Yanlış ay kaldırılabilir, başlangıç kaldırılamaz.
        self.json_request("PUT", f"/api/members/{elif_['id']}", {"monthly_income_minor": 5000000, "income_from": "2030-05"})
        self.assertEqual(self.json_request("PUT", f"/api/members/{elif_['id']}", {"remove_income_from": "2030-05"})[0], 200)
        self.assertEqual(history(), [("2000-01", 4750000)])
        self.assertEqual(self.json_request("PUT", f"/api/members/{elif_['id']}", {"remove_income_from": "2000-01"})[0], 400)
        self.assertEqual(self.json_request("PUT", f"/api/members/{elif_['id']}", {"remove_income_from": "2030-06"})[0], 404)
        # Pasifleştirme sonraki aydan 0 yazar; geri etkinleştirme bunu geri alır.
        this_month = date.today().strftime("%Y-%m")
        following = fields.next_month(this_month)
        self.json_request("PUT", f"/api/members/{elif_['id']}", {"active": False})
        self.assertEqual(history(), [("2000-01", 4750000), (following, 0)])
        self.json_request("PUT", f"/api/members/{elif_['id']}", {"active": True})
        self.assertNotIn((following, 0), history())
        self.assertEqual(next(m for m in self.json_request("GET", "/api/settings")[1]["members"] if m["id"] == elif_["id"])["monthly_income_minor"], 4750000)
        self.assertEqual(fields.next_month("2026-12"), "2027-01")
        self.assertEqual(fields.next_month("2026-03"), "2026-04")
        # Geri yüklenen dosyada gelir geçmişi boşsa üyelerin gelirinden başlatılır.
        data = json.loads(self.request("GET", "/api/export")[1])
        data["tables"]["member_incomes"] = []
        self.assertEqual(self.request("POST", "/api/restore", data)[0], 200)
        self.assertEqual(len(self.json_request("GET", "/api/settings")[1]["member_incomes"]), 2)
        data["tables"]["member_incomes"] = [{"member_id": elif_["id"], "effective_month": "2026-15", "monthly_income_minor": 1}]
        self.assertEqual(self.request("POST", "/api/restore", data)[0], 400)

    def test_settings_reports_account_creation_day(self) -> None:
        accounts = self.json_request("GET", "/api/settings")[1]["accounts"]
        self.assertTrue(all(a["created_on"] and len(a["created_on"]) == 10 for a in accounts))
        self.assertTrue(all("created_at" not in a for a in accounts))

    def test_investments_average_cost_fx_and_account_cash(self) -> None:
        status, account = self.json_request("POST", "/api/accounts", {"name": "Yatırım hesabı", "kind": "yatirim", "track_balance": True,
                                                                      "opening_balance_minor": 10_000_000, "opening_date": "2026-01-01"})
        self.assertEqual(status, 201, account)
        status, fund = self.json_request("POST", "/api/assets", {"name": "BIST 30 fonu", "symbol": "xu030", "asset_type": "fon", "account_id": account["id"], "owner_member_id": 1})
        self.assertEqual(status, 201, fund)
        status, etf = self.json_request("POST", "/api/assets", {"name": "Dünya ETF", "asset_type": "etf", "currency": "USD", "account_id": account["id"]})
        self.assertEqual(status, 201, etf)
        trade = lambda **kw: self.json_request("POST", "/api/trades", kw)
        # TRY fon: 100 adet × 10,00 + 5,00 masraf; 50 adet × 12,00; 60 adet sat × 15,00 − 3,00 masraf
        self.assertEqual(trade(asset_id=fund["id"], trade_type="buy", trade_date="2026-02-01", quantity_micro=100_000_000, price_minor=1000, fee_minor=500)[0], 201)
        self.assertEqual(trade(asset_id=fund["id"], trade_type="buy", trade_date="2026-03-01", quantity_micro=50_000_000, price_minor=1200)[0], 201)
        self.assertEqual(trade(asset_id=fund["id"], trade_type="sell", trade_date="2026-04-01", quantity_micro=200_000_000, price_minor=1500)[0], 400)
        status, sell = trade(asset_id=fund["id"], trade_type="sell", trade_date="2026-04-01", quantity_micro=60_000_000, price_minor=1500, fee_minor=300)
        self.assertEqual(status, 201, sell)
        self.assertEqual(trade(asset_id=fund["id"], trade_type="dividend", trade_date="2026-05-01", amount_minor=2000)[0], 201)
        self.assertEqual(trade(asset_id=fund["id"], trade_type="fee", trade_date="2026-05-02", amount_minor=100)[0], 201)
        # USD ETF: 2,5 adet × 100,00 USD, kur 32,50; fiyatı 110 USD, kur 35
        self.assertEqual(trade(asset_id=etf["id"], trade_type="buy", trade_date="2026-06-01", quantity_micro=2_500_000, price_minor=10000)[0], 400)
        self.assertEqual(trade(asset_id=etf["id"], trade_type="buy", trade_date="2026-06-01", quantity_micro=2_500_000, price_minor=10000, fx_rate_micro=32_500_000)[0], 201)
        self.assertEqual(self.json_request("POST", "/api/prices", {"asset_id": fund["id"], "price_date": date.today().isoformat(), "price_minor": 1400})[0], 200)
        self.assertEqual(self.json_request("POST", "/api/prices", {"asset_id": etf["id"], "price_date": "2026-06-10", "price_minor": 11000})[0], 200)
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "USD", "rate_date": "2026-06-10", "rate_micro": 35_000_000})[0], 200)
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "TRY", "rate_date": "2026-06-10", "rate_micro": 1})[0], 400)
        p = self.json_request("GET", "/api/portfolio")[1]
        f = next(a for a in p["assets"] if a["asset_id"] == fund["id"])
        cost_after_buys = 100_500 + 60_000          # 1.005,00 + 600,00 TL
        removed = round(cost_after_buys * 60 / 150)  # ortalama maliyetle satılan pay
        self.assertEqual(f["quantity_micro"], 90_000_000)
        self.assertEqual(f["cost_minor"], cost_after_buys - removed)
        self.assertEqual(f["realized_minor"], (90_000 - 300) - removed)
        self.assertEqual((f["income_minor"], f["fees_minor"]), (2000, 100))
        self.assertEqual(f["value_minor"], 90 * 1400)
        self.assertFalse(f["stale"])
        self.assertEqual(f["symbol"], "XU030")
        e = next(a for a in p["assets"] if a["asset_id"] == etf["id"])
        self.assertEqual(e["cost_minor"], round(25_000 * 32.5))
        self.assertEqual(e["value_minor"], round(round(2.5 * 11000) * 35))
        self.assertTrue(e["stale"])  # fiyat ve kur 10 Haziran'dan
        self.assertEqual(p["value_minor"], f["value_minor"] + e["value_minor"])
        # Hesap bakiyesi: açılış − alımlar + satış + temettü − masraf (TL)
        expected_cash = 10_000_000 - 100_500 - 60_000 + (90_000 - 300) + 2000 - 100 - round(25_000 * 32.5)
        balance = next(a for a in self.json_request("GET", "/api/settings")[1]["accounts"] if a["id"] == account["id"])["balance_minor"]
        self.assertEqual(balance, expected_cash)
        # Alımı silmek satışı geçersiz kılacaksa reddedilir; varlık kullanıldığı için pasifleşir.
        buys = sorted((t for t in self.json_request("GET", "/api/settings")[1]["trades"] if t["asset_id"] == fund["id"] and t["trade_type"] == "buy"), key=lambda t: t["trade_date"])
        self.assertEqual(self.json_request("DELETE", f"/api/trades/{buys[0]['id']}")[0], 400)
        self.assertEqual(self.json_request("PUT", f"/api/trades/{sell['id']}", {"quantity_micro": 160_000_000})[0], 400)
        self.assertEqual(self.json_request("PUT", f"/api/assets/{etf['id']}", {"currency": "EUR"})[0], 409)
        self.assertEqual(self.json_request("DELETE", f"/api/assets/{etf['id']}")[1].get("deactivated"), True)
        cards = self.json_request("POST", "/api/accounts", {"name": "Kart X", "kind": "kredi_karti"})[1]
        self.assertEqual(self.json_request("POST", "/api/assets", {"name": "Altın", "asset_type": "altin", "account_id": cards["id"]})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/assets", {"name": "Altın", "asset_type": "pul"})[0], 400)
        # Dışa aktarma ve geri yükleme yatırımları da taşır.
        exported = json.loads(self.request("GET", "/api/export")[1])
        self.assertEqual(self.request("POST", "/api/restore", exported)[0], 200)
        self.assertEqual(self.json_request("GET", "/api/portfolio")[1]["value_minor"], p["value_minor"])

    def test_net_worth_uses_the_prices_of_that_day(self) -> None:
        self.assertEqual(self.json_request("GET", "/api/net-worth"), (200, {"all": [], "own": []}))
        with db.database() as connection:
            connection.executescript("""
                INSERT INTO accounts (id, name, kind, track_balance, opening_balance_minor, opening_date, active) VALUES
                    (70, 'Vadesiz', 'banka', 1, 1000000, '2026-04-10', 1), (71, 'Kart', 'kredi_karti', 1, -50000, '2026-06-01', 1),
                    (72, 'İzlenmeyen', 'banka', 0, 999, '2026-01-01', 1), (73, 'Eski, içi dolu', 'banka', 1, 777, '2026-01-01', 0);
                INSERT INTO assets (id, name, asset_type, currency, account_id) VALUES (80, 'Dolar fonu', 'fon', 'USD', 70);
                INSERT INTO investment_trades (asset_id, trade_type, trade_date, quantity_micro, price_minor, fx_rate_micro) VALUES (80, 'buy', '2026-05-05', 10000000, 1000, 40000000);
                INSERT INTO asset_prices (asset_id, price_date, price_minor, source) VALUES (80, '2026-06-20', 1200, 'elle'), (80, '2026-07-02', 1500, 'elle');
                INSERT INTO fx_rates (currency, rate_date, rate_micro, source) VALUES ('USD', '2026-06-30', 41000000, 'elle'), ('USD', '2026-07-01', 50000000, 'elle');""")
        with mock.patch.object(clock, "today", return_value=date(2026, 7, 15)):
            points = self.json_request("GET", "/api/net-worth")[1]["all"]
        # Alım hesaptan 4.000 TL düşer; fonun değeri her ay sonunda o günün fiyatı ve kuruyla bulunur.
        self.assertEqual([(p["date"], p["cash_minor"], p["savings_minor"], p["cards_minor"], p["started"]) for p in points], [
            ("2026-04-30", 1_000_000, 0, 0, ["Vadesiz"]), ("2026-05-31", 600_000, 400_000, 0, []),
            ("2026-06-30", 600_000, 492_000, -50_000, ["Kart"]), ("2026-07-15", 600_000, 750_000, -50_000, [])])
        self.assertEqual(points[-1]["total_minor"], 1_300_000)

    def test_sale_money_moves_to_the_chosen_account(self) -> None:
        def add(kind, body):
            status, answer = self.json_request("POST", f"/api/{kind}", body)
            self.assertEqual(status, 201, answer)
            return answer["id"]
        track = {"track_balance": True, "opening_balance_minor": 1_000_000, "opening_date": "2026-01-01"}
        broker, bank, other = (add("accounts", {"name": name, "kind": kind, **track})
                               for name, kind in (("Aracı kurum", "yatirim"), ("Vadesiz A", "banka"), ("Vadesiz B", "banka")))
        fund, loose = add("assets", {"name": "Deneme fonu", "asset_type": "fon", "account_id": broker}), add("assets", {"name": "Bağsız fon", "asset_type": "fon"})
        for asset in (fund, loose):
            add("trades", {"asset_id": asset, "trade_type": "buy", "trade_date": "2026-02-01", "quantity_micro": 10_000_000, "price_minor": 10_000})

        def balances():
            rows = {a["id"]: a["balance_minor"] for a in self.json_request("GET", "/api/settings")[1]["accounts"]}
            return rows[broker], rows[bank], rows[other]
        transfers = lambda: [t for t in self.json_request("GET", "/api/transactions")[1] if t["transaction_type"] == "transfer"]
        sale = {"asset_id": fund, "trade_type": "sell", "trade_date": "2026-03-01", "quantity_micro": 4_000_000, "price_minor": 12_000, "fee_minor": 500}
        # Bağlı hesabı olmayan varlıktan, alımdan ve aynı hesaba aktarılmaz; geçersiz istek satışı da kaydetmez.
        for wrong in ({**sale, "asset_id": loose, "move_to_account_id": bank}, {**sale, "trade_type": "buy", "move_to_account_id": bank},
                      {**sale, "move_to_account_id": broker}, {**sale, "move_to_account_id": 9999}, {**sale, "price_minor": 0, "fee_minor": 0, "move_to_account_id": bank}):
            self.assertEqual(self.json_request("POST", "/api/trades", wrong)[0], 400, wrong)
        self.assertEqual((balances(), len(transfers())), ((900_000, 1_000_000, 1_000_000), 0))

        sold = add("trades", {**sale, "move_to_account_id": bank})
        self.assertEqual(balances(), (900_000, 1_047_500, 1_000_000))
        self.assertEqual([(t["title"], t["amount_minor"], t["transaction_date"]) for t in transfers()], [("Deneme fonu satışı", 47_500, "2026-03-01")])
        shown = lambda: next(t for t in self.json_request("GET", "/api/settings")[1]["trades"] if t["id"] == sold)["moved_to_account_id"]
        self.assertEqual(shown(), bank)
        # Satış düzelince aktarma da düzelir; hedef gönderilmezse aynı kalır.
        put = lambda **body: self.assertEqual(self.json_request("PUT", f"/api/trades/{sold}", body)[0], 200)
        put(quantity_micro=5_000_000, trade_date="2026-03-05")
        self.assertEqual((balances(), transfers()[0]["transaction_date"]), ((900_000, 1_059_500, 1_000_000), "2026-03-05"))
        put(move_to_account_id=other)
        self.assertEqual((balances(), len(transfers())), ((900_000, 1_000_000, 1_059_500), 1))
        put(move_to_account_id=None)
        self.assertEqual((balances(), transfers(), shown()), ((959_500, 1_000_000, 1_000_000), [], None))
        put(move_to_account_id=bank)
        # Elle değiştirilen aktarma kullanıcınındır; satış silinince ona dokunulmaz.
        exported = json.loads(self.request("GET", "/api/export")[1])
        self.assertEqual(self.request("POST", "/api/restore", exported)[0], 200)
        self.assertEqual(shown(), bank)
        self.assertEqual(self.json_request("DELETE", f"/api/trades/{sold}")[0], 200)
        self.assertEqual((balances(), transfers()), ((900_000, 1_000_000, 1_000_000), []))
        sold = add("trades", {**sale, "move_to_account_id": bank})
        moved = transfers()[0]
        status, answer = self.json_request("PUT", f"/api/transactions/{moved['id']}", {
            "title": "Elle", "transaction_date": moved["transaction_date"], "amount_minor": 1_000, "transaction_type": "transfer",
            "member_id": moved["member_id"], "account_id": broker, "target_account_id": bank})
        self.assertEqual((status, shown()), (200, None), answer)
        self.assertEqual(self.json_request("DELETE", f"/api/trades/{sold}")[0], 200)
        self.assertEqual([t["title"] for t in transfers()], ["Elle"])

    def test_investment_guards(self) -> None:
        bank = self.json_request("POST", "/api/accounts", {"name": "Aracı kurum", "kind": "yatirim"})[1]
        other = self.json_request("POST", "/api/accounts", {"name": "İkinci kurum", "kind": "yatirim"})[1]
        fund = self.json_request("POST", "/api/assets", {"name": "İş Fonu", "asset_type": "fon", "account_id": bank["id"]})[1]
        usd = self.json_request("POST", "/api/assets", {"name": "Altın ETF", "asset_type": "etf", "currency": "USD"})[1]
        self.assertEqual(self.json_request("POST", "/api/assets", {"name": "iş fonu", "asset_type": "fon"})[0], 409)
        status, buy = self.json_request("POST", "/api/trades", {"asset_id": fund["id"], "trade_type": "buy", "trade_date": "2025-06-01", "quantity_micro": 1_000_000, "price_minor": 1000})
        self.assertEqual(status, 201, buy)
        self.assertEqual(self.json_request("PUT", f"/api/assets/{fund['id']}", {"account_id": other["id"]})[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/trades/{buy['id']}", {"asset_id": usd["id"]})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/trades", {"asset_id": fund["id"], "trade_type": "dividend", "trade_date": "2025-07-01", "amount_minor": 100, "fee_minor": 500})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/trades", {"asset_id": fund["id"], "trade_type": "sell", "trade_date": "2025-07-01", "quantity_micro": 1_000_000, "price_minor": 10, "fee_minor": 500})[0], 400)
        future = (date.today() + timedelta(days=366)).isoformat()
        self.assertEqual(self.json_request("POST", "/api/prices", {"asset_id": fund["id"], "price_date": future, "price_minor": 1})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "USD", "rate_date": future, "rate_micro": 1})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/prices", {"asset_id": usd["id"], "price_date": "2025-06-01", "price_minor": 100})[0], 200)
        # Yalnız fiyatı olan varlığın para birimi düzeltilebilir; işlemi olanın düzeltilemez.
        self.assertEqual(self.json_request("PUT", f"/api/assets/{fund['id']}", {"currency": "EUR"})[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/assets/{usd['id']}", {"currency": "EUR"})[0], 200)
        # Kapalı yılda yatırım işlemi eklenemez, silinemez.
        self.assertEqual(self.json_request("POST", "/api/years/2025/close")[0], 200)
        self.assertEqual(self.json_request("DELETE", f"/api/trades/{buy['id']}")[0], 409)
        self.assertEqual(self.json_request("POST", "/api/trades", {"asset_id": fund["id"], "trade_type": "fee", "trade_date": "2025-08-01", "amount_minor": 1})[0], 409)
        self.assertEqual(self.json_request("DELETE", "/api/years/2025/close")[0], 200)
        # Pasif varlığa yeni işlem girilemez.
        self.assertEqual(self.json_request("DELETE", f"/api/assets/{fund['id']}")[1].get("deactivated"), True)
        self.assertEqual(self.json_request("POST", "/api/trades", {"asset_id": fund["id"], "trade_type": "fee", "trade_date": "2026-01-01", "amount_minor": 1})[0], 400)
        trades = self.json_request("GET", "/api/settings")[1]["trades"]
        self.assertEqual(trades[0]["cash_try_minor"], -1000)
        self.assertEqual(fields.div_round(5, 10), 1)
        self.assertEqual(fields.div_round(-5, 10), -1)
        self.assertEqual(fields.div_round(4, 10), 0)

    def test_scenarios_rules_and_validation(self) -> None:
        settings = self.json_request("GET", "/api/settings")[1]
        default = settings["scenarios"][0]
        self.assertEqual((default["name"], default["income_drop_bp"]), ("İşsizlik", 5000))
        by_name = {c["name"]: c["id"] for c in settings["categories"]}
        self.assertEqual(default["rules"][str(by_name["Tatil ve Eğlence"])], 10000)
        self.assertEqual(default["rules"][str(by_name["Dışarıda Yemek"])], 5000)
        status, created = self.json_request("POST", "/api/scenarios", {
            "name": "Bir maaş", "income_drop_bp": 4000, "extra_income_minor": 1_500_000,
            "rules": [{"category_id": by_name["Mutfak"], "cut_bp": 2000}, {"category_id": by_name["Kira ve Aidat"], "cut_bp": 0}]})
        self.assertEqual(status, 201, created)
        row = lambda: next(s for s in self.json_request("GET", "/api/settings")[1]["scenarios"] if s["id"] == created["id"])
        self.assertEqual(row()["rules"], {str(by_name["Mutfak"]): 2000})
        # Ayar değişince kurallar korunur; rules gelirse tümü değişir.
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{created['id']}", {"note": "Eşin işi"})[0], 200)
        self.assertEqual((row()["note"], row()["income_drop_bp"], row()["rules"]), ("Eşin işi", 4000, {str(by_name["Mutfak"]): 2000}))
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{created['id']}", {"rules": [{"category_id": by_name["Faturalar"], "cut_bp": 10000}]})[0], 200)
        self.assertEqual(row()["rules"], {str(by_name["Faturalar"]): 10000})
        income_id = next(c["id"] for c in settings["categories"] if c["behavior"] == "income")
        bad = [
            {"name": "işsizlik"},
            {"name": "X", "income_drop_bp": 10001},
            {"name": "X", "extra_income_minor": -1},
            {"name": "X", "rules": [{"category_id": income_id, "cut_bp": 100}]},
            {"name": "X", "rules": [{"category_id": 9999, "cut_bp": 100}]},
            {"name": "X", "rules": [{"category_id": by_name["Mutfak"], "cut_bp": 10001}]},
            {"name": "X", "rules": [{"category_id": by_name["Mutfak"], "cut_bp": 100}, {"category_id": by_name["Mutfak"], "cut_bp": 200}]},
            {"name": "X", "rules": {"a": 1}},
        ]
        for payload in bad:
            self.assertIn(self.json_request("POST", "/api/scenarios", payload)[0], (400, 409), payload)
        # Kullanılmamış kategori silinince kuralı da gider; senaryo silinince kuralları gider.
        status, extra = self.json_request("POST", "/api/categories", {"name": "Geçici", "group_name": "İstekler", "rate_bp": 0})
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{created['id']}", {"rules": [{"category_id": extra["id"], "cut_bp": 5000}]})[0], 200)
        self.assertIn("deleted_id", self.json_request("DELETE", f"/api/categories/{extra['id']}")[1])
        self.assertEqual(row()["rules"], {})
        # Gelire çevrilen kategorinin kuralı silinir; boş not kabul edilir.
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{created['id']}", {"note": None, "rules": [{"category_id": by_name["Burs"], "cut_bp": 5000}]})[0], 200)
        self.assertEqual(self.json_request("PUT", f"/api/categories/{by_name['Burs']}", {"behavior": "income"})[0], 200)
        self.assertEqual(row()["rules"], {})
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{created['id']}", {"note": 5})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/scenarios", {"name": "İŞSİZLİK"})[0], 409)
        self.assertIn("deleted_id", self.json_request("DELETE", f"/api/scenarios/{created['id']}")[1])
        with db.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM scenario_rules WHERE scenario_id = ?", (created["id"],)).fetchone()[0], 0)

    def test_split_transactions(self) -> None:
        settings = self.json_request("GET", "/api/settings")[1]
        cat = {c["name"]: c["id"] for c in settings["categories"]}
        member = self.json_request("POST", "/api/members", {"name": "Ece"})[1]["id"]
        account = self.json_request("POST", "/api/accounts", {"name": "Kart", "kind": "kredi_karti", "track_balance": True, "opening_date": "2025-01-01"})[1]["id"]
        base = {"title": "Hipermarket", "transaction_date": "2026-03-10", "transaction_type": "expense", "member_id": member, "account_id": account}
        status, body = self.json_request("POST", "/api/transactions", {**base, "amount_minor": 30000, "splits": [
            {"category_id": cat["Mutfak"], "amount_minor": 20000}, {"category_id": cat["Ev İçi Diğer Giderler"], "amount_minor": 10000}]})
        self.assertEqual(status, 201, body)
        self.assertEqual(len(body["ids"]), 2)
        rows = lambda: [r for r in self.json_request("GET", "/api/transactions")[1] if r["split_group"] == body["split_group"]]
        self.assertEqual(sorted((r["category"], r["amount_minor"]) for r in rows()), [("Ev İçi Diğer Giderler", 10000), ("Mutfak", 20000)])
        # Toplam tutmazsa, tek parça yeni işlemde, gelir ya da tekrar ile reddedilir.
        for bad in ({**base, "amount_minor": 1, "splits": [{"category_id": cat["Mutfak"], "amount_minor": 20000}, {"category_id": cat["Evcil Hayvan"], "amount_minor": 1}]},
                    {**base, "splits": [{"category_id": cat["Mutfak"], "amount_minor": 1}]},
                    {**base, "repeat": "monthly", "splits": [{"category_id": cat["Mutfak"], "amount_minor": 1}, {"category_id": cat["Evcil Hayvan"], "amount_minor": 1}]},
                    {**base, "transaction_type": "income", "splits": [{"category_id": cat["Mutfak"], "amount_minor": 1}, {"category_id": cat["Evcil Hayvan"], "amount_minor": 1}]},
                    {**base, "splits": [{"category_id": cat["Mutfak"], "amount_minor": 0}, {"category_id": cat["Evcil Hayvan"], "amount_minor": 1}]}):
            self.assertEqual(self.json_request("POST", "/api/transactions", bad)[0], 400, bad)
        # Grubun parçası splits olmadan düzenlenemez; splits ile yerinde güncellenir, ilk kimlik korunur.
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{body['ids'][1]}", {**base, "amount_minor": 5, "category_id": cat["Mutfak"]})[0], 400)
        status, edited = self.json_request("PUT", f"/api/transactions/{body['ids'][1]}", {**base, "transaction_date": "2026-03-11", "splits": [
            {"category_id": cat["Mutfak"], "amount_minor": 15000}, {"category_id": cat["Evcil Hayvan"], "amount_minor": 5000}, {"category_id": cat["Faturalar"], "amount_minor": 2500}]})
        self.assertEqual(status, 200, edited)
        self.assertEqual(edited["ids"][:2], body["ids"])
        self.assertEqual(len(rows()), 3)
        self.assertTrue(all(r["transaction_date"] == "2026-03-11" for r in rows()))
        # Kart bakiyesi parçaların toplamı kadar.
        balance = next(a for a in self.json_request("GET", "/api/settings")[1]["accounts"] if a["id"] == account)["balance_minor"]
        self.assertEqual(balance, -22500)
        # Tek parçaya inince sıradan işlem olur.
        status, single = self.json_request("PUT", f"/api/transactions/{body['ids'][0]}", {**base, "splits": [{"category_id": cat["Mutfak"], "amount_minor": 22500}]})
        self.assertEqual((status, single["split_group"]), (200, None))
        remaining = [r for r in self.json_request("GET", "/api/transactions")[1] if r["id"] in edited["ids"]]
        self.assertEqual([(r["id"], r["amount_minor"], r["split_group"]) for r in remaining], [(body["ids"][0], 22500, None)])
        # Sıradan işlem bölünebilir; grubun bir parçası silinince bütün grup silinir.
        status, again = self.json_request("PUT", f"/api/transactions/{body['ids'][0]}", {**base, "splits": [
            {"category_id": cat["Mutfak"], "amount_minor": 12500}, {"category_id": cat["Evcil Hayvan"], "amount_minor": 10000, "title": "Kedi maması"}]})
        self.assertEqual(status, 200, again)
        self.assertIn("Kedi maması", [r["title"] for r in rows() or self.json_request("GET", "/api/transactions")[1]])
        status, deleted = self.json_request("DELETE", f"/api/transactions/{again['ids'][1]}")
        self.assertEqual(sorted(deleted["deleted_ids"]), sorted(again["ids"]))
        self.assertEqual([r for r in self.json_request("GET", "/api/transactions")[1] if r["id"] in again["ids"]], [])

    def test_refunds(self) -> None:
        settings = self.json_request("GET", "/api/settings")[1]
        cat = {c["name"]: c["id"] for c in settings["categories"]}
        member = self.json_request("POST", "/api/members", {"name": "Ece"})[1]["id"]
        account = self.json_request("POST", "/api/accounts", {"name": "Kart", "kind": "kredi_karti", "track_balance": True, "opening_date": "2025-01-01"})[1]["id"]
        base = {"member_id": member, "account_id": account, "category_id": cat["Kişisel Bakım"]}
        original = self.json_request("POST", "/api/transactions", {**base, "title": "Ayakkabı", "transaction_date": "2025-11-10", "transaction_type": "expense", "amount_minor": 100000})[1]["id"]
        refund = {**base, "title": "Ayakkabı iadesi", "transaction_date": "2025-11-20", "transaction_type": "refund", "refund_of": original}
        status, first = self.json_request("POST", "/api/transactions", {**refund, "amount_minor": 60000})
        self.assertEqual(status, 201, first)
        row = next(r for r in self.json_request("GET", "/api/transactions")[1] if r["id"] == first["id"])
        self.assertEqual((row["transaction_type"], row["amount_minor"], row["refund_of"]), ("expense", -60000, original))
        self.assertEqual(self.json_request("POST", "/api/transactions", {**refund, "amount_minor": 40001})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/transactions", {**refund, "amount_minor": 40000})[0], 201)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{first['id']}", {**refund, "amount_minor": 60001})[0], 400)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{first['id']}", {**refund, "amount_minor": 50000})[0], 200)
        for bad in ({**refund, "amount_minor": 1, "transaction_date": "2025-11-01"},
                    {**refund, "amount_minor": 1, "refund_of": first["id"]},
                    {**refund, "amount_minor": 1, "refund_of": 99999},
                    {**refund, "amount_minor": 1, "transaction_type": "expense"},
                    {**refund, "amount_minor": 1, "refund_of": None, "category_id": cat["Yatırım"]}):
            self.assertEqual(self.json_request("POST", "/api/transactions", bad)[0], 400, bad)
        # Bağımsız iade (refund_of yok) de girilebilir; hesap bakiyesi ve yıl özeti net tutarla hesaplanır.
        self.assertEqual(self.json_request("POST", "/api/transactions", {**refund, "refund_of": None, "amount_minor": 5000})[0], 201)
        balance = next(a for a in self.json_request("GET", "/api/settings")[1]["accounts"] if a["id"] == account)["balance_minor"]
        self.assertEqual(balance, -100000 + 50000 + 40000 + 5000)
        summary = self.json_request("GET", "/api/years/2025/close")[1]
        self.assertEqual(summary["spent_minor"], 100000 - 95000)
        self.assertEqual(self.json_request("POST", "/api/recurring", {**base, "title": "x", "transaction_type": "refund", "amount_minor": 1, "frequency": "monthly", "next_date": "2026-01-01"})[0], 400)
        # İadesi olan harcama iadelerin altına indirilemez, türü değişmez, iadeden sonraya taşınamaz, kendine iade olamaz.
        expense = {**base, "title": "Ayakkabı", "transaction_date": "2025-11-10", "transaction_type": "expense"}
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{original}", {**expense, "amount_minor": 89999})[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{original}", {**expense, "amount_minor": 90000})[0], 200)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{original}", {**expense, "amount_minor": 100000, "transaction_date": "2025-11-25"})[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{original}", {**refund, "amount_minor": 1, "refund_of": None})[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{original}", {**expense, "amount_minor": 100000, "splits": [
            {"category_id": cat["Kişisel Bakım"], "amount_minor": 50000}, {"category_id": cat["Evcil Hayvan"], "amount_minor": 50000}]})[0], 409)
        other = self.json_request("POST", "/api/transactions", {**expense, "amount_minor": 1000})[1]["id"]
        self.assertEqual(self.json_request("PUT", f"/api/transactions/{other}", {**refund, "amount_minor": 1000, "refund_of": other})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/transactions", {**refund, "amount_minor": 1, "repeat": "monthly"})[0], 400)
        # Harcama silinince iadeler kalır, bağlantısı düşer.
        self.assertIn("deleted_id", self.json_request("DELETE", f"/api/transactions/{original}")[1])
        self.assertTrue(all(r["refund_of"] is None for r in self.json_request("GET", "/api/transactions")[1]))

    def test_family_currency_changes_rates_and_cash(self) -> None:
        # The shared fixture has salary amounts; clear them for the empty-family case.
        with db.database() as connection:
            connection.execute("UPDATE members SET monthly_income_minor = 0")
            connection.execute("UPDATE member_incomes SET monthly_income_minor = 0")
        self.assertTrue(self.json_request("GET", "/api/settings")[1]["currency_change_allowed"])
        self.assertEqual(self.json_request("PUT", "/api/household", {"currency": "CHF"})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "TRY", "rate_date": "2026-01-02", "rate_micro": 29_000})[0], 400)
        self.assertEqual(self.json_request("PUT", "/api/household", {"currency": "EUR"})[1]["currency"], "EUR")
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "EUR", "rate_date": "2026-01-02", "rate_micro": 1_000_000})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "TRY", "rate_date": "2026-01-02", "rate_micro": 29_000})[0], 200)
        self.assertEqual(market.rates_in("EUR", {"USD": 34_000_000, "EUR": 40_000_000}), {"USD": 850_000, "TRY": 25_000})
        cash = self.json_request("POST", "/api/assets", {"name": "Kasa", "asset_type": "nakit"})
        self.assertEqual(cash[0], 201)
        trade = {"asset_id": cash[1]["id"], "trade_type": "buy", "trade_date": "2026-01-02", "quantity_micro": 1_000_000, "price_minor": 100}
        self.assertEqual(self.json_request("POST", "/api/trades", trade)[0], 201)
        self.assertEqual(self.json_request("PUT", "/api/household", {"currency": "USD"})[0], 409)

    def test_currency_guard_rejects_stale_api_without_changing_amounts_or_fx(self) -> None:
        self.assertFalse(self.json_request("GET", "/api/settings")[1]["currency_change_allowed"])
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "USD", "rate_date": "2026-01-02", "rate_micro": 35_000_000})[0], 200)
        with db.database() as connection:
            original = [tuple(row) for row in connection.execute("SELECT * FROM fx_rates")]
            incomes = [tuple(row) for row in connection.execute("SELECT * FROM members")]
        for code in ("USD", "EUR", "GBP"):
            self.assertEqual(self.json_request("PUT", "/api/household", {"currency": code, "name": "Changed"})[0], 409)
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["household"]["currency"], "TRY")
        with db.database() as connection:
            self.assertEqual([tuple(row) for row in connection.execute("SELECT * FROM fx_rates")], original)
            self.assertEqual([tuple(row) for row in connection.execute("SELECT * FROM members")], incomes)
        # Same unit is harmless; other preferences still save normally.
        self.assertEqual(self.json_request("PUT", "/api/household", {"currency": "TRY", "name": "Renamed"})[0], 200)

    def test_household_and_first_run(self) -> None:
        household = lambda: self.json_request("GET", "/api/settings")[1]["household"]
        self.assertEqual(household(), {"name": "Bizim Aile", "owner_name": "", "setup_completed": False, "auto_fx": True,
                                       "hidden_pages": [], "session_minutes": 720, "currency": "TRY"})
        status, body = self.json_request("PUT", "/api/household", {"name": " Deneme Ailesi ", "owner_name": "Burak"})
        self.assertEqual(status, 200, body)
        self.assertEqual(household(), {"name": "Deneme Ailesi", "owner_name": "Burak", "setup_completed": False, "auto_fx": True, "hidden_pages": [], "session_minutes": 720, "currency": "TRY"})
        self.assertEqual(self.json_request("PUT", "/api/household", {"setup_completed": True, "auto_fx": True, "hidden_pages": [], "session_minutes": 720, "currency": "TRY"})[0], 200)
        self.assertEqual(household(), {"name": "Deneme Ailesi", "owner_name": "Burak", "setup_completed": True, "auto_fx": True, "hidden_pages": [], "session_minutes": 720, "currency": "TRY"})
        for bad in ({"name": ""}, {"name": "x" * 41}, {"owner_name": "y" * 41}, {"owner_name": 5}, {"setup_completed": "evet"}, []):
            self.assertEqual(self.json_request("PUT", "/api/household", bad)[0], 400, bad)
        status, _ = self.request("PUT", "/api/household", {"name": "Başka"}, {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        self.assertEqual(household()["name"], "Deneme Ailesi")
        self.assertEqual(self.request("POST", "/api/household", {"name": "x"})[0], 404)
        # Dışa aktarılan dosya aile bilgisini taşır.
        data = json.loads(self.request("GET", "/api/export")[1])
        self.assertEqual(data["tables"]["household"][0]["name"], "Deneme Ailesi")
        # Aile satırı olmayan dosya geri yüklenince varsayılan satır kurulur.
        data["tables"]["household"] = []
        self.assertEqual(self.request("POST", "/api/restore", data)[0], 200)
        self.assertEqual(household(), {"name": "Bizim Aile", "owner_name": "", "setup_completed": True, "auto_fx": True, "hidden_pages": [], "session_minutes": 720, "currency": "TRY"})
        self.assertEqual(self.json_request("PUT", "/api/household", {"owner_name": "Burak"})[0], 200)

    def test_household_field_conflicts_are_atomic(self) -> None:
        household = lambda: self.json_request("GET", "/api/settings")[1]["household"]
        original = household()
        status, first = self.json_request("PUT", "/api/household", {
            "name": "Tab A", "expected": {"name": original["name"]}})
        self.assertEqual(status, 200, first)
        status, second = self.json_request("PUT", "/api/household", {
            "owner_name": "Tab B", "expected": {"owner_name": original["owner_name"]}})
        self.assertEqual(status, 200, second)
        self.assertEqual((second["name"], second["owner_name"]), ("Tab A", "Tab B"))
        status, conflict = self.json_request("PUT", "/api/household", {
            "name": "Stale tab", "currency": "EUR",
            "expected": {"name": original["name"], "currency": original["currency"]}})
        self.assertEqual((status, conflict.get("code")), (409, "household_conflict"))
        self.assertEqual(household(), second)
        for invalid in (
            {"name": "Bad", "expected": {}},
            {"name": "Bad", "owner_name": "Bad", "expected": {"name": "Tab A"}},
            {"name": "Bad", "expected": {"auto_fx": "true"}},
            {"name": "Bad", "expected": {"name": None}},
        ):
            self.assertEqual(self.json_request("PUT", "/api/household", invalid)[0], 400, invalid)
            self.assertEqual(household(), second)
        status, cleared = self.json_request("PUT", "/api/household", {
            "owner_name": "", "expected": {"owner_name": "Tab B"}})
        self.assertEqual(status, 200, cleared)
        self.assertEqual((cleared["name"], cleared["owner_name"]), ("Tab A", ""))
        # Existing clients and setup wizard can still submit ordinary partial updates.
        self.assertEqual(self.json_request("PUT", "/api/household", {"auto_fx": False})[0], 200)
        self.assertFalse(household()["auto_fx"])

    def test_year_report(self) -> None:
        settings = self.json_request("GET", "/api/settings")[1]
        cat = {c["name"]: c["id"] for c in settings["categories"]}
        a = self.json_request("POST", "/api/members", {"name": "Ece"})[1]["id"]
        b = self.json_request("POST", "/api/members", {"name": "Can"})[1]["id"]
        acc = self.json_request("POST", "/api/accounts", {"name": "Banka", "kind": "banka"})[1]["id"]
        def tx(title, day, kind, amount, member, category, **extra):
            status, body = self.json_request("POST", "/api/transactions", {"title": title, "transaction_date": day, "transaction_type": kind,
                                                                          "amount_minor": amount, "member_id": member, "account_id": acc, "category_id": category, **extra})
            self.assertIn(status, (200, 201), body)
            return body
        tx("Maaş", "2025-01-05", "income", 1_000_000, a, cat["Düzenli gelir"])
        tx("Maaş", "2025-02-05", "income", 1_000_000, a, cat["Düzenli gelir"])
        tx("Prim", "2025-02-20", "income", 200_000, b, cat["Ek gelir"])
        market = tx("Market", "2025-01-10", "expense", 150_000, a, cat["Mutfak"])
        tx("Kira", "2025-02-01", "expense", 400_000, b, cat["Kira ve Aidat"])
        tx("Market iadesi", "2025-02-11", "refund", 30_000, a, cat["Mutfak"], refund_of=market["id"])
        tx("Eski market", "2024-12-10", "expense", 90_000, a, cat["Mutfak"])
        tx("Eski maaş", "2024-12-05", "income", 800_000, a, cat["Düzenli gelir"])
        self.json_request("POST", "/api/transactions", {"title": "Aktarım", "transaction_date": "2025-03-01", "transaction_type": "transfer", "amount_minor": 5000,
                                                        "member_id": a, "account_id": acc, "target_account_id": self.json_request("POST", "/api/accounts", {"name": "Nakit", "kind": "nakit"})[1]["id"]})
        asset = self.json_request("POST", "/api/assets", {"name": "Fon", "asset_type": "fon"})[1]["id"]
        self.json_request("POST", "/api/trades", {"asset_id": asset, "trade_type": "buy", "trade_date": "2025-03-02", "quantity_micro": 2_000_000, "price_minor": 10_000, "fee_minor": 100})
        status, report = self.json_request("GET", "/api/reports/2025")
        self.assertEqual(status, 200, report)
        self.assertEqual((report["income_minor"], report["expense_minor"], report["net_minor"]), (2_200_000, 520_000, 1_680_000))
        self.assertEqual([m["income_minor"] for m in report["months"][:3]], [1_000_000, 1_200_000, 0])
        self.assertEqual([m["expense_minor"] for m in report["months"][:3]], [150_000, 370_000, 0])
        mutfak = next(c for c in report["categories"] if c["name"] == "Mutfak")
        self.assertEqual((mutfak["spent_minor"], mutfak["months"][:2], mutfak["previous_minor"]), (120_000, [150_000, -30_000], 90_000))
        self.assertEqual(mutfak["planned_minor"], round(2_200_000 * mutfak["rate_bp"] / 10000))
        self.assertEqual((report["previous_income_minor"], report["previous_expense_minor"]), (800_000, 90_000))
        self.assertEqual({m["name"]: (m["income_minor"], m["expense_minor"]) for m in report["members"]}, {"Ece": (2_000_000, 120_000), "Can": (200_000, 400_000)})
        self.assertEqual([t["title"] for t in report["top_expenses"]], ["Kira", "Market"])
        self.assertEqual(report["investments"]["buy_minor"], 20_100)
        self.assertIn(2024, report["years"])
        self.assertIn(2025, report["years"])
        status, body = self.request("GET", "/api/reports/2025.csv")
        self.assertEqual(status, 200)
        text = body.decode("utf-8-sig")
        self.assertIn("Mutfak;Temel İhtiyaçlar;1500,00;-300,00;", text)
        self.assertIn("Gider toplamı", text)
        # Tamamen iade edilen harcama en büyükler listesine girmez; sıralama net tutara göre.
        tv = tx("Televizyon", "2025-04-01", "expense", 900_000, a, cat["Ev İçi Diğer Giderler"])
        tx("TV iadesi", "2025-04-03", "refund", 900_000, a, cat["Ev İçi Diğer Giderler"], refund_of=tv["id"])
        self.assertNotIn("Televizyon", [t["title"] for t in self.json_request("GET", "/api/reports/2025")[1]["top_expenses"]])
        # Davranışı sonradan değişen kategorinin harcaması "Diğer" satırında; satırlar toplamı gider toplamına eşit.
        odd = self.json_request("POST", "/api/categories", {"name": "Okul; servis \"A\"", "group_name": "=Eğitim", "rate_bp": 0})[1]["id"]
        tx("Servis", "2025-05-01", "expense", 70_000, b, odd)
        self.assertEqual(self.json_request("PUT", f"/api/categories/{odd}", {"behavior": "reserve"})[0], 200)
        report = self.json_request("GET", "/api/reports/2025")[1]
        self.assertEqual(sum(c["spent_minor"] for c in report["categories"]), report["expense_minor"])
        self.assertIn("Diğer / kategorisiz", [c["name"] for c in report["categories"]])
        self.assertEqual(self.json_request("PUT", f"/api/categories/{odd}", {"behavior": "expense"})[0], 200)
        import csv as csv_module, io as io_module
        wide = self.json_request("POST", "/api/categories", {"name": "\uff1dSUM(A1)", "group_name": "\uff0b1", "rate_bp": 0})[1]["id"]
        tx("Tam genişlikte", "2025-05-02", "expense", 100, b, wide)
        rows = list(csv_module.reader(io_module.StringIO(self.request("GET", "/api/reports/2025.csv")[1].decode("utf-8-sig")), delimiter=";"))
        self.assertIn(["'\uff1dSUM(A1)", "'\uff0b1"], [r[:2] for r in rows])
        odd_row = next(r for r in rows if r[0].startswith("Okul"))
        self.assertEqual((odd_row[0], odd_row[1], odd_row[6]), ('Okul; servis "A"', "'=Eğitim", "700,00"))
        self.assertTrue(all(len(r) == len(rows[0]) for r in rows))
        self.assertEqual(self.request("GET", "/api/reports/1999")[0], 400)
        self.assertEqual(self.request("GET", "/api/reports/20x5")[0], 404)

    def test_app_version_matches_changelog(self) -> None:
        changelog = (Path(__file__).resolve().parents[2] / "CHANGELOG.md").read_text(encoding="utf-8")
        newest = re.search(r"^## (\d+\.\d+\.\d+)", changelog, re.MULTILINE).group(1)
        self.assertEqual(config.APP_VERSION, newest)
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["app_version"], newest)
        self.assertEqual(json.loads(self.request("GET", "/api/export")[1])["app_version"], newest)

    def tcmb_xml(self, day: date, usd: str = "34.1234", unit_eur: str = "1") -> bytes:
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<Tarih_Date Tarih="{day:%d.%m.%Y}" Date="{day:%m/%d/%Y}" Bulten_No="2026/240">
<Currency CrossOrder="0" Kod="USD" CurrencyCode="USD"><Unit>1</Unit><Isim>ABD DOLARI</Isim><ForexBuying>{usd}</ForexBuying><ForexSelling>34.2000</ForexSelling></Currency>
<Currency CrossOrder="9" Kod="EUR" CurrencyCode="EUR"><Unit>{unit_eur}</Unit><Isim>EURO</Isim><ForexBuying>36.5012</ForexBuying><ForexSelling>36.6000</ForexSelling></Currency>
<Currency CrossOrder="10" Kod="GBP" CurrencyCode="GBP"><Unit>1</Unit><Isim>İNGİLİZ STERLİNİ</Isim><ForexBuying>43.1</ForexBuying><ForexSelling></ForexSelling></Currency>
<Currency CrossOrder="3" Kod="JPY" CurrencyCode="JPY"><Unit>100</Unit><Isim>JAPON YENİ</Isim><ForexBuying>21.9</ForexBuying></Currency>
</Tarih_Date>""".encode("utf-8")

    def test_inflation_from_central_bank(self) -> None:
        original = market.read_tufe_page
        self.addCleanup(setattr, market, "read_tufe_page", original)
        rows = "".join(f"<tr><td>{month:02d}-{year}</td><td>30.00</td><td>{change}</td></tr>"
                       for year, change in ((2024, "2.00"), (2025, "2.00")) for month in range(1, 13))
        market.read_tufe_page = lambda: f"<table>{rows}</table>".encode()
        status, body = self.json_request("POST", "/api/inflation/fetch", {"year": 2025})
        # Her ay %2 artan endekste on iki aylık ortalama 1,02^12 - 1 = %26,82 artar.
        self.assertEqual((status, body["rate_bp"], body["through"]), (200, 2682, "2025-12"))
        self.assertEqual(self.json_request("GET", "/api/reports/2025")[1]["inflation_bp"], 2682)
        self.assertEqual(self.json_request("POST", "/api/inflation/fetch", {"year": 2024})[0], 502)
        self.assertEqual(self.json_request("POST", "/api/inflation/fetch", {"year": "2025"})[0], 400)
        market.read_tufe_page = lambda: b"<html>bakim</html>"
        self.assertEqual(self.json_request("POST", "/api/inflation/fetch", {"year": 2025})[0], 502)

    def test_statement_import_is_not_available(self) -> None:
        for action in ("read", "import", "undo"):
            self.assertEqual(self.request("POST", "/api/statement/" + action, {})[0], 404)

    def test_offline_market_keeps_manual_entries(self) -> None:
        with mock.patch.object(config, "MARKET_ENABLED", False), mock.patch.object(market.urllib.request, "urlopen") as network:
            self.assertFalse(self.json_request("GET", "/api/settings")[1]["market_enabled"])
            for path in ("fx/tcmb", "fx/tcmb?auto=1", "prices/fetch", "prices/fetch?auto=1&asset=1", "prices/check", "inflation/fetch"):
                self.assertEqual(self.json_request("POST", "/api/" + path, {})[0], 403, path)
            with self.assertRaises(market.ApiError):
                market.open_market(market.urllib.request.Request(market.TCMB_URL))
            network.assert_not_called()
            rate = {"currency": "USD", "rate_date": date.today().isoformat(), "rate_micro": 35_000_000}
            self.assertEqual(self.json_request("POST", "/api/fx", rate)[0], 200)

    def test_tcmb_rates(self) -> None:
        original = market.read_tcmb_xml
        self.addCleanup(setattr, market, "read_tcmb_xml", original)
        market.TCMB_STATE.update(last_attempt=0.0, last_error=None, last_success=None)
        day = date.today()
        market.read_tcmb_xml = lambda: self.tcmb_xml(day)
        status, body = self.json_request("POST", "/api/fx/tcmb")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["rates"], {"USD": 34_123_400, "EUR": 36_501_200, "GBP": 43_100_000})
        latest = self.json_request("GET", "/api/portfolio")[1]["fx_latest"]
        self.assertEqual(latest["USD"], {"rate_micro": 34_123_400, "rate_date": day.isoformat(), "source": "TCMB"})
        # Kendiliğinden çağrı 3 saat içinde tekrar denemez; elle girilen aynı günün kuru korunur.
        self.assertEqual(self.json_request("POST", "/api/fx/tcmb?auto=1")[1]["skipped"], "yakın zamanda denendi")
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "USD", "rate_date": day.isoformat(), "rate_micro": 35_000_000})[0], 200)
        market.read_tcmb_xml = lambda: self.tcmb_xml(day, usd="40.0")
        self.assertEqual(self.json_request("POST", "/api/fx/tcmb")[0], 200)
        latest = self.json_request("GET", "/api/portfolio")[1]["fx_latest"]
        self.assertEqual((latest["USD"]["rate_micro"], latest["USD"]["source"]), (35_000_000, "elle"))
        self.assertEqual(self.json_request("POST", "/api/fx/tcmb")[1]["kept_manual"], ["USD"])
        # Kapatılınca kendiliğinden alınmaz; elle düğmeyle yine alınır.
        market.TCMB_STATE["last_attempt"] = 0.0
        self.assertEqual(self.json_request("PUT", "/api/household", {"auto_fx": False})[0], 200)
        self.assertEqual(self.json_request("POST", "/api/fx/tcmb?auto=1")[1]["skipped"], "kapalı")
        self.assertFalse(self.json_request("GET", "/api/settings")[1]["household"]["auto_fx"])
        self.assertEqual(self.json_request("PUT", "/api/household", {"auto_fx": "evet"})[0], 400)
        # Birim 10 olan kur birime bölünür; bozuk, eski tarihli ya da ulaşılamayan dosya 502 döner ve veri değişmez.
        market.read_tcmb_xml = lambda: self.tcmb_xml(day, unit_eur="10")
        self.assertEqual(self.json_request("POST", "/api/fx/tcmb")[1]["rates"]["EUR"], 3_650_120)
        def offline():
            raise OSError("ağ yok")
        def partial():
            import http.client
            raise http.client.IncompleteRead(b"")
        doctype = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><Tarih_Date Tarih="01.01.2026"/>'
        for reader in (lambda: b"<html>bakim</html>", lambda: b"not xml", partial, lambda: doctype,
                       lambda: self.tcmb_xml(day, usd="NaN").replace(b"36.5012", b"Infinity").replace(b"43.1", b"-1"), lambda: self.tcmb_xml(day - timedelta(days=30)), offline,
                       lambda: self.tcmb_xml(day + timedelta(days=2))):
            market.read_tcmb_xml = reader
            status, body = self.json_request("POST", "/api/fx/tcmb")
            self.assertEqual(status, 502, body)
        # Kaynağın verdiği neden kullanıcıya söylenir; başarısız deneme sonraki alımı kilitlemez.
        for code, reason in ((429, "çok sık istek"), (503, "arızalı (HTTP 503)"), (404, "geri çevirdi (HTTP 404)")):
            def refused(code=code):
                raise urllib.error.HTTPError("https://ornek", code, "", None, None)
            market.read_tcmb_xml = refused
            status, body = self.json_request("POST", "/api/fx/tcmb")
            self.assertEqual(status, 502)
            self.assertIn(reason, body["error"])
            self.assertFalse(market.TCMB_STATE["running"])
        with mock.patch.dict(market.TCMB_STATE, {"running": True}):
            self.assertEqual(self.json_request("POST", "/api/fx/tcmb")[0], 409)
            self.assertEqual(self.json_request("POST", "/api/fx/tcmb?auto=1")[1]["skipped"], "alım sürüyor")
        with self.assertRaises(market.PriceError):
            market.read_within(io.BytesIO(b"x" * 100), 50)
        portfolio = self.json_request("GET", "/api/portfolio")[1]
        self.assertTrue(portfolio["fx_auto"]["last_error"])
        self.assertEqual(portfolio["fx_latest"]["EUR"]["rate_micro"], 3_650_120)
        status, _ = self.request("POST", "/api/fx/tcmb", None, {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)

    def test_asset_with_first_purchase(self) -> None:
        status, account = self.json_request("POST", "/api/accounts", {"name": "Yatırım hesabı", "kind": "yatirim", "track_balance": True,
                                                                      "opening_balance_minor": 1_000_000, "opening_date": "2026-01-01"})
        self.assertEqual(status, 201, account)
        day = date.today().isoformat()
        asset = {"name": "Fon", "asset_type": "fon", "account_id": account["id"]}
        # Alım geçersizse varlık da eklenmez.
        status, error = self.json_request("POST", "/api/assets", {**asset, "first_trade": {"trade_date": day, "quantity_micro": 0, "price_minor": 100}})
        self.assertEqual(status, 400, error)
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["assets"], [])
        status, made = self.json_request("POST", "/api/assets", {**asset, "first_trade": {
            "trade_date": day, "quantity_micro": 10_000_000, "price_minor": 25_000, "fee_minor": 500}})
        self.assertEqual(status, 201, made)
        settings = self.json_request("GET", "/api/settings")[1]
        self.assertEqual([(t["id"], t["asset_id"], t["trade_type"]) for t in settings["trades"]], [(made["trade_id"], made["id"], "buy")])
        balance = next(a for a in settings["accounts"] if a["id"] == account["id"])["balance_minor"]
        self.assertEqual(balance, 1_000_000 - 250_500)

    def test_member_scenario_and_active_flag(self) -> None:
        settings = lambda: self.json_request("GET", "/api/settings")[1]
        elif_ = next(m for m in settings()["members"] if m["name"] == "Elif")
        status, mine = self.json_request("POST", "/api/scenarios", {"name": "Elif işsiz", "member_id": elif_["id"], "income_drop_bp": 10000, "is_active": True})
        self.assertEqual(status, 201, mine)
        status, family = self.json_request("POST", "/api/scenarios", {"name": "Herkes"})
        self.assertEqual(status, 201, family)
        by_name = lambda: {s["name"]: s for s in settings()["scenarios"]}
        self.assertEqual((by_name()["Elif işsiz"]["member_id"], bool(by_name()["Elif işsiz"]["active_since"])), (elif_["id"], True))
        self.assertEqual((by_name()["Herkes"]["member_id"], by_name()["Herkes"]["active_since"]), (None, None))
        # Aynı anda tek senaryo devrede olur; kural kaydetmek durumu değiştirmez.
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{family['id']}", {"is_active": True})[0], 200)
        self.assertEqual([name for name, s in by_name().items() if s["active_since"]], ["Herkes"])
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{family['id']}", {"rules": []})[0], 200)
        self.assertTrue(by_name()["Herkes"]["active_since"])
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{family['id']}", {"is_active": False})[0], 200)
        self.assertEqual([s for s in by_name().values() if s["active_since"]], [])
        self.assertEqual(self.json_request("PUT", f"/api/scenarios/{family['id']}", {"is_active": "evet"})[0], 400)
        # Senaryosu olan üye silinmez, pasifleştirilir; senaryo ona bağlı kalır.
        status, removed = self.json_request("DELETE", f"/api/members/{elif_['id']}")
        self.assertEqual((status, removed.get("deactivated")), (200, True), removed)
        self.assertEqual(by_name()["Elif işsiz"]["member_id"], elif_["id"])

    def test_rates_apply_from_their_year(self) -> None:
        # Yıllar bugüne göredir; sabit yıl yazılırsa test takvim ilerleyince bozulur.
        last, following, second, third = (date.today().year + step for step in (-1, 1, 2, 3))
        settings = lambda: self.json_request("GET", "/api/settings")[1]
        category = next(c for c in settings()["categories"] if c["name"] == "Mutfak")
        base = category["rate_bp"]
        path = f"/api/categories/{category['id']}"
        planned = lambda year: {row["category_id"]: row["rate_bp"] for row in self.json_request("GET", f"/api/years/{year}/close")[1]["categories"]}.get(category["id"], 0)
        self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_date=f"{following}-02-01"))
        self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_date=f"{last}-02-01"))
        # Oran yalnız plana eklenmiş yıla yazılır.
        self.assertEqual(self.json_request("PUT", path, {"rate_bp": base - 100, "year": following})[0], 400)
        with db.database() as connection:
            connection.executemany("INSERT OR IGNORE INTO plan_years (year) VALUES (?)", [(last,), (following,)])
        self.assertEqual(self.json_request("PUT", path, {"rate_bp": base - 100, "year": following})[0], 200)
        self.assertEqual(settings()["year_rates"], {str(following): {str(category["id"]): base - 100}})
        self.assertEqual(next(c for c in settings()["categories"] if c["id"] == category["id"])["rate_bp"], base)
        self.assertEqual((planned(last), planned(following)), (base, base - 100))
        # Aynı oranla yeniden kaydetmek yeni satır açmaz.
        with db.database() as connection:
            connection.executemany("INSERT INTO plan_years (year) VALUES (?)", [(second,), (third,)])
        self.assertEqual(self.json_request("PUT", path, {"name": "Mutfak", "rate_bp": base - 100, "year": third})[0], 200)
        self.assertEqual(list(settings()["year_rates"]), [str(following)])
        # Toplam %100'ü aşamaz; reddedilen değişiklik kaydedilmez.
        status, error = self.json_request("PUT", path, {"rate_bp": 9001, "year": second})
        self.assertEqual(status, 400, error)
        self.assertRegex(error["error"], r"\(%\d+,01\)")  # ondalık ayırıcı virgül
        self.assertEqual(list(settings()["year_rates"]), [str(following)])
        # Sonradan eklenen kategori önceki yıllarda pay almaz.
        self.assertEqual(self.json_request("PUT", path, {"rate_bp": 0, "year": second})[0], 200)
        status, made = self.json_request("POST", "/api/categories", {"name": "Bebek", "group_name": "Diğer", "behavior": "expense", "rate_bp": 100, "year": second})
        self.assertEqual(status, 201, made)
        new = next(c for c in settings()["categories"] if c["id"] == made["id"])
        self.assertEqual((new["rate_bp"], settings()["year_rates"][str(second)][str(made["id"])]), (0, 100))
        # Bir yıldaki değişiklik, eklenmiş sonraki yılın oranlarını oynatmaz.
        self.assertEqual(settings()["year_rates"][str(third)], {str(category["id"]): base - 100, str(made["id"]): 0})
        # Kapalı yılın oranı değiştirilemez.
        self.assertEqual(self.json_request("POST", f"/api/years/{last}/close")[0], 200)
        self.assertEqual(self.json_request("PUT", path, {"rate_bp": 500, "year": last})[0], 409)
        self.assertEqual(planned(last), base)

    def test_years_are_added_from_the_previous_plan(self) -> None:
        settings = lambda: self.json_request("GET", "/api/settings")[1]
        this_year = date.today().year
        self.assertEqual(settings()["plan_years"], [this_year])
        category = {c["name"]: c for c in settings()["categories"]}
        kitchen, health = category["Mutfak"], category["Sağlık ve Acil Durum"]
        year = this_year + 1
        total = sum(c["rate_bp"] for c in category.values())
        # Toplam %100'ü aşan plan hiç kaydedilmez.
        self.assertEqual(self.json_request("POST", "/api/years", {"year": year, "rates": {str(kitchen["id"]): 10000}})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/years", {"year": year, "rates": {"99999": 1}})[0], 400)
        self.assertEqual(settings()["plan_years"], [this_year])
        status, body = self.json_request("POST", "/api/years", {
            "year": year, "rates": {str(kitchen["id"]): kitchen["rate_bp"] - 200},
            "categories": [{"name": "Bebek", "group_name": "Çocuk", "behavior": "expense", "is_family": True, "rate_bp": 200}]})
        self.assertEqual((status, body), (201, {"year": year}))
        after = settings()
        self.assertEqual(after["plan_years"], [this_year, year])
        rates = after["year_rates"][str(year)]
        self.assertEqual((rates[str(kitchen["id"])], rates[str(health["id"])]), (kitchen["rate_bp"] - 200, health["rate_bp"]))
        self.assertEqual(sum(rates.values()), total)
        baby = next(c for c in after["categories"] if c["name"] == "Bebek")
        self.assertEqual((baby["group_name"], baby["is_family"], baby["rate_bp"]), ("Çocuk", True, 0))
        self.assertEqual(self.json_request("POST", "/api/years", {"year": year})[0], 409)
        # Bu yılın oranı değişince eklenmiş yeni yıl aynı kalır.
        self.assertEqual(self.json_request("PUT", f"/api/categories/{health['id']}", {"rate_bp": 100, "year": this_year})[0], 200)
        self.assertEqual(settings()["year_rates"][str(year)][str(health["id"])], health["rate_bp"])
        # Kaydı olan yıl silinmez; başlamamış yıl silinir.
        self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_date=date.today().isoformat()))
        self.assertEqual(self.json_request("DELETE", f"/api/years/{this_year}")[0], 409)
        self.assertEqual(self.json_request("DELETE", f"/api/years/{year}")[0], 200)
        self.assertEqual(self.json_request("DELETE", f"/api/years/{year}")[0], 404)
        self.assertEqual((settings()["plan_years"], list(settings()["year_rates"])), ([this_year], [str(this_year)]))
        self.assertEqual(self.json_request("DELETE", f"/api/years/{this_year}")[0], 409)

    def test_category_groups_are_renamed_moved_and_removed(self) -> None:
        settings = lambda: self.json_request("GET", "/api/settings")[1]
        groups = lambda: list(dict.fromkeys(c["group_name"] for c in settings()["categories"] if c["behavior"] != "income"))
        self.assertEqual(groups(), ["Temel İhtiyaçlar", "İstekler", "Yatırım"])
        change = lambda **body: self.json_request("PUT", "/api/category-groups", body)
        self.assertEqual(change(name="İstekler", new_name="Keyfi", position=0)[0], 200)
        self.assertEqual(groups(), ["Keyfi", "Temel İhtiyaçlar", "Yatırım"])
        # Var olan adla değiştirmek iki grubu birleştirir (harf büyüklüğü fark etmez).
        self.assertEqual(change(name="Keyfi", new_name="temel ihtiyaçlar")[1], {"name": "Temel İhtiyaçlar"})
        self.assertEqual(sorted(groups()), ["Temel İhtiyaçlar", "Yatırım"])
        self.assertEqual(change(name="Yok")[0], 404)
        # Grup kaldırılınca kullanılmamış kategoriler silinir, kullanılmış olan pasif kalır.
        self.json_request("POST", "/api/transactions", self.valid_transaction())
        status, body = change(name="Temel İhtiyaçlar", remove=True)
        self.assertEqual((status, body["deactivated"]), (200, 1), body)
        self.assertEqual([c["name"] for c in settings()["categories"] if c["active"] and c["group_name"] == "Temel İhtiyaçlar"], [])
        # Düzenli gelir türünün adı değişebilir; tamamı kaldırılamaz.
        salary = next(c for c in settings()["categories"] if c["is_regular"])
        self.assertEqual(self.json_request("PUT", f"/api/categories/{salary['id']}", {"name": "Maaş"})[0], 200)
        self.assertTrue(next(c for c in settings()["categories"] if c["name"] == "Maaş")["is_regular"])
        self.assertEqual(self.json_request("DELETE", f"/api/categories/{salary['id']}")[0], 409)
        self.assertEqual(self.json_request("PUT", f"/api/categories/{salary['id']}", {"is_regular": False})[0], 409)
        self.assertEqual(change(name="Gelir", remove=True)[0], 409)

    def test_personal_budget_is_shared_equally(self) -> None:
        settings = lambda: self.json_request("GET", "/api/settings")[1]
        month = date.today().isoformat()[:7]
        category = {c["name"]: c for c in settings()["categories"]}
        care, goal, kitchen = category["Kişisel Bakım"], category["Özel Hedefler"], category["Mutfak"]
        self.assertEqual((care["is_family"], goal["is_family"], kitchen["is_family"]), (False, False, True))
        people = settings()["members"]
        self.assertEqual(self.json_request("PUT", f"/api/members/{people[0]['id']}", {"monthly_income_minor": 6_000_000})[0], 200)
        for person in people[1:]:
            self.assertEqual(self.json_request("PUT", f"/api/members/{person['id']}", {"monthly_income_minor": 0})[0], 200)
        limits = settings()["limits"][month]
        self.assertEqual(limits[str(care["id"])], round(6_000_000 * care["rate_bp"] / 10000 / len(people)))
        self.assertEqual(limits[str(goal["id"])], round(6_000_000 * goal["rate_bp"] / 10000 / len(people)))
        self.assertNotIn(str(kitchen["id"]), limits)
        # Ek gelir de aynı oranla bölünür; maaş girilince beklenenin yerine geçer.
        self.json_request("POST", "/api/transactions", self.valid_transaction(
            transaction_date=date.today().isoformat(), transaction_type="income", category="Ek gelir", amount_minor=1_000_000))
        self.assertEqual(settings()["limits"][month][str(care["id"])], round(7_000_000 * care["rate_bp"] / 10000 / len(people)))
        # Aile harcamasına çevrilen kategoride kişi sınırı kalmaz; kişisel hedef hep kişiseldir.
        self.assertEqual(self.json_request("PUT", f"/api/categories/{care['id']}", {"is_family": True})[0], 200)
        self.assertEqual(self.json_request("PUT", f"/api/categories/{goal['id']}", {"is_family": True})[0], 200)
        self.assertEqual(set(settings()["limits"][month]) & {str(care["id"]), str(goal["id"])}, {str(goal["id"])})

    def test_personal_goal_is_spending_outside_the_carried_leftover(self) -> None:
        goal = next(c for c in self.json_request("GET", "/api/settings")[1]["categories"] if c["name"] == "Özel Hedefler")
        self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_date="2025-03-01", transaction_type="income", category="Düzenli gelir", amount_minor=1_000_000))
        before = self.json_request("GET", "/api/years/2025/close")[1]
        status, body = self.json_request("POST", "/api/transactions", self.valid_transaction(transaction_date="2025-03-02", category="Özel Hedefler", amount_minor=20_000))
        self.assertEqual(status, 201, body)
        after = self.json_request("GET", "/api/years/2025/close")[1]
        row = next(r for r in after["categories"] if r["category_id"] == goal["id"])
        self.assertEqual((row["spent_minor"], row["personal_goal"]), (20_000, True))
        self.assertEqual([after[k] for k in ("allocated_minor", "spent_minor", "leftover_minor", "remaining")],
                         [before[k] for k in ("allocated_minor", "spent_minor", "leftover_minor", "remaining")])

    def test_cash_asset_keeps_its_value(self) -> None:
        account = self.json_request("POST", "/api/accounts", {"name": "Aracı kurum", "kind": "yatirim", "track_balance": True, "opening_date": "2025-01-01", "opening_balance_minor": 500_000})[1]["id"]
        self.assertEqual(self.json_request("POST", "/api/assets", {"name": "Dolar", "asset_type": "nakit", "currency": "USD", "account_id": account})[0], 400)
        status, asset = self.json_request("POST", "/api/assets", {"name": "Nakit", "asset_type": "nakit", "account_id": account})
        self.assertEqual(status, 201, asset)
        trade = {"asset_id": asset["id"], "trade_type": "buy", "trade_date": "2025-02-01", "quantity_micro": 2_000_000_000, "price_minor": 555, "fee_minor": 99}
        self.assertEqual(self.json_request("POST", "/api/trades", trade)[0], 201)
        self.assertEqual(self.json_request("POST", "/api/prices", {"asset_id": asset["id"], "price_date": "2025-02-01", "price_minor": 100})[0], 400)
        self.assertEqual(self.json_request("PUT", f"/api/assets/{asset['id']}", {"asset_type": "hisse"})[0], 409)
        settings = self.json_request("GET", "/api/settings")[1]
        self.assertEqual(next(a for a in settings["accounts"] if a["id"] == account)["balance_minor"], 300_000)
        self.assertEqual(next(a for a in settings["assets"] if a["id"] == asset["id"])["asset_type"], "nakit")
        held = next(a for a in self.json_request("GET", "/api/portfolio")[1]["assets"] if a["asset_id"] == asset["id"])
        self.assertEqual((held["asset_type"], held["value_minor"], held["unrealized_minor"]), ("nakit", 200_000, 0))

    def test_plan_migration_keeps_old_records(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            old = sqlite3.connect(Path(folder) / "eski.sqlite3", isolation_level=None)
            db.apply_migrations(old, upto=25)
            old.execute("INSERT INTO members (id, name) VALUES (1, 'Ece')")
            old.execute("INSERT INTO accounts (id, name, kind, saving_category_id) SELECT 1, 'Hedef', 'birikim', id FROM categories WHERE behavior = 'personal_goal'")
            old.execute("INSERT INTO accounts (id, name, kind, saving_category_id) SELECT 2, 'Aracı', 'yatirim', id FROM categories WHERE behavior = 'investment_allocation'")
            old.execute("INSERT INTO transactions (title, transaction_date, amount_minor, transaction_type, member_name, account_name, category,"
                        " member_id, account_id, category_id, is_family) SELECT 'Mama', '2023-04-01', 100, 'expense', 'Ece', 'Hedef', name, 1, 1, id, 1 FROM categories WHERE name = 'Kedi'")
            db.apply_migrations(old)
            one = lambda sql: old.execute(sql).fetchone()[0]
            self.assertEqual([row[0] for row in old.execute("SELECT year FROM plan_years ORDER BY year")], [2023, date.today().year])
            self.assertEqual(one("SELECT c.name FROM transactions t JOIN categories c ON c.id = t.category_id"), "Evcil Hayvan")
            self.assertEqual([row[0] is None for row in old.execute("SELECT saving_category_id FROM accounts ORDER BY id")], [True, False])
            self.assertEqual(one("SELECT name FROM categories WHERE is_regular = 1"), "Düzenli gelir")
            old.close()

    def test_price_request_can_be_sent(self) -> None:
        # Gerçek http_read ile istek gider; başlıklarda gönderilemeyen bir harf olsa burada düşer.
        self.assertTrue(market.http_read(f"http://127.0.0.1:{self.port}/api/settings"))

    def test_price_check_does_not_save(self) -> None:
        original = market.http_read
        self.addCleanup(setattr, market, "http_read", original)
        epoch = int(source_now().timestamp())

        def reader(url, data=None, headers=None):
            if "ALTINS1.IS" in url:
                return json.dumps({"chart": {"result": [{"meta": {"currency": "TRY", "regularMarketPrice": 68.04,
                                                                  "regularMarketTime": epoch, "gmtoffset": 10800}}]}}).encode()
            raise OSError("ağ yok")
        market.http_read = reader
        check = lambda **kw: self.json_request("POST", "/api/prices/check", kw)
        status, found = check(price_source="yahoo", price_code="altins1.is", currency="TRY")
        self.assertEqual((status, found["price_code"], found["price_e10"]), (200, "ALTINS1.IS", 680_400_000_000), found)
        self.assertEqual(check(price_source="yahoo", price_code="YOK.IS", currency="TRY")[0], 502)
        self.assertEqual(check(price_source="yahoo", price_code="bo şluk", currency="TRY")[0], 400)
        self.assertEqual(check(price_source="elle", price_code="X", currency="TRY")[0], 400)
        self.assertEqual(self.json_request("GET", "/api/settings")[1]["assets"], [])
        status, _ = self.request("POST", "/api/prices/check", {"price_source": "yahoo", "price_code": "ALTINS1.IS"}, {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)

    def test_price_sources(self) -> None:
        original = market.http_read
        self.addCleanup(setattr, market, "http_read", original)
        market.PRICE_STATE.update(last_attempt=0.0, last_error=None, last_success=None, failed=[], all_failed=False)
        now = source_now()
        today = now.date().isoformat()
        calls = []
        responses = {}

        def reader(url, data=None, headers=None):
            calls.append((url, data))
            for key, value in responses.items():
                if key in url or (data and key.encode() in data):
                    if isinstance(value, Exception):
                        raise value
                    return value
            raise OSError("ağ yok")
        market.http_read = reader
        epoch = int(now.timestamp())
        yesterday = (now - timedelta(days=1)).date().isoformat()
        responses['"fonKodu": "AFT"'] = json.dumps({"resultList": [
            {"tarih": yesterday, "fonKodu": "AFT", "fiyat": 0.012001},
            {"tarih": today, "fonKodu": "AFT", "fiyat": 0.012345},
            {"tarih": "bozuk", "fonKodu": "AFT", "fiyat": 9.0}]}).encode()
        responses["THYAO.IS"] = json.dumps({"chart": {"result": [{"meta": {"currency": "TRY", "regularMarketPrice": 301.25,
                                                                           "regularMarketTime": epoch, "gmtoffset": 10800}}], "error": None}}).encode()
        responses["VUSA.L"] = json.dumps({"chart": {"result": [{"meta": {"currency": "GBp", "regularMarketPrice": 9000,
                                                                         "regularMarketTime": epoch, "gmtoffset": 0}}]}}).encode()
        responses["ids=bitcoin"] = json.dumps({"bitcoin": {"usd": 95000.5, "last_updated_at": epoch}}).encode()
        responses["ids=yok-coin"] = b"{}"
        responses["NOPE"] = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        make = lambda **kw: self.json_request("POST", "/api/assets", kw)
        status, fund = make(name="Altın fonu", asset_type="fon", price_source="tefas", price_code=" aft ")
        self.assertEqual(status, 201, fund)
        self.assertEqual(make(name="Dolar fonu", asset_type="fon", currency="USD", price_source="tefas", price_code="ABC")[0], 400)
        self.assertEqual(make(name="Kodsuz", asset_type="hisse", price_source="yahoo")[0], 400)
        self.assertEqual(make(name="Kötü", asset_type="kripto", price_source="binance", price_code="x")[0], 400)
        self.assertEqual(make(name="Kötü kod", asset_type="kripto", price_source="coingecko", price_code="bit coin")[0], 400)
        status, stock = make(name="THY", asset_type="hisse", price_source="yahoo", price_code="thyao.is")
        codes = lambda: {a["name"]: a["price_code"] for a in self.json_request("GET", "/api/settings")[1]["assets"]}
        self.assertEqual((status, codes()["THY"]), (201, "THYAO.IS"))
        status, coin = make(name="Bitcoin", asset_type="kripto", currency="USD", price_source="coingecko", price_code="Bitcoin")
        self.assertEqual((status, codes()["Bitcoin"]), (201, "bitcoin"))
        london = make(name="Londra ETF", asset_type="etf", currency="GBP", price_source="yahoo", price_code="VUSA.L")[1]
        missing = make(name="Yok coin", asset_type="kripto", currency="USD", price_source="coingecko", price_code="yok-coin")[1]
        nope = make(name="Yok hisse", asset_type="hisse", price_source="yahoo", price_code="NOPE")[1]
        offline = make(name="Ulaşılamayan", asset_type="hisse", price_source="yahoo", price_code="GARAN.IS")[1]
        make(name="Elle hisse", asset_type="hisse", price_source="elle", price_code="BOŞVER")[1]
        self.assertIsNone(codes()["Elle hisse"])
        trade = lambda asset, price: self.json_request("POST", "/api/trades", {
            "asset_id": asset, "trade_type": "buy", "trade_date": "2026-01-05", "quantity_micro": 1_000_000_000, "price_minor": price,
            **({"fx_rate_micro": 35_000_000} if asset == coin["id"] else {})})
        self.assertEqual(trade(fund["id"], 1)[0], 201)
        self.assertEqual(trade(stock["id"], 25000)[0], 201)
        self.assertEqual(self.json_request("POST", "/api/trades", {"asset_id": coin["id"], "trade_type": "buy", "trade_date": "2026-01-05",
                                                                  "quantity_micro": 10_000, "price_minor": 9_000_000, "fx_rate_micro": 35_000_000})[0], 201)
        self.assertEqual(self.json_request("POST", "/api/fx", {"currency": "USD", "rate_date": today, "rate_micro": 40_000_000})[0], 200)
        # Elle girilmiş aynı günün fiyatı korunur.
        self.assertEqual(self.json_request("POST", "/api/prices", {"asset_id": stock["id"], "price_date": today, "price_minor": 30000})[0], 200)
        status, body = self.json_request("POST", "/api/prices/fetch")
        self.assertEqual(status, 200, body)
        self.assertEqual({item["name"] for item in body["updated"]}, {"Altın fonu", "Bitcoin"})
        self.assertEqual(body["kept_manual"], ["THY"])
        errors = {item["name"]: item["error"] for item in body["failed"]}
        self.assertEqual(set(errors), {"Londra ETF", "Yok coin", "Yok hisse", "Ulaşılamayan"})
        self.assertIn("GBp", errors["Londra ETF"])
        self.assertIn("CoinGecko", errors["Yok coin"])
        self.assertIn("sembol yok", errors["Yok hisse"])
        self.assertIn("ulaşılamadı", errors["Ulaşılamayan"])
        self.assertFalse(any("Elle hisse" in url for url, _ in calls))
        sent = next(json.loads(data) for url, data in calls if data)
        self.assertEqual(sent, {"fonKodu": "AFT", "dil": "TR", "periyod": 1})
        portfolio = self.json_request("GET", "/api/portfolio")[1]
        rows = {row["name"]: row for row in portfolio["assets"]}
        # 1000 adet × 0,012345 TL = 12,35 TL (kuruşa yuvarlanmış fiyatla 12,00 olurdu).
        self.assertEqual((rows["Altın fonu"]["price_e10"], rows["Altın fonu"]["value_minor"], rows["Altın fonu"]["price_source"]), (123_450_000, 1235, "TEFAS"))
        self.assertEqual((rows["THY"]["price_e10"], rows["THY"]["price_source"]), (300 * 10 ** 10, "elle"))
        self.assertEqual(rows["Bitcoin"]["value_minor"], 3_800_020)  # 0,01 × 95.000,50 USD × 40 = 38.000,20 TL
        self.assertEqual(rows["Bitcoin"]["auto_source"], "coingecko")
        self.assertIn("4 varlığın fiyatı alınamadı", portfolio["prices_auto"]["last_error"])
        # Bir kısmı alındıysa kendiliğinden deneme 3 saat bekler; hiçbiri alınamadıysa 15 dakika.
        market.PRICE_STATE["last_attempt"] -= market.TCMB_RETRY_INTERVAL + 1
        self.assertEqual(self.json_request("POST", "/api/prices/fetch?auto=1")[1]["skipped"], "yakın zamanda denendi")
        market.PRICE_STATE.update(all_failed=True)
        self.assertNotIn("skipped", self.json_request("POST", "/api/prices/fetch?auto=1")[1])
        market.PRICE_STATE["last_attempt"] = 0.0
        self.assertEqual(self.json_request("PUT", "/api/household", {"auto_fx": False})[0], 200)
        self.assertEqual(self.json_request("POST", "/api/prices/fetch?auto=1")[1]["skipped"], "kapalı")
        # Bozuk, eski ya da aşırı değer kaydedilmez.
        for bad in (b"not json", b"[]", json.dumps({"bitcoin": {"usd": "NaN", "last_updated_at": epoch}}).encode(),
                    json.dumps({"bitcoin": {"usd": 1e30, "last_updated_at": epoch}}).encode(),
                    json.dumps({"bitcoin": {"usd": 5, "last_updated_at": epoch - 40 * 86400}}).encode()):
            responses["ids=bitcoin"] = bad
            body = self.json_request("POST", "/api/prices/fetch")[1]
            self.assertIn("Bitcoin", {item["name"] for item in body["failed"]}, bad)
        self.assertEqual({row["name"]: row for row in self.json_request("GET", "/api/portfolio")[1]["assets"]}["Bitcoin"]["price_e10"], 950_005_000_000_000)
        # Virgüllü fiyat yazısı da okunur; çok ucuz kripto 10 ondalıkla saklanır.
        responses.pop("ids=bitcoin")
        responses['"fonKodu": "AEA"'] = json.dumps({"resultList": [{"tarih": f"{now:%d.%m.%Y}", "fiyat": "0,034567"}]}).encode()
        responses["ids=pepe"] = json.dumps({"pepe": {"usd": 0.0000098765, "last_updated_at": epoch}}).encode()
        pension = make(name="Emeklilik fonu", asset_type="fon", price_source="tefas", price_code="AEA")[1]
        pepe = make(name="Pepe", asset_type="kripto", currency="USD", price_source="coingecko", price_code="pepe")[1]
        body = self.json_request("POST", "/api/prices/fetch")[1]
        self.assertEqual({item["name"] for item in body["updated"]}, {"Altın fonu", "Emeklilik fonu", "Pepe"})
        rows = {row["name"]: row for row in self.json_request("GET", "/api/portfolio")[1]["assets"]}
        self.assertEqual((rows["Emeklilik fonu"]["price_e10"], rows["Pepe"]["price_e10"]), (345_670_000, 98_765))
        # Kaynaklı varlık kalmayınca eski hata listesi temizlenir.
        for asset in (fund, stock, coin, london, missing, nope, offline, pension, pepe):
            self.json_request("PUT", f"/api/assets/{asset['id']}", {"price_source": "elle"})
        self.assertEqual(self.json_request("POST", "/api/prices/fetch")[1]["failed"], [])
        self.assertIsNone(self.json_request("GET", "/api/portfolio")[1]["prices_auto"]["last_error"])
        status, _ = self.request("POST", "/api/prices/fetch", None, {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)
        # Tek seferde tek alım: sürerken gelen elle istek 409 alır.
        market.PRICE_STATE["running"] = True
        try:
            self.assertEqual(self.json_request("POST", "/api/prices/fetch")[0], 409)
            self.assertEqual(self.json_request("POST", "/api/prices/fetch?auto=1")[1]["skipped"], "alım sürüyor")
        finally:
            market.PRICE_STATE["running"] = False

    def test_seed_adds_two_synthetic_members_and_refuses_to_duplicate(self) -> None:
        count = seed_fixture()
        self.assertEqual(count, 26)

        status, body = self.request("GET", "/api/transactions")
        rows = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), count)
        self.assertEqual({row["member_name"] for row in rows}, {"Elif", "Mert"})

        with self.assertRaises(RuntimeError):
            seed_fixture()

    def test_installment_purchase_is_split_by_month_and_managed_as_a_whole(self) -> None:
        card = self.json_request("POST", "/api/accounts", {"name": "Kart", "kind": "kredi_karti", "credit_limit_minor": 1_000_000})[1]
        payload = self.valid_transaction(transaction_date="2026-01-31", amount_minor=100_000, account_id=card["id"], installments=3)
        payload.pop("account_name")
        status, created = self.json_request("POST", "/api/transactions", payload)
        self.assertEqual(status, 201)

        def rows() -> list[tuple]:
            body = json.loads(self.request("GET", "/api/transactions")[1])
            return sorted((r["transaction_date"], r["amount_minor"], r["installment_no"], r["installment_count"]) for r in body)

        self.assertEqual(rows(), [("2026-01-31", 33_334, 1, 3), ("2026-02-28", 33_333, 2, 3), ("2026-03-31", 33_333, 3, 3)])
        # Tek taksit ayrı düzenlenemez; grup bütün olarak yeniden yazılır.
        second = created["ids"][1]
        self.assertEqual(self.request("PUT", f"/api/transactions/{second}", self.valid_transaction(account_id=card["id"]))[0], 400)
        payload.update(amount_minor=60_000, installments=2, transaction_date="2026-02-10")
        self.assertEqual(self.request("PUT", f"/api/transactions/{second}", payload)[0], 200)
        self.assertEqual(rows(), [("2026-02-10", 30_000, 1, 2), ("2026-03-10", 30_000, 2, 2)])
        # İade sınırı alışverişin toplamıdır; toplam, girilen iadenin altına düşürülemez.
        first = created["ids"][0]
        refund = self.valid_transaction(transaction_type="refund", transaction_date="2026-02-20", amount_minor=50_000,
                                        account_id=card["id"], refund_of=first)
        refund.pop("account_name")
        self.assertEqual(self.request("POST", "/api/transactions", {**refund, "refund_of": created["ids"][1]})[0], 400)
        self.assertEqual(self.request("POST", "/api/transactions", {**refund, "amount_minor": 60_001})[0], 400)
        self.assertEqual(self.request("POST", "/api/transactions", refund)[0], 201)
        payload.update(amount_minor=40_000)
        self.assertEqual(self.request("PUT", f"/api/transactions/{first}", payload)[0], 409)
        # Bir taksit silinince alışverişin tamamı silinir; iade bağımsız iade olarak kalır.
        self.assertEqual(self.request("DELETE", f"/api/transactions/{created['ids'][1]}")[0], 200)
        self.assertEqual([r[1] for r in rows()], [-50_000])

    def test_installments_need_a_credit_card_and_a_plain_expense(self) -> None:
        card = self.json_request("POST", "/api/accounts", {"name": "Kart", "kind": "kredi_karti"})[1]
        base = self.valid_transaction(account_id=card["id"], installments=3)
        base.pop("account_name")
        self.assertEqual(self.request("POST", "/api/transactions", self.valid_transaction(installments=3))[0], 400)
        for extra in ({"installments": 0}, {"installments": 37}, {"installments": "3"}, {"repeat": "monthly"},
                      {"transaction_type": "income", "category": "Düzenli gelir"}, {"amount_minor": 2}):
            self.assertEqual(self.request("POST", "/api/transactions", {**base, **extra})[0], 400, extra)
        self.assertEqual(self.request("GET", "/api/transactions")[1], b"[]")
        # Tek taksit sıradan harcamadır.
        self.assertEqual(self.request("POST", "/api/transactions", {**base, "installments": 1})[0], 201)
        self.assertIsNone(json.loads(self.request("GET", "/api/transactions")[1])[0]["installment_group"])

    def test_card_statement_period_payment_and_limit(self) -> None:
        status, card = self.json_request("POST", "/api/accounts", {
            "name": "Kart", "kind": "kredi_karti", "statement_day": 15, "payment_day": 25, "credit_limit_minor": 1_000_000,
            "track_balance": True, "opening_balance_minor": 0, "opening_date": "2026-01-01"})
        self.assertEqual(status, 201)
        bank = [a for a in self.json_request("GET", "/api/settings")[1]["accounts"] if a["name"] == "Banka hesabı"][0]

        def add(day: str, amount: int, **extra: object) -> None:
            payload = self.valid_transaction(transaction_date=day, amount_minor=amount, account_id=card["id"], **extra)
            payload.pop("account_name", None)
            self.assertEqual(self.request("POST", "/api/transactions", payload)[0], 201)

        add("2026-02-15", 30_000)   # kesim günündeki harcama o ekstreye girer
        add("2026-03-10", 100_000)
        add("2026-03-12", 10_000, transaction_type="refund")
        add("2026-03-16", 50_000)
        add("2026-04-20", 20_000)   # ileri tarihli harcama yalnız limitten düşer
        transfer = {"title": "Ekstre ödemesi", "transaction_date": "2026-03-18", "amount_minor": 40_000, "transaction_type": "transfer",
                    "member_name": "Elif", "account_id": bank["id"], "target_account_id": card["id"]}
        self.assertEqual(self.request("POST", "/api/transactions", transfer)[0], 201)

        with db.database() as connection:
            row = dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (card["id"],)).fetchone())
            result = balances.card_summary(connection, row, date(2026, 3, 20))
        self.assertEqual((result["statement_date"], result["due_date"]), ("2026-03-15", "2026-03-25"))
        self.assertEqual((result["statement_minor"], result["paid_minor"], result["remaining_minor"]), (120_000, 40_000, 80_000))
        self.assertEqual((result["period_start"], result["period_end"], result["period_due_date"]), ("2026-03-16", "2026-04-15", "2026-04-25"))
        self.assertEqual(result["period_spent_minor"], 50_000)
        self.assertEqual((result["used_minor"], result["available_minor"]), (150_000, 850_000))
        self.assertEqual([p["spent_minor"] for p in result["periods"]][-3:], [30_000, 90_000, 50_000])

    def test_card_cut_dates_clamp_to_month_end(self) -> None:
        cuts = balances.statement_cuts(None, date(2027, 2, 28))
        self.assertEqual([c.isoformat() for c in cuts[-3:]], ["2026-12-31", "2027-01-31", "2027-02-28"])
        self.assertEqual(balances.statement_cuts(31, date(2027, 3, 1))[-2].isoformat(), "2027-02-28")
        self.assertEqual(balances.due_after(date(2027, 1, 31), 31).isoformat(), "2027-02-28")
        self.assertEqual(balances.due_after(date(2027, 1, 5), 15).isoformat(), "2027-01-15")

    def test_card_fields_are_validated_and_cleared_for_other_accounts(self) -> None:
        self.assertEqual(self.json_request("POST", "/api/accounts", {"name": "K", "kind": "kredi_karti", "statement_day": 32})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/accounts", {"name": "K", "kind": "kredi_karti", "credit_limit_minor": -1})[0], 400)
        status, bank = self.json_request("POST", "/api/accounts", {"name": "B", "kind": "banka", "statement_day": 5, "credit_limit_minor": 100})
        self.assertEqual(status, 201)
        saved = [a for a in self.json_request("GET", "/api/settings")[1]["accounts"] if a["id"] == bank["id"]][0]
        self.assertEqual((saved["statement_day"], saved["credit_limit_minor"], "card" in saved), (None, None, False))

    def test_family_demo_is_consistent_and_only_fills_an_empty_database(self) -> None:
        # setUp'ın üye ve hesapları var; örnek aile boş veritabanı ister.
        with self.assertRaises(RuntimeError):
            seed_demo_data.seed_family_demo()
        config.DATABASE_PATH = config.DATA_DIR / "aile.sqlite3"
        count = seed_demo_data.seed_family_demo()
        self.assertGreater(count, 1500)

        # Örnek ailede Elif ve Mert yöneticidir; giriş yapmadan kayıt okunmaz.
        self.assertEqual(self.request("GET", "/api/settings")[0], 401)
        people = AdminAccountTests.call(self, "GET", "/api/session")[1]["members"]
        self.assertEqual([(m["name"], m["admin"]) for m in people], [("Elif", True), ("Mert", True), ("Deniz", False)])
        status, _, cookie = AdminAccountTests.call(self, "POST", "/api/session",
                                                   {"member_id": people[0]["id"], "pin": seed_demo_data.DEMO_ADMIN_PASSWORD})
        self.assertEqual(status, 200)
        read = lambda path: AdminAccountTests.call(self, "GET", path, cookie=cookie)[1]
        settings = read("/api/settings")
        self.assertTrue(settings["household"]["setup_completed"])
        self.assertEqual([member["name"] for member in settings["members"]], ["Elif", "Mert", "Deniz"])
        self.assertEqual([request["name"] for request in settings["join_requests"]], ["Nermin"])
        # Geçmiş yıllar kapalı, içinde bulunulan yıl açıktır.
        year = date.today().year
        self.assertEqual([read(f"/api/years/{y}/close")["closed"] for y in (year - 2, year - 1, year)], [True, True, False])
        balances = {account["name"]: account["balance_minor"] for account in settings["accounts"]}
        for account in settings["accounts"]:
            if account["kind"] != "kredi_karti":
                self.assertGreater(balances[account["name"]], 0, account["name"])
        rows = read("/api/transactions")
        today = date.today().isoformat()
        self.assertEqual(len(rows), count)
        # İleri tarihli kayıtlar yalnız henüz günü gelmemiş taksitlerdir.
        self.assertFalse([row for row in rows if row["transaction_date"] > today and not row["installment_group"]])
        self.assertTrue(settings["assets"] and settings["trades"] and settings["recurring"])

        with self.assertRaises(RuntimeError):
            seed_demo_data.seed_family_demo()

    def test_family_demo_stays_positive_when_built_after_new_year(self) -> None:
        for index, day in enumerate((date(2027, 1, 5), date(2027, 6, 15))):
            class Frozen(date):
                @classmethod
                def today(cls, frozen=day):
                    return frozen

            config.DATABASE_PATH = config.DATA_DIR / f"ileri-{index}.sqlite3"
            with mock.patch.object(clock, "today", lambda day=day: day), mock.patch.object(seed_demo_data, "date", Frozen):
                seed_demo_data.seed_family_demo()
                with db.database() as connection:
                    accounts = [dict(row) for row in connection.execute("SELECT * FROM accounts WHERE kind != 'kredi_karti'")]
                    for offset in range(-34, 1):
                        month_end = min(seed_demo_data.month_start(day, offset + 1) - timedelta(days=1), day)
                        for account in accounts:
                            balance = balances.account_balance(connection, account, month_end.isoformat())
                            self.assertGreaterEqual(balance, 0, f"{day} kurulumu: {account['name']} {month_end}")


class SavingsBoxTests(unittest.TestCase):
    """Birikim kutuları: hesabı kutuya bağlama, ay ay ayrılan tutar ve kalanı dağıtma."""
    setUp = TransactionApiTests.setUp
    tearDown = TransactionApiTests.tearDown
    request = TransactionApiTests.request
    json_request = TransactionApiTests.json_request

    def boxes(self) -> tuple[dict, dict]:
        """(kategori adı -> kimlik, hesap adı -> kimlik)"""
        with db.database() as connection:
            connection.execute("UPDATE accounts SET is_kasa = 1, track_balance = 1, opening_balance_minor = ?, opening_date = '2000-01-01' WHERE name = 'Ortak hesap'", (1_000_000,))
            for name in ("Acil birikim", "Aracı kurum"):
                connection.execute("INSERT INTO accounts (name, kind) VALUES (?, 'birikim')", (name,))
            categories = {row["name"]: row["id"] for row in connection.execute("SELECT id, name FROM categories")}
            accounts = {row["name"]: row["id"] for row in connection.execute("SELECT id, name FROM accounts")}
        return categories, accounts

    def settings(self) -> dict:
        return self.json_request("GET", "/api/settings")[1]

    def test_distribute_creates_transfers_links_accounts_and_counts_them(self) -> None:
        categories, accounts = self.boxes()
        health, invest = categories["Sağlık ve Acil Durum"], categories["Yatırım"]
        today = date.today().isoformat()
        payload = {"source_account_id": accounts["Ortak hesap"], "date": today, "items": [
            {"category_id": health, "account_id": accounts["Acil birikim"], "amount_minor": 300_000},
            {"category_id": invest, "account_id": accounts["Aracı kurum"], "amount_minor": 200_000}]}
        status, body = self.json_request("POST", "/api/kasa/distribute", payload)
        self.assertEqual(status, 201, body)
        self.assertEqual(len(body["ids"]), 2)
        settings = self.settings()
        linked = {a["name"]: a["saving_category_id"] for a in settings["accounts"]}
        self.assertEqual((linked["Acil birikim"], linked["Aracı kurum"], linked["Ortak hesap"]), (health, invest, None))
        self.assertEqual(settings["savings"][today[:7]], {str(health): 300_000, str(invest): 200_000})
        kasa = settings["kasa"][-1]
        self.assertEqual((kasa["saved"], kasa["moved_minor"]), ({str(health): 300_000, str(invest): 200_000}, 0))
        # Birikimden kasaya dönen para kutudan düşer, kimsenin katkısı sayılmaz.
        back = {"title": "Geri alındı", "transaction_date": today, "amount_minor": 100_000, "transaction_type": "transfer",
                "member_name": "Elif", "account_id": accounts["Acil birikim"], "target_account_id": accounts["Ortak hesap"]}
        self.assertEqual(self.json_request("POST", "/api/transactions", back)[0], 201)
        settings = self.settings()
        self.assertEqual(settings["savings"][today[:7]][str(health)], 200_000)
        self.assertEqual((settings["kasa"][-1]["from_savings_minor"], settings["kasa"][-1]["contributions"]), (100_000, {}))

    def test_investment_money_waits_until_it_becomes_an_asset(self) -> None:
        categories, accounts = self.boxes()
        invest, broker = categories["Yatırım"], accounts["Aracı kurum"]
        today, month = date.today().isoformat(), date.today().isoformat()[:7]
        with db.database() as connection:
            connection.execute("UPDATE accounts SET saving_category_id = ?, track_balance = 1, opening_date = ? WHERE id = ?", (invest, f"{month}-01", broker))
            connection.execute("UPDATE accounts SET owner_member_id = 1 WHERE name = 'Elif vadesiz'")
        # Kendi hesabından doğrudan yatırıma aktarma: üyenin katkısı ve yatırım kutusuna ayrılan sayılır.
        status, body = self.json_request("POST", "/api/transactions", {
            "title": "Yatırıma", "transaction_date": today, "amount_minor": 3_000_000, "transaction_type": "transfer",
            "member_name": "Elif", "account_name": "Elif vadesiz", "target_account_id": broker})
        self.assertEqual(status, 201, body)
        kasa = self.settings()["kasa"][-1]
        self.assertEqual((kasa["contributions"], kasa["saved"]), ({"1": 3_000_000}, {str(invest): 3_000_000}))
        flow = lambda: {k: v for k, v in self.settings()["investment_flow"][-1].items()}
        self.assertEqual(flow(), {"month": month, "allocated_minor": 3_000_000, "invested_minor": 0, "other_minor": 0, "waiting_minor": 3_000_000})
        asset = self.json_request("POST", "/api/assets", {"name": "Fon", "asset_type": "fon", "account_id": broker})[1]["id"]
        buy = {"asset_id": asset, "trade_type": "buy", "trade_date": today, "quantity_micro": 100_000_000, "price_minor": 10_000, "fee_minor": 0}
        self.assertEqual(self.json_request("POST", "/api/trades", buy)[0], 201)
        self.assertEqual(flow(), {"month": month, "allocated_minor": 3_000_000, "invested_minor": 1_000_000, "other_minor": 0, "waiting_minor": 2_000_000})

    def test_distribute_is_all_or_nothing_and_validates_targets(self) -> None:
        categories, accounts = self.boxes()
        health, invest = categories["Sağlık ve Acil Durum"], categories["Yatırım"]
        today = date.today().isoformat()
        good = {"category_id": health, "account_id": accounts["Acil birikim"], "amount_minor": 1_000}
        for bad in ({"category_id": invest, "account_id": accounts["Acil birikim"], "amount_minor": 1_000},
                    {"category_id": categories["Mutfak"], "account_id": accounts["Aracı kurum"], "amount_minor": 1_000},
                    {"category_id": invest, "account_id": accounts["Ortak hesap"], "amount_minor": 1_000},
                    {"category_id": invest, "account_id": accounts["Aracı kurum"], "amount_minor": 0}):
            status, body = self.json_request("POST", "/api/kasa/distribute", {
                "source_account_id": accounts["Ortak hesap"], "date": today, "items": [good, bad]})
            self.assertEqual(status, 400, (bad, body))
        self.assertEqual(self.json_request("POST", "/api/kasa/distribute", {
            "source_account_id": accounts["Acil birikim"], "date": today, "items": [good]})[0], 400)
        self.assertEqual(json.loads(self.request("GET", "/api/transactions")[1]), [])
        self.assertEqual({a["saving_category_id"] for a in self.settings()["accounts"]}, {None})

    def test_box_link_only_for_family_accounts_and_saving_categories(self) -> None:
        categories, accounts = self.boxes()
        health = categories["Sağlık ve Acil Durum"]
        path = f"/api/accounts/{accounts['Acil birikim']}"
        self.assertEqual(self.json_request("PUT", path, {"saving_category_id": categories["Mutfak"]})[0], 400)
        self.assertEqual(self.json_request("PUT", path, {"saving_category_id": health})[0], 200)
        link = lambda: next(a["saving_category_id"] for a in self.settings()["accounts"] if a["name"] == "Acil birikim")
        self.assertEqual(link(), health)
        # Hesap bir üyenin olunca kutudan çıkar.
        member = self.settings()["members"][0]["id"]
        self.assertEqual(self.json_request("PUT", path, {"owner_member_id": member})[0], 200)
        self.assertIsNone(link())
        self.assertEqual(self.json_request("PUT", path, {"owner_member_id": None, "saving_category_id": health})[0], 200)
        # Kişisel hedefin kutusu olmaz.
        self.assertEqual(self.json_request("PUT", path, {"saving_category_id": categories["Özel Hedefler"]})[0], 400)
        # Kategori artık birikim değilse bağ kalkar.
        self.assertEqual(self.json_request("PUT", f"/api/categories/{health}", {"behavior": "expense"})[0], 200)
        self.assertIsNone(link())


class AdminAccountTests(unittest.TestCase):
    """Eski kurulumdan kalan ayrı yönetici hesabı, katılma isteği, ilk girişte PIN, roller ve üye yetkisi."""
    tearDown = TransactionApiTests.tearDown

    def setUp(self) -> None:
        PrivacyTests.setUp(self)
        with db.database() as connection:
            connection.execute("INSERT INTO admin_account (id, name, password_hash) VALUES (1, 'Yönetici', ?)",
                               (access.hash_password("gizli123"),))
        status, body, self.admin = self.call("POST", "/api/session", {"member_id": 0, "password": "gizli123"})
        self.assertEqual(status, 200, body)

    def test_separate_admin_sees_everything_and_is_not_a_member(self) -> None:
        member = self.call("POST", "/api/session", {"member_id": 1, "new_pin": "1111"})[2]
        self.assertEqual(self.add(member, title="Kuaför", amount_minor=50_000, category_id=self.personal, member_id=1, account_id=2)[0], 201)
        settings = self.call("GET", "/api/settings", cookie=self.admin)[1]
        self.assertEqual((settings["viewer_id"], settings["is_admin"], settings["admin"]), (0, True, {"name": "Yönetici"}))
        self.assertNotIn("Yönetici", [m["name"] for m in settings["members"]])
        self.assertEqual([t["title"] for t in self.call("GET", "/api/transactions", cookie=self.admin)[1]], ["Kuaför"])
        other = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2]
        self.assertNotIn("Kuaför", [t["title"] for t in self.call("GET", "/api/transactions", cookie=other)[1]])
        # Yönetici hesabı varken en küçük kimlikli üye yönetici sayılmaz.
        self.assertEqual(self.call("GET", "/api/export", cookie=member)[0], 403)
        for path in ("/api/unreadable-files", "/api/backups/aile-butcesi-20260101-010101-elle.sqlite3"):
            self.assertEqual(self.call("DELETE", path, cookie=member)[0], 403)
            self.assertEqual(self.call("DELETE", path)[0], 401)
        self.assertEqual(self.call("GET", "/api/export", cookie=self.admin)[0], 200)

    def test_nobody_adds_a_card_for_a_member_who_signs_in(self) -> None:
        card = {"name": "Mert kartı", "kind": "kredi_karti", "owner_member_id": 2}
        # Mert henüz giriş yapmadı: yönetici onun adına tanımlayabilir (ilk kurulum, çocuk).
        status, created, _ = self.call("POST", "/api/accounts", card, self.admin)
        self.assertEqual(status, 201, created)
        mert = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2]
        self.assertEqual(self.call("POST", "/api/accounts", {**card, "name": "İkinci kart"}, self.admin)[0], 403)
        self.assertEqual(self.call("PUT", f"/api/accounts/{created['id']}", {"name": "Başka ad"}, self.admin)[0], 403)
        # Ortak bir hesabı onun üstüne yazmak da aynı şeydir.
        self.assertEqual(self.call("PUT", "/api/accounts/3", {"owner_member_id": 2}, self.admin)[0], 403)
        self.assertEqual(self.call("PUT", f"/api/accounts/{created['id']}", {"name": "Benim kartım"}, mert)[0], 200)

    def test_login_is_required_and_admin_is_created_once(self) -> None:
        self.assertEqual(self.call("GET", "/api/settings")[0], 401)
        self.assertEqual(self.call("POST", "/api/admin", {"password": "baska123"})[0], 403)
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 0, "password": "yanlis1"})[0], 401)
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 0, "password": "gizli123"})[0], 200)
        # PIN'i olmayan üye ilk girişte PIN belirler; sonra PIN'i sorulur.
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 2})[0], 409)
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 2, "new_pin": "12"})[0], 400)
        mert = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2]
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 2, "new_pin": "9999"})[0], 401)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": None, "current_pin": "2222"}, mert)[0], 400)

    def test_join_request_needs_admin_approval(self) -> None:
        self.assertEqual(self.call("POST", "/api/join", {"name": "Burak", "pin": "3333"})[0], 201)
        self.assertEqual(self.call("POST", "/api/join", {"name": "BURAK", "pin": "3333"})[0], 409)
        self.assertEqual(self.call("POST", "/api/join", {"name": "Elif", "pin": "3333"})[0], 409)
        self.assertNotIn("Burak", [m["name"] for m in self.call("GET", "/api/session")[1]["members"]])
        request = self.call("GET", "/api/settings", cookie=self.admin)[1]["join_requests"][0]
        member = self.call("POST", "/api/session", {"member_id": 1, "new_pin": "1111"})[2]
        self.assertEqual(self.call("GET", "/api/settings", cookie=member)[1]["join_requests"], [])
        self.assertEqual(self.call("POST", f"/api/join/{request['id']}", cookie=member)[0], 403)
        status, body = self.call("POST", f"/api/join/{request['id']}", cookie=self.admin)[:2]
        self.assertEqual(status, 201, body)
        self.assertEqual(self.call("POST", "/api/session", {"member_id": body["id"], "pin": "3333"})[0], 200)

    def role(self, **permissions: bool) -> int:
        body = {"name": "Deneme rolü " + "-".join(permissions), "see_budget": False, "see_kasa": False,
                "see_investments": False, "manage_settings": False, **permissions}
        status, created = self.call("POST", "/api/roles", body, self.admin)[:2]
        self.assertEqual(status, 201, created)
        return created["id"]

    def family_records(self) -> str:
        """Elif paylaşıyor; aile harcaması, kasaya katkı, kasadan harcama, aile hedefi ve aile yatırımı."""
        self.assertEqual(self.call("PUT", "/api/members/1", {"monthly_income_minor": 5_000_000}, self.admin)[0], 200)
        # Bu senaryoda katkı gerçek, bakiyesi izlenen nakitten karşılanır.
        with db.database() as connection:
            connection.execute("UPDATE accounts SET opening_balance_minor = ? WHERE id = 2", (10_000_000,))
        elif_cookie = self.call("POST", "/api/session", {"member_id": 1, "new_pin": "1111"})[2]
        self.assertEqual(self.call("PUT", "/api/me", {"sharing": True}, elif_cookie)[0], 200)
        own = {"member_id": 1, "account_id": 2}
        self.assertEqual(self.add(elif_cookie, title="Pazar", category_id=self.kitchen, **own)[0], 201)
        self.assertEqual(self.add(elif_cookie, title="Kuaför", category_id=self.personal, **own)[0], 201)
        self.assertEqual(self.add(elif_cookie, title="Katkı", transaction_type="transfer", category_id=None,
                                  target_account_id=3, **own)[0], 201)
        self.assertEqual(self.add(self.admin, title="Kasadan pazar", category_id=self.kitchen, member_id=1, account_id=3)[0], 201)
        self.assertEqual(self.call("POST", "/api/goals", {"name": "Aile tatili", "target_minor": 100_000}, self.admin)[0], 201)
        self.assertEqual(self.call("POST", "/api/assets", {"name": "Aile altını", "asset_type": "altin", "currency": "TRY"},
                                   self.admin)[0], 201)
        return elif_cookie

    def view(self, role_id: int) -> tuple[str, dict, list[str]]:
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": role_id}, self.admin)[0], 200)
        mert = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2] \
            or self.call("POST", "/api/session", {"member_id": 2, "pin": "2222"})[2]
        settings = self.call("GET", "/api/settings", cookie=mert)[1]
        titles = sorted(t["title"] for t in self.call("GET", "/api/transactions", cookie=mert)[1])
        return mert, settings, titles

    def test_limited_role_sees_only_own_records(self) -> None:
        self.family_records()
        mert, settings, titles = self.view(3)
        self.assertEqual(titles, [])  # paylaşan üyenin satırları da, gizli toplamlar da verilmez
        self.assertEqual(settings["permissions"], {"budget": False, "kasa": False, "investments": False})
        self.assertFalse(settings["can_manage"])
        other = settings["members"][0]
        self.assertEqual((other["monthly_income_minor"], other["income_hidden"]), (0, True))
        self.assertEqual({row["member_id"] for row in settings["member_incomes"]} - {2}, set())
        self.assertEqual({c["rate_bp"] for c in settings["categories"]}, {0})
        for key in ("kasa", "savings", "scenarios", "goals", "assets", "hidden_daily", "plan_rates", "year_rates"):
            self.assertFalse(settings[key], key)
        self.assertEqual({a.get("private") for a in settings["accounts"] if a["id"] in (2, 3)}, {True})
        year = date.today().year
        for path in (f"/api/reports/{year}", f"/api/reports/{year}.csv", f"/api/years/{year}/close"):
            self.assertEqual(self.call("GET", path, cookie=mert)[0], 403, path)
        self.assertEqual(self.call("GET", "/api/portfolio", cookie=mert)[1]["assets"], [])
        # Kendi harcamasını (ortak paradan da) yazar ve görür.
        self.assertEqual(self.add(mert, title="Simit", category_id=self.kitchen, member_id=2, account_id=3)[0], 201)
        self.assertEqual([t["title"] for t in self.call("GET", "/api/transactions", cookie=mert)[1]], ["Simit"])

    def test_each_permission_opens_its_own_area(self) -> None:
        self.family_records()
        _, settings, titles = self.view(self.role(see_kasa=True))
        self.assertEqual(titles, ["Kasadan pazar", "Katkı"])
        self.assertTrue(settings["kasa"])
        self.assertEqual([g["name"] for g in settings["goals"]], ["Aile tatili"])
        self.assertNotIn("private", settings["accounts"][2])
        self.assertEqual((settings["assets"], settings["scenarios"], settings["members"][0]["income_hidden"]), ([], [], True))

        mert, settings, titles = self.view(self.role(see_budget=True))
        self.assertEqual(titles, ["Kasadan pazar", "Kuaför", "Pazar"])  # kasaya aktarma kasayı görene açık
        self.assertEqual((settings["kasa"], settings["goals"], settings["assets"]), ([], [], []))
        self.assertTrue(settings["accounts"][2]["private"])
        self.assertEqual(settings["members"][0]["monthly_income_minor"], 5_000_000)
        self.assertEqual(self.call("GET", f"/api/reports/{date.today().year}", cookie=mert)[0], 200)

        _, settings, titles = self.view(self.role(see_investments=True))
        self.assertEqual((titles, [a["name"] for a in settings["assets"]], settings["kasa"]), ([], ["Aile altını"], []))

        _, settings, titles = self.view(2)
        self.assertEqual(titles, ["Kasadan pazar", "Katkı", "Kuaför", "Pazar"])
        self.assertTrue(settings["kasa"] and settings["goals"] and settings["assets"])

    def test_price_fetch_names_only_visible_assets(self) -> None:
        for name, owner in (("Aile fonu", None), ("Elif fonu", 1), ("Mert fonu", 2)):
            body = {"name": name, "asset_type": "fon", "currency": "TRY", "owner_member_id": owner,
                    "price_source": "tefas", "price_code": "ZZZ"}
            self.assertEqual(self.call("POST", "/api/assets", body, self.admin)[0], 201)
        market.PRICE_STATE.update(last_attempt=0.0, last_error=None, last_success=None, failed=[], all_failed=False)
        self.addCleanup(market.PRICE_STATE.update, last_attempt=0.0, last_error=None, failed=[], all_failed=False)
        self.addCleanup(setattr, market, "http_read", market.http_read)

        def unreachable(*_args: object, **_kwargs: object) -> bytes:
            raise OSError("ağ yok")

        market.http_read = unreachable

        def names(body: dict) -> list[str]:
            return sorted(item["name"] for item in body["failed"])

        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 3}, self.admin)[0], 200)
        mert = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2]
        status, fetched = self.call("POST", "/api/prices/fetch", cookie=mert)[:2]
        self.assertEqual((status, names(fetched), fetched["kept_manual"]), (200, ["Mert fonu"], []))
        self.assertNotIn("Elif", fetched["last_error"])
        status_info = self.call("GET", "/api/portfolio", cookie=mert)[1]["prices_auto"]
        self.assertEqual(names(status_info), ["Mert fonu"])
        self.assertNotIn("Aile", status_info["last_error"])
        everything = self.call("GET", "/api/portfolio", cookie=self.admin)[1]["prices_auto"]
        self.assertEqual(names(everything), ["Aile fonu", "Elif fonu", "Mert fonu"])

    def test_roles_are_managed_by_admin_only(self) -> None:
        elif_cookie = self.call("POST", "/api/session", {"member_id": 1, "new_pin": "1111"})[2]
        body = {"name": "Misafir", "see_budget": True, "see_kasa": False, "see_investments": False, "manage_settings": False}
        self.assertEqual(self.call("POST", "/api/roles", body, elif_cookie)[0], 403)  # tam yetkili üye de rol açamaz
        self.assertEqual(self.call("PUT", "/api/roles/1", {"name": "Başka"}, elif_cookie)[0], 403)
        self.assertEqual(self.call("POST", "/api/roles", {**body, "manage_settings": True}, self.admin)[0], 400)
        self.assertEqual(self.call("POST", "/api/roles", {**body, "see_kasa": "evet"}, self.admin)[0], 400)
        created = self.call("POST", "/api/roles", body, self.admin)[1]["id"]
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 99}, self.admin)[0], 400)
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": created}, self.admin)[0], 200)
        self.assertEqual(self.call("DELETE", f"/api/roles/{created}", cookie=self.admin)[0], 409)  # kullanılıyor
        self.assertEqual(self.call("DELETE", "/api/roles/1", cookie=self.admin)[0], 409)
        self.assertEqual(self.call("DELETE", "/api/roles/2", cookie=self.admin)[0], 409)
        self.assertEqual(self.call("DELETE", "/api/roles/3", cookie=self.admin)[0], 200)
        roles = self.call("GET", "/api/settings", cookie=self.admin)[1]["roles"]
        self.assertEqual([(r["name"], r["see_budget"], r["manage_settings"], r["used"]) for r in roles],
                         [("Yönetici", True, True, False), ("Tam yetkili", True, True, True), ("Üye", True, False, False),
                          ("Misafir", True, False, True)])

    def test_approval_gives_the_chosen_role(self) -> None:
        for name in ("Burak", "Ada"):
            self.assertEqual(self.call("POST", "/api/join", {"name": name, "pin": "3333"})[0], 201)
        first, second = self.call("GET", "/api/settings", cookie=self.admin)[1]["join_requests"]
        self.assertEqual(self.call("POST", f"/api/join/{first['id']}", cookie=self.admin)[0], 201)
        self.assertEqual(self.call("POST", f"/api/join/{second['id']}", {"role_id": 99}, self.admin)[0], 400)
        with db.database() as connection:
            admin_role = access.admin_role_id(connection)
        self.assertEqual(self.call("POST", f"/api/join/{second['id']}", {"role_id": admin_role}, self.admin)[0], 400)
        self.assertEqual(self.call("POST", f"/api/join/{second['id']}", {"role_id": 3}, self.admin)[0], 201)
        members = self.call("GET", "/api/settings", cookie=self.admin)[1]["members"]
        self.assertEqual({m["name"]: m["role_id"] for m in members if m["name"] in ("Burak", "Ada")}, {"Burak": 2, "Ada": 3})

    def test_migration_to_roles_keeps_who_could_change_settings(self) -> None:
        path = config.DATA_DIR / "eski-yetki.sqlite3"
        with closing(sqlite3.connect(path, isolation_level=None)) as old:
            db.apply_migrations(old, upto=23)
            old.execute("INSERT INTO members (name, can_manage) VALUES ('Yetkili', 1), ('Yetkisiz', 0)")
            db.apply_migrations(old)
            self.assertEqual(old.execute("SELECT name, role_id FROM members ORDER BY id").fetchall(),
                             [("Yetkili", 1), ("Yetkisiz", 2)])

    def test_member_without_manage_permission_keeps_family_settings_closed(self) -> None:
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 2}, self.admin)[0], 200)
        mert = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2]
        category = {"name": "Deneme", "group_name": "İstekler", "behavior": "expense", "rate_bp": 0}
        self.assertEqual(self.call("POST", "/api/categories", category, mert)[0], 403)
        self.assertEqual(self.call("POST", "/api/accounts", {"name": "Ortak 2", "kind": "ortak"}, mert)[0], 403)
        self.assertEqual(self.call("POST", "/api/accounts", {"name": "Mert cüzdan", "kind": "nakit", "owner_member_id": 2}, mert)[0], 201)
        self.assertEqual(self.call("POST", "/api/goals", {"name": "Aile tatili", "target_minor": 100_000}, mert)[0], 403)
        self.assertEqual(self.call("POST", "/api/goals", {"name": "Bisiklet", "member_id": 2, "target_minor": 100_000}, mert)[0], 201)
        self.assertEqual(self.call("PUT", "/api/household", {"name": "Başka"}, mert)[0], 403)
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 1}, mert)[0], 403)
        # Günlük kayıt her üyeye açıktır: aile kasasından harcama.
        self.assertEqual(self.add(mert, category_id=self.kitchen, member_id=2, account_id=3)[0], 201)

    def test_member_without_manage_permission_changes_only_own_records(self) -> None:
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 2}, self.admin)[0], 200)
        wallet = self.call("POST", "/api/accounts", {"name": "Mert cüzdan", "kind": "nakit", "owner_member_id": 2, "track_balance": True, "opening_date": "2000-01-01", "opening_balance_minor": 100_000}, self.admin)[1]["id"]
        rent = self.add(self.admin, title="Ev kirası", category_id=self.kitchen, member_id=1, account_id=3)[1]["id"]
        mert = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2]
        change = TransactionApiTests.valid_transaction(category_id=self.kitchen, member_id=2, account_id=3)
        for key in ("category", "account_name", "member_name"):
            change.pop(key, None)
        # Ailenin kaydını silemez, değiştiremez, kendi üstüne alamaz.
        self.assertEqual(self.call("DELETE", f"/api/transactions/{rent}", cookie=mert)[0], 403)
        self.assertEqual(self.call("PUT", f"/api/transactions/{rent}", change, mert)[0], 403)
        # Başkasının adına yazamaz; kasadan para aktaramaz, kasaya tekrar kuralı ya da gelir yazamaz.
        self.assertEqual(self.add(mert, category_id=self.kitchen, member_id=1, account_id=wallet)[0], 403)
        self.assertEqual(self.add(mert, transaction_type="transfer", category_id=None, member_id=2,
                                  account_id=3, target_account_id=wallet)[0], 403)
        self.assertEqual(self.add(mert, category_id=self.kitchen, member_id=2, account_id=3, repeat="monthly")[0], 403)
        self.assertEqual(self.add(mert, transaction_type="refund", category_id=self.kitchen, member_id=2, account_id=3)[0], 403)
        with db.database() as connection:
            reserve = connection.execute("SELECT id FROM categories WHERE behavior = 'reserve'").fetchone()[0]
        box = self.call("POST", "/api/accounts", {"name": "Acil kutusu", "kind": "birikim", "saving_category_id": reserve}, self.admin)[1]["id"]
        self.assertEqual(self.add(mert, category_id=self.kitchen, member_id=2, account_id=box)[0], 403)
        # Kendi cüzdanındaki kaydı ekler, kasaya katkı yapar, kaydını siler.
        own = self.add(mert, category_id=self.kitchen, member_id=2, account_id=wallet)[1]["id"]
        self.assertEqual(self.add(mert, transaction_type="transfer", category_id=None, member_id=2,
                                  account_id=wallet, target_account_id=3)[0], 201)
        self.assertEqual(self.call("DELETE", f"/api/transactions/{own}", cookie=mert)[0], 200)
        # Ortak kasadan kendi adına yaptığı harcamayı düzeltir, iade alır ve siler.
        status, spent = self.add(mert, title="Ekmek", amount_minor=5_000, category_id=self.kitchen, member_id=2, account_id=3)
        self.assertEqual(status, 201, spent)
        path = f"/api/transactions/{spent['id']}"
        self.assertEqual(self.call("PUT", path, {**change, "amount_minor": 6_000}, mert)[0], 200)
        refund = {**change, "transaction_type": "refund", "refund_of": spent["id"], "amount_minor": 1_000}
        status, returned, _ = self.call("POST", "/api/transactions", refund, mert)
        self.assertEqual(status, 201, returned)
        self.assertEqual(self.call("DELETE", f"/api/transactions/{returned['id']}", cookie=mert)[0], 200)
        # Harcamayı başka bir şeye çeviremez: transfer, gelir, başkasının adı, birikim kutusu, kişi alanı boş bir transfer.
        moves = ({"transaction_type": "transfer", "category_id": None, "target_account_id": wallet},
                 {"transaction_type": "income"}, {"member_id": 1}, {"account_id": box})
        for move in moves:
            self.assertIn(self.call("PUT", path, {**change, **move}, mert)[0], (400, 403), move)
        partial = {key: value for key, value in change.items() if key not in ("account_id", "member_id")}
        partial.update(transaction_type="transfer", category_id=None, target_account_id=wallet)
        self.assertIn(self.call("PUT", path, partial, mert)[0], (400, 403))
        self.assertEqual(self.call("DELETE", path, cookie=mert)[0], 200)
        # Başkasının adına yazılı ortak harcamaya yine dokunamaz.
        self.assertEqual(self.call("DELETE", f"/api/transactions/{rent}", cookie=mert)[0], 403)
        # Kur, gelir ve üyelik durumu da kapalıdır.
        rate = {"currency": "USD", "rate_date": "2026-01-02", "rate_micro": 40_000_000}
        self.assertEqual(self.call("POST", "/api/fx", rate, mert)[0], 403)
        self.assertEqual(self.call("POST", "/api/fx", rate, self.admin)[0], 200)
        self.assertEqual(self.call("PUT", "/api/members/2", {"monthly_income_minor": 100}, mert)[0], 403)
        self.assertEqual(self.call("PUT", "/api/members/2", {"incomes": {"2026": [100] * 12}}, mert)[0], 403)
        self.assertEqual(self.call("PUT", "/api/members/2", {"name": "Mert", "active": False}, mert)[0], 403)
        self.assertEqual(self.call("PUT", "/api/members/2", {"name": "Mert", "active": True}, mert)[0], 200)

    def test_manual_price_follows_asset_ownership(self) -> None:
        asset = {"name": "Örnek fon", "asset_type": "fon", "currency": "TRY", "owner_member_id": 1, "price_source": "elle"}
        asset_id = self.call("POST", "/api/assets", asset, self.admin)[1]["id"]
        price = {"asset_id": asset_id, "price_date": "2026-01-02", "price_minor": 1000}
        mert = self.call("POST", "/api/session", {"member_id": 2, "new_pin": "2222"})[2]
        owner = self.call("POST", "/api/session", {"member_id": 1, "new_pin": "1111"})[2]
        self.assertEqual(self.call("POST", "/api/prices", price, mert)[0], 400)  # olmayan varlıkla aynı yanıt
        self.assertEqual(self.call("POST", "/api/prices", price, owner)[0], 200)

    def test_admin_survives_restore_of_backup_without_it(self) -> None:
        data = self.call("GET", "/api/export", cookie=self.admin)[1]
        data["tables"]["admin_account"] = []
        self.assertEqual(self.call("POST", "/api/restore", data, self.admin)[0], 200)
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 0, "password": "gizli123"})[0], 200)


class PrivacyTests(unittest.TestCase):
    """Giriş, paylaşım tercihi ve başkasının kayıtlarını görememe."""
    tearDown = TransactionApiTests.tearDown

    def setUp(self) -> None:
        TransactionApiTests.setUp(self)
        access.SESSIONS.clear()
        with db.database() as connection:
            connection.execute("UPDATE accounts SET owner_member_id = 1, track_balance = 1, opening_date = '2000-01-01' WHERE name = 'Elif vadesiz'")
            connection.execute("UPDATE accounts SET is_kasa = 1 WHERE name = 'Ortak hesap'")
            self.personal = connection.execute("SELECT id FROM categories WHERE name = 'Kişisel Bakım'").fetchone()[0]
            self.kitchen = connection.execute("SELECT id FROM categories WHERE name = 'Mutfak'").fetchone()[0]
        self.elif_cookie = self.login(1)
        self.mert_cookie = self.login(2)

    def call(self, method: str, path: str, payload: object | None = None, cookie: str | None = None):
        if path == "/api/session" and isinstance(payload, dict) and "new_pin" in payload and "code" not in payload:
            # Yöneticinin ilk giriş kodunu verdiği varsayılır; kodun kendisi LoginCodeTests'te denenir.
            with db.database() as connection:
                if connection.execute("SELECT 1 FROM members WHERE id = ? AND pin_hash IS NULL", (payload["member_id"],)).fetchone():
                    payload = {**payload, "code": access.new_login_code(connection, payload["member_id"])}
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if cookie:
            headers["Cookie"] = cookie
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        data = response.read()
        issued = (response.getheader("Set-Cookie") or "").split(";")[0]
        connection.close()
        return response.status, json.loads(data) if data.startswith((b"{", b"[")) else data, issued

    def login(self, member_id: int, pin: str | None = None) -> str:
        status, body, cookie = self.call("POST", "/api/session", {"member_id": member_id, "pin": pin})
        self.assertEqual(status, 200, body)
        return cookie

    def add(self, cookie: str | None, **fields: object) -> tuple[int, dict]:
        payload = TransactionApiTests.valid_transaction(**fields)
        for key in ("category", "account_name", "member_name"):
            payload.pop(key, None)
        return self.call("POST", "/api/transactions", payload, cookie)[:2]

    def test_personal_lines_are_hidden_but_totals_remain(self) -> None:
        own = {"member_id": 1, "account_id": 2, "transaction_date": date.today().isoformat()}
        self.assertEqual(self.add(self.elif_cookie, title="Kuaför", amount_minor=50_000, category_id=self.personal, **own)[0], 201)
        self.assertEqual(self.add(self.elif_cookie, title="Cilt bakımı", amount_minor=20_000, category_id=self.personal, **own)[0], 201)
        self.assertEqual(self.add(self.elif_cookie, title="Pazar", amount_minor=30_000, category_id=self.kitchen, **own)[0], 201)
        mine = self.call("GET", "/api/transactions", cookie=self.elif_cookie)[1]
        self.assertEqual(sorted(t["title"] for t in mine), ["Cilt bakımı", "Kuaför", "Pazar"])
        rows = self.call("GET", "/api/transactions", cookie=self.mert_cookie)[1]
        self.assertEqual(sorted(t["title"] for t in rows), ["Ayrıntısı gizli harcamalar", "Pazar"])
        hidden = next(t for t in rows if t.get("private"))
        self.assertEqual((hidden["amount_minor"], hidden["category_id"], hidden["member_id"], hidden["account_id"]),
                         (70_000, self.personal, 1, None))
        settings = self.call("GET", "/api/settings", cookie=self.mert_cookie)[1]
        # Grafiğe giden günlük tutarlar gerçek günleri göstermez: ayın geçen günlerine eşit dağıtılır.
        self.assertEqual(sum(day["amount_minor"] for day in settings["hidden_daily"]), 70_000)
        self.assertEqual(len(settings["hidden_daily"]), date.today().day)
        account = next(a for a in settings["accounts"] if a["id"] == 2)
        self.assertEqual((account["name"], account["kind"]), ("Elif, gizli hesap 1", None))
        self.assertEqual(next(t for t in rows if t["title"] == "Pazar")["account_name"], "Elif, gizli hesap 1")
        self.assertTrue(account["private"])
        self.assertIsNone(account["balance_minor"])
        top = self.call("GET", f"/api/reports/{date.today().year}", cookie=self.mert_cookie)[1]["top_expenses"]
        self.assertNotIn("Kuaför", [t["title"] for t in top])

    def test_sharing_is_one_switch(self) -> None:
        self.add(self.elif_cookie, title="Kuaför", amount_minor=50_000, category_id=self.personal, member_id=1, account_id=2)
        self.assertEqual(self.call("POST", "/api/goals", {"name": "Tatil", "member_id": 1, "target_minor": 100_000}, self.elif_cookie)[0], 201)

        def seen():
            rows = self.call("GET", "/api/transactions", cookie=self.mert_cookie)[1]
            settings = self.call("GET", "/api/settings", cookie=self.mert_cookie)[1]
            account = next(a for a in settings["accounts"] if a["id"] == 2)
            return [t["title"] for t in rows], account["balance_minor"], [g["name"] for g in settings["goals"]]

        closed = (["Ayrıntısı gizli harcamalar"], None, [])
        self.assertEqual(seen(), closed)
        self.assertEqual(self.call("PUT", "/api/me", {"sharing": True}, self.elif_cookie)[0], 200)
        self.assertEqual(seen(), (["Kuaför"], -50_000, ["Tatil"]))
        self.assertEqual(self.call("PUT", "/api/me", {"sharing": False}, self.elif_cookie)[0], 200)
        self.assertEqual(seen(), closed)
        self.assertEqual(self.call("PUT", "/api/me", {"sharing": "all"}, self.elif_cookie)[0], 400)

    def test_personal_investment_is_only_for_owner_and_admin(self) -> None:
        with db.database() as connection:
            connection.execute("INSERT INTO accounts (id, name, kind, owner_member_id, track_balance, opening_date) VALUES (50, 'Elif yatırım', 'yatirim', 1, 1, '2000-01-01')")
            connection.execute("INSERT INTO assets (id, name, asset_type, owner_member_id, account_id) VALUES (60, 'Altın', 'altin', 1, 50)")
        move = {"title": "Yatırıma", "transaction_date": date.today().isoformat(), "amount_minor": 70_000, "transaction_type": "transfer",
                "member_id": 1, "account_id": 2, "target_account_id": 50}
        self.assertEqual(self.call("POST", "/api/transactions", move, self.elif_cookie)[0], 201)
        self.assertEqual(self.call("POST", "/api/goals", {"name": "Ev", "member_id": 1, "target_minor": 1, "account_id": 50}, self.elif_cookie)[0], 201)
        self.assertEqual(self.call("PUT", "/api/me", {"sharing": True}, self.elif_cookie)[0], 200)

        def seen(cookie):
            settings = self.call("GET", "/api/settings", cookie=cookie)[1]
            rows = self.call("GET", "/api/transactions", cookie=cookie)[1]
            account = next((a for a in settings["accounts"] if a["id"] == 50), {})
            worth = self.call("GET", "/api/net-worth", cookie=cookie)[1]
            self.assertEqual([sum(p["savings_minor"] for p in worth[scope][-1:]) for scope in ("all", "own")], [account.get("balance_minor") or 0] * 2)
            return ([a["name"] for a in settings["assets"]], account.get("balance_minor"), [g["name"] for g in settings["goals"]],
                    "Yatırıma" in [t["title"] for t in rows])

        # Paylaşım açık olsa da yatırım hesabı, varlığı, ona yapılan aktarma ve bağlı hedef kapalı kalır.
        self.assertEqual(seen(self.mert_cookie), ([], None, [], False))
        self.assertEqual(seen(self.elif_cookie), (["Altın"], 70_000, ["Ev"], True))

    def test_others_records_cannot_be_changed(self) -> None:
        status, created = self.add(self.elif_cookie, title="Kuaför", category_id=self.personal, member_id=1, account_id=2)
        self.assertEqual(status, 201, created)
        payload = {"title": "x", "transaction_date": date.today().isoformat(), "amount_minor": 1, "transaction_type": "expense",
                   "member_id": 2, "account_id": 1, "category_id": self.personal}
        self.assertEqual(self.call("PUT", f"/api/transactions/{created['id']}", payload, self.mert_cookie)[0], 404)
        self.assertEqual(self.call("DELETE", f"/api/transactions/{created['id']}", cookie=self.mert_cookie)[0], 404)
        self.assertEqual(self.add(self.mert_cookie, category_id=self.personal, member_id=2, account_id=2)[0], 403)
        self.assertEqual(self.call("PUT", "/api/accounts/2", {"owner_member_id": 2}, self.mert_cookie)[0], 403)
        goal = {"name": "Tatil", "member_id": 1, "target_minor": 100_000}
        self.assertEqual(self.call("POST", "/api/goals", goal, self.mert_cookie)[0], 403)
        self.assertEqual(self.call("POST", "/api/goals", goal, self.elif_cookie)[0], 201)
        self.assertEqual(self.call("GET", "/api/settings", cookie=self.mert_cookie)[1]["goals"], [])
        self.assertEqual(self.call("PUT", "/api/members/1", {"name": "Başka"}, self.mert_cookie)[0], 403)

    def test_pin_locks_data_and_admin_can_reset(self) -> None:
        self.assertEqual(self.call("GET", "/api/settings")[0], 200)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "12a4"}, self.mert_cookie)[0], 400)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "4821"}, self.mert_cookie)[0], 200)
        self.assertEqual(self.call("GET", "/api/settings")[0], 401)
        self.assertEqual(self.call("GET", "/api/transactions")[0], 401)
        self.assertEqual(self.call("GET", "/api/export")[0], 401)
        self.assertEqual(self.call("DELETE", "/api/members/2")[0], 401)
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 2})[0], 401)
        mert = self.login(2, "4821")
        member = next(m for m in self.call("GET", "/api/settings", cookie=mert)[1]["members"] if m["id"] == 2)
        self.assertTrue(member["has_pin"])
        self.assertNotIn("pin_hash", member)
        self.assertEqual(self.call("GET", "/api/export", cookie=mert)[0], 403)
        self.assertEqual(self.call("POST", "/api/backups", cookie=mert)[0], 403)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": None, "current_pin": "0000"}, mert)[0], 401)
        for _ in range(4):
            self.assertEqual(self.call("POST", "/api/session", {"member_id": 2, "pin": "0000"})[0], 401)
        self.assertEqual(self.call("POST", "/api/session", {"member_id": 2, "pin": "4821"})[0], 429)
        self.assertEqual(self.call("DELETE", "/api/members/2/pin", cookie=mert)[0], 403)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "1357"}, self.elif_cookie)[0], 200)
        self.assertEqual(self.call("DELETE", "/api/members/2/pin", cookie=self.elif_cookie)[0], 200)
        # Sıfırlanan üyenin açık oturumu kapanır; yöneticinin PIN'i olduğu için veri kilitli kalır.
        self.assertEqual(self.call("GET", "/api/settings", cookie=mert)[0], 401)
        self.assertEqual(self.call("GET", "/api/settings", cookie=self.login(2))[0], 200)

    def test_admin_without_pin_cannot_open_others_data(self) -> None:
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "4821"}, self.mert_cookie)[0], 200)
        # Yönetici (Elif) PIN'siz: hesabına herkes girebildiği için tüm veriye ve PIN'lere dokunamaz.
        self.assertEqual(self.call("GET", "/api/export", cookie=self.elif_cookie)[0], 403)
        self.assertEqual(self.call("DELETE", "/api/members/2/pin", cookie=self.elif_cookie)[0], 403)
        self.assertEqual(self.call("GET", "/api/backups", cookie=self.elif_cookie)[0], 200)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "1357"}, self.elif_cookie)[0], 200)
        self.assertEqual(self.call("GET", "/api/export", cookie=self.elif_cookie)[0], 200)

    def test_shared_account_cannot_be_claimed_to_reveal_lines(self) -> None:
        with db.database() as connection:
            connection.execute("INSERT INTO accounts (name, kind) VALUES ('Nakit', 'nakit')")
            cash = connection.execute("SELECT id FROM accounts WHERE name = 'Nakit'").fetchone()[0]
        self.assertEqual(self.add(self.mert_cookie, title="Harçlık", category_id=self.personal, member_id=2, account_id=cash)[0], 201)
        self.assertEqual(self.call("PUT", f"/api/accounts/{cash}", {"owner_member_id": 1}, self.elif_cookie)[0], 403)
        self.assertEqual(self.call("PUT", f"/api/accounts/{cash}", {"is_kasa": True}, self.elif_cookie)[0], 403)
        self.assertEqual(self.call("PUT", f"/api/accounts/{cash}", {"name": "Cüzdan"}, self.elif_cookie)[0], 200)

    def test_split_with_hidden_part_cannot_be_changed(self) -> None:
        payload = {"title": "Alışveriş", "transaction_date": date.today().isoformat(), "transaction_type": "expense",
                   "member_id": 2, "account_id": 3,
                   "splits": [{"category_id": self.kitchen, "amount_minor": 100}, {"category_id": self.personal, "amount_minor": 200}]}
        status, created = self.call("POST", "/api/transactions", payload, self.mert_cookie)[:2]
        self.assertEqual(status, 201, created)
        with db.database() as connection:
            connection.execute("UPDATE transactions SET account_id = NULL, is_family = CASE WHEN category_id = ? THEN 1 ELSE 0 END",
                               (self.kitchen,))
        self.assertEqual(self.call("DELETE", f"/api/transactions/{created['ids'][0]}", cookie=self.elif_cookie)[0], 403)
        self.assertEqual(self.call("DELETE", f"/api/transactions/{created['ids'][0]}", cookie=self.mert_cookie)[0], 200)

    def test_category_decides_whether_spending_is_the_familys(self) -> None:
        self.add(self.elif_cookie, title="Pazar", amount_minor=30_000, category_id=self.kitchen, member_id=1, account_id=2,
                 transaction_date=date.today().isoformat())
        self.add(self.elif_cookie, title="Hediye", amount_minor=10_000, category_id=self.personal, member_id=1, account_id=2, is_family=True)
        self.add(self.elif_cookie, title="Kasadan", amount_minor=5_000, category_id=self.personal, member_id=1, account_id=3, is_family=False)
        family = {t["title"]: t["is_family"] for t in self.call("GET", "/api/transactions", cookie=self.elif_cookie)[1]}
        # Gönderilen işaret dikkate alınmaz: kategori kişiselse harcama kişiseldir, kasadan ödenen ailenindir.
        self.assertEqual(family, {"Pazar": 1, "Hediye": 0, "Kasadan": 1})
        month = self.call("GET", "/api/settings", cookie=self.mert_cookie)[1]["kasa"][-1]
        self.assertEqual(month["family_paid"], {"1": 30_000})
        # Kategori sonradan aileye çevrilse de düzeltilen eski satır gizli kalır.
        gift = next(t for t in self.call("GET", "/api/transactions", cookie=self.elif_cookie)[1] if t["title"] == "Hediye")
        with db.database() as connection:
            connection.execute("UPDATE categories SET is_family = 1 WHERE id = ?", (self.personal,))
        self.assertEqual(self.call("PUT", f"/api/transactions/{gift['id']}", {**gift, "amount_minor": 11_000}, self.elif_cookie)[0], 200)
        again = next(t for t in self.call("GET", "/api/transactions", cookie=self.elif_cookie)[1] if t["id"] == gift["id"])
        self.assertEqual((again["amount_minor"], again["is_family"]), (11_000, 0))


AdminAccountTests.call = PrivacyTests.call
AdminAccountTests.login = PrivacyTests.login
AdminAccountTests.add = PrivacyTests.add


class MemberAdminTests(unittest.TestCase):
    """Yönetici bir aile üyesidir; iki yönetici olabilir, biri hep kalır."""
    setUp = TransactionApiTests.setUp
    tearDown = TransactionApiTests.tearDown
    call = lambda self, *args, **kwargs: PrivacyTests.call(self, *args, **kwargs)

    def first_admin(self, name: str = "Elif") -> str:
        access.SESSIONS.clear()
        status, body, cookie = self.call("POST", "/api/admin", {"name": name, "password": "gizli123"})
        self.assertEqual(status, 201, body)
        return cookie

    def settings(self, cookie: str) -> dict:
        status, body = self.call("GET", "/api/settings", cookie=cookie)[:2]
        self.assertEqual(status, 200, body)
        return body

    def admin_role(self, cookie: str) -> int:
        return next(role["id"] for role in self.settings(cookie)["roles"] if role["is_admin"])

    def login(self, member_id: int, **secret: str) -> tuple[int, dict, str]:
        return self.call("POST", "/api/session", {"member_id": member_id, **secret})

    def test_first_admin_is_the_family_member_of_that_name(self) -> None:
        access.SESSIONS.clear()
        before = self.call("GET", "/api/session")[1]
        self.assertEqual((before["has_admin"], before["can_create_admin"], before["locked"]), (False, True, False))
        self.assertEqual(self.call("POST", "/api/admin", {"name": "Elif", "password": "1234"})[0], 400)
        cookie = self.first_admin("elif")
        settings = self.settings(cookie)
        self.assertEqual((settings["viewer_id"], settings["is_admin"], settings["sees_all"], settings["admin"]), (1, True, True, None))
        self.assertEqual([m["name"] for m in settings["members"]], ["Elif", "Mert"])  # yeni kişi açılmadı
        after = self.call("GET", "/api/session")[1]
        self.assertEqual((after["has_admin"], after["can_create_admin"], after["locked"]), (True, False, True))
        self.assertEqual([m["admin"] for m in after["members"]], [True, False])
        self.assertEqual(self.call("POST", "/api/admin", {"name": "Mert", "password": "baska123"})[0], 403)
        self.assertEqual(self.login(1, pin="yanlis1")[1]["error"], "Şifre yanlış")
        self.assertEqual(self.login(1, pin="gizli123")[0], 200)
        self.assertEqual(self.call("GET", "/api/export", cookie=cookie)[0], 200)

    def test_first_admin_with_a_new_name_becomes_a_member(self) -> None:
        cookie = self.first_admin("Aylin")
        settings = self.settings(cookie)
        self.assertEqual([m["name"] for m in settings["members"]], ["Elif", "Mert", "Aylin"])
        self.assertEqual(settings["viewer_id"], settings["members"][2]["id"])

    def test_two_admins_see_everything_and_one_always_stays(self) -> None:
        elif_cookie = self.first_admin()
        role = self.admin_role(elif_cookie)
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": role}, elif_cookie)[0], 400)  # şifre gerekir
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": role, "new_password": "1234"}, elif_cookie)[0], 400)
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": role, "new_password": "ikinci123"}, elif_cookie)[0], 200)
        status, _, mert = self.login(2, pin="ikinci123")
        self.assertEqual(status, 200)
        own = TransactionApiTests.valid_transaction(title="Elif'in harcaması")
        for key in ("category", "account_name", "member_name"):
            own.pop(key)
        with db.database() as connection:
            personal = connection.execute("SELECT id FROM categories WHERE name = 'Kişisel Bakım'").fetchone()[0]
        own.update(category_id=personal, member_id=1, account_id=2)
        self.assertEqual(self.call("POST", "/api/transactions", own, elif_cookie)[0], 201)
        # Elif paylaşmıyor; ikinci yönetici yine görür.
        self.assertEqual([t["title"] for t in self.call("GET", "/api/transactions", cookie=mert)[1]], ["Elif'in harcaması"])
        # Yönetici şifresi sıfırlanmaz; kendi şifresi en az 6 karakterdir.
        self.assertEqual(self.call("DELETE", "/api/members/2/pin", cookie=elif_cookie)[0], 403)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "1234", "current_pin": "ikinci123"}, mert)[0], 400)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": None, "current_pin": "ikinci123"}, mert)[0], 400)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "kendi-sifrem", "current_pin": "ikinci123"}, mert)[0], 200)
        self.assertEqual(self.call("PUT", "/api/members/2", {"new_password": "kendim123"}, mert)[0], 400)
        # Öteki yönetici yenisini verebilir; o üyenin açık oturumu kapanır.
        self.assertEqual(self.call("PUT", "/api/members/2", {"new_password": "unutulan1"}, elif_cookie)[0], 200)
        self.assertEqual(self.call("GET", "/api/settings", cookie=mert)[0], 401)
        # Yöneticilikten alınan üye artık yalnız kendi rolünün izinleriyle girer.
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 2}, elif_cookie)[0], 200)
        mert = self.login(2, pin="unutulan1")[2]
        person = self.call("GET", "/api/session")[1]["members"][1]
        self.assertEqual((person["admin"], person["password"]), (False, True))  # giriş alanı şifre olarak açılır
        self.assertEqual(self.call("GET", "/api/export", cookie=mert)[0], 403)
        self.assertEqual(self.call("GET", "/api/transactions", cookie=mert)[1][0]["title"], "Ayrıntısı gizli harcamalar")
        # Tek yönetici rolünü bırakamaz, kendini pasifleştiremez, silinemez.
        for change in ({"role_id": 2}, {"active": False}):
            self.assertEqual(self.call("PUT", "/api/members/1", change, elif_cookie)[0], 409, change)
        self.assertEqual(self.call("DELETE", "/api/members/1", cookie=elif_cookie)[0], 409)
        # İkinci yönetici varken bırakabilir.
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": role, "new_password": "ikinci123"}, elif_cookie)[0], 200)
        self.assertEqual(self.call("PUT", "/api/members/1", {"role_id": 2}, elif_cookie)[0], 200)
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 2}, elif_cookie)[0], 403)

    def test_only_an_admin_grants_the_admin_role(self) -> None:
        access.SESSIONS.clear()
        with db.database() as connection:
            role = access.admin_role_id(connection)
        # Yöneticisi olmayan kurulumda rol yalnız kurulum ekranından verilir.
        self.assertEqual(self.call("PUT", "/api/members/1", {"role_id": role, "new_password": "gizli123"})[0], 403)
        admin = self.first_admin()
        self.assertEqual(self.call("PUT", "/api/members/2", {"role_id": 1}, admin)[0], 200)
        mert = self.login(2, new_pin="2222")[2]
        for change in ({"role_id": role, "new_password": "mert-sifre"}, {"new_password": "mert-sifre"}):
            self.assertIn(self.call("PUT", "/api/members/2", change, mert)[0], (400, 403), change)
        self.assertEqual(self.call("POST", "/api/members", {"name": "Ece", "role_id": role}, admin)[0], 400)
        status, created = self.call("POST", "/api/members", {"name": "Ece", "role_id": role, "new_password": "ece-sifre"}, admin)[:2]
        self.assertEqual(status, 201, created)
        self.assertEqual(self.login(created["id"], pin="ece-sifre")[0], 200)
        self.assertEqual(self.call("PUT", f"/api/roles/{role}", {"name": "Patron"}, admin)[0], 409)
        self.assertEqual(self.call("DELETE", f"/api/roles/{role}", cookie=admin)[0], 409)
        self.assertEqual(self.call("POST", "/api/join", {"name": "Burak", "pin": "3333"})[0], 201)
        request = self.settings(admin)["join_requests"][0]["id"]
        self.assertEqual(self.call("POST", f"/api/join/{request}", {"role_id": role}, admin)[0], 400)

    def test_added_member_starts_as_uye(self) -> None:
        admin = self.first_admin()
        status, created = self.call("POST", "/api/members", {"name": "Ece"}, admin)[:2]
        self.assertEqual(status, 201, created)
        settings = self.settings(admin)
        role = next(m["role_id"] for m in settings["members"] if m["name"] == "Ece")
        self.assertEqual(next(r["name"] for r in settings["roles"] if r["id"] == role), "Üye")

    def test_separate_account_is_removed_only_after_a_member_admin(self) -> None:
        access.SESSIONS.clear()
        with db.database() as connection:
            connection.execute("INSERT INTO admin_account (id, name, password_hash) VALUES (1, 'Yönetici', ?)",
                               (access.hash_password("gizli123"),))
        account = self.login(0, password="gizli123")[2]
        self.assertEqual(self.call("DELETE", "/api/admin", cookie=account)[0], 409)
        role = self.admin_role(account)
        self.assertEqual(self.call("PUT", "/api/members/1", {"role_id": role, "new_password": "elif-sifre"}, account)[0], 200)
        elif_cookie = self.login(1, pin="elif-sifre")[2]
        mert = self.login(2, new_pin="2222")[2]
        self.assertEqual(self.call("DELETE", "/api/admin", cookie=mert)[0], 403)
        self.assertEqual(self.call("DELETE", "/api/admin", cookie=elif_cookie)[0], 200)
        self.assertEqual(self.call("GET", "/api/settings", cookie=account)[0], 401)
        self.assertEqual(self.login(0, password="gizli123")[0], 400)
        self.assertIsNone(self.settings(elif_cookie)["admin"])

    def test_reset_clears_the_admin_password_and_asks_for_a_new_one(self) -> None:
        self.first_admin()
        with mock.patch("builtins.print"):
            server.reset_admin()
        access.SESSIONS.clear()
        info = self.call("GET", "/api/session")[1]
        self.assertEqual((info["locked"], info["has_admin"], info["members"][0]["has_pin"]), (True, True, False))
        self.assertEqual(self.call("GET", "/api/settings")[0], 401)
        self.assertEqual(self.login(1)[0], 409)
        self.assertEqual(self.login(1, new_pin="1234")[0], 400)
        self.assertEqual(self.login(1, new_pin="yeni-sifre")[0], 200)

    def test_restoring_a_file_without_admins_keeps_the_current_admin(self) -> None:
        cookie = self.first_admin()
        data = self.call("GET", "/api/export", cookie=cookie)[1]
        for member in data["tables"]["members"]:
            member.update(role_id=2, pin_hash=None)
        self.assertEqual(self.call("POST", "/api/restore", data, cookie)[0], 200)
        self.assertEqual(self.login(1, pin="gizli123")[0], 200)
        # Aynı adlı üye yoksa yönetici ayrı hesap olarak kalır; kilit açık kalmaz.
        cookie = self.login(1, pin="gizli123")[2]
        data["tables"]["members"][0]["name"] = "Başka Kişi"
        self.assertEqual(self.call("POST", "/api/restore", data, cookie)[0], 200)
        self.assertEqual(self.login(0, password="gizli123")[0], 200)


class SettingsAndDemoTests(unittest.TestCase):
    """Ayarlar ekranı: sayfa gizleme, oturum süresi, ilk giriş kodu ve ayrı veritabanındaki demo."""
    setUp = TransactionApiTests.setUp
    tearDown = TransactionApiTests.tearDown
    call = lambda self, *args, **kwargs: PrivacyTests.call(self, *args, **kwargs)
    first_admin = MemberAdminTests.first_admin
    settings = MemberAdminTests.settings
    login = MemberAdminTests.login

    def test_first_login_needs_the_code_from_the_admin(self) -> None:
        admin = self.first_admin()
        self.assertEqual([m["needs_code"] for m in self.call("GET", "/api/session")[1]["members"]], [False, True])
        self.assertEqual(self.login(2, new_pin="2222", code=None)[0], 403)
        self.assertEqual(self.call("POST", "/api/members/1/code", cookie=admin)[0], 409)  # girişi var
        status, body = self.call("POST", "/api/members/2/code", cookie=admin)[:2]
        self.assertEqual(status, 201)
        self.assertRegex(body["code"], r"^[0-9]{6}$")
        wrong = "000000" if body["code"] != "000000" else "111111"
        self.assertEqual(self.login(2, new_pin="2222", code=wrong)[0], 401)
        mert = self.login(2, new_pin="2222", code=body["code"])
        self.assertEqual(mert[0], 200)
        self.assertEqual(self.call("POST", "/api/members/1/code", cookie=mert[2])[0], 403)
        self.assertNotIn("login_code_hash", self.settings(admin)["members"][1])

    def test_sessions_expire_when_unused(self) -> None:
        admin = self.first_admin()
        self.assertEqual(self.call("PUT", "/api/household", {"session_minutes": 7}, admin)[0], 400)
        self.assertEqual(self.call("PUT", "/api/household", {"session_minutes": 15}, admin)[0], 200)
        start = access.time.monotonic()
        with mock.patch.object(access.time, "monotonic", return_value=start + 10 * 60):
            self.assertEqual(self.call("GET", "/api/settings", cookie=admin)[0], 200)
        with mock.patch.object(access.time, "monotonic", return_value=start + 24 * 60):
            self.assertEqual(self.call("GET", "/api/settings", cookie=admin)[0], 200)  # kullanıldıkça uzar
        with mock.patch.object(access.time, "monotonic", return_value=start + 40 * 60):
            self.assertEqual(self.call("GET", "/api/settings", cookie=admin)[0], 401)

    def test_independent_page_changes_preserve_other_tabs(self) -> None:
        admin = self.first_admin()

        def change(page, visible):
            payload = {"page_visibility": {"page": page, "visible": visible}}
            status, result, _ = self.call("PUT", "/api/household", payload, admin)
            return status, result.get("hidden_pages")

        self.assertEqual(change("reports", False), (200, ["reports"]))
        self.assertEqual(change("cards", False), (200, ["cards", "reports"]))
        self.assertEqual(change("cards", False), (200, ["cards", "reports"]))
        self.assertEqual(change("members", False)[0], 400)
        self.assertEqual(change("cards", "false")[0], 400)
        self.assertEqual(change("cards", True), (200, ["reports"]))

    def test_only_the_admin_hides_pages(self) -> None:
        admin = self.first_admin()
        status, body = self.call("PUT", "/api/household", {"hidden_pages": ["scenarios", "goals"]}, admin)[:2]
        self.assertEqual((status, body["hidden_pages"]), (200, ["goals", "scenarios"]))
        self.assertEqual(self.call("PUT", "/api/household", {"hidden_pages": ["members"]}, admin)[0], 400)
        with db.database() as connection:
            connection.execute("UPDATE members SET role_id = 1 WHERE id = 2")
        mert = self.login(2, new_pin="2222")[2]
        self.assertEqual(self.call("PUT", "/api/household", {"auto_fx": False}, mert)[0], 200)
        self.assertEqual(self.call("PUT", "/api/household", {"hidden_pages": []}, mert)[0], 403)
        change = {"page_visibility": {"page": "reports", "visible": False}}
        self.assertEqual(self.call("PUT", "/api/household", change, mert)[0], 403)

    def test_demo_lives_in_its_own_database(self) -> None:
        admin = self.first_admin()
        self.assertEqual(self.call("POST", "/api/transactions", {**TransactionApiTests.valid_transaction()}, admin)[0], 201)
        before = config.DATABASE_PATH.read_bytes()
        self.assertEqual(self.call("DELETE", "/api/demo", cookie=admin)[0], 409)
        mert = self.login(2, new_pin="2222")[2]
        self.assertEqual(self.call("POST", "/api/demo", cookie=mert)[0], 403)
        before = config.DATABASE_PATH.read_bytes()
        status, _, demo = self.call("POST", "/api/demo", cookie=self.login(1, pin="gizli123")[2])
        self.assertEqual(status, 201)
        settings = self.settings(demo)
        self.assertEqual((settings["demo"], settings["household"]["name"]), (True, "Yılmaz Ailesi"))
        # Bilinen demo şifresi geçmez; örnek üyelere yöneticinin kendi şifresiyle girilir.
        self.assertEqual(self.login(1, pin="aile1234")[0], 401)
        self.assertEqual(self.login(3, pin="gizli123")[0], 200)
        for method, path in (("GET", "/api/export"), ("POST", "/api/backups"), ("POST", "/api/restore")):
            self.assertEqual(self.call(method, path, {} if method == "POST" else None, demo)[0], 409, path)
        db.daily_backup()
        with closing(sqlite3.connect(db.backup_files()[0])) as copy:
            self.assertEqual(copy.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 1)  # gerçek kaydın yedeği
        self.assertEqual(config.DATABASE_PATH.read_bytes(), before)
        self.assertEqual(self.call("DELETE", "/api/demo", cookie=demo)[0], 200)
        self.assertEqual(self.call("GET", "/api/settings", cookie=demo)[0], 401)
        self.assertFalse(db.demo_path().exists())
        self.assertEqual(len(self.call("GET", "/api/transactions", cookie=self.login(1, pin="gizli123")[2])[1]), 1)

    def test_page_opened_on_other_records_cannot_read_or_write(self) -> None:
        def page(method: str, path: str, records: str, cookie: str, payload: object | None = None):
            status, body = TransactionApiTests.request(self, method, path, payload, {"Cookie": cookie, "X-Records": records})
            return status, json.loads(body)

        admin = self.first_admin()
        saved = TransactionApiTests.valid_transaction()
        self.assertEqual(self.call("POST", "/api/transactions", saved, admin)[0], 201)
        records = lambda: self.call("GET", "/api/session")[1]["records"]
        family = records()
        self.assertEqual(page("GET", "/api/settings", family, admin)[0], 200)
        demo = self.call("POST", "/api/demo", cookie=admin)[2]
        sample = records()
        self.assertNotEqual(sample, family)
        before = self.call("GET", "/api/transactions", cookie=demo)[1]
        for method, path, payload in (("GET", "/api/settings", None), ("POST", "/api/transactions", saved), ("PUT", "/api/transactions/1", saved),
                                      ("DELETE", "/api/transactions/1", None), ("PUT", "/api/household", {"name": "Karışan"}), ("DELETE", "/api/demo", None)):
            status, body = page(method, path, family, demo, payload)
            self.assertEqual((status, body.get("records")), (409, True), (method, path))
        self.assertEqual(self.call("GET", "/api/transactions", cookie=demo)[1], before)
        self.assertEqual(page("GET", "/api/settings", sample, demo)[0], 200)
        self.assertEqual(page("GET", "/api/session", family, demo)[0], 200)  # sayfa yeni kimliği buradan öğrenir
        self.assertEqual(page("DELETE", "/api/demo", sample, demo)[0], 200)
        self.assertEqual(page("POST", "/api/transactions", sample, demo, saved)[0], 401)  # çıkmış oturum önce giriş ister
        admin = self.login(1, pin="gizli123")[2]
        self.assertEqual(records(), family)
        self.assertEqual(page("POST", "/api/transactions", sample, admin, saved)[0], 409)
        export = self.call("GET", "/api/export", cookie=admin)[1]
        self.assertEqual(page("POST", "/api/restore", family, admin, export)[0], 200)
        admin = self.login(1, pin="gizli123")[2]
        self.assertNotIn(records(), (family, sample))
        self.assertEqual(page("PUT", "/api/transactions/1", family, admin, saved)[0], 409)
        self.assertEqual(page("POST", "/api/transactions", records(), admin, saved)[0], 201)
        self.assertEqual(len(self.call("GET", "/api/transactions", cookie=admin)[1]), 2)

    def test_old_page_does_not_delete_a_changed_definition(self) -> None:
        admin = self.first_admin()
        for path, body in (("accounts", {"name": "Yeni hesap", "kind": "nakit"}), ("goals", {"name": "Tatil", "target_minor": 100000})):
            status, created, _ = self.call("POST", f"/api/{path}", body, admin)
            self.assertEqual(status, 201, created)
            address = f"/api/{path}/{created['id']}"
            self.assertEqual(self.call("PUT", address, {**body, "name": "Yeni ad", "version": 1}, admin)[0], 200)
            self.assertEqual(self.call("DELETE", address, {"version": 1}, admin)[0], 409)
            self.assertEqual(self.call("DELETE", address, {"version": "2"}, admin)[0], 400)
            self.assertEqual(self.call("DELETE", address, {"version": 2}, admin)[0], 200)

    def test_export_has_no_login_hashes_and_restore_keeps_logins(self) -> None:
        admin = self.first_admin()
        self.assertEqual(self.login(2, new_pin="2222")[0], 200)
        data = self.call("GET", "/api/export", cookie=admin)[1]
        self.assertNotIn("pbkdf2", json.dumps(data))
        self.assertEqual(self.call("POST", "/api/restore", data, admin)[0], 200)
        self.assertEqual(self.login(1, pin="gizli123")[0], 200)
        self.assertEqual(self.login(2, pin="2222")[0], 200)

    def test_security_headers(self) -> None:
        for path in ("/", "/api/session"):
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request("GET", path)
            response = connection.getresponse()
            response.read()
            connection.close()
            self.assertIn("frame-ancestors 'self'", response.getheader("Content-Security-Policy"))
            self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")


@unittest.skipIf(vault.sqlcipher is None, "app/requirements.txt kurulu değil")
class EncryptionTests(unittest.TestCase):
    """Ayarlar'daki şifreleme: açma, kilit, şifre değişikliği, yedek ve kapatma."""
    call = lambda self, *args, **kwargs: PrivacyTests.call(self, *args, **kwargs)
    first_admin = MemberAdminTests.first_admin
    settings = MemberAdminTests.settings
    login = MemberAdminTests.login

    def setUp(self) -> None:
        costs = mock.patch.dict(vault.KDF, iterations=1, lanes=1, memory_cost=64)
        costs.start()
        self.addCleanup(costs.stop)
        self.addCleanup(vault.set_key, None)
        TransactionApiTests.setUp(self)

    tearDown = TransactionApiTests.tearDown

    def turn_on(self) -> tuple[str, str]:
        """Bir kayıt girer, şifrelemeyi açar; (oturum, kurtarma anahtarı) döner."""
        admin = self.first_admin()
        self.assertEqual(self.call("POST", "/api/transactions", TransactionApiTests.valid_transaction(), admin)[0], 201)
        self.assertEqual(self.call("POST", "/api/backups", cookie=admin)[0], 201)
        self.assertEqual(self.call("POST", "/api/encryption", {"password": "yanlis1"}, admin)[0], 401)
        recovery = self.call("POST", "/api/encryption", {"password": "gizli123"}, admin)[1]["recovery_key"]
        self.assertTrue(vault.is_plain(config.DATABASE_PATH))  # onaydan önce hiçbir dosya değişmez
        self.assertFalse(vault.key_file().exists())
        for body in ({"last": recovery[-4:]}, {"last": "AAAA", "understood": True}):
            self.assertEqual(self.call("POST", "/api/encryption/confirm", body, admin)[0], 400)
        status, body, _ = self.call("POST", "/api/encryption/confirm", {"last": recovery[-4:].lower(), "understood": True}, admin)
        self.assertEqual((status, body["on"], body["failed_backups"], body["plain_backups"]), (200, True, 0, 0))
        return admin, recovery

    def restart(self) -> None:
        access.SESSIONS.clear()
        vault.set_key(None)

    def titles(self, cookie: str) -> list[str]:
        return [row["title"] for row in self.call("GET", "/api/transactions", cookie=cookie)[1]]

    def test_nothing_readable_is_left_on_disk(self) -> None:
        admin, recovery = self.turn_on()
        title = TransactionApiTests.valid_transaction()["title"]
        self.assertEqual(self.titles(admin), [title])
        self.assertEqual(self.call("POST", "/api/backups", cookie=admin)[0], 201)
        files = [path for path in config.DATA_DIR.rglob("*") if path.is_file()]
        self.assertEqual(sorted(path.suffix for path in files), [".aile-yedek", ".aile-yedek", ".json", ".sqlite3"])
        for path in files:
            data = path.read_bytes()
            for secret in (title.encode(), b"SQLite format", b"gizli123", vault.plain_recovery(recovery).encode(), vault._key, vault._key.hex().encode()):
                self.assertNotIn(secret, data, path.name)

    def test_locked_until_admin_password_or_recovery_key(self) -> None:
        _, recovery = self.turn_on()
        self.restart()
        self.assertTrue(self.call("GET", "/api/session")[1]["sealed"])
        self.assertEqual(self.call("GET", "/api/settings")[0], 401)
        self.assertEqual(self.login(1, pin="gizli123")[0], 401)
        db.daily_backup()  # kilitliyken sessizce geçilir
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "yanlis1"})[0], 401)
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "gizli123", "reset_admin": True})[0], 400)
        status, body, cookie = self.call("POST", "/api/unlock", {"secret": "gizli123"})
        self.assertEqual((status, body["member_id"]), (200, 1))
        self.assertEqual(len(self.titles(cookie)), 1)
        self.restart()
        status, body, _ = self.call("POST", "/api/unlock", {"secret": recovery.lower().replace("-", " ")})
        self.assertEqual((status, body["member_id"]), (200, None))
        self.assertEqual(self.login(1, pin="gizli123")[0], 200)

    def test_wrong_attempts_wait(self) -> None:
        self.turn_on()
        self.restart()
        for _ in range(access.MAX_PIN_FAILURES):
            self.assertEqual(self.call("POST", "/api/unlock", {"secret": "yanlis1"})[0], 401)
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "gizli123"})[0], 429)

    def test_password_changes_follow(self) -> None:
        admin, _ = self.turn_on()
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "yenisifre1", "current_pin": "gizli123"}, admin)[0], 200)
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "gizli123"})[0], 401)
        admin = self.call("POST", "/api/unlock", {"secret": "yenisifre1"})[2]
        # İkinci yöneticinin şifresi de açar; yöneticilikten çıkınca açmaz.
        role = next(r["id"] for r in self.settings(admin)["roles"] if r["is_admin"])
        member = {key: self.settings(admin)["members"][1][key] for key in ("name",)}
        self.assertEqual(self.call("PUT", "/api/members/2", {**member, "role_id": role, "new_password": "ikinci12"}, admin)[0], 200)
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "ikinci12"})[1]["member_id"], 2)
        admin = self.login(1, pin="yenisifre1")[2]
        self.assertEqual(self.call("PUT", "/api/members/2", {**member, "role_id": access.DEFAULT_ROLE_ID}, admin)[0], 200)
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "ikinci12"})[0], 401)

    def test_forgotten_password_with_recovery_key(self) -> None:
        _, recovery = self.turn_on()
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": recovery, "reset_admin": True})[0], 200)
        self.assertEqual(self.login(1, new_pin="baska1234")[0], 200)
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "gizli123"})[0], 401)
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "baska1234"})[0], 200)

    def test_opens_by_itself_only_when_chosen(self) -> None:
        admin, _ = self.turn_on()
        self.assertEqual(self.call("PUT", "/api/encryption", {"password": "gizli123", "auto_open": True}, admin)[0], 200)
        self.restart()
        vault.open_from_device()
        self.assertFalse(vault.locked())
        admin = self.login(1, pin="gizli123")[2]
        self.assertEqual(self.call("PUT", "/api/encryption", {"password": "gizli123", "auto_open": False}, admin)[0], 200)
        self.restart()
        vault.open_from_device()
        self.assertTrue(vault.locked())

    def test_new_recovery_key_replaces_the_old_one(self) -> None:
        admin, old = self.turn_on()
        new = self.call("PUT", "/api/encryption", {"password": "gizli123", "new_recovery_key": True}, admin)[1]["recovery_key"]
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": old})[0], 401)
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": new})[0], 200)

    def restore(self, body: bytes, cookie: str, key: str = "") -> int:
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request("POST", "/api/restore", body, {"Content-Type": "application/octet-stream", "Cookie": cookie, "X-Backup-Key": key})
        response = connection.getresponse()
        response.read()
        connection.close()
        return response.status

    def test_encrypted_backup_opens_here_and_after_turning_off(self) -> None:
        admin, recovery = self.turn_on()
        backup = db.backup_files()[0].read_bytes()
        self.assertEqual(self.call("DELETE", "/api/transactions/1", cookie=admin)[0], 200)
        self.assertEqual(self.restore(backup, admin), 200)  # aynı anahtar: şifre sorulmaz
        admin = self.login(1, pin="gizli123")[2]
        self.assertEqual(len(self.titles(admin)), 1)
        records = self.call("GET", "/api/session")[1]["records"]
        self.assertNotEqual(records, "0")
        self.assertEqual(self.call("PUT", "/api/encryption", {"password": "gizli123", "on": False}, admin)[1]["on"], False)
        self.assertEqual(self.call("GET", "/api/session")[1]["records"], records)  # kayıtlar aynı; açık sayfa çalışmayı sürdürür
        self.assertTrue(vault.is_plain(config.DATABASE_PATH))
        self.assertFalse(vault.key_file().exists())
        self.assertEqual(len(self.titles(admin)), 1)
        self.assertEqual(self.restore(backup, admin), 428)
        self.assertEqual(self.restore(backup, admin, "yanlis"), 428)
        self.assertEqual(self.restore(backup[:-5000], admin, recovery), 400)
        self.assertEqual(self.restore(backup, admin, recovery), 200)
        self.assertTrue(vault.is_plain(config.DATABASE_PATH))

    def test_password_of_a_restored_backup_opens_the_lock_before_any_login(self) -> None:
        admin, recovery = self.turn_on()
        backup = db.backup_files()[0].read_bytes()
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "yenisifre1", "current_pin": "gizli123"}, admin)[0], 200)
        self.assertEqual(self.restore(backup, admin), 200)
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "yenisifre1"})[0], 401)
        admin = self.call("POST", "/api/unlock", {"secret": "gizli123"})[2]
        self.assertEqual(len(self.titles(admin)), 1)
        # Başka anahtarla şifrelenmiş yedek: geri yüklerken yazılan o günkü şifre de kilidi açar.
        self.assertEqual(self.call("PUT", "/api/encryption", {"password": "gizli123", "on": False}, admin)[0], 200)
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "yenisifre1", "current_pin": "gizli123"}, admin)[0], 200)
        newer = self.call("POST", "/api/encryption", {"password": "yenisifre1"}, admin)[1]["recovery_key"]
        self.assertEqual(self.call("POST", "/api/encryption/confirm", {"last": newer[-4:], "understood": True}, admin)[0], 200)
        self.assertEqual(self.restore(backup, admin, "gizli123"), 200)
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": recovery})[0], 401)  # eski kurtarma anahtarı geri gelmez
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "gizli123"})[0], 200)
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": newer})[0], 200)

    def test_plain_backup_and_export_restore_into_encrypted(self) -> None:
        admin = self.first_admin()
        self.assertEqual(self.call("POST", "/api/transactions", TransactionApiTests.valid_transaction(), admin)[0], 201)
        plain = db.create_backup("elle").read_bytes()
        export = self.call("GET", "/api/export", cookie=admin)[1]
        recovery = self.call("POST", "/api/encryption", {"password": "gizli123"}, admin)[1]["recovery_key"]
        self.assertEqual(self.call("POST", "/api/encryption/confirm", {"last": recovery[-4:], "understood": True}, admin)[0], 200)
        self.assertEqual(self.restore(plain, admin), 200)
        admin = self.login(1, pin="gizli123")[2]
        self.assertEqual(self.call("POST", "/api/restore", export, admin)[0], 200)
        self.assertFalse(vault.is_plain(config.DATABASE_PATH))
        self.restart()
        self.assertEqual(self.call("POST", "/api/unlock", {"secret": "gizli123"})[0], 200)

    def test_interrupted_conversion_leaves_no_readable_copy(self) -> None:
        self.turn_on()
        copies = [config.DATA_DIR / "aile-butcesi.donusum.tmp", db.backup_dir() / "hazirlanan-yedek.tmp",
                  config.DATA_DIR / "aile-butcesi.donusum.tmp-journal", db.backup_dir() / "hazirlanan-yedek.tmp-wal",
                  db.backup_dir() / "aile-butcesi-20270101-010000-elle.tmp",
                  db.backup_dir() / "aile-butcesi-20270101-020000-elle.tmp-journal",
                  db.backup_dir() / "aile-butcesi-20270101-010000-gunluk.aile-yedek.tmp"]
        for other in (db.backup_dir() / "notlar.tmp", config.DATA_DIR / "aile-butcesi.donusum.tmp.bak"):
            other.write_bytes(b"keep")
        for path in copies:
            path.write_bytes(vault.SQLITE_HEADER)
        kept = sorted(path for path in config.DATA_DIR.rglob("*") if path.is_file() and path not in copies)
        encryption.remove_leftovers()
        self.assertEqual(sorted(path for path in config.DATA_DIR.rglob("*") if path.is_file()), kept)

    def test_failed_conversion_changes_nothing(self) -> None:
        admin = self.first_admin()
        recovery = self.call("POST", "/api/encryption", {"password": "gizli123"}, admin)[1]["recovery_key"]
        with mock.patch.object(vault, "convert", side_effect=access.ApiError(500, "deneme")):
            self.assertEqual(self.call("POST", "/api/encryption/confirm", {"last": recovery[-4:], "understood": True}, admin)[0], 500)
        self.assertTrue(vault.is_plain(config.DATABASE_PATH))
        self.assertEqual(self.call("GET", "/api/settings", cookie=admin)[0], 200)

    def test_only_an_admin_with_password_changes_it(self) -> None:
        self.first_admin()
        mert = self.login(2, new_pin="2222")[2]
        self.assertEqual(self.call("POST", "/api/encryption", {"password": "2222"}, mert)[0], 403)
        self.assertEqual(self.call("POST", "/api/encryption", {"password": "gizli123"})[0], 401)
        self.assertNotIn("encryption", self.settings(mert))


class NetworkModeTests(unittest.TestCase):
    """Docker ya da ev sunucusu: ağa açık serviste veri girişsiz verilmez."""
    setUp = TransactionApiTests.setUp
    tearDown = TransactionApiTests.tearDown

    def call(self, method: str, path: str, payload: object | None = None, **headers: str):
        return HomeAssistantTests.call(self, method, path, payload, **headers)

    def test_data_needs_a_login_even_before_any_pin(self) -> None:
        access.SESSIONS.clear()
        self.assertEqual(self.call("GET", "/api/settings")[0], 200)  # yalnız bu bilgisayar: eskisi gibi
        with mock.patch.object(config, "HOST", "0.0.0.0"):
            for path in ("/api/settings", "/api/transactions", "/api/export"):
                self.assertEqual(self.call("GET", path)[0], 401, path)
            self.assertEqual(self.call("POST", "/api/transactions", TransactionApiTests.valid_transaction())[0], 401)
            self.assertEqual(self.call("POST", "/api/session", {"member_id": 1})[0], 403)
            status, _, headers = self.call("POST", "/api/admin", {"name": "Elif", "password": "gizli123"},
                                           Host="192.168.1.20:8765", Origin="http://192.168.1.20:8765")
            self.assertEqual(status, 201)
            cookie = headers["Set-Cookie"].split(";")[0]
            self.assertNotIn("Secure", headers["Set-Cookie"])  # ev ağında düz HTTP
            self.assertEqual(self.call("GET", "/api/settings", Cookie=cookie, Host="[fe80::1]:8765")[0], 200)

    def test_network_mode_accepts_addresses_but_not_unknown_names(self) -> None:
        self.assertEqual(self.call("GET", "/api/session", Host="192.168.1.20:8765")[0], 421)
        with mock.patch.object(config, "HOST", "0.0.0.0"):
            self.assertEqual(self.call("GET", "/api/session", Host="192.168.1.20:8765")[0], 200)
            self.assertEqual(self.call("GET", "/api/session", Host="kotu.ornek:8765")[0], 421)


class HomeAssistantTests(unittest.TestCase):
    """Eklenti kipi: yalnız Home Assistant ara sunucusundan bağlantı, adres ve çerez davranışı."""
    setUp = TransactionApiTests.setUp
    tearDown = TransactionApiTests.tearDown

    def call(self, method: str, path: str, payload: object | None = None, **headers: str):
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        sent = {name.replace("_", "-"): value for name, value in headers.items()}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            sent["Content-Type"] = "application/json"
        connection.request(method, path, body=body, headers=sent)
        response = connection.getresponse()
        data = response.read()
        connection.close()
        return response.status, data, response.headers

    def test_only_the_ingress_proxy_is_accepted(self) -> None:
        with mock.patch.object(config, "INGRESS_PROXY", "172.30.32.2"):
            for path in ("/", "/api/settings", "/api/session"):
                self.assertEqual(self.call("GET", path)[0], 403)

    def test_ingress_accepts_home_assistant_address_and_scopes_the_cookie(self) -> None:
        self.assertEqual(self.call("GET", "/api/settings", Host="ha.ornek:8123")[0], 421)
        prefix = "/api/hassio_ingress/abc-123_x"
        with mock.patch.object(config, "INGRESS_PROXY", "127.0.0.1"):
            self.assertEqual(self.call("GET", "/api/settings", Host="ha.ornek:8123")[0], 200)
            member = {"member_id": 1}
            status, _, headers = self.call("POST", "/api/session", member, Host="ha.ornek:8123",
                                           Origin="http://ha.ornek:8123", X_Ingress_Path=prefix)
            self.assertEqual(status, 200)
            self.assertIn(f"Path={prefix}/", headers["Set-Cookie"])
            # Ters vekil arkasında tarayıcının adresi X-Forwarded-Host ile gelir.
            self.assertEqual(self.call("POST", "/api/session", member, Host="172.30.33.5:8099",
                                       Origin="https://ev.ornek", X_Forwarded_Host="ev.ornek")[0], 200)
            self.assertEqual(self.call("POST", "/api/session", member, Host="ha.ornek",
                                       Origin="https://baska.ornek")[0], 403)
            self.assertEqual(self.call("POST", "/api/session", member, Host="ha.ornek", Sec_Fetch_Site="cross-site")[0], 403)
            odd = self.call("POST", "/api/session", member, X_Ingress_Path="/x; Domain=ornek")[2]["Set-Cookie"]
            self.assertNotIn("; Path=", odd)

    def test_ingress_cookie_prefix_is_compatible_with_normal_proxy_headers(self) -> None:
        prefix = "/api/hassio_ingress/qa-addon_123"
        member = {"member_id": 1}
        with mock.patch.object(config, "INGRESS_PROXY", "127.0.0.1"):
            for sent in ({"X_Ingress_Path": prefix}, {"X_Forwarded_Prefix": prefix},
                         {"X_Forwarded_Prefix": prefix + "/"}):
                with self.subTest(sent=sent):
                    status, _, headers = self.call("POST", "/api/session", member,
                                                   X_Forwarded_Proto="https", **sent)
                    self.assertEqual(status, 200)
                    cookie = headers["Set-Cookie"]
                    self.assertIn(f"; Path={prefix}/", cookie)
                    for flag in ("; HttpOnly", "; SameSite=Strict", "; Secure"):
                        self.assertIn(flag, cookie)
                    status, _, headers = self.call("DELETE", "/api/session", Cookie=cookie.split(";", 1)[0], **sent)
                    self.assertEqual(status, 200)
                    self.assertIn(f"; Path={prefix}/", headers["Set-Cookie"])
                    self.assertIn("Max-Age=0", headers["Set-Cookie"])
            for sent in ({}, {"X_Forwarded_Prefix": "/"}):
                status, _, headers = self.call("POST", "/api/session", member, **sent)
                self.assertEqual(status, 200)
                self.assertNotIn("; Path=", headers["Set-Cookie"])
            status, _, headers = self.call("POST", "/api/session", member,
                                           X_Forwarded_Prefix="/", X_Ingress_Path=prefix)
            self.assertEqual(status, 200)
            self.assertIn(f"; Path={prefix}/", headers["Set-Cookie"])
        # Standalone installations keep the existing root path, independent of forwarded headers.
        status, _, headers = self.call("POST", "/api/session", member, X_Forwarded_Prefix=prefix)
        self.assertEqual(status, 200)
        self.assertIn("; Path=/", headers["Set-Cookie"])

    def test_addon_option_resets_the_admin_once(self) -> None:
        def admin_exists() -> bool:
            with db.database() as connection:
                return access.admin_account(connection) is not None

        def make_admin() -> None:
            with db.database() as connection:
                connection.execute("INSERT INTO admin_account (id, name, password_hash) VALUES (1, 'Y', 'x')")

        options = config.DATA_DIR / "options.json"
        make_admin()
        server.apply_addon_options()
        self.assertTrue(admin_exists())
        options.write_text('{"yonetici_sifirla": true}', encoding="utf-8")
        server.apply_addon_options()
        self.assertFalse(admin_exists())
        make_admin()
        server.apply_addon_options()  # ayar açık unutulsa da ikinci kez sıfırlamaz
        self.assertTrue(admin_exists())
        options.write_text('{"yonetici_sifirla": false}', encoding="utf-8")
        server.apply_addon_options()
        options.write_text('{"yonetici_sifirla": true}', encoding="utf-8")
        server.apply_addon_options()
        self.assertFalse(admin_exists())

    def test_image_context_keeps_every_module_the_server_imports(self) -> None:
        left_out = (Path(__file__).resolve().parents[2] / ".dockerignore").read_text(encoding="utf-8").splitlines()
        for path in Path(server.__file__).parent.glob("*.py"):
            if path.name != "demo.py":
                self.assertNotIn(f"app/src/server/{path.name}", left_out)

    def test_addon_package_matches_the_app(self) -> None:
        root = Path(__file__).resolve().parents[2]
        addon = root / "deployment" / "home-assistant-addon"
        self.assertIn(f'version: "{config.APP_VERSION}"', (root / "config.yaml").read_text(encoding="utf-8"))
        # Home Assistant depoyu klonlayıp her "config.*" dosyasını ayrı bir eklenti sayar; yalnız kökteki olmalı.
        found = [path.relative_to(root).as_posix() for path in root.glob("**/config.*")
                 if path.suffix in (".yaml", ".yml", ".json")
                 and not any(part.startswith(".") or part in ("rootfs", "local-data") for part in path.relative_to(root).parts)]
        self.assertEqual(found, ["config.yaml"])
        self.assertIn('name: "Aile Bütçesi"', (root / "repository.yaml").read_text(encoding="utf-8"))
        sys.path.insert(0, str(addon))
        try:
            import paketle
        finally:
            sys.path.remove(str(addon))
        names = {name for _, name in paketle.package_files()}
        for needed in ("config.yaml", "Dockerfile", "app/src/server/server.py", "app/src/web/index.html",
                       "app/migrations/001_transactions.sql"):
            self.assertIn(f"aile_butcesi/{needed}", names)
        self.assertFalse([name for name in names if name.endswith(("/demo.py", ".sqlite3", ".pyc"))])

    def test_wrong_pin_waits_grow_longer(self) -> None:
        store = access.SessionStore()
        stored = access.hash_pin("1234")
        clock = [1000.0]
        with mock.patch.object(access.time, "monotonic", lambda: clock[0]):
            def attempt(pin: str) -> int:
                try:
                    store.require_pin(1, pin, stored)
                except access.ApiError as error:
                    return error.status
                return 200

            for wait in (60, 300, 900, 3600, 3600):
                for _ in range(5):
                    self.assertEqual(attempt("0000"), 401)
                clock[0] += wait - 1
                self.assertEqual(attempt("1234"), 429)
                clock[0] += 2
            self.assertEqual(attempt("1234"), 200)
            for _ in range(5):
                self.assertEqual(attempt("0000"), 401)
            clock[0] += 61
            self.assertEqual(attempt("1234"), 200)


if __name__ == "__main__":
    unittest.main()