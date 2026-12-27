"""Home Assistant eklenti klasörünü zip olarak hazırlar.

    python deployment/home-assistant-addon/paketle.py [hedef.zip]

Zip'in içindeki "aile_butcesi" klasörü Home Assistant'ın local_apps (addons) paylaşımına kopyalanır.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Eklenti dosyaları depo kökündedir (depo adresiyle kurulum için); uygulamadan yalnız çalışması gerekenler alınır.
ADDON_FILES = ("config.yaml", "Dockerfile", "DOCS.md", "CHANGELOG.md", "icon.png", "LICENSE", "app/requirements.txt")
FOLDERS = ("translations", "app/src", "app/migrations")
LEFT_OUT = {"demo.py"}
TEXT_SUFFIXES = {".py", ".js", ".css", ".html", ".sql", ".yaml", ".yml", ".md", ".json", ".txt", ""}


def package_files():
    """(kaynak dosya, zip içindeki yol) çiftleri."""
    for name in ADDON_FILES:
        yield ROOT / name, f"aile_butcesi/{name}"
    for folder in FOLDERS:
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
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "aile-butcesi-home-assistant.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    print(f"{build(output)} dosya: {output}")
