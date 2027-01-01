"""Girişsiz, ham HTTP istekleriyle saldırı denemeleri."""

from __future__ import annotations

import contextlib
import http.client
import io
import itertools
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SERVER_DIR = Path(__file__).resolve().parents[1] / "src" / "server"
sys.path.insert(0, str(SERVER_DIR))

import access
import config
import db
import fields
import recovery
import server
import test_server
import web
from fixture_data import new_database

PASSWORD = "gizli-sifre-1"


class SignedOutTests(unittest.TestCase):
    """Yönetici şifresi belirlenmiş kurulumda oturumsuz istek hiçbir veriyi okuyamaz ve değiştiremez."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original = config.DATA_DIR, config.DATABASE_PATH
        config.DATA_DIR = Path(self.temp_dir.name)
        config.DATABASE_PATH = config.DATA_DIR / "test.sqlite3"
        access.SESSIONS.clear()
        new_database()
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
        # Wait for post-response writes before resetting globals or removing the test DB.
        self.httpd.daemon_threads = False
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
        with DIRECT.open(f"http://127.0.0.1:{self.port}/api/session", timeout=10) as response:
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
        with DIRECT.open(session, timeout=10) as response:
            cookie = response.headers["Set-Cookie"].split(";")[0]
        for path in ("/api/reports/2026", "/api/transactions", "/api/settings"):
            request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers={"Cookie": cookie})
            with self.subTest(path=path), DIRECT.open(request, timeout=10) as response:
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
                with DIRECT.open(request, timeout=10) as response:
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
                    ("/api/goal_entries", {"goal_id": {"a": 1}, "amount_minor": 100, "entry_date": "2026-01-05"}, admin)):
                with self.subTest(path=path, payload=payload):
                    self.assertEqual(call(path, payload, cookie)[0], 400)
        self.assertEqual(self.state(), before)


class AttackTests(unittest.TestCase):
    """Eşzamanlı istekler, kaynak ve ad kontrolleri."""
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

    def test_wrong_tries_behind_a_trusted_proxy_block_only_that_device(self) -> None:
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "2468"}, self.elif_cookie)[0], 200)

        def attempt(forwarded: str, pin: str) -> int:
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request("POST", "/api/session", json.dumps({"member_id": 1, "pin": pin}),
                               {"Content-Type": "application/json", "X-Forwarded-For": forwarded})
            status = connection.getresponse().status
            connection.close()
            return status

        # İstemcinin kendi yazdığı ilk adres sayılmaz; vekilin eklediği son adres sayılır.
        with mock.patch.object(config, "TRUSTED_PROXIES", ("127.0.0.1",)):
            self.assertEqual([attempt(f"10.9.9.{n}, 192.168.1.50", "0000") for n in range(6)], [401] * 5 + [429])
            self.assertEqual(attempt("192.168.1.60", "2468"), 200)
            self.assertEqual(attempt("192.168.1.50", "2468"), 429)
        access.SESSIONS.clear()
        # Vekil tanıtılmamışsa ya da istek başka yerden geliyorsa başlığa hiç bakılmaz.
        for names in ((), ("192.0.2.7",)):
            with self.subTest(names=names), mock.patch.object(config, "TRUSTED_PROXIES", names):
                self.assertEqual([attempt(f"192.168.1.{n}", "0000") for n in range(6)], [401] * 5 + [429])
            access.SESSIONS.clear()

    def test_trusted_proxy_is_found_again_after_its_address_changes(self) -> None:
        answers = {"https": "172.18.0.3"}

        def resolve(name: str, *_args: object, **_options: object) -> list:
            if name not in answers:
                raise socket.gaierror("ad bulunamadı")
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (answers[name], 0))]

        with mock.patch.object(config, "TRUSTED_PROXIES", ("https", "olmayan")), mock.patch.object(web.socket, "getaddrinfo", resolve), \
                mock.patch.object(web, "_proxies", ((), 0.0, frozenset())):
            self.assertTrue(web.from_trusted_proxy("172.18.0.3"))
            answers["https"] = "172.18.0.9"
            self.assertFalse(web.from_trusted_proxy("172.18.0.9"))  # ad her istekte yeniden sorulmaz
            with mock.patch.object(web, "PROXY_SECONDS", -1):
                self.assertTrue(web.from_trusted_proxy("172.18.0.9"))
            self.assertFalse(web.from_trusted_proxy("172.18.0.3"))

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


class SecondAttackTests(unittest.TestCase):
    """İstek ve kayıt doğrulama testleri."""
    setUp = test_server.PrivacyTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown
    call = test_server.PrivacyTests.call
    login = test_server.PrivacyTests.login

    def sql(self, text: str, *values: object) -> list:
        with db.database() as connection:
            return connection.execute(text, values).fetchall()

    def member(self, name: str, role: int, pin: str = "4321") -> tuple[int, str]:
        self.sql("INSERT INTO members (name, role_id, pin_hash) VALUES (?, ?, ?)", name, role, access.hash_pin(pin))
        member_id = self.sql("SELECT id FROM members WHERE name = ?", name)[0][0]
        return member_id, self.login(member_id, pin)

    def admin(self) -> str:
        """Elif (1) şifreli yönetici olur."""
        self.sql("UPDATE members SET role_id = (SELECT id FROM roles WHERE is_admin = 1), pin_hash = ?, has_password = 1 WHERE id = 1",
                 access.hash_password("dogru-sifre"))
        return self.login(1, "dogru-sifre")

    def manager(self) -> tuple[int, str]:
        self.sql("INSERT INTO roles (name, see_budget, see_kasa, see_investments, manage_settings) VALUES ('Düzenleyen', 1, 1, 1, 1)")
        return self.member("Yavuz", self.sql("SELECT id FROM roles WHERE name = 'Düzenleyen'")[0][0])

    def test_session_access_reflects_current_role_without_touching_session(self) -> None:
        admin = self.admin()
        member_id, cookie = self.manager()
        initial = self.call("GET", "/api/session", cookie=cookie)[1]["access"]
        self.assertTrue(initial["can_manage"])
        self.assertTrue(initial["permissions"]["kasa"])
        self.assertIsNone(self.call("GET", "/api/session")[1]["access"])
        limited = self.sql("SELECT id FROM roles WHERE is_admin = 0 AND manage_settings = 0 AND see_kasa = 0")[0][0]
        self.assertEqual(self.call("PUT", f"/api/members/{member_id}", {"role_id": limited}, admin)[0], 200)
        token = cookie.split("=", 1)[1]
        before = access.SESSIONS._tokens[token]
        status, body, _ = self.call("GET", "/api/session?auto=1", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(access.SESSIONS._tokens[token], before)
        self.assertFalse(body["access"]["can_manage"])
        self.assertFalse(body["access"]["permissions"]["kasa"])
        settings = self.call("GET", "/api/settings", cookie=cookie)[1]
        self.assertEqual(body["access"], {key: settings[key] for key in body["access"]})

    def test_signing_out_during_a_request_gives_no_rights(self) -> None:
        self.admin()
        member_id, _ = self.member("Deniz", 3)
        attempts = [("POST", "/api/roles", {"name": "Hepsi", "see_budget": True, "see_kasa": True, "see_investments": True, "manage_settings": True}),
                    ("PUT", f"/api/members/{member_id}", {"name": "Deniz", "role_id": 1}), ("PUT", "/api/accounts/2", {"owner_member_id": member_id}),
                    ("PUT", "/api/household", {"name": "Ele geçti"}), ("PUT", "/api/category-groups", {"old": "Yaşam", "new": "Ele geçti"}),
                    ("POST", "/api/fx", {"currency": "USD", "rate_date": "2026-01-05", "rate_micro": 1_000_000}),
                    ("POST", "/api/transactions/undo", {"undo": "x"}),
                    ("PUT", "/api/me", {"sharing": True})]
        for method, path, payload in attempts:
            before = [self.sql(f"SELECT * FROM {table} ORDER BY id") for table in ("roles", "members", "accounts", "household", "categories")]
            cookie, body = self.login(member_id, "4321"), json.dumps(payload).encode()
            with self.subTest(path=path), socket.create_connection(("127.0.0.1", self.port), timeout=10) as line:
                line.sendall((f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nCookie: {cookie}\r\n"
                              f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body[:-1])
                time.sleep(0.2)  # giriş denetimi geçilmiş, gövde bekleniyor
                self.call("DELETE", "/api/session", cookie=cookie)
                line.sendall(body[-1:])
                answer = line.makefile("rb").read()
                self.assertIn(b" 401 ", answer.split(b"\r\n")[0])
                self.assertIn(b'"login": true', answer)
            after = [self.sql(f"SELECT * FROM {table} ORDER BY id") for table in ("roles", "members", "accounts", "household", "categories")]
            self.assertEqual([[tuple(row) for row in rows] for rows in before], [[tuple(row) for row in rows] for rows in after])

    def test_restore_checks_the_session_again_after_the_upload(self) -> None:
        cookie = self.admin()
        body = json.dumps(self.call("GET", "/api/export", cookie=cookie)[1]).encode()
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as line:
            line.sendall((f"POST /api/restore HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nCookie: {cookie}\r\n"
                          f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body[:-1])
            time.sleep(0.2)
            self.call("DELETE", "/api/session", cookie=cookie)
            line.sendall(body[-1:])
            self.assertIn(b" 401 ", line.makefile("rb").read().split(b"\r\n")[0])

    def test_export_file_cannot_bring_a_login(self) -> None:
        cookie = self.admin()
        export = self.call("GET", "/api/export", cookie=cookie)[1]
        tables, admin_role = export["tables"], self.sql("SELECT id FROM roles WHERE is_admin = 1")[0][0]
        planted = access.hash_password("yabanci-sifre")
        tables["admin_account"] = [{"id": 1, "name": "Yabancı", "password_hash": planted}]
        tables["members"].append({**tables["members"][0], "id": 90, "name": "Hayalet", "role_id": admin_role, "pin_hash": planted, "has_password": 1})
        status, preview, _ = self.call("POST", "/api/restore?dry_run=1", export, cookie)
        self.assertEqual((status, preview["new_admins"], preview["logins"]), (200, ["Hayalet"], "device"))
        name = self.call("POST", "/api/backups", cookie=cookie)[1]["name"]  # klasördeki yedekte girişler de vardır
        self.assertEqual(self.call("POST", f"/api/backups/{name}/restore?dry_run=1", cookie=cookie)[1]["logins"], "file")
        self.assertEqual(self.call("POST", "/api/restore", export, cookie)[0], 200)
        self.assertNotEqual(self.call("POST", "/api/session", {"member_id": 0, "password": "yabanci-sifre"})[0], 200)
        self.assertNotEqual(self.call("POST", "/api/session", {"member_id": 90, "pin": "yabanci-sifre"})[0], 200)
        self.login(1, "dogru-sifre")

    def test_changing_the_kind_back_and_forth_does_not_open_a_category(self) -> None:
        self.admin()
        _, cookie = self.manager()
        self.assertEqual(self.call("PUT", f"/api/categories/{self.personal}", {"behavior": "reserve"}, cookie)[0], 403)
        self.call("PUT", f"/api/categories/{self.personal}", {"behavior": "expense"}, cookie)
        self.assertEqual(self.sql("SELECT is_family FROM categories WHERE id = ?", self.personal)[0][0], 0)

    def test_claiming_a_shared_account_does_not_open_hidden_transfers(self) -> None:
        self.admin()
        member_id, cookie = self.manager()
        self.sql("INSERT INTO accounts (name, kind) VALUES ('Köprü', 'banka')")
        bridge = self.sql("SELECT id FROM accounts WHERE name = 'Köprü'")[0][0]
        self.assertEqual(self.call("PUT", f"/api/accounts/{bridge}", {"is_kasa": True}, cookie)[0], 200)  # gizli kayıt yokken serbest
        self.assertEqual(self.call("PUT", f"/api/accounts/{bridge}", {"is_kasa": False}, cookie)[0], 200)
        transfer = {"title": "Gizli aktarma", "amount_minor": 1000, "transaction_type": "transfer", "member_id": 1, "account_id": 2,
                    "target_account_id": bridge, "transaction_date": date.today().isoformat()}
        self.assertEqual(self.call("POST", "/api/transactions", transfer, self.login(1, "dogru-sifre"))[0], 201)
        box = self.sql("SELECT id FROM categories WHERE behavior = 'reserve'")[0][0]
        for change in ({"owner_member_id": member_id}, {"is_kasa": True}, {"saving_category_id": box}):
            with self.subTest(change=change):
                self.assertEqual(self.call("PUT", f"/api/accounts/{bridge}", change, cookie)[0], 403)

    def test_no_role_can_change_another_members_records(self) -> None:
        owner, today = self.elif_cookie, date.today().isoformat()

        def made(path: str, **payload: object) -> int:
            status, body, _ = self.call("POST", path, payload, owner)
            self.assertEqual(status, 201, body)
            return body["id"]

        movement = {"amount_minor": 1000, "transaction_type": "expense", "member_id": 1, "account_id": 2, "category_id": self.personal}
        spent = made("/api/transactions", title="Gizli", transaction_date=today, **movement)
        rule = made("/api/recurring", title="Gizli kural", frequency="monthly", next_date=today, **movement)
        goal = made("/api/goals", name="Gizli hedef", target_minor=1000, member_id=1)
        entry = made("/api/goal_entries", goal_id=goal, amount_minor=100, entry_date=today)
        asset = made("/api/assets", name="Gizli fon", asset_type="fon", owner_member_id=1)
        trade = made("/api/trades", asset_id=asset, trade_type="buy", trade_date=today, quantity_micro=1_000_000, price_minor=500)
        people = {"Düzenleyen": self.manager(), "Üye": self.member("Deniz", 2), "Sınırlı üye": self.member("Can", 3)}
        kept = ("transactions", "recurring", "goals", "goal_entries", "assets", "investment_trades", "asset_prices", "accounts")
        change = {"transactions": {"title": "Ele geçti", "transaction_date": today}, "recurring": {"title": "Ele geçti"}, "goals": {"target_minor": 5},
                  "goal_entries": {"amount_minor": 5}, "assets": {"name": "Ele geçti"}, "trades": {"price_minor": 5}, "accounts": {"name": "Ele geçti"}}
        ids = {"transactions": spent, "recurring": rule, "goals": goal, "goal_entries": entry, "assets": asset, "trades": trade, "accounts": 2}
        before = [self.sql(f"SELECT * FROM {table}") for table in kept]
        for sharing, (role, (member_id, cookie)) in itertools.product((0, 1), people.items()):
            self.sql("UPDATE members SET sharing = ? WHERE id = 1", sharing)
            own = {**movement, "member_id": member_id}
            attempts = [(method, f"/api/{name}/{ids[name]}", change[name] if method == "PUT" else None) for name in ids for method in ("PUT", "DELETE")]
            attempts += [
                ("PUT", f"/api/transactions/{spent}", {**own, "title": "Ele geçti", "transaction_date": today}),
                ("POST", "/api/transactions", {**movement, "title": "Onun adına", "transaction_date": today}),
                ("POST", "/api/transactions", {**own, "title": "Onun hesabından", "transaction_date": today}),
                ("POST", f"/api/recurring/{rule}/post", {}), ("POST", f"/api/recurring/{rule}/skip", {}),
                ("POST", "/api/recurring", {**own, "title": "Onun hesabından", "frequency": "monthly", "next_date": today}),
                ("POST", "/api/goals", {"name": "Onun adına", "target_minor": 5, "member_id": 1}),
                ("POST", "/api/goals", {"name": "Onun hesabı", "target_minor": 5, "member_id": member_id, "account_id": 2}),
                ("POST", "/api/goal_entries", {"goal_id": goal, "amount_minor": 5, "entry_date": today}),
                ("POST", "/api/assets", {"name": "Onun adına", "asset_type": "fon", "owner_member_id": 1}),
                ("POST", "/api/assets", {"name": "Onun hesabı", "asset_type": "fon", "owner_member_id": member_id, "account_id": 2}),
                ("POST", "/api/trades", {"asset_id": asset, "trade_type": "buy", "trade_date": today, "quantity_micro": 1, "price_minor": 5}),
                ("POST", "/api/prices", {"asset_id": asset, "price_date": today, "price_minor": 5})]
            if role != "Düzenleyen" or not sharing:  # aile parasını yöneten, gördüğü harcamanın iadesini ortak hesaba yazabilir
                attempts.append(("POST", "/api/transactions", {**own, "title": "Onun iadesi", "transaction_date": today,
                                                               "transaction_type": "refund", "refund_of": spent, "account_id": 1}))
            for method, path, payload in attempts:
                with self.subTest(sharing=sharing, role=role, method=method, path=path, payload=payload):
                    status, body, _ = self.call(method, path, payload, cookie)
                    self.assertIn(status, (400, 403, 404), body)
                    self.assertNotIn("Gizli", json.dumps(body, ensure_ascii=False))
        self.assertEqual([self.sql(f"SELECT * FROM {table}") for table in kept], before)

    def test_errors_do_not_name_hidden_accounts(self) -> None:
        self.admin()
        member_id, cookie = self.member("Deniz", 3)
        self.sql("INSERT INTO accounts (name, kind, owner_member_id) VALUES ('Deniz cüzdan', 'nakit', ?)", member_id)
        own = self.sql("SELECT id FROM accounts WHERE name = 'Deniz cüzdan'")[0][0]
        status, rule, _ = self.call("POST", "/api/recurring", {"title": "x", "amount_minor": 100, "transaction_type": "transfer", "member_id": member_id,
                                    "account_id": own, "target_account_id": 2, "frequency": "monthly", "next_date": date.today().isoformat()}, cookie)
        self.assertEqual(status, 201, rule)
        self.sql("UPDATE accounts SET active = 0 WHERE id = 2")
        status, answer, _ = self.call("POST", f"/api/recurring/{rule['id']}/post", {}, cookie)
        self.assertEqual(status, 409)
        self.assertNotIn("vadesiz", answer["error"])

    def test_first_password_needs_the_code_from_the_log(self) -> None:
        self.admin()
        self.sql("UPDATE members SET pin_hash = NULL, has_password = 0")  # indirilen yedekte giriş bilgisi yoktur
        output = io.StringIO()
        with mock.patch.object(config, "HOST", "0.0.0.0"), contextlib.redirect_stdout(output):
            server.prepare()
            server.prepare()  # yeniden açılış, yazılmış kodu geçersiz kılmaz
            codes = re.findall(r"kod: (\d{6})", output.getvalue())
            self.assertEqual(len(codes), 1)
            with db.database() as connection:
                self.assertTrue(access.needs_login_code(connection, 1))
            given = {"member_id": 1, "new_pin": "yeni-sifre"}
            self.assertEqual(self.call("POST", "/api/session", {**given, "code": "yanlis"})[0], 401)
            self.assertEqual(self.call("POST", "/api/session", {**given, "code": codes[0]})[0], 200)

    def test_network_service_without_an_admin_does_not_open_without_a_pin(self) -> None:
        self.sql("UPDATE members SET role_id = 1, pin_hash = NULL")
        self.sql("UPDATE members SET pin_hash = ? WHERE id = 2", access.hash_pin("4321"))
        with mock.patch.object(config, "HOST", "0.0.0.0"):
            self.assertEqual(self.call("POST", "/api/session", {"member_id": 1})[0], 403)
            with db.database() as connection:
                codes = access.clear_admin_secrets(connection)
            self.assertEqual([name for name, _ in codes], ["Elif"])
            self.assertEqual(self.call("POST", "/api/session", {"member_id": 1, "new_pin": "5678", "code": codes[0][1]})[0], 200)

    def test_removed_pin_can_be_set_again_without_an_admin(self) -> None:
        self.sql("UPDATE members SET role_id = 1, pin_hash = ?", access.hash_pin("4321"))
        for host in ("127.0.0.1", "0.0.0.0"):
            with self.subTest(host=host), mock.patch.object(config, "HOST", host):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    server.reset_pin("Elif")
                code = re.search(r"kod: (\d{6})", output.getvalue())
                self.assertIsNotNone(code, output.getvalue())
                self.assertTrue(self.call("GET", "/api/session")[1]["members"][0]["needs_code"])
                self.assertEqual(self.call("POST", "/api/session", {"member_id": 1})[0], 409)
                self.assertEqual(self.call("POST", "/api/session", {"member_id": 1, "new_pin": "5678", "code": code[1]})[0], 200)

    def test_recovery_page_lets_the_browser_say_where_the_form_is_from(self) -> None:
        def policy() -> str:
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request("GET", "/")
            answer = connection.getresponse()
            answer.read()
            connection.close()
            return ", ".join(answer.headers.get_all("Referrer-Policy"))

        self.assertEqual(policy(), "no-referrer")
        with mock.patch.object(recovery, "problem", recovery.BROKEN):
            self.assertEqual(policy(), "same-origin")


if __name__ == "__main__":
    unittest.main()
