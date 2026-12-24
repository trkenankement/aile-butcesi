"""SQLite bağlantısı, şema güncellemeleri ve yedek dosyaları."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import config
from config import AUTO_BACKUP_KEEP, BACKUP_NAME, MIGRATIONS_DIR

_forced = threading.local()


def demo_folder() -> Path:
    return config.DATA_DIR / "demo"


def demo_path() -> Path:
    return demo_folder() / "demo.sqlite3"


def demo_marker() -> Path:
    return demo_folder() / "acik"


def demo_active() -> bool:
    """Ayarlar'dan demo verisi açıldıysa uygulama ayrı demo veritabanıyla çalışır."""
    return demo_marker().exists()


@contextmanager
def using(path: Path) -> Iterator[None]:
    """Bu iş parçacığında, demo açık olsa da olmasa da verilen veritabanı kullanılır."""
    previous = getattr(_forced, "path", None)
    _forced.path = path
    try:
        yield
    finally:
        _forced.path = previous


def current_path() -> Path:
    return getattr(_forced, "path", None) or (demo_path() if demo_active() else config.DATABASE_PATH)


@contextmanager
def database() -> Iterator[sqlite3.Connection]:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(current_path())
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def migration_files() -> list[tuple[int, Path]]:
    files = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        number = path.name.split("_", 1)[0]
        if number.isdecimal():
            files.append((int(number), path))
    return files


def latest_version() -> int:
    files = migration_files()
    return files[-1][0] if files else 0


def apply_migrations(connection: sqlite3.Connection, upto: int | None = None) -> None:
    """Sürümlü şemayı uygular. Her dosya bir kez çalışır; sürüm PRAGMA user_version'da tutulur."""
    current = connection.execute("PRAGMA user_version").fetchone()[0]
    for version, path in migration_files():
        if version <= current or (upto is not None and version > upto):
            continue
        connection.executescript("BEGIN;\n" + path.read_text(encoding="utf-8") + f"\nPRAGMA user_version = {version};\nCOMMIT;")


def has_data_tables(connection: sqlite3.Connection) -> bool:
    return connection.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'transactions'").fetchone()[0] > 0


def initialize_database() -> None:
    """Şemayı günceller. Var olan veritabanı yeni sürüme taşınmadan önce otomatik yedeklenir."""
    with database() as connection:
        current = connection.execute("PRAGMA user_version").fetchone()[0]
        if current < latest_version() and has_data_tables(connection) and current_path() != demo_path():
            create_backup(f"goc-oncesi-v{current}", connection)
        apply_migrations(connection)


def backup_dir() -> Path:
    # Veri dizinine göre hesaplanır (testler ve HA add-on veri dizinini değiştirebilir).
    return config.DATA_DIR / "yedekler"


def backup_files() -> list[Path]:
    folder = backup_dir()
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if p.is_file() and BACKUP_NAME.match(p.name)), key=lambda p: p.name, reverse=True)


def create_backup(reason: str, connection: sqlite3.Connection | None = None) -> Path:
    """SQLite'ın yedekleme API'siyle tutarlı bir kopya alır (yazma sürerken bile)."""
    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = folder / f"aile-butcesi-{stamp}-{reason}.sqlite3"
    counter = 1
    while target.exists():
        counter += 1
        target = folder / f"aile-butcesi-{stamp}-{counter}-{reason}.sqlite3"
    destination = sqlite3.connect(target)
    try:
        if connection is None:
            with database() as source:
                source.backup(destination)
        else:
            connection.backup(destination)
    finally:
        destination.close()
    prune_backups()
    return target


def prune_backups() -> None:
    automatic = [p for p in backup_files() if not p.name.endswith("-elle.sqlite3")]
    for old in automatic[AUTO_BACKUP_KEEP:]:
        old.unlink(missing_ok=True)


def daily_backup() -> None:
    """Uygulama açılırken o gün henüz yedek yoksa bir kopya alır."""
    today = datetime.now().strftime("%Y%m%d")
    if not config.DATABASE_PATH.exists() or any(p.name.startswith(f"aile-butcesi-{today}-") for p in backup_files()):
        return
    with using(config.DATABASE_PATH), database() as connection:
        if connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] or connection.execute("SELECT COUNT(*) FROM members").fetchone()[0]:
            create_backup("gunluk", connection)
