from __future__ import annotations

import http.client
import json
import sqlite3
from datetime import date
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer

SERVER_DIR = Path(__file__).resolve().parents[1] / "src" / "server"
sys.path.insert(0, str(SERVER_DIR))

import server
import seed_demo_data


class TransactionApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_data_dir = server.DATA_DIR
        self.original_database_path = server.DATABASE_PATH
        server.DATA_DIR = Path(self.temp_dir.name)
        server.DATABASE_PATH = server.DATA_DIR / "test.sqlite3"
        server.initialize_database()
        with server.database() as connection:
            connection.executemany("INSERT INTO members (name, monthly_income_minor) VALUES (?, ?)", [("Elif", 4750000), ("Mert", 5300000)])
            connection.executemany("INSERT INTO accounts (name, kind) VALUES (?, ?)", [("Banka hesabı", "banka"), ("Elif vadesiz", "banka"), ("Ortak hesap", "ortak")])
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.RequestHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.httpd.server_address[1]

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        server.DATA_DIR = self.original_data_dir
        server.DATABASE_PATH = self.original_database_path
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
            body=body + b" " * (server.MAX_REQUEST_BYTES + 1 - len(body)),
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
        old_path = server.DATA_DIR / "eski.sqlite3"
        connection = sqlite3.connect(old_path)
        connection.executescript((server.MIGRATIONS_DIR / "001_transactions.sql").read_text(encoding="utf-8"))
        connection.execute(
            "INSERT INTO transactions (title, category, member_name, account_name, transaction_date, amount_minor, transaction_type) "
            "VALUES ('Eski', 'Mutfak', 'Elif', 'Nakit', '2026-12-01', 100, 'expense')"
        )
        connection.commit()
        connection.close()
        server.DATABASE_PATH = old_path
        server.initialize_database()
        server.initialize_database()
        connection = sqlite3.connect(old_path)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(transactions)")}
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        count = connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        connection.close()
        self.assertIn("target_account_name", columns)
        self.assertEqual((version, count), (len(server.migration_files()), 1))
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
        self.assertEqual(self.json_request("POST", "/api/categories", {"name": "Yeni", "group_name": "Diğer", "rate_bp": 1})[0], 400)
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
        self.assertEqual(server.shift_date(date(2027, 1, 31), "monthly", 31), date(2027, 2, 28))
        self.assertEqual(server.shift_date(date(2027, 2, 28), "monthly", 31), date(2027, 3, 31))
        self.assertEqual(server.shift_date(date(2028, 1, 31), "monthly", 31), date(2028, 2, 29))
        self.assertEqual(server.shift_date(date(2026, 12, 15), "monthly", 15), date(2027, 1, 15))
        self.assertEqual(server.shift_date(date(2028, 2, 29), "yearly", 29), date(2029, 2, 28))
        self.assertEqual(server.shift_date(date(2026, 12, 29), "weekly", 29), date(2027, 1, 5))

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
        status, posted = self.json_request("POST", f"/api/recurring/{rule_id}/post", {"amount_minor": 2300000, "transaction_date": "2027-02-01"})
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

    def test_seed_adds_two_synthetic_members_and_refuses_to_duplicate(self) -> None:
        count = seed_demo_data.seed_demo_data()
        self.assertEqual(count, 26)

        status, body = self.request("GET", "/api/transactions")
        rows = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), count)
        self.assertEqual({row["member_name"] for row in rows}, {"Elif", "Mert"})

        with self.assertRaises(RuntimeError):
            seed_demo_data.seed_demo_data()


if __name__ == "__main__":
    unittest.main()