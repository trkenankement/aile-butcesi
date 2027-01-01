"""SQLite bağlantısı, şema güncellemeleri ve yedek dosyaları."""

from __future__ import annotations

import os
import re
import secrets
import shutil
import sqlite3
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import config
import vault
from access import ApiError
from config import BACKUP_NAME, MIGRATIONS_DIR

UNREADABLE_NAME = re.compile(r"acilamayan-\d{8}-\d{6}[.-]")
_forced = threading.local()
_gate = threading.Condition()
_open = 0
_closed = False
GATE_SECONDS = 20
SPACE_RESERVE = 50 * 1024 * 1024
_backup_lock = threading.RLock()
# Bugünün yedeği alınamadıysa nedeni; yöneticiye Ayarlar'da ve Genel Bakış'ta gösterilir.
backup_problem: str | None = None
DAMAGED = "Kayıt dosyasında bozulma bulundu; yedek alınmadı. Eski yedekleriniz duruyor: son sağlam yedeği geri yükleyin."


@contextmanager
def _entered() -> Iterator[None]:
    """Açık bağlantılar sayılır; dosya değiştirilirken yeni bağlantı bekler. İç içe açılan bağlantı beklemez."""
    global _open
    depth = getattr(_forced, "depth", 0)
    with _gate:
        if depth == 0 and not _gate.wait_for(lambda: not _closed, GATE_SECONDS):
            raise ApiError(503, "Kayıtlar şu anda dönüştürülüyor; birazdan yeniden deneyin")
        _open += 1
    _forced.depth = depth + 1
    try:
        yield
    finally:
        _forced.depth = depth
        with _gate:
            _open -= 1
            _gate.notify_all()


def is_open_here() -> bool:
    """Bu iş parçacığında açık bağlantı olup olmadığını gösterir."""
    return getattr(_forced, "depth", 0) > 0

@contextmanager
def exclusive() -> Iterator[None]:
    """Veritabanı dosyası değiştirilirken başka hiçbir bağlantı açık olmaz; bu iş parçacığı bağlantı açabilir."""
    global _closed
    with _gate:
        if _closed:
            raise ApiError(409, "Bir dönüştürme zaten sürüyor")
        _closed = True
        if not _gate.wait_for(lambda: _open == 0, GATE_SECONDS):
            _closed = False
            _gate.notify_all()
            raise ApiError(503, "Uygulama meşgul; birazdan yeniden deneyin")
    depth = getattr(_forced, "depth", 0)
    _forced.depth = depth + 1
    try:
        yield
    finally:
        _forced.depth = depth
        with _gate:
            _closed = False
            _gate.notify_all()


def require_space(copies: int = 1, extra: int = 0) -> None:
    """Büyük yazma işlemlerinde kayıt ve geçici kopyalar için boş yer ayır."""
    try:
        size = current_path().stat().st_size if current_path().exists() else 0
        free = shutil.disk_usage(config.DATA_DIR).free
    except OSError:
        raise ApiError(507, "Diskteki boş alan denetlenemedi; kayıtlar değiştirilmedi") from None
    needed = copies * size + extra + SPACE_RESERVE
    if free < needed:
        raise ApiError(507, "Diskte yeterli boş yer yok; yer açıp yeniden deneyin. Kayıtlar değiştirilmedi.")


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
    with _entered():
        path = current_path()
        key = None if vault.is_plain(path) else vault.current_key()
        connection = vault.connect(path, key)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
            connection.commit()
            if key and connection.total_changes:
                vault.sync(connection)  # yönetici ya da şifresi değişmiş olabilir
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


def records_id(connection: sqlite3.Connection) -> str:
    """Kayıt dosyasının kimliği. Açık kalmış bir sayfa, açıldığı dosyadan başkasına yazmasın diye her istekte geri gelir."""
    return str(connection.execute("PRAGMA application_id").fetchone()[0])


