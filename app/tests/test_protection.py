"""Sentetik 2FA ve güvenlik olayları regresyonları."""

from __future__ import annotations

import base64
import contextlib
import http.client
import io
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

SERVER_DIR = Path(__file__).resolve().parents[1] / "src" / "server"
sys.path.insert(0, str(SERVER_DIR))

import access
import config
import db
import second_factor
import security_log
import server
import test_server  # sınıflar adıyla alınmaz; alınsaydı testleri burada bir daha çalışırdı
import vault
import web

ADMIN = "gizli123"
PIN = "482915"


class ProtectionCase(unittest.TestCase):
    """Yönetici Elif (1) ve PIN'li üye Mert (2)."""
    tearDown = test_server.TransactionApiTests.tearDown
    call = lambda self, *args, **kwargs: test_server.PrivacyTests.call(self, *args, **kwargs)
    first_admin = test_server.MemberAdminTests.first_admin
    settings = test_server.MemberAdminTests.settings
    login = test_server.MemberAdminTests.login

    def setUp(self) -> None:
        test_server.TransactionApiTests.setUp(self)
        quick = mock.patch.object(access, "PIN_ITERATIONS", 1000)  # özetin yavaşlığı burada denenmiyor
        quick.start()
        self.addCleanup(quick.stop)
        security_log._queue.clear()
        self.admin = self.first_admin()
        self.mert = self.ok(self.login(2, new_pin=PIN))[1]
        self.clock = time.time()

    def ok(self, answer: tuple, status: int = 200) -> tuple:
        self.assertEqual(answer[0], status, answer[1])
        return answer[1], answer[2]

    def refused(self, answer: tuple, *statuses: int) -> dict:
        self.assertIn(answer[0], statuses, answer[1])
        self.assertEqual(answer[2], "", "reddedilen girişte çerez verilmez")
        return answer[1]

    def later(self, seconds: float) -> None:
        """Doğrulama kodlarının saatini ileri (ya da geri) alır."""
        self.clock += seconds

    def code(self, secret: str, shift: int = 0) -> str:
        return second_factor.code_at(secret, int(self.clock) // 30 + shift)

    def turn_on(self, cookie: str, password: str) -> tuple[str, list[str]]:
        patcher = mock.patch.object(second_factor.time, "time", lambda: self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)
        secret = self.ok(self.call("POST", "/api/me/second-factor", {"password": password}, cookie))[0]["secret"]
        codes = self.ok(self.call("POST", "/api/me/second-factor/confirm", {"code": self.code(secret)}, cookie))[0]["backup_codes"]
        self.later(60)  # kurulumda kullanılan kodun dilimi geçsin
        return secret, codes

    def events(self, cookie: str | None = None) -> list[dict]:
        return self.ok(self.call("GET", "/api/security-events", cookie=cookie or self.admin))[0]

    def kinds(self) -> list[str]:
        return [event["kind"] for event in self.events()]


class SecondFactorTests(ProtectionCase):
    def test_codes_match_the_published_examples(self) -> None:
        secret = base64.b32encode(b"12345678901234567890").decode()
        for moment, code in ((59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"),
                             (2000000000, "279037"), (20000000000, "353130")):
            self.assertEqual(second_factor.code_at(secret, moment // 30), code)

    def test_the_password_alone_no_longer_opens_a_session(self) -> None:
        secret, _ = self.turn_on(self.mert, PIN)
        answer = self.refused(self.login(2, pin=PIN), 401)
        self.assertTrue(answer["second_factor"])
        for odd in (None, "", 0, 123456, [], ["123456"], {"a": 1}, True, "١٢٣٤٥٦", "12345", "1234567", "' OR 1=1 --", "0" * 5000):
            with self.subTest(odd=str(odd)[:20]):
                self.refused(self.login(2, pin=PIN, otp=odd), 400, 401)
                access.SESSIONS.forgive(2)
        # Şifre yanlışken kodun doğru olup olmadığı söylenmez ve kod harcanmaz.
        self.assertNotIn("second_factor", self.refused(self.login(2, pin="000111", otp=self.code(secret)), 401))
        self.ok(self.login(2, pin=PIN, otp=self.code(secret)))

    def test_a_seen_code_cannot_be_used_again(self) -> None:
        secret, _ = self.turn_on(self.mert, PIN)
        code = self.code(secret)
        self.ok(self.login(2, pin=PIN, otp=f" {code[:3]} {code[3:]} "))
        self.refused(self.login(2, pin=PIN, otp=code), 401)
        self.refused(self.login(2, pin=PIN, otp=self.code(secret, -1)), 401)  # daha eski dilim de geçmez
        self.ok(self.login(2, pin=PIN, otp=self.code(secret, 1)))
        self.later(-600)  # cihazın saati geri alınsa da eski kodlar geçmez
        self.refused(self.login(2, pin=PIN, otp=self.code(secret)), 401)

    def test_only_neighbouring_time_slots_are_accepted(self) -> None:
        secret, _ = self.turn_on(self.mert, PIN)
        for shift in (-3, -2, 2, 3, 2880):
            self.refused(self.login(2, pin=PIN, otp=self.code(secret, shift)), 401)
            access.SESSIONS.forgive(2)
        self.ok(self.login(2, pin=PIN, otp=self.code(secret, 1)))

    def test_the_same_code_sent_twice_at_once_opens_one_session(self) -> None:
        secret, backup = self.turn_on(self.mert, PIN)
        for code in (self.code(secret), backup[0]):
            with ThreadPoolExecutor(8) as pool:
                answers = list(pool.map(lambda _: self.login(2, pin=PIN, otp=code)[0], range(8)))
            self.assertEqual(answers.count(200), 1, answers)
            access.SESSIONS.forgive(2)

    def test_backup_code_works_once_in_any_writing(self) -> None:
        _, backup = self.turn_on(self.mert, PIN)
        self.assertEqual((len(backup), len(set(backup))), (10, 10))
        self.ok(self.login(2, pin=PIN, otp=backup[3].lower().replace("-", " ")))
        self.refused(self.login(2, pin=PIN, otp=backup[3]), 401)
        event = self.events()[0]
        self.assertEqual((event["kind"], event["member"], event["detail"]), ("backup_code_used", "Mert", "9"))
        cookie = self.ok(self.login(2, pin=PIN, otp=backup[4]))[1]
        self.assertEqual(self.settings(cookie)["second_factor"], {"on": True, "backup_left": 8})
        # Başka üyenin yedek kodu işe yaramaz; kodlar üyenin kendi anahtarına bağlıdır.
        _, admin_codes = self.turn_on(self.admin, ADMIN)
        self.refused(self.login(2, pin=PIN, otp=admin_codes[0]), 401)

    def test_neither_codes_nor_keys_are_shown_or_stored_openly_again(self) -> None:
        secret, backup = self.turn_on(self.mert, PIN)
        cookie = self.ok(self.login(2, pin=PIN, otp=self.code(secret)))[1]
        self.call("POST", "/api/backups", cookie=self.admin)
        seen = [self.call("GET", path, cookie=who)[1] for who in (cookie, self.admin)
                for path in ("/api/settings", "/api/session", "/api/export", "/api/security-events", "/api/backups")]
        text = json.dumps([body if not isinstance(body, bytes) else body.decode("utf-8", "replace") for body in seen])
        self.assertNotIn(secret, text)
        name = self.call("GET", "/api/backups", cookie=self.admin)[1][0]["name"]
        downloaded = self.call("GET", f"/api/backups/{name}", cookie=self.admin)[1]
        self.assertTrue(downloaded.startswith(b"SQLite format"))
        for code in backup:
            self.assertNotIn(code, text)
            for data in (downloaded, *(path.read_bytes() for path in config.DATA_DIR.rglob("*.sqlite3*"))):
                self.assertNotIn(code.encode(), data)
                self.assertNotIn(code.replace("-", "").encode(), data)
        self.assertNotIn(secret.encode(), downloaded)
        # Bir üye başkasının iki adımlı giriş kullanıp kullanmadığını görmez; yönetici görür.
        self.assertEqual([m["second_factor"] for m in self.settings(cookie)["members"]], [None, True])
        self.assertEqual([m["second_factor"] for m in self.settings(self.admin)["members"]], [False, True])

    def test_guessing_codes_is_stopped_and_the_right_password_does_not_reset_the_count(self) -> None:
        secret, _ = self.turn_on(self.mert, PIN)
        right = {self.code(secret, shift) for shift in (-1, 0, 1)}
        wrong = [code for code in (f"{number:06d}" for number in range(20)) if code not in right]
        answers = [self.login(2, pin=PIN, otp=code)[0] for code in wrong[:8]]
        self.assertEqual(answers[:5], [401] * 5)
        self.assertEqual(set(answers[5:]), {429})
        self.refused(self.login(2, pin=PIN, otp=self.code(secret)), 429)  # beklerken doğru kod da geçmez
        self.assertIn(("lockout", "Mert", "code:1"), [(e["kind"], e["member"], e["detail"]) for e in self.events()])
        self.assertEqual(self.settings(self.admin)["lockout"]["member"], "Mert")
        self.ok(self.call("DELETE", "/api/members/2/second-factor", cookie=self.admin))  # yönetici kaldırınca bekleme de biter
        self.ok(self.login(2, pin=PIN))

    def test_an_open_screen_is_not_enough_to_change_it(self) -> None:
        """Açık bırakılmış oturumu bulan kişi şifreyi bilmeden açamaz, kapatamaz, yedek kod alamaz."""
        for body in ({}, {"password": "yanlis"}, {"password": None}, [], "x"):
            self.refused(self.call("POST", "/api/me/second-factor", body, self.mert), 400, 401)
        access.SESSIONS.forgive(2)
        secret, backup = self.turn_on(self.mert, PIN)
        for step in ("codes", "off"):
            for body in ({"code": self.code(secret)}, {"password": PIN}, {"password": PIN, "code": "000000"}, {"password": "yanlis", "code": backup[0]}):
                self.refused(self.call("POST", f"/api/me/second-factor/{step}", body, self.mert), 400, 401)
                access.SESSIONS.forgive(2)
        fresh = self.ok(self.call("POST", "/api/me/second-factor/codes", {"password": PIN, "code": backup[0]}, self.mert))[0]["backup_codes"]
        self.refused(self.login(2, pin=PIN, otp=backup[1]), 401)  # eskiler geçmez
        self.ok(self.call("POST", "/api/me/second-factor/off", {"password": PIN, "code": fresh[0]}, self.mert))
        self.ok(self.login(2, pin=PIN))
        self.refused(self.call("POST", "/api/me/second-factor/off", {"password": PIN, "code": fresh[1]}, self.mert), 409)

    def test_setup_needs_the_phone_before_anything_changes(self) -> None:
        self.refused(self.call("POST", "/api/me/second-factor/confirm", {"code": "123456"}, self.mert), 409)
        secret = self.ok(self.call("POST", "/api/me/second-factor", {"password": PIN}, self.mert))[0]["secret"]
        self.refused(self.call("POST", "/api/me/second-factor/confirm", {"code": "12"}, self.mert), 400)
        # Başka üye bu kurulumu kendi hesabında onaylayamaz.
        self.refused(self.call("POST", "/api/me/second-factor/confirm", {"code": second_factor.code_at(secret, int(time.time()) // 30)}, self.admin), 409)
        self.ok(self.login(2, pin=PIN))  # yarım kalan kurulum kimseyi dışarıda bırakmaz
        newer = self.ok(self.call("POST", "/api/me/second-factor", {"password": PIN}, self.mert))[0]["secret"]
        self.assertNotEqual(secret, newer)
        self.refused(self.call("POST", "/api/me/second-factor/confirm", {"code": second_factor.code_at(secret, int(time.time()) // 30)}, self.mert), 400)
        second_factor._waiting[2] = (newer, time.monotonic() - 1)  # süre doldu
        self.refused(self.call("POST", "/api/me/second-factor/confirm",
                               {"code": second_factor.code_at(newer, int(time.time()) // 30)}, self.mert), 409)
        self.assertFalse(self.settings(self.mert)["second_factor"]["on"])

    def test_turning_it_on_closes_sessions_opened_with_the_password_alone(self) -> None:
        other = self.ok(self.login(2, pin=PIN))[1]
        self.turn_on(self.mert, PIN)
        self.assertEqual(self.call("GET", "/api/settings", cookie=other)[0], 401)
        self.assertEqual(self.call("GET", "/api/settings", cookie=self.mert)[0], 200)

    def test_login_started_before_it_was_turned_on_is_refused(self) -> None:
        """Şifre denetlenirken iki adımlı giriş açılırsa o istek oturum alamaz."""
        real = access.SESSIONS.require_pin

        def slow(*args, **kwargs):
            real(*args, **kwargs)
            with db.database() as connection:
                connection.execute("INSERT OR IGNORE INTO second_factors (member_id, secret, last_step, backup_codes) VALUES (2, ?, 0, '')",
                                   (base64.b32encode(b"x" * 20).decode(),))

        with mock.patch.object(access.SESSIONS, "require_pin", slow):
            answer = self.login(2, pin=PIN)
        self.assertNotEqual(answer[0], 200, answer)
        self.assertEqual(answer[2], "")

    def test_a_reset_pin_still_needs_the_phone(self) -> None:
        """Yönetici PIN'i sıfırlayınca verilen kod, iki adımlı girişi atlatmaz; kaldırmak ayrı bir iştir."""
        secret, _ = self.turn_on(self.mert, PIN)
        self.ok(self.call("DELETE", "/api/members/2/pin", cookie=self.admin))
        code = self.ok(self.call("POST", "/api/members/2/code", cookie=self.admin), 201)[0]["code"]
        self.assertTrue(self.refused(self.login(2, code=code, new_pin="736251"), 401)["second_factor"])
        self.ok(self.login(2, code=code, new_pin="736251", otp=self.code(secret)))
        self.assertTrue(self.refused(self.login(2, pin="736251"), 401)["second_factor"])

    def test_only_the_admin_removes_it_for_someone_else(self) -> None:
        self.turn_on(self.mert, PIN)
        for who in (None, self.mert):
            self.refused(self.call("DELETE", "/api/members/2/second-factor", cookie=who), 401, 403)
        self.refused(self.call("DELETE", "/api/members/99/second-factor", cookie=self.admin), 404)
        self.refused(self.call("DELETE", "/api/members/1/second-factor", cookie=self.admin), 400)
        self.ok(self.call("DELETE", "/api/members/2/second-factor", cookie=self.admin))
        self.refused(self.call("DELETE", "/api/members/2/second-factor", cookie=self.admin), 404)
        event = self.events()[0]
        self.assertEqual((event["kind"], event["member"], event["actor"]), ("second_factor_reset", "Mert", "Elif"))

    def test_only_signed_in_members_with_a_pin_can_set_it_up(self) -> None:
        for step in ("", "/confirm", "/codes", "/off"):
            self.refused(self.call("POST", f"/api/me/second-factor{step}", {"password": ADMIN, "code": "123456"}), 401)
        self.assertEqual(self.call("POST", "/api/me/second-factor/baska", {}, self.mert)[0], 404)

    def test_forgotten_admin_command_opens_the_way_back(self) -> None:
        self.turn_on(self.admin, ADMIN)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            server.reset_admin()
        code = re.search(r"\b(\d{6})\b", output.getvalue()).group(1)
        self.assertEqual(self.call("GET", "/api/settings", cookie=self.admin)[0], 401)  # açık oturum da düşer
        cookie = self.ok(self.login(1, code=code, new_pin="yeni-sifre-1"))[1]
        self.assertFalse(self.settings(cookie)["second_factor"]["on"])
        self.assertIn("admin_reset", [event["kind"] for event in self.events(cookie)])

    def test_restoring_a_backup_neither_removes_nor_brings_it(self) -> None:
        exported = self.ok(self.call("GET", "/api/export", cookie=self.admin))[0]
        clean = self.ok(self.call("POST", "/api/backups", cookie=self.admin), 201)[0]["name"]
        secret, _ = self.turn_on(self.mert, PIN)
        with_factor = self.ok(self.call("POST", "/api/backups", cookie=self.admin), 201)[0]["name"]
        self.ok(self.call("POST", f"/api/backups/{clean}/restore", cookie=self.admin))
        self.assertTrue(self.refused(self.login(2, pin=PIN), 401)["second_factor"], "eski yedek korumayı kaldırmamalı")
        self.admin = self.ok(self.login(1, pin=ADMIN))[1]
        self.ok(self.call("DELETE", "/api/members/2/second-factor", cookie=self.admin))
        self.ok(self.call("POST", f"/api/backups/{with_factor}/restore", cookie=self.admin))
        self.ok(self.login(2, pin=PIN))  # yedekteki eski anahtar geri gelmez
        self.assertNotIn("second_factors", json.dumps(exported))
        self.assertNotIn(secret, json.dumps(exported))

    def test_setup_address_fits_the_qr_code_for_any_name(self) -> None:
        secret = base64.b32encode(b"\xff" * 20).decode()
        for name in ("Elif", "Ğ" * 100, "😀" * 60, "a&secret=X&issuer=Y#?/", "%00" * 50):
            address = second_factor.setup_address(name, secret)
            self.assertLessEqual(len(address), 213, name)  # QR sürüm 10, orta düzeltme
            self.assertTrue(address.isascii())
            self.assertEqual((address.count("secret="), address.count("&"), address.count("?")), (1, 1, 1), name)


class SecurityLogTests(ProtectionCase):
    def test_only_the_admin_reads_it(self) -> None:
        self.assertEqual(self.call("GET", "/api/security-events")[0], 401)
        self.assertEqual(self.call("GET", "/api/security-events", cookie=self.mert)[0], 403)
        mine = self.settings(self.mert)
        self.assertFalse({"lockout", "record_problems"} & set(mine))
        self.assertIn("first_login", self.kinds())

    def test_what_happened_is_written_with_who_did_it(self) -> None:
        roles = {role["name"]: role["id"] for role in self.settings(self.admin)["roles"]}
        new = self.ok(self.call("POST", "/api/members", {"name": "Can"}, self.admin), 201)[0]["id"]
        member = next(m for m in self.settings(self.admin)["members"] if m["id"] == new)
        base = {"name": "Can", "monthly_income_minor": 0, "active": True, "version": member["version"], "new_password": "can-sifre-1"}
        self.ok(self.call("PUT", f"/api/members/{new}", {**base, "role_id": self.settings(self.admin)["members"][0]["role_id"]}, self.admin))
        version = next(m for m in self.settings(self.admin)["members"] if m["id"] == new)["version"]
        other = next(value for name, value in roles.items() if value not in (member["role_id"], self.settings(self.admin)["members"][0]["role_id"]))
        self.ok(self.call("PUT", f"/api/members/{new}", {**base, "role_id": other, "version": version, "new_password": None}, self.admin))
        self.ok(self.call("DELETE", f"/api/members/{new}", cookie=self.admin))
        self.ok(self.call("GET", "/api/export", cookie=self.admin))
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/export.xlsx", headers={"Cookie": self.admin})
        response = connection.getresponse()
        self.assertEqual((response.status, response.read()[:2]), (200, b"PK"))
        self.assertEqual(self.kinds()[:2], ["exported", "exported"])  # Excel de bütün kayıtları verir
        self.assertEqual(self.kinds()[1:7], ["exported", "member_deleted", "admin_role_taken", "secret_reset", "admin_role_given", "member_added"])
        for event in self.events()[2:7]:
            self.assertEqual((event["member"], event["actor"], event["device"]), ("Can", "Elif", "127.0.0.1"))

    def test_changed_role_rights_are_written_but_a_new_name_is_not(self) -> None:
        role = next(item for item in self.settings(self.admin)["roles"] if not item["is_admin"] and not item["see_budget"])
        self.ok(self.call("PUT", f"/api/roles/{role['id']}", {"name": "Çocuk", "version": role["version"]}, self.admin))
        self.assertNotIn("role_rights", self.kinds())
        version = next(item for item in self.settings(self.admin)["roles"] if item["id"] == role["id"])["version"]
        self.ok(self.call("PUT", f"/api/roles/{role['id']}", {"see_budget": True, "version": version}, self.admin))
        event = self.events()[0]
        self.assertEqual((event["kind"], event["member"], event["actor"], event["detail"]), ("role_rights", "", "Elif", "Çocuk"))

    def test_a_refused_change_leaves_no_line(self) -> None:
        before = self.kinds()
        self.refused(self.call("POST", "/api/members", {"name": "Elif"}, self.admin), 400, 409)
        self.refused(self.call("POST", "/api/members", {"name": "Can"}, self.mert), 403)
        self.refused(self.call("DELETE", "/api/members/1", cookie=self.admin), 400, 409)
        self.assertEqual(self.kinds(), before)

    def test_no_secret_or_amount_is_ever_written(self) -> None:
        self.login(2, pin="918273")
        self.call("POST", "/api/session", {"member_id": 2, "code": "564738", "new_pin": "918273"})
        self.ok(self.call("POST", "/api/transactions", test_server.TransactionApiTests.valid_transaction(title="Gizli hediye", amount_minor=987654), self.admin), 201)
        self.ok(self.call("PUT", "/api/me", {"pin": "551177", "current_pin": PIN}, self.mert))
        text = json.dumps(self.events(), ensure_ascii=False)
        for word in ("918273", "564738", "551177", PIN, ADMIN, "Gizli hediye", "987654"):
            self.assertNotIn(word, text)

    def test_flooding_wrong_logins_does_not_erase_the_rest(self) -> None:
        with db.database() as connection:
            for number in range(security_log.KEEP_LOCKOUTS + 50):
                security_log.add(connection, "lockout", 2, detail=f"code:{number}")
        self.assertIn("admin_created", [row["kind"] for row in self.rows()])
        self.assertEqual(sum(row["kind"] == "lockout" for row in self.rows()), security_log.KEEP_LOCKOUTS)
        with db.database() as connection:
            for _ in range(security_log.KEEP + 50):
                security_log.add(connection, "exported", 1)
        self.assertEqual(len(self.rows()), security_log.KEEP + security_log.KEEP_LOCKOUTS)

    def rows(self) -> list[dict]:
        with db.database() as connection:
            return [dict(row) for row in connection.execute("SELECT * FROM security_events")]

    def test_a_locked_database_does_not_break_the_answer(self) -> None:
        security_log.later("exported", 1)
        with mock.patch.object(security_log, "_insert", side_effect=OSError("disk")), contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(self.call("GET", "/api/session")[0], 200)
            for _ in range(100):  # bu yanıttan sonra yazılmaya çalışılır
                if said.getvalue().endswith("OSError\n") and security_log._queue:
                    break
                time.sleep(0.02)
        self.assertIn("yazılamadı", said.getvalue())
        self.assertEqual(self.call("GET", "/api/session")[0], 200)  # sonraki istekte, yanıt gittikten sonra yazılır
        for _ in range(100):
            if "exported" in self.kinds():
                break
            time.sleep(0.02)
        self.assertEqual(self.kinds().count("exported"), 1)

    def test_the_log_stays_out_of_exports_and_downloaded_backups(self) -> None:
        exported = json.dumps(self.ok(self.call("GET", "/api/export", cookie=self.admin))[0])
        self.assertNotIn("first_login", exported)
        name = self.ok(self.call("POST", "/api/backups", cookie=self.admin), 201)[0]["name"]
        self.assertNotIn(b"first_login", self.call("GET", f"/api/backups/{name}", cookie=self.admin)[1])
        self.ok(self.call("DELETE", f"/api/backups/{name}", cookie=self.admin))
        self.assertEqual(self.kinds()[:3], ["backup_deleted", "backup_downloaded", "backup_taken"])
        self.assertEqual({event["member"] for event in self.events()[:3]}, {"Elif"})

    def test_restore_cannot_rewrite_the_log(self) -> None:
        name = self.ok(self.call("POST", "/api/backups", cookie=self.admin), 201)[0]["name"]
        self.login(2, pin="918273")
        self.ok(self.call("GET", "/api/export", cookie=self.admin))
        before = len(self.events())
        self.ok(self.call("POST", f"/api/backups/{name}/restore", cookie=self.admin))
        self.admin = self.ok(self.login(1, pin=ADMIN))[1]
        events = self.events()
        self.assertEqual(len(events), before + 1)
        self.assertEqual((events[0]["kind"], events[0]["member"]), ("restored", "Elif"))
        self.assertIn("exported", self.kinds())

    def test_a_new_device_is_told_once(self) -> None:
        with mock.patch.object(web.RequestHandler, "address_string", lambda _: "x"):
            self.ok(self.login(2, pin=PIN))
        self.assertNotIn("new_device", self.kinds())
        access.SESSIONS._known.clear()
        self.ok(self.login(2, pin=PIN))
        self.ok(self.login(2, pin=PIN))
        self.assertEqual(self.kinds().count("new_device"), 1)


@unittest.skipIf(vault.sqlcipher is None, "app/requirements.txt kurulu değil")
class SealedTests(unittest.TestCase):
    """Şifreli kayıtlarda iki adımlı giriş."""
    setUp, tearDown = test_server.EncryptionTests.setUp, test_server.EncryptionTests.tearDown
    call, first_admin, settings, login = (lambda self, *a, **k: test_server.PrivacyTests.call(self, *a, **k)), test_server.MemberAdminTests.first_admin, test_server.MemberAdminTests.settings, test_server.MemberAdminTests.login
    turn_on_encryption = test_server.EncryptionTests.turn_on

    def test_unlocking_the_records_does_not_skip_the_code(self) -> None:
        admin, recovery = self.turn_on_encryption()
        secret = self.call("POST", "/api/me/second-factor", {"password": "gizli123"}, admin)[1]["secret"]
        moment = time.time()  # saat sabit: kodun 30 saniyelik dilimi istek yoldayken değişmesin
        clock = mock.patch.object(second_factor.time, "time", lambda: moment)
        clock.start()
        self.addCleanup(clock.stop)
        step = int(moment) // 30
        self.assertEqual(self.call("POST", "/api/me/second-factor/confirm", {"code": second_factor.code_at(secret, step - 1)}, admin)[0], 200)
        vault.set_key(None)
        access.SESSIONS.clear()
        status, body, cookie = self.call("POST", "/api/unlock", {"secret": "gizli123"})
        self.assertEqual((status, body["member_id"], cookie), (200, None, ""))
        status, body, cookie = self.login(1, pin="gizli123")
        self.assertEqual((status, body["second_factor"], cookie), (401, True, ""))
        self.assertEqual(self.login(1, pin="gizli123", otp=second_factor.code_at(secret, step + 1))[0], 200)
        # Anahtar da dosyada okunur durmaz.
        for path in config.DATA_DIR.rglob("*"):
            if path.is_file():
                self.assertNotIn(secret.encode(), path.read_bytes(), path.name)



class AdditionalFactorTests(ProtectionCase):
    def test_self_renew_keeps_sessions_but_disabling_closes_other_sessions(self):
        _, codes = self.turn_on(self.mert, PIN)
        other = self.ok(self.login(2, pin=PIN, otp=codes[0]))[1]
        renewed = self.ok(self.call("POST", "/api/me/second-factor/codes",
                                   {"password": PIN, "code": codes[1]}, self.mert))[0]["backup_codes"]
        self.assertEqual(self.call("GET", "/api/settings", cookie=other)[0], 200)
        self.assertTrue(self.settings(self.mert)["second_factor"]["on"])
        self.ok(self.call("POST", "/api/me/second-factor/off",
                          {"password": PIN, "code": renewed[0]}, self.mert))
        self.assertEqual(self.call("GET", "/api/settings", cookie=other)[0], 401)
        self.assertFalse(self.settings(self.mert)["second_factor"]["on"])
        self.ok(self.login(2, pin=PIN))

    def test_admin_reset_ends_target_sessions_but_not_admin_session(self):
        _, codes = self.turn_on(self.mert, PIN)
        other = self.ok(self.login(2, pin=PIN, otp=codes[0]))[1]
        self.ok(self.call("DELETE", "/api/members/2/second-factor", cookie=self.admin))
        for session in (self.mert, other):
            self.assertEqual(self.call("GET", "/api/settings", cookie=session)[0], 401)
        self.assertEqual(self.call("GET", "/api/settings", cookie=self.admin)[0], 200)
        self.assertFalse(self.settings(self.ok(self.login(2, pin=PIN))[1])["second_factor"]["on"])

    def test_legacy_separate_admin_remains_supported_but_enrollment_is_for_members(self):
        with db.database() as connection:
            connection.execute("INSERT INTO admin_account(id,name,password_hash) VALUES (1,?,?)",
                               ("QA ayrı yönetici", access.hash_password("QA-legacy-admin")))
        legacy = self.ok(self.call("POST", "/api/session",
                                   {"member_id": 0, "password": "QA-legacy-admin"}))[1]
        self.assertIsNone(self.settings(legacy)["second_factor"])
        self.assertTrue(self.settings(legacy)["is_admin"])
        self.refused(self.call("POST", "/api/me/second-factor",
                               {"password": "QA-legacy-admin"}, legacy), 409)
        self.turn_on(self.mert, PIN)
        self.ok(self.call("DELETE", "/api/members/2/second-factor", cookie=legacy))
        self.assertEqual(self.call("GET", "/api/settings", cookie=self.mert)[0], 401)
        self.ok(self.login(2, pin=PIN))

    def test_setup_is_bound_to_the_initiating_session(self):
        other = self.ok(self.login(2, pin=PIN))[1]
        body = self.ok(self.call("POST", "/api/me/second-factor", {"password": PIN}, self.mert))[0]
        secret = body["secret"]
        step = int(time.time()) // 30
        self.refused(self.call("POST", "/api/me/second-factor/confirm",
                              {"code": second_factor.code_at(secret, step)}, other), 409)
        self.ok(self.call("POST", "/api/me/second-factor/confirm",
                          {"code": second_factor.code_at(secret, step)}, self.mert))

    def test_cancel_removes_only_own_pending_setup(self):
        body = self.ok(self.call("POST", "/api/me/second-factor", {"password": PIN}, self.mert))[0]
        secret = body["secret"]
        step = int(time.time()) // 30
        other = self.ok(self.login(2, pin=PIN))[1]
        self.ok(self.call("POST", "/api/me/second-factor/cancel", {"setup_id": body["setup_id"]}, other))
        self.ok(self.call("POST", "/api/me/second-factor/cancel", {"setup_id": body["setup_id"]}, self.mert))
        self.refused(self.call("POST", "/api/me/second-factor/confirm",
                              {"code": second_factor.code_at(secret, step)}, self.mert), 409)

    def test_only_admin_security_events_even_when_no_account(self):
        self.assertIn(self.call("GET", "/api/security-events")[0], (401, 403))
        self.assertEqual(self.call("GET", "/api/security-events", cookie=self.mert)[0], 403)

class FactorMigrationTests(unittest.TestCase):
    def test_40_and_local_41_upgrade(self):
        path = Path(__file__).resolve().parents[1] / "migrations" / "042_second_factor_and_security_events.sql"
        for adopted in (False, True):
            with self.subTest(adopted=adopted), contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as cn:
                db.apply_migrations(cn, upto=40)
                cn.execute("INSERT INTO members (id,name) VALUES (1,'QA')")
                if adopted:
                    cn.executescript(path.read_text(encoding="utf-8"))
                    cn.execute("PRAGMA user_version=41")
                    cn.execute("INSERT INTO second_factors(member_id,secret) VALUES (1,'synthetic')")
                db.apply_migrations(cn)
                self.assertEqual(cn.execute("PRAGMA user_version").fetchone()[0], db.latest_version())
                self.assertEqual(cn.execute("SELECT COUNT(*) FROM second_factors").fetchone()[0], int(adopted))
                self.assertEqual(cn.execute("SELECT name FROM members WHERE id=1").fetchone()[0],"QA")
                self.assertEqual(cn.execute("PRAGMA integrity_check").fetchone()[0],"ok")
