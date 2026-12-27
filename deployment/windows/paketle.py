"""Windows paketini hazırlar: Python gerektirmeyen klasör ve zip.

    python deployment/windows/paketle.py                 Python'u indirir, dist/ içine paketi yazar
    python deployment/windows/paketle.py --python X.nupkg  indirilmiş dosyayı kullanır

Python, Python Software Foundation'ın NuGet'teki resmi paketinden alınır; dosyanın özeti aşağıda sabittir.
Kurulum programı (.exe) bu klasörden Inno Setup ile Windows'ta üretilir: deployment/windows/kurulum.iss"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import struct
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PYTHON_VERSION = "3.14.11"
PYTHON_URL = f"https://api.nuget.org/v3-flatcontainer/python/{PYTHON_VERSION}/python.{PYTHON_VERSION}.nupkg"
PYTHON_SHA256 = "8a4fa1ea5416120d30b6488ac4757cd0ccca3f132e3b7da22d696ccad30090ae"
# Uygulamanın kullanmadığı parçalar pakete girmez.
SKIPPED_LIBRARY = ("site-packages", "ensurepip", "idlelib", "tkinter", "turtledemo", "venv", "pydoc_data", "test", "__pycache__")
SKIPPED_DLLS = ("_tkinter", "_test", "_ctypes_test", "xxlimited")
LAUNCHERS = ("baslat.py", "Aile Butcesi.cmd", "Aile Butcesi - telefondan da ac.cmd", "Yonetici sifresini sifirla.cmd", "BENIOKU.txt")
LEFT_OUT = {"demo.py"}
FOLDER = "AileButcesi"


def app_version() -> str:
    for line in (ROOT / "app" / "src" / "server" / "config.py").read_text(encoding="utf-8").splitlines():
        if line.startswith("APP_VERSION"):
            return line.split('"')[1]
    raise SystemExit("config.py içinde APP_VERSION bulunamadı")


def python_package(given: str | None, cache: Path) -> Path:
    path = Path(given) if given else cache / f"python.{PYTHON_VERSION}.nupkg"
    if not path.is_file():
        if given:
            raise SystemExit(f"Dosya bulunamadı: {path}")
        cache.mkdir(parents=True, exist_ok=True)
        print("Python indiriliyor:", PYTHON_URL)
        urllib.request.urlretrieve(PYTHON_URL, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != PYTHON_SHA256:
        raise SystemExit(f"Python paketinin özeti beklenenden farklı, kullanılmadı: {digest}")
    return path


def library_wheels(cache: Path) -> list[Path]:
    """Şifreleme kitaplıklarının Windows dosyaları; sürüm ve özetleri app/requirements.txt'te sabittir."""
    folder = cache / "kitapliklar"
    shutil.rmtree(folder, ignore_errors=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--disable-pip-version-check", "--no-deps",
                    "--only-binary=:all:", "--require-hashes", "--platform", "win_amd64",
                    "--python-version", PYTHON_VERSION.rsplit(".", 1)[0],
                    "-r", str(ROOT / "app" / "requirements.txt"), "-d", str(folder)], check=True)
    return sorted(folder.glob("*.whl"))


def wanted_python_file(name: str) -> str | None:
    """NuGet paketindeki dosyanın python/ altındaki yeri; alınmayacaksa None."""
    parts = name.split("/")
    if parts[0] != "tools" or name.endswith("/"):
        return None
    rest = parts[1:]
    if len(rest) == 1:
        keep = rest[0] in ("python.exe", "pythonw.exe", "LICENSE.txt") or rest[0].endswith(".dll")
    elif rest[0] == "Lib":
        keep = not any(part in SKIPPED_LIBRARY for part in rest[1:])
    elif rest[0] == "DLLs":
        keep = not rest[-1].startswith(SKIPPED_DLLS) and rest[-1].endswith((".pyd", ".dll"))
    else:
        keep = False
    return "/".join(rest) if keep and ".." not in rest else None


def icon_file(png: bytes) -> bytes:
    """Tek PNG içeren .ico (Windows Vista ve sonrası okur)."""
    width, height = struct.unpack(">II", png[16:24])
    entry = struct.pack("<BBBBHHII", width % 256, height % 256, 0, 0, 1, 32, len(png), 6 + 16)
    return struct.pack("<HHH", 0, 1, 1) + entry + png


def build(nupkg: Path, out: Path, wheels: list[Path] | tuple = ()) -> Path:
    target = out / "windows" / FOLDER
    shutil.rmtree(target, ignore_errors=True)
    (target / "python").mkdir(parents=True)
    with zipfile.ZipFile(nupkg) as package:
        for name in package.namelist():
            place = wanted_python_file(name)
            if place:
                destination = target / "python" / place
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(package.read(name))
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as library:
            library.extractall(target / "python" / "Lib" / "site-packages")
    for folder in ("app/src", "app/migrations"):
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.name not in LEFT_OUT:
                destination = target / path.relative_to(ROOT)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, destination)
    for name in LAUNCHERS:
        shutil.copyfile(HERE / name, target / name)
    shutil.copyfile(ROOT / "LICENSE", target / "LISANS.txt")
    (target / "simge.ico").write_bytes(icon_file((ROOT / "icon.png").read_bytes()))
    return target


def compress(target: Path, out: Path) -> Path:
    archive = out / f"aile-butcesi-{app_version()}-windows.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as packed:
        for path in sorted(target.rglob("*")):
            if path.is_file():
                packed.write(path, f"{FOLDER}/{path.relative_to(target).as_posix()}")
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description="Aile Bütçesi Windows paketi")
    parser.add_argument("--python", help="indirilmiş python NuGet paketi")
    parser.add_argument("--cikti", default=str(ROOT / "dist"), help="çıktı klasörü")
    options = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    out = Path(options.cikti).resolve()
    target = build(python_package(options.python, out / "indirilen"), out, library_wheels(out / "indirilen"))
    archive = compress(target, out)
    print("Klasör:", target)
    print("Zip:", archive, f"({archive.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
