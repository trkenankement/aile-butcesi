"""Yerel sağlık ve disk ön denetimleri: yalnız sentetik kayıtlar."""
from __future__ import annotations

import contextlib
import hashlib
import io
import shutil
import unittest
from unittest import mock

import test_server
import checkup
import clock
import config
import db
import server
import web
import vault


class HealthCase(unittest.TestCase):
    tearDown = test_server.TransactionApiTests.tearDown
    call = lambda self, *args, **kwargs: test_server.PrivacyTests.call(self, *args, **kwargs)
    first_admin = test_server.MemberAdminTests.first_admin
    settings = test_server.MemberAdminTests.settings
    login = test_server.MemberAdminTests.login

    def setUp(self):
        test_server.TransactionApiTests.setUp(self)
        self.addCleanup(setattr, checkup, "problems", [])
        self.addCleanup(setattr, checkup, "_last_checked", None)
        checkup.problems = []
        checkup._last_checked = None
        self.admin = self.first_admin()
        status, _, self.member = self.login(2, new_pin="482915")
        self.assertEqual(status, 200)


class HealthTests(HealthCase):
    def test_health_tells_nothing_and_is_not_logged(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            self.assertEqual(self.call("GET", "/api/health")[:2], (200, {"ok": True}))
        self.assertEqual(output.getvalue(), "")
        for method, path in (("POST", "/api/health"), ("DELETE", "/api/health"), ("GET", "/api/health/"), ("GET", "/api/health?x=1")):
            self.assertNotEqual(self.call(method, path)[0], 200)

    def test_health_keeps_the_network_rules(self):
        with mock.patch.object(config, "INGRESS_PROXY", "172.30.32.2"):
            self.assertEqual(self.call("GET", "/api/health")[0], 403)
        result = test_server.HomeAssistantTests.call(self, "GET", "/api/health", Host="other.invalid")
        self.assertEqual(result[0], 421)

    def test_health_works_while_records_are_locked_or_damaged(self):
        with mock.patch.object(vault, "locked", return_value=True), mock.patch.object(web, "database", side_effect=AssertionError("health must not open records")):
            self.assertEqual(self.call("GET", "/api/health")[:2], (200, {"ok": True}))
        with mock.patch.object(web.recovery, "problem", "synthetic damage"), mock.patch.object(web, "database", side_effect=AssertionError("health must not open records")):
            self.assertEqual(self.call("GET", "/api/health")[:2], (200, {"ok": True}))


class CheckupTests(HealthCase):
    def test_healthy_records_give_no_warning(self):
        status, _, _ = self.call("POST", "/api/transactions", test_server.TransactionApiTests.valid_transaction(), self.admin)
        self.assertEqual(status, 201)
        checkup.run()
        self.assertEqual(checkup.problems, [])
        self.assertEqual(self.settings(self.admin)["record_problems"], [])
        self.assertNotIn("record_problems", self.settings(self.member))

    def test_outside_damage_is_found_and_shown_only_to_the_admin(self):
        status, row, _ = self.call("POST", "/api/transactions", test_server.TransactionApiTests.valid_transaction(), self.admin)
        self.assertEqual(status, 201)
        with db.database() as connection:
            connection.commit()
            connection.execute("PRAGMA foreign_keys = OFF")
            connection.execute("UPDATE transactions SET category_id = 9999 WHERE id = ?", (row["id"],))
        def records():
            with db.database() as connection:
                return [tuple(r) for r in connection.execute("SELECT * FROM transactions")]
        before = records()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            checkup.run()
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(checkup.problems, ["1 kayıt, artık bulunmayan bir üyeye, hesaba ya da kategoriye bağlı"])
        self.assertEqual(self.settings(self.admin)["record_problems"], checkup.problems)
        self.assertNotIn("record_problems", self.settings(self.member))
        self.assertEqual(records(), before)
        with mock.patch.object(vault, "locked", return_value=True):
            checkup.run()
        self.assertEqual(checkup.problems, [])

    def test_records_are_checked_once_a_day_while_the_app_stays_open(self):
        with mock.patch.object(clock, "today", side_effect=["2026-03-01"] * 5 + ["2026-03-02"] * 5), mock.patch.object(checkup, "find", return_value=[]) as find:
            for _ in range(10):
                checkup.run(force=False)
            self.assertEqual(find.call_count, 2)

    def test_a_full_disk_is_told_before_anything_changes(self):
        def snapshot():
            return {str(p.relative_to(config.DATA_DIR)): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in config.DATA_DIR.rglob("*") if p.is_file()}
        before = snapshot()
        usage = shutil.disk_usage(config.DATA_DIR)
        with mock.patch.object(db.shutil, "disk_usage", return_value=usage._replace(free=3 * 1024 * 1024)):
            status, body, _ = self.call("POST", "/api/backups", cookie=self.admin)
        self.assertEqual(status, 507, body)
        self.assertIn("Diskte yeterli", body["error"])
        self.assertEqual(snapshot(), before)
        with mock.patch.object(db.shutil, "disk_usage", side_effect=OSError("/private/path")):
            status, body, _ = self.call("POST", "/api/backups", cookie=self.admin)
        self.assertEqual(status, 507, body)
        self.assertNotIn("private", str(body))
        self.assertEqual(snapshot(), before)
    def test_low_disk_refuses_restore_preview_and_write(self):
        status, exported, _ = self.call("GET", "/api/export", cookie=self.admin)
        self.assertEqual(status, 200)
        before = config.DATABASE_PATH.read_bytes()
        usage = shutil.disk_usage(config.DATA_DIR)
        with mock.patch.object(db.shutil, "disk_usage", return_value=usage._replace(free=3 * 1024 * 1024)):
            for path in ("/api/restore?dry_run=1", "/api/restore"):
                status, body, _ = self.call("POST", path, exported, self.admin)
                self.assertEqual(status, 507, body)
        self.assertEqual(config.DATABASE_PATH.read_bytes(), before)

    def test_restore_removes_stale_health_result(self):
        status, exported, _ = self.call("GET", "/api/export", cookie=self.admin)
        self.assertEqual(status, 200)
        checkup.problems = ["synthetic stale warning"]
        self.assertEqual(self.call("POST", "/api/restore", exported, self.admin)[0], 200)
        self.assertEqual(checkup.problems, [])
        self.assertIsNone(checkup._last_checked)


class EncryptionDiskTests(unittest.TestCase):
    setUp = test_server.EncryptionTests.setUp
    tearDown = test_server.EncryptionTests.tearDown
    call = test_server.EncryptionTests.call
    first_admin = test_server.EncryptionTests.first_admin

    def test_low_disk_prevents_encryption_conversion(self):
        if not vault.sqlcipher:
            self.skipTest("SQLCipher unavailable")
        admin = self.first_admin()
        status, body, _ = self.call("POST", "/api/encryption", {"password": "gizli123"}, admin)
        self.assertEqual(status, 200)
        recovery = body["recovery_key"]
        before = config.DATABASE_PATH.read_bytes()
        usage = shutil.disk_usage(config.DATA_DIR)
        with mock.patch.object(db.shutil, "disk_usage", return_value=usage._replace(free=3 * 1024 * 1024)):
            status, response, _ = self.call("POST", "/api/encryption/confirm", {"last": recovery[-4:], "understood": True}, admin)
        self.assertEqual(status, 507, response)
        self.assertEqual(config.DATABASE_PATH.read_bytes(), before)
        self.assertFalse(vault.key_file().exists())
        self.assertTrue(vault.is_plain(config.DATABASE_PATH))