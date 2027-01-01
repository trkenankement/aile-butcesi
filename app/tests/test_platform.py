"""Paketler: sürüm numarası her yerde aynı mı, Windows paketi ve başlatıcısı doğru çalışıyor mu."""

from __future__ import annotations

import http.client
import importlib.util
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ROOT / "deployment" / "windows"
sys.path.insert(0, str(ROOT / "app" / "src" / "server"))

import config
import server
import web


def load(name: str, path: Path):
    """Paket betikleri aynı adı taşıdığından (paketle.py) dosya yolundan, ayrı adla yüklenir."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


baslat = load("windows_baslat", WINDOWS / "baslat.py")
paketle = load("windows_paketle", WINDOWS / "paketle.py")


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class VersionTests(unittest.TestCase):
    def test_every_place_shows_the_same_version(self) -> None:
        version = config.APP_VERSION
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertIn(f'version: "{version}"', text("config.yaml"))
        self.assertEqual(re.search(r"^## (\S+)", text("CHANGELOG.md"), re.MULTILINE).group(1), version)
        self.assertEqual(text("README.md").splitlines()[0], f"# Aile Bütçesi {version.rsplit('.', 1)[0]}")
        self.assertIn(f"image: ghcr.io/trkenankement/aile-butcesi:{version}", text("deployment/docker/compose.yaml"))
        self.assertIn(f"image: ghcr.io/trkenankement/aile-butcesi:{version}", text("deployment/docker/compose.https.yaml"))
        self.assertIn(f'org.opencontainers.image.version="{version}"', text("deployment/docker/Dockerfile"))
        self.assertEqual(paketle.app_version(), version)

    def test_signing_and_privacy_links(self) -> None:
        for page in ("README.md", "deployment/windows/README.md"):
            for label, filename in (("Code signing policy", "code-signing.md"), ("Privacy policy", "privacy.md")):
                link = re.search(r"\[" + label + r"[^\]]*\]\(([^)]+)\)", text(page))
                self.assertIsNotNone(link, page)
                self.assertEqual((ROOT / page).parent.joinpath(link[1]).resolve(), ROOT / "docs" / filename)
                self.assertTrue((ROOT / "docs" / filename).is_file())
        self.assertIn("[Code signing policy]", text(".github/workflows/surum.yml"))


class WindowsPackageTests(unittest.TestCase):
    def test_only_the_needed_parts_of_python_are_taken(self) -> None:
        taken = {
            "tools/python.exe": "python.exe",
            "tools/python314.dll": "python314.dll",
            "tools/LICENSE.txt": "LICENSE.txt",
            "tools/Lib/os.py": "Lib/os.py",
            "tools/Lib/sqlite3/__init__.py": "Lib/sqlite3/__init__.py",
            "tools/DLLs/_sqlite3.pyd": "DLLs/_sqlite3.pyd",
        }
        for name, place in taken.items():
            self.assertEqual(paketle.wanted_python_file(name), place, name)
        for name in ("tools/include/Python.h", "tools/Lib/site-packages/pip/__init__.py", "tools/Lib/tkinter/__init__.py",
                     "tools/DLLs/_tkinter.pyd", "tools/Lib/../../x.py", "python.nuspec", "tools/Lib/"):
            self.assertIsNone(paketle.wanted_python_file(name), name)

    def test_package_holds_the_app_and_launchers(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            nupkg = Path(folder) / "python.nupkg"
            with zipfile.ZipFile(nupkg, "w") as archive:
                archive.writestr("tools/python.exe", b"exe")
                archive.writestr("tools/Lib/os.py", b"")
            wheel = Path(folder) / "sqlcipher3.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("sqlcipher3/__init__.py", b"")
            target = paketle.build(nupkg, Path(folder), [wheel])
            found = {path.relative_to(target).as_posix() for path in target.rglob("*") if path.is_file()}
            for needed in ("python/python.exe", "python/Lib/os.py", "python/Lib/site-packages/sqlcipher3/__init__.py", "app/src/UCUNCU-TARAF.txt", "baslat.py", "BENIOKU.txt", "LISANS.txt", "simge.ico",
                           "app/src/server/server.py", "app/src/web/index.html", "app/migrations/001_transactions.sql",
                           *paketle.LAUNCHERS):
                self.assertIn(needed, found)
            self.assertFalse([name for name in found if name.endswith(("/demo.py", ".sqlite3", ".pyc"))])
            self.assertEqual((target / "simge.ico").read_bytes()[:4], b"\x00\x00\x01\x00")
            with zipfile.ZipFile(paketle.compress(target, Path(folder))) as archive:
                self.assertIn("AileButcesi/python/python.exe", archive.namelist())

    def test_batch_files_are_plain_ascii_with_windows_line_endings(self) -> None:
        files = sorted(WINDOWS.glob("*.cmd"))
        self.assertEqual(len(files), 3)
        for path in files:
            data = path.read_bytes()
            data.decode("ascii")
            self.assertNotIn(b"\n", data.replace(b"\r\n", b""), path.name)


class LauncherTests(unittest.TestCase):
    def test_records_are_kept_outside_the_program_folder(self) -> None:
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": "D:/yerel"}):
            os.environ.pop("AILE_BUTCESI_DATA_DIR", None)
            self.assertEqual(baslat.data_dir(), Path("D:/yerel") / "AileButcesi")
            os.environ["AILE_BUTCESI_DATA_DIR"] = "D:/baska"
            self.assertEqual(baslat.data_dir(), Path("D:/baska"))

    def test_launcher_starts_once_and_recognises_the_running_app(self) -> None:
        port = free_port()
        self.assertFalse(baslat.is_our_app("127.0.0.1", port))
        with tempfile.TemporaryDirectory() as folder:
            environment = {**os.environ, "AILE_BUTCESI_DATA_DIR": folder, "AILE_BUTCESI_PORT": str(port)}
            command = [sys.executable, "-I", "-B", "-X", "utf8", str(WINDOWS / "baslat.py"), "--tarayicisiz"]
            running = subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if baslat.is_our_app("127.0.0.1", port):
                        break
                    time.sleep(0.2)
                self.assertTrue(baslat.is_our_app("127.0.0.1", port))
                with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=5)) as client:
                    client.request("POST", "/api/fx/tcmb", headers={"Content-Type": "application/json"})
                    response = client.getresponse()
                    self.assertEqual(response.status, 403)
                    self.assertIn("Çevrimdışı", response.read().decode())
                again = subprocess.run(command, env=environment, stdin=subprocess.DEVNULL, capture_output=True,
                                       encoding="utf-8", timeout=60)
                self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
                self.assertIn("zaten açık", again.stdout)
                self.assertTrue((Path(folder) / "aile-butcesi.sqlite3").is_file())
            finally:
                running.kill()
                running.wait(timeout=30)

    def test_admin_reset_works_on_a_console_without_turkish_letters(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, "-B", str(ROOT / "app" / "src" / "server" / "server.py"), "--yonetici-sifirla"],
                                  env={**os.environ, "AILE_BUTCESI_DATA_DIR": folder, "PYTHONIOENCODING": "cp1252"},
                                  capture_output=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr[-500:])

    def test_a_second_server_cannot_take_the_same_port(self) -> None:
        first = server.Server(("127.0.0.1", 0), web.RequestHandler)
        thread = threading.Thread(target=first.serve_forever, daemon=True)
        thread.start()
        try:
            with self.assertRaises(OSError):
                server.Server(("127.0.0.1", first.server_address[1]), web.RequestHandler).server_close()
        finally:
            first.shutdown()
            first.server_close()
            thread.join()


class PackageContentTests(unittest.TestCase):
    def test_developer_demo_launcher_stays_out_of_every_package(self) -> None:
        self.assertIn("app/src/server/demo.py", text(".dockerignore"))
        self.assertIn("app/src/server/demo.py", text("deployment/docker/Dockerfile.dockerignore"))
        self.assertIn("demo.py", text("deployment/windows/paketle.py"))

    def test_documented_limits_match_the_code(self) -> None:
        import config
        self.assertIn(f"en çok {config.MAX_JOIN_REQUESTS} bekleyen", text("docs/architecture.tr.md"))
        self.assertIn(f"at most {config.MAX_JOIN_REQUESTS} pending", text("docs/architecture.md"))
        latest = max(int(path.name[:3]) for path in (ROOT / "app" / "migrations").glob("[0-9]*.sql"))
        self.assertIn(f"schema {latest}", text("docs/architecture.md"))
        self.assertIn(f"şema sürümü {latest}", text("docs/architecture.tr.md"))


if __name__ == "__main__":
    unittest.main()
