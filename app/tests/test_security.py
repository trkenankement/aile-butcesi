"""Girişsiz, ham HTTP istekleriyle saldırı denemeleri."""

from __future__ import annotations

import contextlib
import http.client
import io
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SERVER_DIR = Path(__file__).resolve().parents[1] / "src" / "server"
sys.path.insert(0, str(SERVER_DIR))

import access
import config
import db
import fields
import server
import test_server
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

class HiddenAccountTests(unittest.TestCase):
    """Paylaşmayan üyenin kartıyla yapılan aile harcaması görünür, kartın adı görünmez."""

    setUp, tearDown = SignedOutTests.setUp, SignedOutTests.tearDown

    def test_reports_and_lists_do_not_name_a_private_card(self) -> None:
        with db.database() as connection:
            connection.execute("INSERT INTO members (id, name, role_id, sharing) VALUES (2, 'Mert', ?, 0), (3, 'Ali', ?, 0)",
                               (access.DEFAULT_ROLE_ID, access.DEFAULT_ROLE_ID))
            access.store_secret(connection, 3, access.hash_pin("5555"))
            connection.execute("INSERT INTO accounts (id, name, kind, owner_member_id) VALUES (2, 'Mert Gizli Kart', 'kredi_karti', 2)")
            category = connection.execute("SELECT id, name FROM categories WHERE behavior = 'expense' LIMIT 1").fetchone()
            connection.execute(
                "INSERT INTO transactions (title, transaction_date, amount_minor, transaction_type, member_name, account_name,"
                " category, member_id, account_id, category_id, is_family)"
                " VALUES ('Tatil', '2026-02-01', 500000, 'expense', 'Mert', 'Mert Gizli Kart', ?, 2, 2, ?, 1)",
                (category["name"], category["id"]))
        session = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/session", json.dumps({"member_id": 3, "pin": "5555"}).encode(),
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(session, timeout=10) as response:
            cookie = response.headers["Set-Cookie"].split(";")[0]
        for path in ("/api/reports/2026", "/api/transactions", "/api/settings"):
            request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"Cookie": cookie})
            with self.subTest(path=path), urllib.request.urlopen(request, timeout=10) as response:
                body = response.read().decode("utf-8")
                self.assertNotIn("Mert Gizli Kart", body)
                if path != "/api/settings":
                    self.assertIn("Tatil", body)


class OddShapeTests(unittest.TestCase):
    """Kimlik yerine liste ya da nesne gönderilince sunucu hatası değil "istek biçimi" yanıtı döner, kayıt değişmez."""

    setUp, tearDown, state = SignedOutTests.setUp, SignedOutTests.tearDown, SignedOutTests.state

    def test_list_instead_of_id(self) -> None:
        with db.database() as connection:
            role = connection.execute("SELECT id FROM roles WHERE name = 'Sınırlı üye'").fetchone()[0]
            connection.execute("INSERT INTO members (id, name, role_id) VALUES (2, 'Ali', ?)", (role,))
            access.store_secret(connection, 2, access.hash_pin("5555"))

        def call(path: str, payload: dict, cookie: str = "") -> tuple[int, str]:
            request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(payload).encode(),
                                             {"Content-Type": "application/json", "Cookie": cookie})
            try:
                with urllib.request.urlopen(request, timeout=10) as response:
                    return response.status, response.headers.get("Set-Cookie", "").split(";")[0]
            except urllib.error.HTTPError as error:
                error.close()
                return error.code, ""

        admin = call("/api/session", {"member_id": 1, "pin": PASSWORD})[1]
        limited = call("/api/session", {"member_id": 2, "pin": "5555"})[1]
        before = self.state()
        with contextlib.redirect_stderr(io.StringIO()):
            for path, payload, cookie in (
                    ("/api/goal_entries", {"goal_id": [1], "amount_minor": 100, "entry_date": "2026-01-05"}, limited),
                    ("/api/statement/import", {"account_id": [1], "rows": [{}]}, admin),
                    ("/api/statement/import", {"account_id": {"a": 1}, "rows": [{}]}, admin)):
                with self.subTest(path=path, payload=payload):
                    self.assertEqual(call(path, payload, cookie)[0], 400)
        self.assertEqual(self.state(), before)


