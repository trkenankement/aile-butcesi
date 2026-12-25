"""Girişsiz, ham HTTP istekleriyle saldırı denemeleri."""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SERVER_DIR = Path(__file__).resolve().parents[1] / "src" / "server"
sys.path.insert(0, str(SERVER_DIR))

import access
import config
import db
import web

PASSWORD = "gizli-sifre-1"


class SignedOutTests(unittest.TestCase):
    """Yönetici şifresi belirlenmiş kurulumda oturumsuz istek hiçbir veriyi okuyamaz ve değiştiremez."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original = config.DATA_DIR, config.DATABASE_PATH
        config.DATA_DIR = Path(self.temp_dir.name)
        config.DATABASE_PATH = config.DATA_DIR / "test.sqlite3"
        access.SESSIONS.clear()
        db.initialize_database()
        with db.database() as connection:
            connection.execute("INSERT INTO members (id, name) VALUES (1, 'Elif')")
            connection.execute("UPDATE members SET role_id = ? WHERE id = 1", (access.admin_role_id(connection),))
            access.store_secret(connection, 1, access.hash_password(PASSWORD), password=True)
            connection.execute("INSERT INTO accounts (id, name, kind) VALUES (1, 'Banka', 'banka')")
            category = connection.execute("SELECT id, name FROM categories WHERE behavior = 'expense' LIMIT 1").fetchone()
            connection.execute(
                "INSERT INTO transactions (id, title, transaction_date, amount_minor, transaction_type, member_name, account_name,"
                " category, member_id, account_id, category_id) VALUES (1, 'Kira', '2026-01-05', 1000, 'expense', 'Elif', 'Banka', ?, 1, 1, ?)",
                (category["name"], category["id"]))
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), web.RequestHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, args=(0.02,), daemon=True)
        self.thread.start()
        self.port = self.httpd.server_address[1]

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join()
        access.SESSIONS.clear()
        config.DATA_DIR, config.DATABASE_PATH = self.original
        self.temp_dir.cleanup()

    def raw(self, method: str, target: str, payload: object = None) -> int:
        body = b"" if payload is None else json.dumps(payload).encode()
        head = (f"{method} {target} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n")
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as link:
            link.sendall(head.encode() + body)
            answer = b""
            while chunk := link.recv(65536):
                answer += chunk
        return int(answer.split(b" ", 2)[1])

    def test_static_files_never_touch_paths_outside_the_web_folder(self) -> None:
        """Windows'ta "\\\\sunucu\\paylaşım" diske sorulduğu anda o sunucuya kullanıcı kimliğiyle bağlanılır."""
        asked: list[str] = []
        real = os.path.realpath

        def watch(path, *args, **kwargs):
            text = os.fspath(path)
            if text.replace("/", "\\").startswith("\\\\"):
                asked.append(text)
                return text  # testte ağa bağlanılmaz
            asked.append(text)
            return real(path, *args, **kwargs)

        inside = str(config.WEB_ROOT)
        with mock.patch("os.path.realpath", watch):
            for target in ("/\\\\saldirgan\\paylasim\\x.js", "/\\/saldirgan/paylasim/x.js", "/..\\server\\config.py",
                           "/../server/config.py", "/C:/Windows/win.ini", "/js/..\\..\\server\\web.py"):
                with self.subTest(target=target):
                    asked.clear()
                    self.assertEqual(self.raw("GET", target), 404)
                    self.assertEqual([path for path in asked if not path.startswith(inside)], [])
            self.assertEqual(self.raw("GET", "/index.html"), 200)

    def state(self) -> tuple:
        with db.database() as connection:
            return tuple(tuple(tuple(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid"))
                         for table in ("transactions", "accounts", "members", "categories", "year_closings"))

    def test_target_without_leading_slash_cannot_skip_the_sign_in(self) -> None:
        before = self.state()
        attempts = [
            ("DELETE", "api/transactions/1", None),
            ("PUT", "api/accounts/1", {"name": "Ele geçirildi", "kind": "banka"}),
            ("POST", "api/accounts", {"name": "Sahte", "kind": "banka"}),
            ("POST", "api/members", {"name": "Davetsiz"}),
            ("GET", "api/years/2025/close", None),
            ("POST", "api/years/2025/close", None),
            ("DELETE", "api/years/2025/close", None),
            ("DELETE", "http:api/transactions/1", None),
            ("POST", "http://127.0.0.1//api/accounts", {"name": "Sahte 2", "kind": "banka"}),
            ("DELETE", "http://127.0.0.1/api/transactions/1", None),
        ]
        for method, target, payload in attempts:
            with self.subTest(method=method, target=target):
                self.assertIn(self.raw(method, target, payload), (400, 401))
        self.assertEqual(self.state(), before)

    def test_ordinary_paths_still_ask_for_sign_in(self) -> None:
        for method, target in (("GET", "/api/transactions"), ("GET", "/api/settings"), ("DELETE", "/api/transactions/1"),
                               ("GET", "//api/transactions"), ("GET", "/api/export")):
            with self.subTest(method=method, target=target):
                self.assertIn(self.raw(method, target), (401, 404))
        self.assertEqual(self.raw("GET", "/api/session"), 200)

    def test_responses_do_not_announce_the_python_version(self) -> None:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/session", timeout=10) as response:
            self.assertNotIn("Python", response.headers["Server"])
            self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])


if __name__ == "__main__":
    unittest.main()
