"""Restore rejects semantic corruption without touching the current database."""
import copy
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

import test_server
import db
import vault
import http.client


class BackupSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_server.TransactionApiTests("test_export_and_json_restore_round_trip")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.temp_dir = self.fixture.temp_dir
        self.raw = self.fixture.raw
        self.json_request = self.fixture.json_request
        self.valid_transaction = self.fixture.valid_transaction


    def test_semantic_backup_corruption_json_and_sqlite(self):
        test_server.seed_fixture()
        # Both linked and free-standing refunds are deliberately valid negative
        # expenses. Old export data can contain either.
        _, created = self.json_request("POST", "/api/transactions", self.valid_transaction())
        for ref in (created["id"], None):
            data = self.valid_transaction(transaction_type="refund", amount_minor=100, refund_of=ref)
            self.assertEqual(self.json_request("POST", "/api/transactions", data)[0], 201)
        original = json.loads(self.raw("GET", "/api/export")[1])
        tables = original["tables"]
        income = next(row for row in tables["transactions"] if row["transaction_type"] == "income")
        rid = income["id"]
        cases = [
            ("members", tables["members"][0]["id"], "name", "   "),
            ("accounts", tables["accounts"][0]["id"], "name", " " + chr(0x200b) + " "),
            ("transactions", rid, "title", "   "),
            ("transactions", rid, "amount_minor", 0),
            ("transactions", rid, "amount_minor", -100),
            ("transactions", rid, "id", 2**63 - 1),
        ]
        copies = []
        for table, identity, column, value in cases:
            data = copy.deepcopy(original)
            next(row for row in data["tables"][table] if row["id"] == identity)[column] = value
            copies.append((json.dumps(data).encode(), "application/json"))
            path = Path(self.temp_dir.name) / ("bad-" + str(len(copies)) + ".sqlite3")
            with closing(sqlite3.connect(path)) as target:
                with db.database() as source:
                    source.backup(target)
                target.execute(f"UPDATE {table} SET {column}=? WHERE id=?", (value, identity))
                target.commit()
            copies.append((path.read_bytes(), "application/vnd.sqlite3"))
        path = Path(self.temp_dir.name) / "bad-sequence.sqlite3"
        with closing(sqlite3.connect(path)) as target:
            with db.database() as source:
                source.backup(target)
            target.execute("UPDATE sqlite_sequence SET seq=? WHERE name='transactions'", (2**63 - 1,))
            target.commit()
        copies.append((path.read_bytes(), "application/vnd.sqlite3"))
        data = copy.deepcopy(original)
        data["tables"]["transactions"][0]["title"] = chr(0xd800)
        copies.append((json.dumps(data).encode(), "application/json"))
        for body, mime in copies:
            for endpoint in ("/api/restore?dry_run=1", "/api/restore"):
                with self.subTest(mime=mime, endpoint=endpoint):
                    status, response, _ = self.raw("POST", endpoint, body, mime)
                    self.assertEqual(status, 400, response)
                    self.assertNotRegex(json.loads(response)["error"], r"1-\d karakter")  # sınır, bozuk değerin kendi boyu değildir
                    self.assertEqual(json.loads(self.raw("GET", "/api/export")[1])["tables"], tables)
                    self.assertEqual(db.backup_files(), [])
        # Genuine backup roundtrip still preserves both refund records precisely.
        self.assertEqual(self.raw("POST", "/api/restore?dry_run=1", json.dumps(original).encode(), "application/json")[0], 200)
        self.assertEqual(self.raw("POST", "/api/restore", json.dumps(original).encode(), "application/json")[0], 200)
        self.assertEqual(json.loads(self.raw("GET", "/api/export")[1])["tables"], tables)
        self.assertEqual(len([r for r in tables["transactions"] if r["amount_minor"] < 0]), 2)

@unittest.skipIf(vault.sqlcipher is None, "SQLCipher unavailable")
class EncryptedBackupSemanticsTests(unittest.TestCase):
    def test_encrypted_semantic_corruption_rejected(self):
        # Use an independently created encrypted fixture and a copy of its backup.
        # The destination and its backup list are never edited directly.
        fixture = test_server.EncryptionTests("test_encrypted_backup_opens_here_and_after_turning_off")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.addCleanup(fixture.tearDown)
        admin, _ = fixture.turn_on()
        paths = db.backup_files()
        header, data = vault.unpack_backup(paths[0].read_bytes())
        bad = Path(fixture.temp_dir.name) / "bad-encrypted.sqlite3"
        bad.write_bytes(data)
        with closing(vault.connect(bad, vault.current_key())) as target:
            target.execute("UPDATE transactions SET amount_minor = 0")
            target.commit()
        packed = bad.with_suffix(".aile-yedek")
        vault.pack_backup(bad, packed, header)
        before = fixture.call("GET", "/api/export", cookie=admin)[1]["tables"]
        for endpoint in ("/api/restore?dry_run=1", "/api/restore"):
            connection = http.client.HTTPConnection("127.0.0.1", fixture.port)
            try:
                connection.request("POST", endpoint, packed.read_bytes(), {"Content-Type": "application/octet-stream", "Cookie": admin})
                result = connection.getresponse()
                self.assertEqual(result.status, 400, result.read())
            finally:
                connection.close()
            self.assertEqual(fixture.call("GET", "/api/export", cookie=admin)[1]["tables"], before)
            self.assertEqual(db.backup_files(), paths)
        self.assertEqual(fixture.restore(paths[0].read_bytes(), admin), 200)
