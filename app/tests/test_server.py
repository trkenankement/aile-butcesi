from __future__ import annotations

import http.client
import json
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

    def test_delete_returns_not_found_for_unknown_id(self) -> None:
        status, _ = self.request("DELETE", "/api/transactions/999")
        self.assertEqual(status, 404)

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