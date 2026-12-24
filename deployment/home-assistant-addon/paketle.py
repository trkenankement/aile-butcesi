"""Home Assistant eklenti klasörünü zip olarak hazırlar.

    python deployment/home-assistant-addon/paketle.py [hedef.zip]

Zip'in içindeki "aile_butcesi" klasörü Home Assistant'ın local_apps (addons) paylaşımına kopyalanır.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADDON = Path(__file__).resolve().parent / "aile_butcesi"
# Uygulamanın çalışması için gerekenler; deneme verisi ve testler pakete girmez.
APP_FOLDERS = ("app/src", "app/migrations")
LEFT_OUT = {"demo.py", "seed_demo_data.py"}
TEXT_SUFFIXES = {".py", ".js", ".css", ".html", ".sql", ".yaml", ".yml", ".md", ".json", ""}


def package_files():
    """(kaynak dosya, zip içindeki yol) çiftleri."""
    for path in sorted(ADDON.rglob("*")):
        if path.is_file():
            yield path, f"aile_butcesi/{path.relative_to(ADDON).as_posix()}"
    for folder in APP_FOLDERS:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.name not in LEFT_OUT:
                yield path, f"aile_butcesi/{path.relative_to(ROOT).as_posix()}"


def build(target: Path) -> int:
    count = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for source, name in package_files():
            data = source.read_bytes()
            if source.suffix in TEXT_SUFFIXES:
                data = data.replace(b"\r\n", b"\n")  # konteyner Linux'tur
            archive.writestr(name, data)
            count += 1
    return count


if __name__ == "__main__":
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "aile-butcesi-home-assistant.zip"
    print(f"{build(output)} dosya: {output}")
