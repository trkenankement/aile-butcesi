"""Home Assistant yedeği sürerken yazmanın bekletilmesi. Windows'ta kullanılmaz."""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "app" / "src" / "server"))

import config
import db
import pause

SCRIPT = ROOT / "app" / "src" / "server" / "pause.py"


class AddonBackupSettingsTests(unittest.TestCase):
    def test_home_assistant_runs_the_script_in_the_image(self) -> None:
        settings = (ROOT / "config.yaml").read_text(encoding="utf-8")
        self.assertRegex(settings, r"(?m)^backup: hot$")
        for name, action in (("backup_pre", "basla"), ("backup_post", "bitir")):
            path = re.search(rf"(?m)^{name}: python3 -B /opt/aile/(\S+) {action}$", settings).group(1)
            self.assertTrue((ROOT / path).is_file(), path)
        self.assertIn("COPY app/src /opt/aile/app/src", (ROOT / "Dockerfile").read_text(encoding="utf-8"))


@unittest.skipIf(os.name == "nt", "yalnız Home Assistant eklentisinde (Linux) kullanılır")
class PauseTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data, self.other = Path(folder.name) / "veri", Path(folder.name) / "gecici"
        self.other.mkdir()
        for target, name, value in ((config, "DATA_DIR", self.data), (config, "DATABASE_PATH", self.data / "aile-butcesi.sqlite3"),
                                    (pause, "marker", lambda: self.other / "aile-butcesi-yedek-suruyor")):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        db.initialize_database()
        self.addCleanup(self.run_script, "bitir")

    def run_script(self, action: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(SCRIPT), action], capture_output=True, encoding="utf-8", timeout=60,
                              env={**os.environ, "AILE_BUTCESI_DATA_DIR": str(self.data), "TMPDIR": str(self.other), "PYTHONIOENCODING": "utf-8"})

    def write(self, name: str, timeout: float = 0) -> bool:
        with closing(sqlite3.connect(config.DATABASE_PATH, timeout=timeout)) as connection:
            try:
                connection.execute("INSERT INTO members (name) VALUES (?)", (name,))
                connection.commit()
                return True
            except sqlite3.OperationalError as error:
                self.assertIn("locked", str(error))
                return False

    def names(self, path: Path | None = None) -> set[str]:
        with closing(sqlite3.connect(path or config.DATABASE_PATH)) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            return {row[0] for row in connection.execute("SELECT name FROM members")}

    def test_records_are_readable_but_not_writable_during_the_backup(self) -> None:
        self.assertTrue(self.write("Önce"))
        done = self.run_script("basla")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(self.write("Sırasında"))
        self.assertEqual(self.names(), {"Önce"})
        self.assertFalse(list(self.data.glob("*-journal")))
        shutil.copytree(self.data, self.other / "yedek")
        self.assertEqual(self.run_script("bitir").returncode, 0)
        self.assertTrue(self.write("Sonra", 10))
        self.assertEqual(self.names(self.other / "yedek" / "aile-butcesi.sqlite3"), {"Önce"})

    def test_a_write_in_progress_is_finished_first(self) -> None:
        with closing(sqlite3.connect(config.DATABASE_PATH, check_same_thread=False)) as connection:
            connection.execute("INSERT INTO members (name) VALUES ('Süren')")
            timer = threading.Timer(1, connection.commit)
            timer.start()
            start = time.monotonic()
            self.assertEqual(self.run_script("basla").returncode, 0)
            self.assertGreater(time.monotonic() - start, 0.8)
            timer.join()
        self.assertEqual(self.names(), {"Süren"})
        self.assertFalse(self.write("Sonraki"))

    def test_records_that_cannot_be_opened_are_held_too(self) -> None:
        """Şifreli ve kilitli dosyanın içini kimse okuyamaz; kilit yine konur."""
        config.DATABASE_PATH.write_bytes(os.urandom(8192))
        self.assertEqual(self.run_script("basla").returncode, 0)
        with open(config.DATABASE_PATH, "rb+") as file:
            self.assertFalse(pause.lock(file))
            self.run_script("bitir")
            end = time.monotonic() + 10
            while not pause.lock(file) and time.monotonic() < end:
                time.sleep(0.05)
            self.assertTrue(pause.lock(file))

    def test_a_second_backup_replaces_a_forgotten_one(self) -> None:
        self.assertEqual([self.run_script("basla").returncode for _ in range(2)], [0, 0])
        self.assertFalse(self.write("Sırasında"))
        self.run_script("bitir")
        self.assertTrue(self.write("Sonra", 10))

    def test_writing_opens_by_itself_when_the_end_never_comes(self) -> None:
        with mock.patch.object(pause, "MAX_SECONDS", 0.3), mock.patch("builtins.print"):
            pause.keep()
        self.assertFalse(pause.marker().exists())
        self.assertTrue(self.write("Sonra"))

    def test_leftover_of_an_interrupted_write_is_not_hidden(self) -> None:
        """Günlüğü duran dosya kilitlenirse uygulama yarım yazmayı geri alamaz."""
        journal = config.DATABASE_PATH.with_name(config.DATABASE_PATH.name + "-journal")
        journal.write_bytes(b"yarim")
        with mock.patch.object(pause, "LEFTOVER_SECONDS", 0.2):
            self.assertIsNone(pause.hold(config.DATABASE_PATH))
        journal.unlink()
        self.assertTrue(self.write("Sonra"))

    def test_missing_records_do_not_stop_the_backup(self) -> None:
        config.DATABASE_PATH.unlink()
        self.assertEqual(self.run_script("basla").returncode, 0)

    def test_busy_records_fail_the_backup_instead_of_copying_half(self) -> None:
        with closing(sqlite3.connect(config.DATABASE_PATH)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            probe = ("import sys; sys.path.insert(0, sys.argv[1]); import pause, config; pause.WAIT_SECONDS = 0.3\n"
                     "try: pause.hold(config.DATABASE_PATH)\nexcept TimeoutError: print('mesgul')")
            done = subprocess.run([sys.executable, "-B", "-c", probe, str(SCRIPT.parent)], capture_output=True, encoding="utf-8", timeout=60,
                                  env={**os.environ, "AILE_BUTCESI_DATA_DIR": str(self.data)})
            self.assertEqual(done.stdout.strip(), "mesgul", done.stderr)


if __name__ == "__main__":
    unittest.main()