def renew_records_id(connection: sqlite3.Connection) -> None:
    """Geri yüklenen kayıtlar ve demo yeni kimlik alır; aynı numaralı kayıtlar başka şeylere ait olabilir."""
    connection.execute(f"PRAGMA application_id = {secrets.randbelow(2 ** 31 - 1) + 1}")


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


def columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def adopt_unpublished_currency(connection: sqlite3.Connection) -> None:
    """Para birimini içeren ancak satış aktarımı eksik olan şemayı veri kaybetmeden tamamlar."""
    if connection.execute("PRAGMA user_version").fetchone()[0] != 37:
        return
    if "currency" not in columns(connection, "household") or "transfer_id" in columns(connection, "investment_trades"):
        return
    missing = (MIGRATIONS_DIR / "037_sale_transfer.sql").read_text(encoding="utf-8")
    connection.executescript("BEGIN;\n" + missing + "\nPRAGMA user_version = 38;\nCOMMIT;")


def apply_migrations(connection: sqlite3.Connection, upto: int | None = None) -> None:
    """Sürümlü şemayı uygular. Her dosya bir kez çalışır; sürüm PRAGMA user_version'da tutulur."""
    adopt_unpublished_currency(connection)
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
        if current > latest_version():
            raise ApiError(409, "Bu kayıtlar uygulamanın daha yeni bir sürümüyle açılmış. Uygulamayı güncelleyin; kayıtlara dokunulmadı.")
        # İçi bozulmuş dosya her istekte hata vereceğine açılışta kurtarma sayfasına gitsin.
        if current and not healthy(connection):
            raise sqlite3.DatabaseError(DAMAGED)
        if current < latest_version() and has_data_tables(connection) and current_path() != demo_path():
            require_space(3)
            create_backup(f"goc-oncesi-v{current}", connection)
        apply_migrations(connection)
        if current < 40:
            from plan import keep_old_limits  # döngüsel yükleme olmasın
            keep_old_limits(connection)


def backup_dir() -> Path:
    # Veri dizinine göre hesaplanır (testler ve HA add-on veri dizinini değiştirebilir).
    return config.DATA_DIR / "yedekler"


def size_of(path: Path) -> int:
    """Dosyanın boyutu; liste okunurken silinen yedek için 0."""
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


def backup_files() -> list[Path]:
    folder = backup_dir()
    if not folder.is_dir():
        return []
    # Eski sürümlerde yarıda kesilen yedekten kalmış boş dosya yedek sayılmaz.
    return sorted((p for p in folder.iterdir() if p.is_file() and BACKUP_NAME.match(p.name) and size_of(p)), key=lambda p: p.name, reverse=True)


def healthy(connection: sqlite3.Connection) -> bool:
    try:
        return connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except vault.OperationalError:
        raise
    except vault.DatabaseError:
        return False


def create_backup(reason: str, connection: sqlite3.Connection | None = None, damaged_ok: bool = False) -> Path:
    """SQLite'ın yedekleme API'siyle tutarlı bir kopya alır (yazma sürerken bile). Kopya geçici adla yazılır ve
    denetlenir; yarım ya da bozuk dosya yedek adını almaz. `damaged_ok`: geri yüklemeden önce bozuk veri de saklanır."""
    with _backup_lock:
        require_space(2)
        folder = backup_dir()
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        encrypted = vault.encrypted()
        suffix = vault.BACKUP_SUFFIX if encrypted else ".sqlite3"
        target = folder / f"aile-butcesi-{stamp}-{reason}{suffix}"
        counter = 1
        while target.exists():
            counter += 1
            target = folder / f"aile-butcesi-{stamp}-{counter}-{reason}{suffix}"
        copy = folder / "hazirlanan-yedek.tmp"
        copy.unlink(missing_ok=True)
        try:
            destination = vault.connect(copy, vault.current_key() if encrypted else None)
            try:
                if connection is None:
                    with database() as source:
                        source.backup(destination)
                else:
                    connection.backup(destination)
                sound = healthy(destination)
            except vault.OperationalError:
                raise
            except vault.DatabaseError:
                sound = False
                if damaged_ok:
                    shutil.copyfile(current_path(), copy)
            finally:
                destination.close()
            if not sound and not damaged_ok:
                raise ApiError(500, DAMAGED)
            if encrypted:
                vault.pack_backup(copy, target, vault.read_keys())
            else:
                with open(copy, "rb+") as file:
                    os.fsync(file.fileno())
                os.replace(copy, target)
        finally:
            copy.unlink(missing_ok=True)
        prune_backups(target)
        return target