class AttackTests(unittest.TestCase):
    """2.1.3: saldırı yöntemlerinden (yarış, sahte kaynak, benzer ad) çıkan denemeler."""
    setUp = test_server.PrivacyTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown
    call = test_server.PrivacyTests.call
    login = test_server.PrivacyTests.login

    def sign_in_while(self, change) -> tuple[int, str]:
        """Eski şifre doğrulandığı anda `change` çalışır; giriş ondan sonra tamamlanır."""
        real = access.secret_matches

        def matches(secret: object, stored: str) -> bool:
            result = real(secret, stored)
            with mock.patch.object(access, "secret_matches", real):
                change()
            return result

        with mock.patch.object(access, "secret_matches", matches):
            status, _, cookie = self.call("POST", "/api/session", {"member_id": 3, "pin": "4321"})
        return status, cookie

    def test_sign_in_with_the_old_pin_does_not_outlive_a_change(self) -> None:
        def put(sql: str, *values: object) -> None:
            with db.database() as connection:
                connection.execute(sql, values)
            access.SESSIONS.drop_member(3)

        def restore() -> None:
            put("UPDATE members SET active = 1, pin_hash = ? WHERE id = 3", access.hash_pin("4321"))

        put("INSERT INTO members (id, name, role_id) VALUES (3, 'Deniz', 3)")
        restore()
        self.assertEqual(self.sign_in_while(lambda: None)[0], 200)
        for change in (lambda: put("UPDATE members SET pin_hash = NULL WHERE id = 3"),
                       lambda: put("UPDATE members SET pin_hash = ? WHERE id = 3", access.hash_pin("8642")),
                       lambda: put("UPDATE members SET active = 0 WHERE id = 3")):
            restore()
            status, cookie = self.sign_in_while(change)
            self.assertEqual((status, cookie), (409, ""))
            self.assertFalse([entry for entry in access.SESSIONS._tokens.values() if entry[0] == 3])

    def test_request_without_a_real_origin_is_refused_behind_the_proxy(self) -> None:
        with mock.patch.object(config, "INGRESS_PROXY", "127.0.0.1"):
            for origin, expected in (("null", 403), ("file://", 403), ("http://", 403), ("http://baska.example", 403), (f"http://127.0.0.1:{self.port}", 201)):
                connection = http.client.HTTPConnection("127.0.0.1", self.port)
                connection.request("POST", "/api/categories", json.dumps({"name": "Yeni", "group_name": "Yaşam", "rate_bp": 0}),
                                   {"Content-Type": "application/json", "Origin": origin, "Cookie": self.elif_cookie})
                self.assertEqual(connection.getresponse().status, expected, origin)
                connection.close()

    def test_very_long_id_is_a_bad_request(self) -> None:
        for number in ("9" * 19, "9" * 5000):
            self.assertEqual(self.call("DELETE", f"/api/transactions/{number}", cookie=self.elif_cookie)[0], 400)

    def test_name_that_looks_the_same_is_refused(self) -> None:
        with db.database() as connection:
            connection.execute("INSERT INTO members (id, name, role_id) VALUES (3, 'Ömer', 3)")
            for name in ("Elif\ufe0f", "Elif\u200d", "Eli\u034ff", "\uff25lif", "O\u0308mer"):
                with self.assertRaises(access.ApiError, msg=ascii(name)):
                    fields.clean_new_name(connection, "members", name, "Ad", None)
            self.assertEqual(fields.clean_new_name(connection, "members", "Çınar", "Ad", None), "Çınar")

    def test_many_devices_can_connect_at_once(self) -> None:
        self.assertGreaterEqual(server.Server.request_queue_size, 64)


if __name__ == "__main__":
    unittest.main()
