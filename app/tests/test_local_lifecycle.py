"""Yalnız rastgele localhost ve geçici klasörlerde yaşam döngüsü testleri."""
from __future__ import annotations

import contextlib
import http.client
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1] / "src" / "server" / "server.py"


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="ab-lifecycle-test-")
        self.addCleanup(self.folder.cleanup)
        self.port = free_port()

    def start(self, port=None):
        process = subprocess.Popen([sys.executable, "-B", str(SERVER)], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                                   env={**os.environ, "AILE_BUTCESI_DATA_DIR": self.folder.name,
                                        "AILE_BUTCESI_HOST": "127.0.0.1", "AILE_BUTCESI_PORT": str(port or self.port),
                                        "AILE_BUTCESI_MARKET": "0", "AILE_BUTCESI_INGRESS_PROXY": "",
                                        "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
        def cleanup():
            if process.poll() is None:
                process.kill()  # disposable subprocess only
            process.communicate(timeout=30)
        self.addCleanup(cleanup)
        return process

    def send(self, method, path, payload=None, cookie=""):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                   data=None if payload is None else json.dumps(payload).encode(),
                                   headers={"Content-Type": "application/json", "Cookie": cookie})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=10) as answer:
            return json.loads(answer.read()), (answer.headers["Set-Cookie"] or "").split(";")[0]

    def wait(self):
        for _ in range(150):
            with contextlib.suppress(OSError):
                self.send("GET", "/api/session")
                return
            time.sleep(.1)
        self.fail("synthetic server did not start")

    def test_a_second_copy_does_not_touch_the_same_folder(self):
        self.start()
        self.wait()
        process = self.start(free_port())
        output, _ = process.communicate(timeout=30)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("Kayıt klasörü başka bir kopyada açık", output)
        self.assertNotIn("Traceback", output)
        self.assertNotIn(self.folder.name, output)
        self.send("GET", "/api/session")

    @unittest.skipIf(os.name == "nt", "SIGTERM is a forced process termination on Windows")
    def test_stop_request_finishes_the_running_work(self):
        process = self.start()
        self.wait()
        _, cookie = self.send("POST", "/api/admin", {"name": "QA admin", "password": "synthetic-only"}, "")
        settings, _ = self.send("GET", "/api/settings", cookie=cookie)
        member = settings["viewer_id"]
        account, _ = self.send("POST", "/api/accounts", {"name": "QA bank", "kind": "banka"}, cookie)
        category = next(c for c in settings["categories"] if c["behavior"] == "expense")["id"]
        body = json.dumps({"title":"QA accepted in-flight", "transaction_type":"expense", "amount_minor":1,
                           "transaction_date":"2026-01-05", "member_id":member, "account_id":account["id"], "category_id":category}).encode()
        header = (f"POST /api/transactions HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n"
                  f"Content-Type: application/json\r\nCookie: {cookie}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n").encode()
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as sock:
            sock.sendall(header + body[:10])
            time.sleep(0.25)  # worker waiting for remaining request body
            process.send_signal(signal.SIGTERM)
            time.sleep(0.15)
            sock.sendall(body[10:])
            response = http.client.HTTPResponse(sock)
            response.begin()
            saved = json.loads(response.read())
            self.assertEqual(response.status, 201, saved)
        output, _ = process.communicate(timeout=30)
        self.assertEqual(process.returncode, 0, output[-800:])
        self.assertIn("Kapandı.", output)
        self.assertNotIn("Traceback", output)
        with sqlite3.connect(Path(self.folder.name) / "aile-butcesi.sqlite3") as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(connection.execute("SELECT title, amount_minor FROM transactions WHERE id=?", (saved["id"],)).fetchone(), ("QA accepted in-flight", 1))
        # Process exit released the same inode lock; a new isolated instance opens cleanly.
        self.start()
        self.wait()