def is_manual(path: Path) -> bool:
    return path.stem.endswith("-elle")


def delete_backup(name: str) -> None:
    """Elle alınan yedekler kendiliğinden silinmez; yönetici listeden siler. Otomatik yedekler sınırla temizlenir."""
    with _backup_lock:
        path = next((p for p in backup_files() if p.name == name), None)
        if path is None:
            raise ApiError(404, "Yedek bulunamadı")
        if not is_manual(path):
            raise ApiError(409, "Yalnız elle alınan yedekler silinir; otomatik yedekler eskidikçe kendiliğinden temizlenir")
        path.unlink()


def unreadable_files() -> list[Path]:
    """Yedeğe dönülürken kenara konan, açılamamış kayıt dosyaları ve günlükleri (bkz. recovery.return_to)."""
    return [p for p in config.DATA_DIR.glob("acilamayan-*") if p.is_file() and UNREADABLE_NAME.match(p.name)] if config.DATA_DIR.is_dir() else []


def delete_unreadable() -> int:
    files = unreadable_files()
    for path in files:
        path.unlink(missing_ok=True)
    return len(files)


def prune_backups(newest: Path | None = None) -> None:
    """Az önce alınan yedek, cihazın saati geri kalmış olsa da silinmez."""
    for reason, keep in config.AUTO_BACKUP_KEEP.items():
        files = [p for p in backup_files() if re.search(rf"-\d{{6}}(?:-\d+)?-{reason}(?:-v\d+)?$", p.stem) and p != newest]
        monthly = {}
        if reason == "gunluk":
            for path in files:  # yeniden eskiye: her ayın son yazılanı o ayın ilk yedeğidir
                monthly[path.name[len("aile-butcesi-"):][:6]] = path
        kept = {monthly[month] for month in sorted(monthly, reverse=True)[:config.MONTHLY_BACKUP_KEEP]}
        if reason == "goc-oncesi":  # yineleyen başarısız güncelleme, her eski sürümün ilk yedeğini silmesin
            kept = set({path.stem.rsplit("-", 1)[1]: path for path in files}.values())
        for old in files[keep - (newest is not None and f"-{reason}" in newest.stem):]:
            if old not in kept:
                old.unlink(missing_ok=True)


def daily_backup() -> None:
    """Uygulama açılırken ve açıkken saatte bir: o gün henüz yedek yoksa bir kopya alır. Yedek alınamaması
    uygulamayı durdurmaz; nedeni yöneticiye gösterilir."""
    global backup_problem
    try:
        _daily_backup()
        backup_problem = None
    except ApiError as error:
        backup_problem = str(error)
    except (OSError, *vault.AnyError) as error:
        backup_problem = "Bugünün yedeği alınamadı. Diskte yer kalmamış ya da yedek klasörüne yazılamıyor olabilir."
        print(f"Günlük yedek alınamadı: {type(error).__name__}", file=sys.stderr)


def _daily_backup() -> None:
    if vault.locked() and vault._key is None:
        return
    today = datetime.now().strftime("%Y%m%d")
    if not config.DATABASE_PATH.exists() or any(p.name.startswith(f"aile-butcesi-{today}-") for p in backup_files()):
        return
    with using(config.DATABASE_PATH), database() as connection:
        if connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] or connection.execute("SELECT COUNT(*) FROM members").fetchone()[0]:
            create_backup("gunluk", connection)
