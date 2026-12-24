from __future__ import annotations

import calendar
import http.client
import csv
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
import xml.etree.ElementTree as ElementTree
from decimal import Decimal, InvalidOperation
from http.cookies import CookieError, SimpleCookie
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlencode, urlparse

import access
from access import ApiError

PROJECT_ROOT = Path(__file__).resolve().parents[3]
WEB_ROOT = PROJECT_ROOT / "app" / "src" / "web"
MIGRATIONS_DIR = PROJECT_ROOT / "app" / "migrations"
# Veri dizini ortam değişkeniyle seçilir; HA add-on'da örneğin /data verilir.
DATA_DIR = Path(os.environ.get("AILE_BUTCESI_DATA_DIR") or PROJECT_ROOT / "local-data")
DATABASE_PATH = DATA_DIR / "aile-butcesi.sqlite3"
# Otomatik yedeklerden en yeni bu kadarı tutulur; elle alınan yedeklere dokunulmaz.
AUTO_BACKUP_KEEP = 30
BACKUP_NAME = re.compile(r"^aile-butcesi-\d{8}-\d{6}(?:-\d+)?-[a-z0-9-]+\.sqlite3$")
# Dışa aktarma dosyası ve yedek yükleme için üst sınır.
MAX_RESTORE_BYTES = 50 * 1024 * 1024
EXPORT_FORMAT = 1
# Tablolar yabancı anahtar sırasıyla yazılır.
DATA_TABLES = ("household", "members", "member_incomes", "accounts", "categories", "year_rates", "member_shares", "recurring", "transactions", "year_closings", "plan_rates",
               "assets", "investment_trades", "asset_prices", "fx_rates", "scenarios", "scenario_rules", "goals", "goal_entries",
               "admin_account")
APP_VERSION = "1.12.0"
# Home Assistant eklentisi: ağ bağlantısı yalnız Home Assistant'ın ara sunucusundan (ingress) kabul edilir.
INGRESS_PROXY = os.environ.get("AILE_BUTCESI_INGRESS_PROXY", "").strip()
INGRESS_PATH_PATTERN = re.compile(r"/api/hassio_ingress/[A-Za-z0-9_-]+")
HOST = "0.0.0.0" if INGRESS_PROXY else "127.0.0.1"
PORT = int(os.environ.get("AILE_BUTCESI_PORT", "8765"))
MAX_REQUEST_BYTES = 16_384
MAX_JOIN_REQUESTS = 10
TRANSACTION_TYPES = {"income", "expense", "transfer"}
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)
# DNS rebinding'e karşı yalnız yerel adlarla gelen isteklere yanıt verilir.
# Telefondan ağ üzerinden erişim gerekirse ek adlar virgülle eklenebilir.
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"} | {
    host.strip().lower() for host in os.environ.get("AILE_BUTCESI_ALLOWED_HOSTS", "").split(",") if host.strip()
}
TEXT_LIMITS = {"title": 80}
NAME_LIMIT = 40
ACCOUNT_KINDS = {"nakit", "banka", "ortak", "kredi_karti", "birikim", "yatirim"}
KASA_KINDS = {"nakit", "banka", "ortak", "birikim"}  # aile kasası sayılabilen hesap türleri
CATEGORY_BEHAVIORS = {"expense", "donation", "reserve", "investment_allocation", "personal_goal", "income"}
EXPENSE_BEHAVIORS = {"expense", "donation"}
SAVING_BEHAVIORS = {"reserve", "investment_allocation", "personal_goal"}
MAX_AMOUNT_MINOR = 9_000_000_000_000_000
TRANSACTION_QUERY = """
    SELECT t.id, t.title,
        COALESCE(c.name, t.category) AS category, t.category_id,
        COALESCE(m.name, t.member_name) AS member_name, t.member_id,
        COALESCE(a.name, t.account_name) AS account_name, t.account_id,
        COALESCE(ta.name, t.target_account_name) AS target_account_name, t.target_account_id,
        t.transaction_date, t.amount_minor, t.transaction_type, t.recurring_id, t.split_group, t.refund_of,
        t.installment_group, t.installment_no, t.installment_count, t.is_family
    FROM transactions t
    LEFT JOIN categories c ON c.id = t.category_id
    LEFT JOIN members m ON m.id = t.member_id
    LEFT JOIN accounts a ON a.id = t.account_id
    LEFT JOIN accounts ta ON ta.id = t.target_account_id
"""


@contextmanager
def database() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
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
        if current < latest_version() and has_data_tables(connection):
            create_backup(f"goc-oncesi-v{current}", connection)
        apply_migrations(connection)


def backup_dir() -> Path:
    # Veri dizinine göre hesaplanır (testler ve HA add-on veri dizinini değiştirebilir).
    return DATA_DIR / "yedekler"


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
    if not DATABASE_PATH.exists() or any(p.name.startswith(f"aile-butcesi-{today}-") for p in backup_files()):
        return
    with database() as connection:
        if connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] or connection.execute("SELECT COUNT(*) FROM members").fetchone()[0]:
            create_backup("gunluk", connection)


def export_data(connection: sqlite3.Connection) -> dict[str, object]:
    tables = {}
    for table in DATA_TABLES:
        tables[table] = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid")]
    return {
        "app": "aile-butcesi",
        "app_version": APP_VERSION,
        "format": EXPORT_FORMAT,
        "schema_version": connection.execute("PRAGMA user_version").fetchone()[0],
        "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tables": tables,
    }


def counts(connection: sqlite3.Connection) -> dict[str, int]:
    return {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in DATA_TABLES}


def check_restored(connection: sqlite3.Connection) -> None:
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise ApiError(400, "Dosya bozuk görünüyor (bütünlük kontrolü geçmedi)")
    if connection.execute("PRAGMA foreign_key_check").fetchall():
        raise ApiError(400, "Dosyada birbirine bağlanamayan kayıtlar var (üye, hesap ya da kategori eksik)")
    if connection.execute("PRAGMA user_version").fetchone()[0] != latest_version():
        raise ApiError(400, "Dosya bu uygulamanın sürümüne taşınamadı")


def build_from_export(payload: object, work: sqlite3.Connection) -> None:
    """Dışa aktarma dosyasını boş bir veritabanına yazar: önce dosyanın şema sürümüne kadar göç,
    kayıtlar, sonra kalan göçler. Böylece eski sürümde alınmış dosyalar da geri yüklenebilir."""
    data = require_object(payload)
    if data.get("app") != "aile-butcesi" or data.get("format") != EXPORT_FORMAT:
        raise ApiError(400, "Bu dosya Aile Bütçesi dışa aktarma dosyası değil")
    version = data.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 5 or version > latest_version():
        raise ApiError(400, "Dosyanın şema sürümü bu uygulamayla uyumlu değil")
    tables = data.get("tables")
    if not isinstance(tables, dict) or set(tables) - set(DATA_TABLES):
        raise ApiError(400, "Dosyadaki tablo listesi tanınmadı")
    apply_migrations(work, upto=version)
    work.execute("PRAGMA foreign_keys = OFF")
    work.execute("BEGIN")
    present = [t for t in DATA_TABLES if work.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone()[0]]
    if set(tables) - set(present):
        raise ApiError(400, "Dosyadaki tablo listesi şema sürümüyle uyuşmuyor")
    # Göçlerin eklediği varsayılan kategoriler dosyadakiyle değiştirilir.
    for table in reversed(present):
        work.execute(f"DELETE FROM {table}")
    for table in present:
        rows = tables.get(table, [])
        if not isinstance(rows, list):
            raise ApiError(400, f"{table} tablosu liste olmalıdır")
        declared = {row[1]: (row[2] or "").upper() for row in work.execute(f"PRAGMA table_info({table})")}
        for row in rows:
            if not isinstance(row, dict) or not row or set(row) - set(declared):
                raise ApiError(400, f"{table} tablosunda tanınmayan alan var")
            if "id" in declared and (not isinstance(row.get("id"), int) or isinstance(row.get("id"), bool) or row["id"] <= 0):
                raise ApiError(400, f"{table} tablosunda geçersiz kimlik var")
            for column, value in row.items():
                expected = int if "INT" in declared[column] else str
                if value is not None and (type(value) is not expected):
                    raise ApiError(400, f"{table} tablosunda geçersiz değer var ({column})")
                if column.endswith("_date") and value is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    raise ApiError(400, f"{table} tablosunda geçersiz tarih var ({column})")
            columns = list(row)
            try:
                work.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})", [row[c] for c in columns])
            except sqlite3.IntegrityError:
                raise ApiError(400, f"{table} tablosunda kurallara uymayan ya da yinelenen kayıt var") from None
    if "member_incomes" in present:
        work.execute("INSERT INTO member_incomes (member_id, effective_month, monthly_income_minor)"
                     " SELECT id, ?, monthly_income_minor FROM members WHERE id NOT IN (SELECT member_id FROM member_incomes)", (FIRST_MONTH,))
    work.execute("COMMIT")
    work.execute("PRAGMA foreign_keys = ON")
    apply_migrations(work)


def prepare_restore(kind: str, body: bytes, work_path: Path) -> sqlite3.Connection:
    """Yüklenen dosyayı geçici bir veritabanında hazırlar ve doğrular; asıl veriye dokunmaz."""
    if kind == "json":
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "Geçersiz JSON dosyası") from None
    elif not body.startswith(b"SQLite format 3\x00"):
        raise ApiError(400, "Bu dosya bir SQLite veritabanı değil")
    else:
        work_path.write_bytes(body)
    work = sqlite3.connect(work_path, isolation_level=None)
    try:
        if kind == "json":
            build_from_export(payload, work)
        else:
            version = work.execute("PRAGMA user_version").fetchone()[0]
            if version > latest_version():
                raise ApiError(400, "Bu yedek uygulamanın daha yeni bir sürümüyle alınmış")
            if not has_data_tables(work):
                raise ApiError(400, "Bu veritabanında Aile Bütçesi kayıtları yok")
            apply_migrations(work)
        # Aile satırı olmayan (elle düzenlenmiş) dosyada varsayılan satır kurulur; kurulum tamamlanmış sayılır.
        work.execute("INSERT OR IGNORE INTO household (id, name, setup_completed) VALUES (1, 'Bizim Aile', 1)")
        # Senaryo kuralı yalnız harcama kategorilerine ait olabilir; elle düzenlenmiş dosyadaki gelir kuralları atılır.
        work.execute("DELETE FROM scenario_rules WHERE category_id IN (SELECT id FROM categories WHERE behavior = 'income')")
        check_restored(work)
    except sqlite3.DatabaseError:
        work.close()
        raise ApiError(400, "Dosya okunamadı ya da kurallara uymayan kayıt içeriyor") from None
    except BaseException:
        work.close()
        raise
    work.row_factory = sqlite3.Row
    return work


def restore_from(kind: str, body: bytes, dry_run: bool) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as folder:
        work = prepare_restore(kind, body, Path(folder) / "geri-yukleme.sqlite3")
        try:
            result: dict[str, object] = {"counts": counts(work)}
            if dry_run:
                return result
            result["backup"] = create_backup("geri-yukleme-oncesi").name
            with database() as connection:
                # Yönetici hesabı olmayan eski bir dosya, bugünkü yönetici hesabını silmez.
                keep = access.admin_account(connection)
                if keep is not None and work.execute("SELECT COUNT(*) FROM admin_account").fetchone()[0] == 0:
                    work.execute("INSERT INTO admin_account (id, name, password_hash) VALUES (1, ?, ?)",
                                 (keep["name"], keep["password_hash"]))
                work.backup(connection)
            # Üye kimlikleri değişmiş olabilir; herkes yeniden girer.
            access.SESSIONS.clear()
            return result
        finally:
            work.close()


def turkish_fold(value: str) -> str:
    """Türkçe büyük/küçük harf farkını yok sayarak karşılaştırma anahtarı üretir (İ→i, I→ı)."""
    return value.replace("İ", "i").replace("I", "ı").lower()


def clean_name(value: object, field: str, limit: int = NAME_LIMIT) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ApiError(400, f"{field} 1-{limit} karakter olmalıdır")
    return value.strip()


def clean_int(value: object, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ApiError(400, f"{field} {minimum}-{maximum} aralığında tam sayı olmalıdır")
    return value


def clean_active(payload: dict, current: int = 1) -> int:
    value = payload.get("active", bool(current))
    if not isinstance(value, bool):
        raise ApiError(400, "active alanı true/false olmalıdır")
    return int(value)


def require_object(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ApiError(400, "İstek gövdesi JSON nesnesi olmalıdır")
    return payload


def resolve(connection: sqlite3.Connection, table: str, payload: dict, id_field: str, name_field: str,
            label: str, allowed_inactive_id: int | None = None) -> sqlite3.Row | None:
    """Kimlik ya da (eski istemciler için) adla tablo satırını bulur. Pasif kayıt yalnız
    düzenlenen işlem zaten ona bağlıysa kabul edilir."""
    if payload.get(id_field) is not None:
        ref = payload[id_field]
        if isinstance(ref, bool) or not isinstance(ref, int):
            raise ApiError(400, f"{id_field} tam sayı olmalıdır")
        row = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (ref,)).fetchone()
    elif isinstance(payload.get(name_field), str) and payload[name_field].strip():
        row = connection.execute(f"SELECT * FROM {table} WHERE name = ?", (payload[name_field].strip(),)).fetchone()
    else:
        return None
    if row is None:
        raise ApiError(400, f"{label} bulunamadı")
    if not row["active"] and row["id"] != allowed_inactive_id:
        raise ApiError(400, f"{label} pasif; önce etkinleştirin")
    return row


def ensure_year_open(connection: sqlite3.Connection, iso_date: str) -> None:
    year = int(iso_date[:4])
    if connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
        raise ApiError(409, f"{year} yılı kapatıldı; bu yıla kayıt eklemek ya da değiştirmek için önce yılı yeniden açın")


def investment_target(connection: sqlite3.Connection) -> sqlite3.Row | None:
    """Yıl sonu kalanının aktarılacağı genel yatırım kategorisi."""
    return connection.execute(
        "SELECT id, name FROM categories WHERE behavior = 'investment_allocation' AND active = 1"
        " ORDER BY CASE WHEN name = 'Yatırım' THEN 0 ELSE 1 END, sort_order, id LIMIT 1"
    ).fetchone()


def effective_rates(connection: sqlite3.Connection, year: int) -> dict[int, int]:
    """Yılın oranları: o yıl ya da daha önceki bir yıl için en son girilen; hiç girilmediyse kategorinin genel oranı."""
    rates = {row["id"]: row["rate_bp"] for row in connection.execute("SELECT id, rate_bp FROM categories")}
    for row in connection.execute("SELECT category_id, rate_bp FROM year_rates WHERE year <= ? ORDER BY year", (year,)):
        rates[row["category_id"]] = row["rate_bp"]
    return rates


def check_rate_totals(connection: sqlite3.Connection, from_year: int | None) -> None:
    """Değişiklikten etkilenen hiçbir açık yılda oranların toplamı %100'ü aşmamalı."""
    closed = {row[0] for row in connection.execute("SELECT year FROM year_closings")}
    listed = {row[0] for row in connection.execute("SELECT DISTINCT year FROM year_rates")}
    if from_year is None:  # genel oran: yıla özel kaydı olmayan yılları etkiler
        years = listed | {date.today().year} | ({min(listed) - 1} if listed else set())
    else:
        years = {from_year} | {year for year in listed if year > from_year}
    active = [row[0] for row in connection.execute("SELECT id FROM categories WHERE active = 1 AND behavior <> 'income'")]
    for year in sorted(years - closed):
        rates = effective_rates(connection, year)
        total = sum(rates[category_id] for category_id in active)
        if total > 10000:
            raise ApiError(400, f"{year} yılında oranların toplamı %100'ü aşıyor (%{total / 100:g}); önce başka bir oranı azaltın")


def year_summary(connection: sqlite3.Connection, year: int) -> dict[str, object]:
    """Yılın gerçekleşen geliri × kategori oranı ile harcamayı karşılaştırır.
    Kapalı yılda dondurulmuş oranlar, açık yılda o yılın oranları kullanılır."""
    start, end = f"{year:04d}-01-01", f"{year:04d}-12-31"
    closing = connection.execute("SELECT * FROM year_closings WHERE year = ?", (year,)).fetchone()
    frozen = {row["category_id"]: row["rate_bp"] for row in connection.execute("SELECT category_id, rate_bp FROM plan_rates WHERE year = ?", (year,))}
    income = connection.execute(
        "SELECT COALESCE(SUM(amount_minor), 0) FROM transactions WHERE transaction_type = 'income' AND transaction_date BETWEEN ? AND ?",
        (start, end),
    ).fetchone()[0]
    spent_by = {row[0]: row[1] for row in connection.execute(
        "SELECT category_id, SUM(amount_minor) FROM transactions WHERE transaction_type = 'expense' AND transaction_date BETWEEN ? AND ? GROUP BY category_id",
        (start, end),
    )}
    rows = []
    rates = effective_rates(connection, year)
    for category in connection.execute(
        "SELECT id, name, group_name, behavior, rate_bp, active FROM categories WHERE behavior IN ('expense', 'donation') ORDER BY sort_order, id"
    ):
        # Kapalı yılda yalnız dondurulan oranlar geçerlidir; açık yılda pasif kategorinin payı yoktur.
        rate = frozen.get(category["id"], 0) if closing else (rates[category["id"]] if category["active"] else 0)
        spent = spent_by.get(category["id"], 0)
        if not rate and not spent:
            continue
        allocated = round(income * rate / 10000)
        rows.append({"category_id": category["id"], "name": category["name"], "group": category["group_name"], "rate_bp": rate,
                     "allocated_minor": allocated, "spent_minor": spent, "leftover_minor": allocated - spent})
    allocated_total = sum(r["allocated_minor"] for r in rows)
    spent_total = sum(r["spent_minor"] for r in rows)
    leftover = allocated_total - spent_total
    target = investment_target(connection)
    previous = connection.execute("SELECT transfer_minor FROM year_closings WHERE year = ?", (year - 1,)).fetchone()
    result: dict[str, object] = {
        "year": year,
        "closed": closing is not None,
        "closed_at": closing["closed_at"] if closing else None,
        "income_minor": income,
        "allocated_minor": allocated_total,
        "spent_minor": spent_total,
        "leftover_minor": leftover,
        "transfer_minor": max(leftover, 0),
        "target": dict(target) if target else None,
        "carried_in_minor": previous["transfer_minor"] if previous else 0,
        "categories": rows,
        "next_year_closed": connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year + 1,)).fetchone() is not None,
        "due_recurring": connection.execute(
            "SELECT COUNT(*) FROM recurring WHERE active = 1 AND next_date <= ?", (end,)
        ).fetchone()[0],
        "closable_from": f"{year:04d}-12-31",
    }
    if closing:
        # Kapanışta kaydedilen rakamlar esastır; sonradan değişen kategori adları yalnız etiketi etkiler.
        for key in ("income_minor", "allocated_minor", "spent_minor", "leftover_minor", "transfer_minor"):
            result[key] = closing[key]
        stored_target = connection.execute("SELECT id, name FROM categories WHERE id = ?", (closing["target_category_id"],)).fetchone()
        result["target"] = dict(stored_target) if stored_target else None
    return result


def year_report(connection: sqlite3.Connection, year: int, viewer: access.Viewer | None = None) -> dict[str, object]:
    """Yıllık rapor: aylara göre gelir ve gider (iadeler düşülmüş), kategori bazında plan, gerçekleşen
    ve önceki yıl, üyeler, en büyük harcamalar ve yatırıma giden net tutar. Transferler sayılmaz."""
    start, end = f"{year:04d}-01-01", f"{year:04d}-12-31"
    months = [{"month": f"{year:04d}-{m:02d}", "income_minor": 0, "expense_minor": 0} for m in range(1, 13)]
    member_totals: dict[object, dict[str, object]] = {}
    category_months: dict[int | None, list[int]] = {}
    for row in connection.execute(
            "SELECT CAST(substr(t.transaction_date, 6, 2) AS INTEGER) AS m, t.transaction_type, t.category_id, t.member_id,"
            " COALESCE(mb.name, t.member_name) AS member_name, SUM(t.amount_minor) AS total"
            " FROM transactions t LEFT JOIN members mb ON mb.id = t.member_id"
            " WHERE t.transaction_type IN ('income', 'expense') AND t.transaction_date BETWEEN ? AND ?"
            " GROUP BY m, t.transaction_type, t.category_id, t.member_id, member_name", (start, end)):
        key = "income_minor" if row["transaction_type"] == "income" else "expense_minor"
        months[row["m"] - 1][key] += row["total"]
        # Eski kayıtlarda üye kimliği yoksa kayıttaki ad kullanılır (işlem listesindeki gibi).
        member_key = row["member_id"] if row["member_id"] is not None else ("ad", row["member_name"] or "")
        member = member_totals.setdefault(member_key, {"member_id": row["member_id"], "name": row["member_name"] or "Belirtilmemiş",
                                                       "income_minor": 0, "expense_minor": 0})
        member[key] += row["total"]
        if key == "expense_minor":
            category_months.setdefault(row["category_id"], [0] * 12)[row["m"] - 1] += row["total"]
    previous: dict[int | None, int] = {}
    previous_seen: set[int | None] = set()
    for row in connection.execute(
            "SELECT category_id, SUM(amount_minor), COUNT(*) FROM transactions WHERE transaction_type = 'expense' AND transaction_date BETWEEN ? AND ? GROUP BY category_id",
            (f"{year - 1:04d}-01-01", f"{year - 1:04d}-12-31")):
        previous[row[0]] = row[1]
        previous_seen.add(row[0])
    previous_records = connection.execute(
        "SELECT COUNT(*) FROM transactions WHERE transaction_type IN ('income', 'expense') AND transaction_date BETWEEN ? AND ?",
        (f"{year - 1:04d}-01-01", f"{year - 1:04d}-12-31")).fetchone()[0]
    previous_income = connection.execute(
        "SELECT COALESCE(SUM(amount_minor), 0) FROM transactions WHERE transaction_type = 'income' AND transaction_date BETWEEN ? AND ?",
        (f"{year - 1:04d}-01-01", f"{year - 1:04d}-12-31")).fetchone()[0]
    summary = year_summary(connection, year)
    plan = {row["category_id"]: row for row in summary["categories"]}
    categories = []
    listed: set[int | None] = set()
    for category in connection.execute("SELECT id, name, group_name, behavior FROM categories WHERE behavior IN ('expense', 'donation') ORDER BY sort_order, id"):
        monthly = category_months.get(category["id"], [0] * 12)
        planned = plan.get(category["id"])
        if category["id"] not in category_months and not planned and category["id"] not in previous_seen:
            continue
        listed.add(category["id"])
        categories.append({"category_id": category["id"], "name": category["name"], "group": category["group_name"],
                           "behavior": category["behavior"], "months": monthly, "spent_minor": sum(monthly),
                           "planned_minor": planned["allocated_minor"] if planned else 0,
                           "rate_bp": planned["rate_bp"] if planned else 0,
                           "previous_minor": previous.get(category["id"], 0),
                           "has_previous": category["id"] in previous_seen})
    # Kategorisiz eski kayıtlar ve sonradan gider dışı davranışa çevrilmiş kategoriler tek satırda toplanır,
    # böylece satırların toplamı gider toplamına eşit kalır.
    other = [0] * 12
    for category_id, monthly in category_months.items():
        if category_id not in listed:
            other = [a + b for a, b in zip(other, monthly)]
    other_previous = sum(v for k, v in previous.items() if k not in listed)
    if any(other) or other_previous:
        categories.append({"category_id": None, "name": "Diğer / kategorisiz", "group": "—", "behavior": "expense",
                           "months": other, "spent_minor": sum(other), "planned_minor": 0, "rate_bp": 0,
                           "previous_minor": other_previous, "has_previous": any(k not in listed for k in previous_seen)})
    members = sorted(member_totals.values(), key=lambda member: turkish_fold(str(member["name"])))
    # En büyük harcamalar, bağlı iadeler düşülmüş net tutara göre; tamamen iade edilenler listelenmez.
    top = []
    for row in connection.execute(
            "SELECT * FROM (" + TRANSACTION_QUERY.replace("t.refund_of", "t.refund_of, t.amount_minor + COALESCE("
            "(SELECT SUM(r.amount_minor) FROM transactions r WHERE r.refund_of = t.id), 0) AS net_minor") +
            " WHERE t.transaction_type = 'expense' AND t.amount_minor > 0 AND t.transaction_date BETWEEN ? AND ?)"
            " WHERE net_minor > 0 ORDER BY net_minor DESC, transaction_date", (start, end)):
        if viewer is None or viewer.sees_movement(row):
            top.append(dict(row))
        if len(top) == 5:
            break
    invested = {"buy_minor": 0, "sell_minor": 0, "income_minor": 0, "fee_minor": 0}
    for trade in connection.execute("SELECT * FROM investment_trades WHERE trade_date BETWEEN ? AND ?", (start, end)):
        if viewer is not None and not viewer.sees_asset(trade["asset_id"]):
            continue
        gross = to_try(trade_gross_minor(trade), trade["fx_rate_micro"])
        fee = to_try(trade["fee_minor"], trade["fx_rate_micro"])
        amount = to_try(trade["amount_minor"], trade["fx_rate_micro"])
        if trade["trade_type"] == "buy":
            invested["buy_minor"] += gross + fee
        elif trade["trade_type"] == "sell":
            invested["sell_minor"] += gross - fee
        elif trade["trade_type"] == "dividend":
            invested["income_minor"] += amount - fee
        else:
            invested["fee_minor"] += amount
    income = sum(m["income_minor"] for m in months)
    expense = sum(m["expense_minor"] for m in months)
    years = sorted({int(row[0]) for row in connection.execute(
        "SELECT DISTINCT substr(transaction_date, 1, 4) FROM transactions WHERE transaction_date GLOB '[0-9][0-9][0-9][0-9]-*'")} | {date.today().year})
    return {
        "year": year,
        "years": years,
        "closed": summary["closed"],
        "income_minor": income,
        "expense_minor": expense,
        "net_minor": income - expense,
        "previous_income_minor": previous_income,
        "previous_expense_minor": sum(previous.values()),
        "previous_has_records": previous_records > 0,
        "months": months,
        "categories": categories,
        "members": members,
        "top_expenses": top,
        "investments": invested,
    }


def report_csv(report: dict[str, object]) -> bytes:
    """Kategori × ay tablosu; Excel'in Türkçe ayarıyla açılsın diye noktalı virgül ve virgüllü ondalık."""
    def money(minor: int) -> str:
        return f"{minor / 100:.2f}".replace(".", ",")

    def text(value: str) -> str:
        # Formül enjeksiyonuna karşı: hücre formül gibi başlıyorsa önüne kesme işareti konur.
        return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(["Kategori", "Grup", *[m["month"] for m in report["months"]], "Toplam", "Plan", "Önceki yıl"])
    writer.writerow(["Gelir", "", *[money(m["income_minor"]) for m in report["months"]], money(report["income_minor"]), "", money(report["previous_income_minor"])])
    for row in report["categories"]:
        writer.writerow([text(row["name"]), text(row["group"]), *[money(v) for v in row["months"]],
                         money(row["spent_minor"]), money(row["planned_minor"]), money(row["previous_minor"])])
    writer.writerow(["Gider toplamı", "", *[money(m["expense_minor"]) for m in report["months"]], money(report["expense_minor"]), "", money(report["previous_expense_minor"])])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def close_year(connection: sqlite3.Connection, year: int) -> dict[str, object]:
    today = date.today()
    if year > today.year or (year == today.year and today < date(year, 12, 31)):
        raise ApiError(400, f"{year} yılı en erken 31 Aralık'ta kapatılabilir")
    if connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
        raise ApiError(409, f"{year} yılı zaten kapatılmış")
    summary = year_summary(connection, year)
    if summary["target"] is None:
        raise ApiError(400, "Kalanın aktarılacağı etkin bir yatırım tahsisi kategorisi yok")
    connection.execute(
        "INSERT INTO year_closings (year, income_minor, allocated_minor, spent_minor, leftover_minor, transfer_minor, target_category_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (year, summary["income_minor"], summary["allocated_minor"], summary["spent_minor"], summary["leftover_minor"],
         summary["transfer_minor"], summary["target"]["id"]),
    )
    rates = effective_rates(connection, year)
    connection.executemany(
        "INSERT INTO plan_rates (year, category_id, rate_bp) VALUES (?, ?, ?)",
        [(year, row["id"], rates[row["id"]] if row["active"] else 0)
         for row in connection.execute("SELECT id, active FROM categories WHERE behavior != 'income'").fetchall()])
    return year_summary(connection, year)


def reopen_year(connection: sqlite3.Connection, year: int) -> dict[str, object]:
    if not connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
        raise ApiError(404, f"{year} yılı kapatılmamış")
    if connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year + 1,)).fetchone():
        raise ApiError(409, f"Önce {year + 1} yılını yeniden açın; devreden tutar ona bağlı")
    connection.execute("DELETE FROM plan_rates WHERE year = ?", (year,))
    connection.execute("DELETE FROM year_closings WHERE year = ?", (year,))
    return year_summary(connection, year)


def validate_transaction(connection: sqlite3.Connection, payload: object, existing: sqlite3.Row | None = None,
                         check_year: bool = True) -> dict[str, object]:
    payload = require_object(payload)
    for field in ("title", "transaction_date", "amount_minor", "transaction_type"):
        if field not in payload:
            raise ApiError(400, f"{field} alanı zorunludur")

    amount = payload["amount_minor"]
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ApiError(400, "Tutar kuruş cinsinden pozitif tam sayı olmalıdır")
    if amount > MAX_AMOUNT_MINOR:
        raise ApiError(400, "Tutar izin verilen üst sınırı aşıyor")

    transaction_type = payload["transaction_type"]
    # İade, eksi tutarlı gider olarak saklanır; istemci "refund" türüyle ve artı tutarla gönderir.
    refund = transaction_type == "refund"
    if refund:
        transaction_type = "expense"
        if payload.get("repeat") not in (None, "", "none"):
            raise ApiError(400, "İade tekrar eden kurala bağlanamaz")
    if transaction_type not in TRANSACTION_TYPES:
        raise ApiError(400, "Geçersiz işlem türü")

    title = clean_name(payload["title"], "title", TEXT_LIMITS["title"])

    transaction_date = payload["transaction_date"]
    if not isinstance(transaction_date, str):
        raise ApiError(400, "Tarih YYYY-MM-DD biçiminde olmalıdır")
    try:
        parsed_date = date.fromisoformat(transaction_date)
    except ValueError:
        raise ApiError(400, "Tarih YYYY-MM-DD biçiminde olmalıdır") from None
    if parsed_date.isoformat() != transaction_date:
        raise ApiError(400, "Tarih YYYY-MM-DD biçiminde olmalıdır")
    if not MIN_DATE <= parsed_date <= MAX_DATE:
        raise ApiError(400, "Tarih 2000-2100 aralığında olmalıdır")
    if check_year:
        ensure_year_open(connection, transaction_date)

    keep = (lambda field: existing[field] if existing is not None else None)
    member = resolve(connection, "members", payload, "member_id", "member_name", "Üye", keep("member_id"))
    if member is None:
        raise ApiError(400, "Üye seçilmelidir")
    account = resolve(connection, "accounts", payload, "account_id", "account_name", "Hesap", keep("account_id"))
    if account is None:
        raise ApiError(400, "Hesap seçilmelidir")

    target = None
    category = None
    if transaction_type == "transfer":
        target = resolve(connection, "accounts", payload, "target_account_id", "target_account_name", "Hedef hesap", keep("target_account_id"))
        if target is None:
            raise ApiError(400, "Transfer için hedef hesap seçilmelidir")
        if target["id"] == account["id"]:
            raise ApiError(400, "Transferde kaynak ve hedef hesap farklı olmalıdır")
        if payload.get("category_id") is not None:
            raise ApiError(400, "Transferde kategori kullanılmaz")
    else:
        if payload.get("target_account_id") is not None or payload.get("target_account_name") not in (None, ""):
            raise ApiError(400, "Hedef hesap yalnız transferde kullanılır")
        category = resolve(connection, "categories", payload, "category_id", "category", "Kategori", keep("category_id"))
        if category is None:
            raise ApiError(400, "Kategori seçilmelidir")
        allowed = EXPENSE_BEHAVIORS if transaction_type == "expense" else {"income"}
        if category["behavior"] not in allowed:
            raise ApiError(400, "Kategori bu işlem türüne uygun değil")

    refund_of = None
    if refund:
        refund_of = payload.get("refund_of")
        if refund_of is not None:
            original = connection.execute("SELECT * FROM transactions WHERE id = ?", (refund_of,)).fetchone() \
                if isinstance(refund_of, int) and not isinstance(refund_of, bool) else None
            if original is None or original["transaction_type"] != "expense" or original["amount_minor"] <= 0 \
                    or (existing is not None and original["id"] == existing["id"]):
                raise ApiError(400, "İadesi yapılan harcama bulunamadı")
            cap = original["amount_minor"]
            if original["installment_group"] is not None:
                if original["id"] != original["installment_group"]:
                    raise ApiError(400, "Taksitli alışverişin iadesi ilk taksite bağlanır")
                cap = connection.execute("SELECT SUM(amount_minor) FROM transactions WHERE installment_group = ?", (refund_of,)).fetchone()[0]
            if transaction_date < original["transaction_date"]:
                raise ApiError(400, "İade, harcamadan önceki bir tarihe girilemez")
            refunded = connection.execute(
                "SELECT COALESCE(SUM(-amount_minor), 0) FROM transactions WHERE refund_of = ? AND id IS NOT ?",
                (refund_of, existing["id"] if existing is not None else None)).fetchone()[0]
            if refunded + amount > cap:
                raise ApiError(400, "İadeler toplamı harcama tutarını aşamaz")
    elif payload.get("refund_of") is not None:
        raise ApiError(400, "refund_of yalnız iadede kullanılır")
    if existing is not None:
        ensure_refunds_fit(connection, existing["id"], amount if transaction_type == "expense" and not refund else 0, transaction_date)

    # Aile harcamasını herkes görür. Verilmezse kategorinin varsayılanı; kasadan ödenen her zaman aileye aittir.
    family = 0
    if transaction_type == "expense":
        requested = payload.get("is_family", keep("is_family"))
        if requested is None:
            requested = category["is_family"]
        if requested not in (True, False):
            raise ApiError(400, "is_family alanı true/false olmalıdır")
        family = 1 if account["is_kasa"] else int(requested)

    return {
        "title": title,
        "transaction_date": transaction_date,
        "amount_minor": -amount if refund else amount,
        "refund_of": refund_of,
        "transaction_type": transaction_type,
        "member_id": member["id"], "member_name": member["name"],
        "account_id": account["id"], "account_name": account["name"],
        "target_account_id": target["id"] if target else None,
        "target_account_name": target["name"] if target else None,
        "category_id": category["id"] if category else None,
        "category": category["name"] if category else "Transfer",
        "is_family": family,
    }


FIRST_MONTH = "2000-01"


def clean_month(value: object, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value) or not "2000-01" <= value <= "2100-12":
        raise ApiError(400, f"{label} YYYY-AA biçiminde olmalıdır")
    return value


def validate_member(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    values: dict[str, object] = {
        "name": clean_name(payload.get("name", current["name"] if current else None), "Ad"),
        "monthly_income_minor": clean_int(payload.get("monthly_income_minor", current["monthly_income_minor"] if current else 0),
                                          "Aylık gelir", 0, MAX_AMOUNT_MINOR),
        "active": clean_active(payload, current["active"] if current else 1),
    }
    # Aile kasasına aylık beklenen katkı isteğe bağlıdır; boş ya da 0 "serbest" demektir.
    expected = payload.get("kasa_expected_minor", current["kasa_expected_minor"] if current else None)
    if expected is not None:
        clean_int(expected, "Beklenen kasa katkısı", 0, MAX_AMOUNT_MINOR)
    values["kasa_expected_minor"] = expected or None
    previous = current["kasa_expected_minor"] if current else None
    values["kasa_expected_from"] = (current["kasa_expected_from"] if current else None) if values["kasa_expected_minor"] == previous \
        else date.today().strftime("%Y-%m")
    allowed = payload.get("can_manage", bool(current["can_manage"]) if current else True)
    if not isinstance(allowed, bool):
        raise ApiError(400, "can_manage alanı true/false olmalıdır")
    values["can_manage"] = int(allowed)
    # Gelirin hangi aydan itibaren geçerli olduğu; yeni üyede varsayılan tüm geçmiş, düzenlemede bu ay.
    default_month = FIRST_MONTH if current is None else date.today().strftime("%Y-%m")
    values["_income_from"] = clean_month(payload.get("income_from") or default_month, "Gelirin geçerli olduğu ay")
    remove = payload.get("remove_income_from")
    values["_remove_income_from"] = clean_month(remove, "Silinecek gelir ayı") if remove is not None else None
    values["_was_active"] = bool(current["active"]) if current is not None else True
    return values


def validate_goal(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    member = payload.get("member_id", current["member_id"] if current else None)
    if member is not None:
        clean_int(member, "Üye", 1, 2**62)
        if connection.execute("SELECT 1 FROM members WHERE id = ?", (member,)).fetchone() is None:
            raise ApiError(400, "Hedefin üyesi bulunamadı")
    account = payload.get("account_id", current["account_id"] if current else None)
    active = clean_active(payload, current["active"] if current else 1)
    if account is not None:
        clean_int(account, "Hesap", 1, 2**62)
        row = connection.execute("SELECT kind, track_balance FROM accounts WHERE id = ?", (account,)).fetchone()
        if row is None or row["kind"] == "kredi_karti" or not row["track_balance"]:
            raise ApiError(400, "Hedefe yalnız bakiyesi izlenen, kredi kartı olmayan bir hesap bağlanabilir")
        # Bir hesabın parası iki hedefte birden sayılmaz.
        other = connection.execute("SELECT name FROM goals WHERE account_id = ? AND active = 1 AND id IS NOT ?",
                                   (account, current["id"] if current else None)).fetchone()
        if active and other is not None:
            raise ApiError(400, f"Bu hesap \"{other['name']}\" hedefine bağlı")
    target_date = payload.get("target_date", current["target_date"] if current else None)
    return {
        "name": clean_name(payload.get("name", current["name"] if current else None), "Ad"),
        "member_id": member,
        "target_minor": clean_int(payload.get("target_minor", current["target_minor"] if current else None),
                                  "Hedef tutar", 1, MAX_AMOUNT_MINOR),
        "target_date": None if target_date in (None, "") else clean_date(target_date, "Hedef tarihi"),
        "account_id": account,
        "active": active,
    }


def validate_goal_entry(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    goal_id = clean_int(payload.get("goal_id", current["goal_id"] if current else None), "Hedef", 1, 2**62)
    goal = connection.execute("SELECT account_id FROM goals WHERE id = ?", (goal_id,)).fetchone()
    if goal is None:
        raise ApiError(400, "Hedef bulunamadı")
    if goal["account_id"] is not None:
        raise ApiError(400, "Hesaba bağlı hedefte birikim hesabın bakiyesinden okunur")
    amount = clean_int(payload.get("amount_minor", current["amount_minor"] if current else None), "Tutar",
                       -MAX_AMOUNT_MINOR, MAX_AMOUNT_MINOR)
    if not amount:
        raise ApiError(400, "Tutar sıfır olamaz")
    others = connection.execute("SELECT COALESCE(SUM(amount_minor), 0) FROM goal_entries WHERE goal_id = ? AND id IS NOT ?",
                                (goal_id, current["id"] if current else None)).fetchone()[0]
    if others + amount < 0:
        raise ApiError(400, "Hedefte bu kadar birikim yok")
    note = payload.get("note", current["note"] if current else "")
    if not isinstance(note, str) or len(note.strip()) > 80:
        raise ApiError(400, "Not en çok 80 karakter olabilir")
    return {
        "goal_id": goal_id,
        "entry_date": clean_date(payload.get("entry_date", current["entry_date"] if current else None), "Tarih", future_ok=False),
        "amount_minor": amount,
        "note": note.strip(),
    }


def goal_summary(connection: sqlite3.Connection, goal: dict, today: date) -> dict[str, object]:
    """Hedefte biriken, kalan ve hedef tarihine yetişmek için ayda ayrılması gereken tutar."""
    if goal["account_id"] is None:
        saved = connection.execute("SELECT COALESCE(SUM(amount_minor), 0) FROM goal_entries WHERE goal_id = ?",
                                   (goal["id"],)).fetchone()[0]
    else:
        account = dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (goal["account_id"],)).fetchone())
        saved = None if account["kind"] == "kredi_karti" else account_balance(connection, account, today.isoformat())
    remaining = None if saved is None else max(0, goal["target_minor"] - saved)
    months_left = monthly = None
    overdue = False
    if goal["target_date"] and remaining:
        target = date.fromisoformat(goal["target_date"])
        overdue = target < today
        if not overdue:
            # Bu ay içindeki hedef için kalanın tamamı gerekir.
            months_left = max(1, (target.year - today.year) * 12 + target.month - today.month)
            monthly = -(-remaining // months_left)
    return {"saved_minor": saved, "remaining_minor": remaining, "months_left": months_left,
            "monthly_needed_minor": monthly, "overdue": overdue}


def next_month(month: str) -> str:
    year, number = int(month[:4]), int(month[5:])
    return f"{year + number // 12:04d}-{number % 12 + 1:02d}"


def sync_member_income(connection: sqlite3.Connection, member_id: int, amount: int, month: str, changed: bool,
                       remove_month: str | None = None, was_active: bool = True, active: bool = True) -> None:
    """Gelir geçmişini günceller ve üyenin bugünkü gelirini geçmişten yeniden hesaplar.
    Pasifleştirilen üyenin geliri sonraki aydan 0 olur; böylece geçmiş ayların beklenen geliri korunur."""
    this_month = date.today().strftime("%Y-%m")
    if not connection.execute("SELECT 1 FROM member_incomes WHERE member_id = ?", (member_id,)).fetchone():
        # Geçmişi olmayan üye (eski kayıt ya da eksik geri yükleme): mevcut gelir başlangıç kabul edilir.
        current = connection.execute("SELECT monthly_income_minor FROM members WHERE id = ?", (member_id,)).fetchone()[0]
        connection.execute("INSERT INTO member_incomes (member_id, effective_month, monthly_income_minor) VALUES (?, ?, ?)",
                           (member_id, FIRST_MONTH, amount if changed else current))
    upsert = ("INSERT INTO member_incomes (member_id, effective_month, monthly_income_minor) VALUES (?, ?, ?)"
              " ON CONFLICT (member_id, effective_month) DO UPDATE SET monthly_income_minor = excluded.monthly_income_minor")
    if remove_month is not None:
        if remove_month == FIRST_MONTH:
            raise ApiError(400, "Başlangıç geliri silinemez; tutarını değiştirebilirsiniz")
        if connection.execute("DELETE FROM member_incomes WHERE member_id = ? AND effective_month = ?", (member_id, remove_month)).rowcount == 0:
            raise ApiError(404, "Bu ay için gelir kaydı yok")
    if changed:
        connection.execute(upsert, (member_id, month, amount))
    if was_active and not active:
        connection.execute(upsert, (member_id, next_month(this_month), 0))
    elif active and not was_active:
        last = connection.execute(
            "SELECT monthly_income_minor FROM member_incomes WHERE member_id = ? AND monthly_income_minor > 0"
            " ORDER BY effective_month DESC LIMIT 1", (member_id,)).fetchone()
        if not changed and last:
            connection.execute(upsert, (member_id, this_month, last[0]))
        connection.execute("DELETE FROM member_incomes WHERE member_id = ? AND effective_month > ? AND monthly_income_minor = 0",
                           (member_id, this_month))
    now = connection.execute(
        "SELECT monthly_income_minor FROM member_incomes WHERE member_id = ? AND effective_month <= ? ORDER BY effective_month DESC LIMIT 1",
        (member_id, this_month),
    ).fetchone()
    connection.execute("UPDATE members SET monthly_income_minor = ? WHERE id = ?", (now[0] if now else 0, member_id))


def validate_account(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    kind = payload.get("kind", current["kind"] if current else "banka")
    if kind not in ACCOUNT_KINDS:
        raise ApiError(400, "Hesap türü geçersiz")
    owner = payload.get("owner_member_id", current["owner_member_id"] if current else None)
    if owner is not None:
        clean_int(owner, "Sahip", 1, 2**62)
        if connection.execute("SELECT 1 FROM members WHERE id = ?", (owner,)).fetchone() is None:
            raise ApiError(400, "Sahip üye bulunamadı")
    day = payload.get("payment_day", current["payment_day"] if current else None)
    if day is not None:
        clean_int(day, "Ödeme günü", 1, 31)
    statement_day = payload.get("statement_day", current["statement_day"] if current else None)
    if statement_day is not None:
        clean_int(statement_day, "Hesap kesim günü", 1, 31)
    limit = payload.get("credit_limit_minor", current["credit_limit_minor"] if current else None)
    if limit is not None:
        clean_int(limit, "Kart limiti", 0, MAX_AMOUNT_MINOR)
    if kind != "kredi_karti":
        day = statement_day = limit = None
    # Birikim kutusu yalnız aile hesaplarında tutulur: sahibi olmayan ve kredi kartı olmayan hesap.
    saving = payload.get("saving_category_id", current["saving_category_id"] if current else None)
    if owner is not None or kind == "kredi_karti":
        saving = None
    elif saving is not None:
        clean_int(saving, "Birikim kutusu", 1, 2**62)
        box = connection.execute("SELECT behavior FROM categories WHERE id = ?", (saving,)).fetchone()
        if box is None or box["behavior"] not in SAVING_BEHAVIORS:
            raise ApiError(400, "Birikim kutusu yalnız sağlık, yatırım ya da hedef kategorisi olabilir")
    # Yeni ortak hesap kendiliğinden aile kasası sayılır.
    kasa = payload.get("is_kasa", bool(current["is_kasa"]) if current else kind == "ortak")
    if not isinstance(kasa, bool):
        raise ApiError(400, "is_kasa alanı true/false olmalıdır")
    track = payload.get("track_balance", bool(current["track_balance"]) if current else False)
    if not isinstance(track, bool):
        raise ApiError(400, "track_balance alanı true/false olmalıdır")
    opening = payload.get("opening_balance_minor", current["opening_balance_minor"] if current else 0)
    clean_int(opening, "Açılış bakiyesi", -MAX_AMOUNT_MINOR, MAX_AMOUNT_MINOR)
    opening_date = payload.get("opening_date", current["opening_date"] if current else None)
    if opening_date in (None, ""):
        opening_date = date.today().isoformat() if track else None
    else:
        try:
            parsed = date.fromisoformat(opening_date) if isinstance(opening_date, str) else None
        except ValueError:
            parsed = None
        if parsed is None or parsed.isoformat() != opening_date or not MIN_DATE <= parsed <= MAX_DATE:
            raise ApiError(400, "Açılış tarihi YYYY-MM-DD biçiminde, 2000-2100 aralığında olmalıdır")
    return {
        "name": clean_name(payload.get("name", current["name"] if current else None), "Ad"),
        "kind": kind,
        "owner_member_id": owner,
        "saving_category_id": saving,
        "payment_day": day,
        "statement_day": statement_day,
        "credit_limit_minor": limit,
        "is_kasa": int(kasa and kind in KASA_KINDS),
        "track_balance": int(track),
        "opening_balance_minor": opening,
        "opening_date": opening_date,
        "active": clean_active(payload, current["active"] if current else 1),
    }


def validate_category(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    name = clean_name(payload.get("name", current["name"] if current else None), "Ad")
    if turkish_fold(name) == "transfer":
        raise ApiError(400, "\"Transfer\" adı ayrılmıştır")
    behavior = payload.get("behavior", current["behavior"] if current else "expense")
    if behavior not in CATEGORY_BEHAVIORS:
        raise ApiError(400, "Kategori davranışı geçersiz")
    rate = clean_int(payload.get("rate_bp", current["rate_bp"] if current else 0), "Oran", 0, 10000)
    active = clean_active(payload, current["active"] if current else 1)
    # "year" gelirse oran o yıldan itibaren geçerlidir ve genel oran (önceki yıllar) değişmez.
    year = payload.get("year")
    year_rate = None
    if year is not None:
        clean_int(year, "Yıl", MIN_DATE.year, MAX_DATE.year)
    if behavior == "income":
        rate = 0
        if current is not None:
            connection.execute("DELETE FROM year_rates WHERE category_id = ?", (current["id"],))
    elif year is not None:
        previous = effective_rates(connection, year)[current["id"]] if current else 0
        if "rate_bp" in payload and rate != previous:
            if connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
                raise ApiError(409, f"{year} yılı kapatıldı; oranını değiştirmek için önce yılı yeniden açın")
            year_rate = (year, rate)
        rate = current["rate_bp"] if current else 0
    if behavior not in SAVING_BEHAVIORS and current is not None:
        connection.execute("UPDATE accounts SET saving_category_id = NULL WHERE saving_category_id = ?", (current["id"],))
    if behavior == "income" and current is not None:
        # Gelire çevrilen kategori senaryolarda yer almaz.
        connection.execute("DELETE FROM scenario_rules WHERE category_id = ?", (current["id"],))
    sort_order = payload.get("sort_order", current["sort_order"] if current else None)
    if sort_order is None:
        sort_order = connection.execute("SELECT COALESCE(MAX(sort_order), 0) + 10 FROM categories WHERE behavior <> 'income'").fetchone()[0]
    clean_int(sort_order, "Sıra", 0, 1_000_000)
    family = payload.get("is_family", bool(current["is_family"]) if current else False)
    if family not in (True, False):
        raise ApiError(400, "is_family alanı true/false olmalıdır")
    return {
        "_year_rate": year_rate,
        # Yeniden etkinleştirmede oran bütün yıllara döner; hepsi denetlenir.
        "_rate_year": None if current is not None and active and not current["active"] else year,
        "is_family": int(bool(family) and behavior in EXPENSE_BEHAVIORS),
        "name": name,
        "group_name": clean_name(payload.get("group_name", current["group_name"] if current else None), "Grup"),
        "behavior": behavior,
        "rate_bp": rate,
        "sort_order": sort_order,
        "active": active,
    }


def validate_scenario(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    """Senaryo ve kategori kesintileri. rules verilirse senaryonun tüm kuralları onunla değiştirilir."""
    payload = require_object(payload)
    get = lambda field, default=None: payload.get(field, current[field] if current is not None else default)
    name = clean_name(get("name"), "Senaryo adı")
    for other in connection.execute("SELECT id, name FROM scenarios WHERE id IS NOT ?", (current["id"] if current is not None else None,)):
        if turkish_fold(other["name"]) == turkish_fold(name):
            raise ApiError(409, "Bu adla bir senaryo zaten var")
    note = get("note", "")
    note = "" if note is None else note
    if not isinstance(note, str):
        raise ApiError(400, "Not metin olmalıdır")
    if len(note.strip()) > 200:
        raise ApiError(400, "Not en fazla 200 karakter olmalıdır")
    values: dict[str, object] = {
        "name": name,
        "income_drop_bp": clean_int(get("income_drop_bp", 5000), "Gelir düşüşü", 0, 10000),
        "extra_income_minor": clean_int(get("extra_income_minor", 0), "Ek gelir", 0, MAX_AMOUNT_MINOR),
        "note": note.strip(),
        # Boşsa düşüş bütün aile gelirine, doluysa yalnız o üyenin gelirine uygulanır.
        "member_id": optional_ref(connection, "members", get("member_id"), "Üye", current["member_id"] if current is not None else None),
        "active_since": current["active_since"] if current is not None else None,
    }
    if "is_active" in payload:
        if payload["is_active"] not in (True, False):
            raise ApiError(400, "is_active alanı true/false olmalıdır")
        values["active_since"] = (values["active_since"] or date.today().isoformat()) if payload["is_active"] else None
        if payload["is_active"]:  # aynı anda tek senaryo devrede olur
            connection.execute("UPDATE scenarios SET active_since = NULL WHERE id IS NOT ?", (current["id"] if current is not None else None,))
    rules = payload.get("rules")
    if rules is None and current is None:
        rules = []
    if rules is not None:
        if not isinstance(rules, list) or len(rules) > 500:
            raise ApiError(400, "rules liste olmalıdır")
        clean: dict[int, int] = {}
        for rule in rules:
            if not isinstance(rule, dict):
                raise ApiError(400, "Her kural nesne olmalıdır")
            category_id = rule.get("category_id")
            category = connection.execute("SELECT behavior FROM categories WHERE id = ?", (category_id,)).fetchone() \
                if isinstance(category_id, int) and not isinstance(category_id, bool) else None
            if category is None or category["behavior"] == "income":
                raise ApiError(400, "Kuraldaki kategori bulunamadı")
            if category_id in clean:
                raise ApiError(400, "Bir kategori için tek kural girilebilir")
            clean[category_id] = clean_int(rule.get("cut_bp"), "Kesinti", 0, 10000)
        values["_rules"] = {key: value for key, value in clean.items() if value}
    return values


def save_scenario_rules(connection: sqlite3.Connection, scenario_id: int, rules: dict[int, int]) -> None:
    connection.execute("DELETE FROM scenario_rules WHERE scenario_id = ?", (scenario_id,))
    connection.executemany("INSERT INTO scenario_rules (scenario_id, category_id, cut_bp) VALUES (?, ?, ?)",
                           [(scenario_id, category_id, cut) for category_id, cut in rules.items()])


# Ayar kaynakları: tablo, doğrulayıcı ve kullanımda olup olmadığını soran sorgu.
FREQUENCIES = {"weekly", "monthly", "yearly"}


def shift_date(value: date, frequency: str, anchor_day: int) -> date:
    """Bir sonraki tekrar tarihi. Ayın 31'i gibi günler kısa aylarda ayın son gününe kayar."""
    if frequency == "weekly":
        return value + timedelta(days=7)
    year, month = value.year, value.month
    if frequency == "monthly":
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    else:
        year += 1
    return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))


def parse_iso_date(value: object, label: str) -> date:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        parsed = None
    if parsed is None or parsed.isoformat() != value or not MIN_DATE <= parsed <= MAX_DATE:
        raise ApiError(400, f"{label} YYYY-MM-DD biçiminde, 2000-2100 aralığında olmalıdır")
    return parsed


MAX_SPLITS = 20


def ensure_refunds_fit(connection: sqlite3.Connection, transaction_id: int, new_amount: int, new_date: str | None) -> None:
    """İadesi girilmiş harcama, iadeler toplamının altına düşürülemez, türü değişemez, ilk iadeden sonraya taşınamaz.
    Harcama silinirse iadeleri bağımsız iade olarak kalır (refund_of boşalır)."""
    refunded, earliest = connection.execute(
        "SELECT COALESCE(SUM(-amount_minor), 0), MIN(transaction_date) FROM transactions WHERE refund_of = ?", (transaction_id,)).fetchone()
    if earliest is None:
        return
    if new_amount < refunded:
        raise ApiError(409, "Bu harcamaya girilmiş iadeler var; tutarı iadeler toplamının altına düşürülemez ya da türü değiştirilemez")
    if new_date is not None and new_date > earliest:
        raise ApiError(409, "Bu harcamaya girilmiş iadeler var; tarihi ilk iadeden sonraya taşınamaz")


def save_split(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> tuple[int, dict]:
    """Bölünmüş gider: ortak alanlar (başlık, tarih, üye, hesap) ve kategori başına tutarlar.
    Var olan grup yerinde güncellenir; tek parça kalırsa sıradan işleme döner."""
    payload = require_object(payload)
    splits = payload.get("splits")
    if not isinstance(splits, list) or not 1 <= len(splits) <= MAX_SPLITS or (current is None and len(splits) < 2):
        raise ApiError(400, f"Bölünmüş işlem 2-{MAX_SPLITS} parça olmalıdır")
    if payload.get("transaction_type") != "expense":
        raise ApiError(400, "Yalnız gider kategorilere bölünebilir")
    if payload.get("repeat") not in (None, "", "none"):
        raise ApiError(400, "Bölünmüş işlem tekrar eden kurala bağlanamaz")
    group = []
    if current is not None:
        group = [dict(row) for row in connection.execute(
            "SELECT * FROM transactions WHERE id = ? OR (split_group IS NOT NULL AND split_group = ?) ORDER BY id",
            (current["id"], current["split_group"]))]
        if any(row["amount_minor"] < 0 or row["transaction_type"] != "expense" for row in group):
            raise ApiError(400, "İade ya da gider olmayan işlem bölünemez")
    parts = []
    for index, split in enumerate(splits):
        if not isinstance(split, dict):
            raise ApiError(400, "Her parça nesne olmalıdır")
        part = {**payload, "category_id": split.get("category_id"), "amount_minor": split.get("amount_minor")}
        part.pop("splits", None)
        part.pop("refund_of", None)
        part.pop("category", None)
        if split.get("title") not in (None, ""):
            part["title"] = split["title"]
        keep_row = group[index] if index < len(group) else None
        parts.append(validate_transaction(connection, part, keep_row))
    total = sum(part["amount_minor"] for part in parts)
    if "amount_minor" in payload and payload["amount_minor"] != total:
        raise ApiError(400, "Parçaların toplamı işlem tutarına eşit olmalıdır")
    if total > MAX_AMOUNT_MINOR:
        raise ApiError(400, "Tutar izin verilen üst sınırı aşıyor")
    ids = []
    for index, values in enumerate(parts):
        columns = list(values)
        if index < len(group):
            connection.execute(
                f"UPDATE transactions SET {', '.join(f'{c} = :{c}' for c in columns)}, updated_at = CURRENT_TIMESTAMP WHERE id = :id",
                {**values, "id": group[index]["id"]})
            ids.append(group[index]["id"])
        else:
            cursor = connection.execute(
                f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values)
            ids.append(cursor.lastrowid)
    for row in group[len(parts):]:
        connection.execute("DELETE FROM transactions WHERE id = ?", (row["id"],))
    split_group = ids[0] if len(ids) > 1 else None
    connection.execute(f"UPDATE transactions SET split_group = ? WHERE id IN ({', '.join('?' * len(ids))})",
                       (split_group, *ids))
    return (201 if current is None else 200), {"id": ids[0], "ids": ids, "split_group": split_group}


MAX_INSTALLMENTS = 36


def installment_rows(connection: sqlite3.Connection, current: sqlite3.Row) -> list[dict]:
    """Düzenlenen ya da silinen kaydın taksit grubu (grup yoksa kaydın kendisi), sırayla."""
    return [dict(row) for row in connection.execute(
        "SELECT * FROM transactions WHERE id = ? OR (installment_group IS NOT NULL AND installment_group = ?) ORDER BY installment_no, id",
        (current["id"], current["installment_group"]))]


def save_installments(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> tuple[int, dict]:
    """Kartla taksitli alışveriş: toplam tutar aylara bölünür, her ay bir gider yazılır. Kuruş artığı ilk taksittedir.
    Grup bütün olarak düzenlenir; taksit sayısı 1 olursa sıradan işleme döner."""
    payload = require_object(payload)
    count = clean_int(payload.get("installments"), "Taksit sayısı", 1, MAX_INSTALLMENTS)
    if payload.get("transaction_type") != "expense":
        raise ApiError(400, "Yalnız kart harcaması taksitlendirilebilir")
    if "splits" in payload or (current is not None and current["split_group"] is not None):
        raise ApiError(400, "Bölünmüş harcama taksitlendirilemez")
    if payload.get("repeat") not in (None, "", "none"):
        raise ApiError(400, "Taksitli alışveriş tekrar eden kurala bağlanamaz")
    group = installment_rows(connection, current) if current is not None else []
    if any(row["amount_minor"] < 0 or row["transaction_type"] != "expense" for row in group):
        raise ApiError(400, "İade ya da gider olmayan işlem taksitlendirilemez")
    for row in group:
        ensure_year_open(connection, row["transaction_date"])
    purchase = {key: value for key, value in payload.items() if key not in ("installments", "refund_of", "repeat")}
    # Toplam tutar, tarih (ilk taksit), üye, hesap ve kategori sıradan işlem gibi doğrulanır.
    base = validate_transaction(connection, purchase, group[0] if group else None)
    if connection.execute("SELECT kind FROM accounts WHERE id = ?", (base["account_id"],)).fetchone()[0] != "kredi_karti":
        raise ApiError(400, "Taksit yalnız kredi kartı harcamasında kullanılır")
    total = base["amount_minor"]
    if total < count:
        raise ApiError(400, "Tutar taksit sayısına bölünemeyecek kadar küçük")
    each = total // count
    first = date.fromisoformat(base["transaction_date"])
    dates = [day_of_month(first.year, first.month + index, first.day) for index in range(count)]
    if dates[-1] > MAX_DATE:
        raise ApiError(400, "Son taksit izin verilen tarih aralığını aşıyor")
    ids = []
    for index, day in enumerate(dates):
        ensure_year_open(connection, day.isoformat())
        values = {**base, "transaction_date": day.isoformat(), "amount_minor": total - each * (count - 1) if index == 0 else each,
                  "installment_no": index + 1 if count > 1 else None, "installment_count": count if count > 1 else None}
        columns = list(values)
        if index < len(group):
            connection.execute(
                f"UPDATE transactions SET {', '.join(f'{c} = :{c}' for c in columns)}, updated_at = CURRENT_TIMESTAMP WHERE id = :id",
                {**values, "id": group[index]["id"]})
            ids.append(group[index]["id"])
        else:
            cursor = connection.execute(
                f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values)
            ids.append(cursor.lastrowid)
    for row in group[count:]:
        connection.execute("DELETE FROM transactions WHERE id = ?", (row["id"],))
    group_id = ids[0] if count > 1 else None
    connection.execute(f"UPDATE transactions SET installment_group = ? WHERE id IN ({', '.join('?' * len(ids))})", (group_id, *ids))
    return (201 if current is None else 200), {"id": ids[0], "ids": ids, "installment_group": group_id}


RECURRING_TX_FIELDS = ("title", "amount_minor", "transaction_type", "member_id", "account_id", "target_account_id", "category_id",
                       "is_family")


def validate_recurring(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    merged = {**(dict(current) if current else {}), **payload}
    next_date = parse_iso_date(merged.get("next_date"), "Sonraki tarih")
    tx = {field: merged.get(field) for field in RECURRING_TX_FIELDS}
    for name_field in ("member_name", "account_name", "target_account_name", "category"):
        if name_field in payload:
            tx[name_field] = payload[name_field]
    tx["transaction_date"] = next_date.isoformat()
    if tx.get("transaction_type") not in TRANSACTION_TYPES:
        raise ApiError(400, "Tekrar eden kural gelir, gider ya da transfer olmalıdır")
    # Kural tanımı kapalı yıla kayıt yazmaz; kayıt "Kaydet" ile oluşurken yıl yine denetlenir.
    values = validate_transaction(connection, tx, current, check_year=False)
    frequency = merged.get("frequency")
    if frequency not in FREQUENCIES:
        raise ApiError(400, "Tekrar sıklığı weekly, monthly ya da yearly olmalıdır")
    if current is not None and "next_date" not in payload and "anchor_day" not in payload:
        anchor = current["anchor_day"]
    else:
        anchor = clean_int(payload.get("anchor_day", next_date.day), "Ayın günü", 1, 31)
    end_date = merged.get("end_date")
    if end_date in (None, ""):
        end_date = None
    elif parse_iso_date(end_date, "Bitiş tarihi") < next_date:
        raise ApiError(400, "Bitiş tarihi sonraki tarihten önce olamaz")
    return {
        **{field: values[field] for field in RECURRING_TX_FIELDS},
        "frequency": frequency,
        "anchor_day": anchor,
        "next_date": next_date.isoformat(),
        "end_date": end_date,
        "active": clean_active(payload, current["active"] if current else 1),
    }


def advance_recurring(connection: sqlite3.Connection, rule: sqlite3.Row) -> dict[str, object]:
    following = shift_date(date.fromisoformat(rule["next_date"]), rule["frequency"], rule["anchor_day"])
    active = int(rule["end_date"] is None or following.isoformat() <= rule["end_date"])
    connection.execute("UPDATE recurring SET next_date = ?, active = ? WHERE id = ?", (following.isoformat(), active, rule["id"]))
    return {"next_date": following.isoformat(), "active": bool(active)}


def post_recurring(connection: sqlite3.Connection, rule_id: int, payload: dict, skip: bool) -> tuple[int, dict]:
    """Vadesi gelen tekrarı işleme dönüştürür (ya da atlar) ve sonraki tarihe ilerletir."""
    rule = connection.execute("SELECT * FROM recurring WHERE id = ?", (rule_id,)).fetchone()
    if rule is None:
        raise ApiError(404, "Kayıt bulunamadı")
    if not rule["active"]:
        raise ApiError(400, "Bu tekrar eden işlem pasif")
    result: dict[str, object] = {"id": rule_id, "occurrence": rule["next_date"]}
    if not skip:
        tx = {field: rule[field] for field in RECURRING_TX_FIELDS}
        tx["transaction_date"] = payload.get("transaction_date", rule["next_date"])
        if "amount_minor" in payload:
            tx["amount_minor"] = payload["amount_minor"]
        values = validate_transaction(connection, tx, rule)
        values["recurring_id"] = rule_id
        columns = list(values)
        cursor = connection.execute(
            f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values
        )
        result["transaction_id"] = cursor.lastrowid
    result.update(advance_recurring(connection, rule))
    return (200 if skip else 201), result


# ---- Yatırımlar ----
PRICE_SOURCES = {"elle", "tefas", "yahoo", "coingecko"}
PRICE_CODE_PATTERNS = {"tefas": re.compile(r"[A-Z0-9]{2,6}"), "yahoo": re.compile(r"[A-Z0-9][A-Z0-9.=^-]{0,19}"),
                       "coingecko": re.compile(r"[a-z0-9][a-z0-9-]{0,79}")}
PRICE_CODE_HINTS = {"tefas": "TEFAS fon kodu 2-6 harf ya da rakam olmalıdır (örn. AFT)",
                    "yahoo": "Yahoo Finance sembolü girilmelidir (örn. THYAO.IS, VOO)",
                    "coingecko": "CoinGecko kimliği küçük harf ve tire olmalıdır (örn. bitcoin)"}
ASSET_TYPES = {"hisse", "fon", "etf", "altin", "doviz", "kripto", "tahvil", "diger"}
CURRENCIES = {"TRY", "USD", "EUR", "GBP"}
TRADE_TYPES = {"buy", "sell", "dividend", "fee"}
MICRO = 1_000_000
# Son fiyatı bu günden eski olan varlık "fiyat eski" diye işaretlenir.
STALE_PRICE_DAYS = 7


def clean_date(value: object, label: str, future_ok: bool = True) -> str:
    if not isinstance(value, str):
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde olmalıdır")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde olmalıdır") from None
    if parsed.isoformat() != value or not MIN_DATE <= parsed <= MAX_DATE:
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde ve 2000-2100 aralığında olmalıdır")
    if not future_ok and parsed > date.today():
        raise ApiError(400, f"{label} bugünden ileri olamaz")
    return value


def optional_ref(connection: sqlite3.Connection, table: str, value: object, label: str, allowed_inactive_id: int | None = None) -> int | None:
    """İsteğe bağlı kimlik; pasif kayıt yalnız düzenlenen kayıt zaten ona bağlıysa kabul edilir."""
    if value in (None, ""):
        return None
    row = connection.execute(f"SELECT active FROM {table} WHERE id = ?", (value,)).fetchone() \
        if not isinstance(value, bool) and isinstance(value, int) else None
    if row is None:
        raise ApiError(400, f"{label} bulunamadı")
    if not row["active"] and value != allowed_inactive_id:
        raise ApiError(400, f"{label} pasif; önce etkinleştirin")
    return value


def clean_price_source(price_source: object, raw_code: object, currency: str) -> str | None:
    """Fiyat kaynağı ve kaynaktaki kod; elle girilen fiyatta kod yoktur."""
    if price_source not in PRICE_SOURCES:
        raise ApiError(400, "Fiyat kaynağı elle, TEFAS, Yahoo Finance ya da CoinGecko olmalıdır")
    if price_source == "elle":
        return None
    raw = raw_code.strip() if isinstance(raw_code, str) else ""
    price_code = raw.lower() if price_source == "coingecko" else raw.upper()
    if not PRICE_CODE_PATTERNS[price_source].fullmatch(price_code):
        raise ApiError(400, PRICE_CODE_HINTS[price_source])
    if price_source == "tefas" and currency != "TRY":
        raise ApiError(400, "TEFAS fon fiyatları TL'dir; varlığın para birimi TRY olmalıdır")
    return price_code


def validate_asset(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    get = lambda key, default=None: payload.get(key, current[key] if current is not None else default)
    asset_type = get("asset_type", "hisse")
    if asset_type not in ASSET_TYPES:
        raise ApiError(400, "Geçersiz varlık türü")
    currency = get("currency", "TRY")
    if currency not in CURRENCIES:
        raise ApiError(400, "Para birimi TRY, USD, EUR ya da GBP olmalıdır")
    has_trades = current is not None and connection.execute(
        "SELECT 1 FROM investment_trades WHERE asset_id = ?", (current["id"],)).fetchone() is not None
    has_prices = current is not None and connection.execute(
        "SELECT 1 FROM asset_prices WHERE asset_id = ?", (current["id"],)).fetchone() is not None
    if current is not None and currency != current["currency"] and (has_trades or has_prices):
        raise ApiError(409, "İşlemi ya da fiyatı olan varlığın para birimi değiştirilemez")
    symbol = get("symbol")
    symbol = clean_name(symbol, "Sembol", 20).upper() if symbol not in (None, "") else None
    keep = (lambda field: current[field] if current is not None else None)
    account_id = optional_ref(connection, "accounts", get("account_id"), "Hesap", keep("account_id"))
    if account_id is not None and connection.execute("SELECT kind FROM accounts WHERE id = ?", (account_id,)).fetchone()[0] == "kredi_karti":
        raise ApiError(400, "Varlık kredi kartı hesabına bağlanamaz")
    if has_trades and account_id != current["account_id"]:
        raise ApiError(409, "İşlemi olan varlığın hesabı değiştirilemez; geçmiş işlemler o hesabın bakiyesini etkiliyor")
    price_source = get("price_source", "elle")
    price_code = clean_price_source(price_source, get("price_code"), currency)
    name = clean_name(get("name"), "Varlık adı")
    for other in connection.execute("SELECT id, name FROM assets WHERE id IS NOT ?", (current["id"] if current is not None else None,)):
        if turkish_fold(other["name"]) == turkish_fold(name):
            raise ApiError(409, "Bu adla bir varlık zaten var")
    return {
        "name": name,
        "symbol": symbol,
        "asset_type": asset_type,
        "currency": currency,
        "owner_member_id": optional_ref(connection, "members", get("owner_member_id"), "Üye", keep("owner_member_id")),
        "account_id": account_id,
        "active": clean_active(payload, current["active"] if current is not None else 1),
        "price_source": price_source,
        "price_code": price_code,
    }


def div_round(numerator: int, denominator: int) -> int:
    """Tam sayı bölmesi, yarımlar sıfırdan uzağa yuvarlanır (tarayıcıdaki hesapla aynı sonuç)."""
    sign = -1 if (numerator < 0) != (denominator < 0) else 1
    numerator, denominator = abs(numerator), abs(denominator)
    return sign * ((2 * numerator + denominator) // (2 * denominator))


def trade_gross_minor(trade: sqlite3.Row | dict) -> int:
    return div_round(trade["quantity_micro"] * trade["price_minor"], MICRO)


def trade_cash_minor(trade: sqlite3.Row | dict) -> int:
    """İşlemin varlık para birimindeki nakit etkisi: alımda eksi, satışta, temettüde artı, masrafta eksi."""
    gross = trade_gross_minor(trade)
    kind = trade["trade_type"]
    if kind == "buy":
        return -(gross + trade["fee_minor"])
    if kind == "sell":
        return gross - trade["fee_minor"]
    if kind == "dividend":
        return trade["amount_minor"] - trade["fee_minor"]
    return -trade["amount_minor"]


def to_try(amount_minor: int, fx_rate_micro: int) -> int:
    return div_round(amount_minor * fx_rate_micro, MICRO)


def check_positions(trades: list[dict]) -> None:
    held = 0
    for trade in sorted(trades, key=lambda t: (t["trade_date"], t.get("id") or 0)):
        if trade["trade_type"] == "buy":
            held += trade["quantity_micro"]
        elif trade["trade_type"] == "sell":
            held -= trade["quantity_micro"]
            if held < 0:
                raise ApiError(400, f"{trade['trade_date']} tarihindeki satış, o tarihte eldeki adetten fazla")


def validate_trade(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    get = lambda key, default=None: payload.get(key, current[key] if current is not None else default)
    asset_id = optional_ref(connection, "assets", get("asset_id"), "Varlık", current["asset_id"] if current is not None else None)
    if asset_id is None:
        raise ApiError(400, "Varlık seçilmelidir")
    asset = connection.execute("SELECT currency FROM assets WHERE id = ?", (asset_id,)).fetchone()
    if current is not None:
        ensure_year_open(connection, current["trade_date"])
        previous_currency = connection.execute("SELECT currency FROM assets WHERE id = ?", (current["asset_id"],)).fetchone()["currency"]
        if asset["currency"] != "TRY" and previous_currency != asset["currency"] and "fx_rate_micro" not in payload:
            raise ApiError(400, "Varlığın para birimi farklı; bu işlem için kuru da girin")
    trade_type = get("trade_type")
    if trade_type not in TRADE_TYPES:
        raise ApiError(400, "İşlem türü alım, satım, temettü ya da masraf olmalıdır")
    values: dict[str, object] = {
        "asset_id": asset_id,
        "trade_type": trade_type,
        "trade_date": clean_date(get("trade_date"), "Tarih", future_ok=True),
        "quantity_micro": clean_int(get("quantity_micro", 0), "Adet", 0, MAX_AMOUNT_MINOR),
        "price_minor": clean_int(get("price_minor", 0), "Birim fiyat", 0, MAX_AMOUNT_MINOR),
        "amount_minor": clean_int(get("amount_minor", 0), "Tutar", 0, MAX_AMOUNT_MINOR),
        "fee_minor": clean_int(get("fee_minor", 0), "Masraf", 0, MAX_AMOUNT_MINOR),
        "fx_rate_micro": MICRO if asset["currency"] == "TRY" else clean_int(get("fx_rate_micro"), "Döviz kuru", 1, MAX_AMOUNT_MINOR),
        "note": clean_name(get("note"), "Not", TEXT_LIMITS["title"]) if get("note") not in (None, "") else None,
    }
    ensure_year_open(connection, values["trade_date"])
    if trade_type in ("buy", "sell"):
        if not values["quantity_micro"] or not values["price_minor"]:
            raise ApiError(400, "Alım ve satışta adet ve birim fiyat sıfırdan büyük olmalıdır")
        values["amount_minor"] = 0
        if trade_type == "sell" and values["fee_minor"] > trade_gross_minor(values):
            raise ApiError(400, "Satış masrafı satış tutarından büyük olamaz")
    else:
        if not values["amount_minor"]:
            raise ApiError(400, "Temettü ve masrafta tutar sıfırdan büyük olmalıdır")
        values["quantity_micro"] = values["price_minor"] = 0
        if trade_type == "fee":
            values["fee_minor"] = 0
        elif values["fee_minor"] > values["amount_minor"]:
            raise ApiError(400, "Temettü masrafı temettü tutarından büyük olamaz")
    others = [dict(row) for row in connection.execute("SELECT * FROM investment_trades WHERE asset_id = ? AND id IS NOT ?",
                                                      (asset_id, current["id"] if current is not None else None))]
    check_positions(others + [{**values, "id": current["id"] if current is not None else 1 << 62}])
    if current is not None and current["asset_id"] != asset_id:
        check_positions([dict(row) for row in connection.execute(
            "SELECT * FROM investment_trades WHERE asset_id = ? AND id != ?", (current["asset_id"], current["id"]))])
    return values


def upsert_price(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    payload = require_object(payload)
    asset_id = optional_ref(connection, "assets", payload.get("asset_id"), "Varlık")
    if asset_id is None:
        raise ApiError(400, "Varlık seçilmelidir")
    price_date = clean_date(payload.get("price_date"), "Fiyat tarihi", future_ok=False)
    price = clean_int(payload.get("price_minor"), "Fiyat", 1, MAX_AMOUNT_MINOR)
    connection.execute(
        "INSERT INTO asset_prices (asset_id, price_date, price_minor, price_e10, source) VALUES (?, ?, ?, NULL, 'elle')"
        " ON CONFLICT (asset_id, price_date) DO UPDATE SET price_minor = excluded.price_minor, price_e10 = NULL, source = 'elle'",
        (asset_id, price_date, price))
    return {"asset_id": asset_id, "price_date": price_date}


def upsert_fx(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    payload = require_object(payload)
    currency = payload.get("currency")
    if currency not in CURRENCIES - {"TRY"}:
        raise ApiError(400, "Kur için para birimi USD, EUR ya da GBP olmalıdır")
    rate_date = clean_date(payload.get("rate_date"), "Kur tarihi", future_ok=False)
    rate = clean_int(payload.get("rate_micro"), "Kur", 1, MAX_AMOUNT_MINOR)
    connection.execute(
        "INSERT INTO fx_rates (currency, rate_date, rate_micro, source) VALUES (?, ?, ?, 'elle')"
        " ON CONFLICT (currency, rate_date) DO UPDATE SET rate_micro = excluded.rate_micro, source = excluded.source", (currency, rate_date, rate))
    return {"currency": currency, "rate_date": rate_date}


# Merkez Bankası günlük kurları: hafta sonu ve tatilde son iş gününün dosyası gelir.
# Test ve çevrimdışı deneme için ortam değişkeniyle başka bir adres (ör. file://) verilebilir.
TCMB_URL = os.environ.get("AILE_BUTCESI_TCMB_URL", "https://www.tcmb.gov.tr/kurlar/today.xml")
TCMB_SOURCE = "TCMB"
TCMB_MAX_BYTES = 512 * 1024
TCMB_AUTO_INTERVAL = 3 * 60 * 60  # başarılı alımdan sonra kendiliğinden deneme en fazla 3 saatte bir
TCMB_RETRY_INTERVAL = 15 * 60  # başarısız denemeden sonra 15 dakikada bir
TURKEY_TZ = timezone(timedelta(hours=3))  # Türkiye 2016'dan beri yaz saati uygulamıyor
TCMB_STATE: dict[str, object] = {"last_attempt": 0.0, "last_error": None, "last_success": None, "running": False}
TCMB_LOCK = threading.Lock()


def read_tcmb_xml() -> bytes:
    """today.xml dosyasını indirir (testlerde değiştirilir)."""
    request = urllib.request.Request(TCMB_URL, headers={"User-Agent": "aile-butcesi"})
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read(TCMB_MAX_BYTES + 1)
    if len(body) > TCMB_MAX_BYTES:
        raise ValueError("yanıt beklenenden büyük")
    return body


def parse_tcmb(body: bytes) -> tuple[str, dict[str, int]]:
    """Kur tarihini ve USD, EUR, GBP için döviz alış kurunu (1 birim = TL, milyonda bir) döner."""
    # Varlık (entity) tanımı içeren dosya ayrıştırılmaz; Merkez Bankası dosyasında yoktur.
    if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise ValueError("kur dosyası beklenmeyen biçimde")
    root = ElementTree.fromstring(body)
    raw_date = root.get("Tarih") or ""
    try:
        rate_date = datetime.strptime(raw_date, "%d.%m.%Y").date()
    except ValueError:
        raise ValueError("kur dosyasında tarih okunamadı") from None
    today = datetime.now(TURKEY_TZ).date()
    if rate_date > today or rate_date < today - timedelta(days=14):
        raise ValueError("kur dosyasının tarihi beklenen aralıkta değil")
    rates: dict[str, int] = {}
    for currency in root.iter("Currency"):
        code = currency.get("CurrencyCode") or currency.get("Kod")
        if code not in ("USD", "EUR", "GBP"):
            continue
        try:
            unit = int((currency.findtext("Unit") or "1").strip())
            value = Decimal((currency.findtext("ForexBuying") or "").strip())
        except (ValueError, InvalidOperation):
            continue
        if unit <= 0 or not value.is_finite() or value <= 0:
            continue
        micro = int((value * MICRO / unit).to_integral_value())
        if 0 < micro <= MAX_AMOUNT_MINOR:
            rates[code] = micro
    if not rates:
        raise ValueError("kur dosyasında USD, EUR ya da GBP bulunamadı")
    return rate_date.isoformat(), rates


def fetch_tcmb(automatic: bool) -> dict[str, object]:
    """Kurları alır ve kaydeder. Kendiliğinden çağrı kapalıysa hiç, yakın zamanda denendiyse yeniden denenmez.
    İndirme kilit dışında yapılır; aynı anda ikinci bir alım başlatılmaz."""
    with TCMB_LOCK:
        if TCMB_STATE["running"]:
            if automatic:
                return {"skipped": "alım sürüyor", **tcmb_status()}
            raise ApiError(409, "Kurlar şu anda alınıyor; birkaç saniye sonra yeniden deneyin.")
        if automatic:
            with database() as connection:
                row = connection.execute("SELECT auto_fx FROM household WHERE id = 1").fetchone()
            if row is not None and not row["auto_fx"]:
                return {"skipped": "kapalı", **tcmb_status()}
            interval = TCMB_RETRY_INTERVAL if TCMB_STATE["last_error"] else TCMB_AUTO_INTERVAL
            if time.time() - float(TCMB_STATE["last_attempt"]) < interval:
                return {"skipped": "yakın zamanda denendi", **tcmb_status()}
        TCMB_STATE["last_attempt"] = time.time()
        TCMB_STATE["running"] = True
    try:
        try:
            rate_date, rates = parse_tcmb(read_tcmb_xml())
        except Exception as error:  # ağ, HTTP, ayrıştırma: hepsi aynı kullanıcı mesajına iner
            TCMB_STATE["last_error"] = f"Merkez Bankası kurları alınamadı ({type(error).__name__})"
            raise ApiError(502, "Merkez Bankası kurları alınamadı; internet bağlantısını kontrol edip yeniden deneyin. "
                                "Kurları elle de girebilirsiniz.") from None
        kept_manual = []
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                for currency, rate in rates.items():
                    # Aynı gün için elle girilmiş kur korunur.
                    cursor = connection.execute(
                        "INSERT INTO fx_rates (currency, rate_date, rate_micro, source) VALUES (?, ?, ?, ?)"
                        " ON CONFLICT (currency, rate_date) DO UPDATE SET rate_micro = excluded.rate_micro, source = excluded.source"
                        " WHERE fx_rates.source <> 'elle'", (currency, rate_date, rate, TCMB_SOURCE))
                    if cursor.rowcount == 0:
                        kept_manual.append(currency)
        except sqlite3.Error:
            TCMB_STATE["last_error"] = "Kurlar kaydedilemedi (veritabanı meşgul)"
            raise ApiError(503, "Kurlar alındı ama kaydedilemedi; birkaç saniye sonra yeniden deneyin.") from None
        TCMB_STATE["last_error"] = None
        TCMB_STATE["last_success"] = datetime.now().astimezone().isoformat(timespec="seconds")
        return {"rate_date": rate_date, "rates": rates, "kept_manual": kept_manual, **tcmb_status()}
    finally:
        TCMB_STATE["running"] = False


def tcmb_status() -> dict[str, object]:
    return {"last_error": TCMB_STATE["last_error"], "last_success": TCMB_STATE["last_success"]}


PRICE_SCALE = 10 ** 10  # price_e10 = birim fiyat × 10^10 (çok ucuz kripto ve 6 ondalıklı fonlar için)
PRICE_E10_PER_MINOR = PRICE_SCALE // 100
PRICE_E10_MAX = 9_000_000_000_000_000_000  # SQLite 64 bit sınırının altında
PRICE_MAX_BYTES = 512 * 1024
PRICE_MAX_AGE_DAYS = 14
TEFAS_URL = os.environ.get("AILE_BUTCESI_TEFAS_URL", "https://www.tefas.gov.tr/api/DB/BindHistoryInfo")
YAHOO_URL = os.environ.get("AILE_BUTCESI_YAHOO_URL", "https://query1.finance.yahoo.com/v8/finance/chart/{code}?range=5d&interval=1d")
COINGECKO_URL = os.environ.get(
    "AILE_BUTCESI_COINGECKO_URL",
    "https://api.coingecko.com/api/v3/simple/price?ids={code}&vs_currencies={currency}&include_last_updated_at=true&precision=full")
PRICE_SOURCE_LABELS = {"tefas": "TEFAS", "yahoo": "Yahoo Finance", "coingecko": "CoinGecko"}
# Uygulama kendini olduğu gibi tanıtır; bir kaynak isteği geri çevirirse o varlık için hata gösterilir.
# HTTP başlığında Türkçe harf gönderilemez; yalnız ASCII kullanın, yoksa her fiyat isteği düşer.
CLIENT_HEADERS = {"User-Agent": f"aile-butcesi/{APP_VERSION}", "Accept": "application/json"}
PRICE_STATE: dict[str, object] = {"last_attempt": 0.0, "last_error": None, "last_success": None, "running": False, "failed": [],
                                  "all_failed": False}
PRICE_LOCK = threading.Lock()


class PriceError(ValueError):
    """Kullanıcıya gösterilecek kısa neden."""


def http_read(url: str, data: bytes | None = None, headers: dict[str, str] | None = None) -> bytes:
    """Bir fiyat kaynağını okur (testlerde değiştirilir)."""
    request = urllib.request.Request(url, data=data, headers={**CLIENT_HEADERS, **(headers or {})})
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read(PRICE_MAX_BYTES + 1)
    if len(body) > PRICE_MAX_BYTES:
        raise PriceError("yanıt beklenenden büyük")
    return body


def checked_price(value: object, day: date) -> tuple[str, int]:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise PriceError("fiyat okunamadı") from None
    if not number.is_finite() or number <= 0:
        raise PriceError("fiyat okunamadı")
    today = datetime.now(TURKEY_TZ).date()
    if day > today + timedelta(days=1) or day < today - timedelta(days=PRICE_MAX_AGE_DAYS):
        raise PriceError(f"son {PRICE_MAX_AGE_DAYS} günde fiyat yok")
    scaled = int((number * PRICE_SCALE).to_integral_value())
    if not 0 < scaled <= PRICE_E10_MAX:
        raise PriceError("fiyat beklenen aralıkta değil")
    return min(day, today).isoformat(), scaled


def json_object(body: bytes) -> dict:
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise PriceError("yanıt okunamadı") from None
    if not isinstance(data, dict):
        raise PriceError("yanıt okunamadı")
    return data


def price_from_tefas(code: str, currency: str) -> tuple[str, int]:
    """Önce yatırım fonlarında (YAT), bulunamazsa emeklilik fonlarında (EMK) arar."""
    today = datetime.now(TURKEY_TZ).date()
    for fund_kind in ("YAT", "EMK"):
        form = urlencode({"fontip": fund_kind, "sfontur": "", "fonkod": code, "fongrup": "", "fonturkod": "", "fonunvantip": "",
                          "kurucukod": "", "bastarih": f"{today - timedelta(days=PRICE_MAX_AGE_DAYS):%d.%m.%Y}",
                          "bittarih": f"{today:%d.%m.%Y}"}).encode()
        body = http_read(TEFAS_URL.replace("{code}", quote(code, safe="")), form,
                         {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
        rows = json_object(body).get("data")
        best = None
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict) or str(row.get("FONKODU", code)).upper() != code:
                continue
            try:
                day = datetime.fromtimestamp(int(row.get("TARIH")) / 1000, TURKEY_TZ).date()
            except (TypeError, ValueError, OverflowError, OSError):
                continue
            if row.get("FIYAT") and (best is None or day > best[0]):
                best = (day, row["FIYAT"])
        if best is not None:
            return checked_price(best[1], best[0])
    raise PriceError("TEFAS'ta bu kodla son günlerde fiyat yok")


def price_from_yahoo(code: str, currency: str) -> tuple[str, int]:
    try:
        body = http_read(YAHOO_URL.replace("{code}", quote(code, safe="")))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise PriceError("Yahoo Finance'te bu sembol yok") from None
        raise PriceError(f"Yahoo Finance isteği geri çevirdi (HTTP {error.code})") from None
    chart = json_object(body).get("chart")
    results = chart.get("result") if isinstance(chart, dict) else None
    meta = results[0].get("meta") if isinstance(results, list) and results and isinstance(results[0], dict) else None
    if not isinstance(meta, dict) or meta.get("regularMarketPrice") is None:
        raise PriceError("Yahoo Finance'te bu sembol yok")
    if meta.get("currency") != currency:
        raise PriceError(f"Yahoo Finance fiyatı {meta.get('currency') or 'bilinmeyen'} para biriminde, varlık {currency}")
    try:
        moment = int(meta.get("regularMarketTime")) + int(meta.get("gmtoffset") or 0)
        day = datetime.fromtimestamp(moment, timezone.utc).date()
    except (TypeError, ValueError, OverflowError, OSError):
        raise PriceError("fiyat tarihi okunamadı") from None
    return checked_price(meta["regularMarketPrice"], day)


def price_from_coingecko(code: str, currency: str) -> tuple[str, int]:
    body = http_read(COINGECKO_URL.replace("{code}", quote(code, safe="")).replace("{currency}", currency.lower()))
    item = json_object(body).get(code)
    if not isinstance(item, dict) or item.get(currency.lower()) is None:
        raise PriceError("CoinGecko'da bu kimlik yok")
    try:
        day = datetime.fromtimestamp(int(item.get("last_updated_at")), TURKEY_TZ).date()
    except (TypeError, ValueError, OverflowError, OSError):
        raise PriceError("fiyat tarihi okunamadı") from None
    return checked_price(item[currency.lower()], day)


PRICE_READERS = {"tefas": price_from_tefas, "yahoo": price_from_yahoo, "coingecko": price_from_coingecko}


def check_price(payload: object) -> dict[str, object]:
    """Kaydetmeden dener: seçilen kaynak bu kodla fiyat veriyor mu."""
    payload = require_object(payload)
    source = payload.get("price_source")
    currency = payload.get("currency", "TRY")
    if currency not in CURRENCIES:
        raise ApiError(400, "Para birimi TRY, USD, EUR ya da GBP olmalıdır")
    code = clean_price_source(source, payload.get("price_code"), currency)
    if code is None:
        raise ApiError(400, "Elle girilen fiyatta denenecek kod yoktur")
    label = PRICE_SOURCE_LABELS[source]
    try:
        price_date, scaled = PRICE_READERS[source](code, currency)
    except PriceError as error:
        raise ApiError(502, str(error)) from None
    except (OSError, http.client.HTTPException):
        raise ApiError(502, f"{label} kaynağına ulaşılamadı") from None
    except Exception:
        raise ApiError(502, f"{label} yanıtı işlenemedi") from None
    return {"price_code": code, "price_date": price_date, "price_e10": scaled, "source": label}


def fetch_prices(automatic: bool) -> dict[str, object]:
    """Fiyat kaynağı seçilmiş etkin varlıkların fiyatını alır. Bir varlıktaki hata diğerlerini durdurmaz;
    aynı gün elle girilmiş fiyat korunur. Zamanlama ve kilit Merkez Bankası kurlarıyla aynı kurala uyar."""
    with PRICE_LOCK:
        if PRICE_STATE["running"]:
            if automatic:
                return {"skipped": "alım sürüyor", **prices_status()}
            raise ApiError(409, "Fiyatlar şu anda alınıyor; birkaç saniye sonra yeniden deneyin.")
        with database() as connection:
            household = connection.execute("SELECT auto_fx FROM household WHERE id = 1").fetchone()
            assets = [dict(row) for row in connection.execute(
                "SELECT id, name, currency, price_source, price_code FROM assets WHERE active = 1 AND price_source <> 'elle' ORDER BY name")]
        if not assets:
            PRICE_STATE.update(failed=[], last_error=None, all_failed=False)
            return {"updated": [], "kept_manual": [], "failed": [], **prices_status()}
        if automatic:
            if household is not None and not household["auto_fx"]:
                return {"skipped": "kapalı", **prices_status()}
            # Bir varlığın kodu yanlışsa diğerleri yüzünden sık deneme yapılmaz; yalnızca hiçbiri alınamadıysa 15 dakikada bir.
            interval = TCMB_RETRY_INTERVAL if PRICE_STATE["all_failed"] else TCMB_AUTO_INTERVAL
            if time.time() - float(PRICE_STATE["last_attempt"]) < interval:
                return {"skipped": "yakın zamanda denendi", **prices_status()}
        PRICE_STATE["last_attempt"] = time.time()
        PRICE_STATE["running"] = True
    try:
        fetched, failed = [], []
        for asset in assets:
            label = PRICE_SOURCE_LABELS[asset["price_source"]]
            try:
                if not asset["price_code"]:
                    raise PriceError("kaynaktaki kodu girilmemiş")
                price_date, scaled = PRICE_READERS[asset["price_source"]](asset["price_code"], asset["currency"])
                fetched.append((asset, price_date, scaled))
            except PriceError as error:
                failed.append({"name": asset["name"], "error": str(error)})
            except (OSError, http.client.HTTPException):  # ağ, zaman aşımı, yarım yanıt
                failed.append({"name": asset["name"], "error": f"{label} kaynağına ulaşılamadı"})
            except Exception:
                failed.append({"name": asset["name"], "error": f"{label} yanıtı işlenemedi"})
        updated, kept_manual = [], []
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                for asset, price_date, scaled in fetched:
                    cursor = connection.execute(
                        "INSERT INTO asset_prices (asset_id, price_date, price_minor, price_e10, source) VALUES (?, ?, ?, ?, ?)"
                        " ON CONFLICT (asset_id, price_date) DO UPDATE SET price_minor = excluded.price_minor,"
                        " price_e10 = excluded.price_e10, source = excluded.source WHERE asset_prices.source <> 'elle'",
                        (asset["id"], price_date, max(1, div_round(scaled, PRICE_E10_PER_MINOR)), scaled,
                         PRICE_SOURCE_LABELS[asset["price_source"]]))
                    if cursor.rowcount:
                        updated.append({"name": asset["name"], "price_date": price_date})
                    else:
                        kept_manual.append(asset["name"])
        except sqlite3.Error:
            PRICE_STATE["last_error"] = "Fiyatlar kaydedilemedi (veritabanı meşgul)"
            raise ApiError(503, "Fiyatlar alındı ama kaydedilemedi; birkaç saniye sonra yeniden deneyin.") from None
        PRICE_STATE["failed"] = failed
        PRICE_STATE["all_failed"] = bool(failed) and not fetched
        PRICE_STATE["last_error"] = (f"{len(failed)} varlığın fiyatı alınamadı: " + ", ".join(item["name"] for item in failed)) if failed else None
        if fetched:
            PRICE_STATE["last_success"] = datetime.now().astimezone().isoformat(timespec="seconds")
        return {"updated": updated, "kept_manual": kept_manual, "failed": failed, **prices_status()}
    finally:
        PRICE_STATE["running"] = False


def prices_status() -> dict[str, object]:
    return {"last_error": PRICE_STATE["last_error"], "last_success": PRICE_STATE["last_success"], "failed": PRICE_STATE["failed"]}


def portfolio(connection: sqlite3.Connection, today: str, viewer: access.Viewer | None = None) -> dict[str, object]:
    """Ortalama maliyet yöntemiyle varlık bazında adet, maliyet, değer ve kâr/zarar (TL)."""
    today_date = date.fromisoformat(today)
    rows = []
    for asset in connection.execute("SELECT * FROM assets ORDER BY active DESC, name"):
        if viewer is not None and not viewer.sees_asset(asset["id"]):
            continue
        quantity = cost = realized = income = fees = 0
        last_trade_price = last_trade_date = last_trade_fx = None
        trades = connection.execute("SELECT * FROM investment_trades WHERE asset_id = ? ORDER BY trade_date, id", (asset["id"],)).fetchall()
        for trade in trades:
            fx = trade["fx_rate_micro"]
            kind = trade["trade_type"]
            if kind == "buy":
                quantity += trade["quantity_micro"]
                cost += to_try(-trade_cash_minor(trade), fx)
            elif kind == "sell":
                removed = div_round(cost * trade["quantity_micro"], quantity) if quantity else 0
                quantity -= trade["quantity_micro"]
                cost -= removed
                realized += to_try(trade_cash_minor(trade), fx) - removed
            elif kind == "dividend":
                income += to_try(trade_cash_minor(trade), fx)
            else:
                fees += to_try(trade["amount_minor"], fx)
            if kind in ("buy", "sell"):
                last_trade_price, last_trade_date, last_trade_fx = trade["price_minor"], trade["trade_date"], fx
        price_row = connection.execute(
            "SELECT price_date, price_minor, price_e10, source FROM asset_prices WHERE asset_id = ? ORDER BY price_date DESC LIMIT 1",
            (asset["id"],)).fetchone()
        if price_row is not None and (last_trade_date is None or price_row["price_date"] >= last_trade_date):
            price, price_date, price_source = price_row["price_minor"], price_row["price_date"], price_row["source"]
            price_e10 = price_row["price_e10"] or price * PRICE_E10_PER_MINOR
        else:
            price, price_date, price_source = last_trade_price, last_trade_date, "son işlem"
            price_e10 = price * PRICE_E10_PER_MINOR if price is not None else None
        fx_rate, fx_date = MICRO, None
        if asset["currency"] != "TRY":
            fx_row = connection.execute("SELECT rate_date, rate_micro FROM fx_rates WHERE currency = ? ORDER BY rate_date DESC LIMIT 1",
                                        (asset["currency"],)).fetchone()
            if fx_row is not None and (last_trade_date is None or fx_row["rate_date"] >= last_trade_date):
                fx_rate, fx_date = fx_row["rate_micro"], fx_row["rate_date"]
            elif last_trade_fx is not None:
                fx_rate, fx_date = last_trade_fx, last_trade_date
            elif fx_row is not None:
                fx_rate, fx_date = fx_row["rate_micro"], fx_row["rate_date"]
            else:
                fx_rate = None
        value = None
        if price is not None and fx_rate is not None:
            value = to_try(div_round(quantity * price_e10, MICRO * PRICE_E10_PER_MINOR), fx_rate)
        stale_dates = [d for d in (price_date, fx_date) if d]
        stale = bool(quantity) and (value is None or any((today_date - date.fromisoformat(d)).days > STALE_PRICE_DAYS for d in stale_dates))
        rows.append({
            "asset_id": asset["id"], "name": asset["name"], "symbol": asset["symbol"], "asset_type": asset["asset_type"],
            "currency": asset["currency"], "owner_member_id": asset["owner_member_id"], "account_id": asset["account_id"],
            "active": bool(asset["active"]), "quantity_micro": quantity, "cost_minor": cost, "value_minor": value,
            "unrealized_minor": value - cost if value is not None else None, "realized_minor": realized,
            "income_minor": income, "fees_minor": fees, "price_minor": price, "price_e10": price_e10, "price_date": price_date, "price_source": price_source,
            "auto_source": asset["price_source"], "price_code": asset["price_code"],
            "fx_rate_micro": fx_rate, "fx_date": fx_date, "stale": stale, "trade_count": len(trades),
        })
    held = [row for row in rows if row["quantity_micro"]]
    return {
        "assets": rows,
        "value_minor": sum(row["value_minor"] or 0 for row in held),
        "cost_minor": sum(row["cost_minor"] for row in held),
        "unrealized_minor": sum(row["unrealized_minor"] or 0 for row in held),
        "realized_minor": sum(row["realized_minor"] for row in rows),
        "income_minor": sum(row["income_minor"] for row in rows),
        "fees_minor": sum(row["fees_minor"] for row in rows),
        "missing_price": [row["name"] for row in held if row["value_minor"] is None],
        "latest_price_date": max((row["price_date"] for row in held if row["price_date"]), default=None),
        "stale_days": STALE_PRICE_DAYS,
        "fx_latest": {row["currency"]: {"rate_micro": row["rate_micro"], "rate_date": row["rate_date"], "source": row["source"]}
                      for row in connection.execute(
                          "SELECT f.currency, f.rate_micro, f.rate_date, f.source FROM fx_rates f WHERE f.rate_date ="
                          " (SELECT MAX(rate_date) FROM fx_rates g WHERE g.currency = f.currency)")},
        "fx_auto": tcmb_status(),
        "prices_auto": prices_status(),
    }


def investment_cash(connection: sqlite3.Connection, account_id: int, start: str, today: str) -> int:
    """Hesaba bağlı varlıkların alım, satım, temettü ve masraflarının hesaptaki TL etkisi."""
    total = 0
    for trade in connection.execute(
            "SELECT t.* FROM investment_trades t JOIN assets a ON a.id = t.asset_id"
            " WHERE a.account_id = ? AND t.trade_date >= ? AND t.trade_date <= ?", (account_id, start, today)):
        total += to_try(trade_cash_minor(trade), trade["fx_rate_micro"])
    return total


RESOURCES = {
    "members": ("members", validate_member,
                "SELECT (SELECT COUNT(*) FROM transactions WHERE member_id = :id) + (SELECT COUNT(*) FROM accounts WHERE owner_member_id = :id)"
                " + (SELECT COUNT(*) FROM recurring WHERE member_id = :id) + (SELECT COUNT(*) FROM assets WHERE owner_member_id = :id)"
                " + (SELECT COUNT(*) FROM goals WHERE member_id = :id) + (SELECT COUNT(*) FROM scenarios WHERE member_id = :id)"),
    "accounts": ("accounts", validate_account,
                 "SELECT (SELECT COUNT(*) FROM transactions WHERE account_id = :id OR target_account_id = :id)"
                 " + (SELECT COUNT(*) FROM recurring WHERE account_id = :id OR target_account_id = :id)"
                 " + (SELECT COUNT(*) FROM assets WHERE account_id = :id) + (SELECT COUNT(*) FROM goals WHERE account_id = :id)"),
    "categories": ("categories", validate_category,
                   "SELECT (SELECT COUNT(*) FROM transactions WHERE category_id = :id) + (SELECT COUNT(*) FROM recurring WHERE category_id = :id)"
                   " + (SELECT COUNT(*) FROM plan_rates WHERE category_id = :id) + (SELECT COUNT(*) FROM year_closings WHERE target_category_id = :id)"),
    "recurring": ("recurring", validate_recurring,
                  "SELECT COUNT(*) FROM transactions WHERE recurring_id = :id"),
    "assets": ("assets", validate_asset,
               "SELECT (SELECT COUNT(*) FROM investment_trades WHERE asset_id = :id) + (SELECT COUNT(*) FROM asset_prices WHERE asset_id = :id)"),
    "trades": ("investment_trades", validate_trade, "SELECT 0"),
    "scenarios": ("scenarios", validate_scenario, "SELECT 0"),
    "goals": ("goals", validate_goal, "SELECT COUNT(*) FROM goal_entries WHERE goal_id = :id"),
    "goal_entries": ("goal_entries", validate_goal_entry, "SELECT 0"),
}


BALANCE_SQL = """
    SELECT COALESCE(SUM(CASE
        WHEN transaction_type = 'income' AND account_id = :id THEN amount_minor
        WHEN transaction_type IN ('expense', 'transfer') AND account_id = :id THEN -amount_minor
        WHEN transaction_type = 'transfer' AND target_account_id = :id THEN amount_minor
        ELSE 0 END), 0)
    FROM transactions
    WHERE (account_id = :id OR target_account_id = :id)
      AND transaction_date >= :start AND transaction_date <= :today
"""


def account_balance(connection: sqlite3.Connection, account: dict, today: str) -> int | None:
    """Açılış bakiyesi + açılış tarihinden bugüne kadarki hareketler. Kredi kartında eksi değer borçtur."""
    if not account["track_balance"]:
        return None
    start = account["opening_date"] or "0000-00-00"
    movement = connection.execute(BALANCE_SQL, {"id": account["id"], "start": start, "today": today}).fetchone()[0]
    return account["opening_balance_minor"] + movement + investment_cash(connection, account["id"], start, today)


def day_of_month(year: int, month: int, day: int) -> date:
    """Ayın `day` günü; kısa ayda son güne kayar. `month` 1-12 dışında verilebilir (0 = önceki yılın aralığı)."""
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


CARD_PERIODS = 6


def statement_cuts(statement_day: int | None, today: date) -> list[date]:
    """Geçmiş son 6 hesap kesim tarihi ve sıradaki kesim (en yenisi sonda). Kesim günü boşsa ay sonu alınır.
    Kesim günündeki harcama o ekstreye girer; bu yüzden kesim günü bugünse dönem henüz açıktır."""
    day = statement_day or 31
    offset = 0 if day_of_month(today.year, today.month, day) < today else -1
    return [day_of_month(today.year, today.month + offset + step, day) for step in range(1 - CARD_PERIODS, 2)]


def due_after(cut: date, payment_day: int | None) -> date | None:
    """Kesimden sonraki ilk son ödeme günü."""
    if payment_day is None:
        return None
    due = day_of_month(cut.year, cut.month, payment_day)
    return due if due > cut else day_of_month(cut.year, cut.month + 1, payment_day)


def card_summary(connection: sqlite3.Connection, card: dict, today: date) -> dict[str, object]:
    """Ekstre dönemi harcaması, son ekstrenin ödenme durumu ve limit kullanımı."""

    def total(where: str, *values: object) -> int:
        return connection.execute(f"SELECT COALESCE(SUM(amount_minor), 0) FROM transactions WHERE {where}", values).fetchone()[0]

    def spent(after: date, until: date) -> int:
        # Harcama ve karttan yapılan aktarma; iade eksi tutar olduğundan kendiliğinden düşer.
        return total("account_id = ? AND transaction_type IN ('expense', 'transfer') AND transaction_date > ? AND transaction_date <= ?",
                     card["id"], after.isoformat(), until.isoformat())

    cuts = statement_cuts(card["statement_day"], today)
    previous, last, upcoming = cuts[-3], cuts[-2], cuts[-1]
    tracked = bool(card["track_balance"])
    # Bakiye izleniyorsa ekstre, kesim günündeki borçtur (ödenmeyen eski borç dahil).
    if tracked and (card["opening_date"] or "") <= last.isoformat():
        statement = max(0, -account_balance(connection, card, last.isoformat()))
    else:
        statement = max(0, spent(previous, last))
    paid = total("((transaction_type = 'transfer' AND target_account_id = ?) OR (transaction_type = 'income' AND account_id = ?))"
                 " AND transaction_date > ? AND transaction_date <= ?", card["id"], card["id"], last.isoformat(), today.isoformat())
    paid = min(paid, statement)
    if tracked:
        # Güncel borç ve ileri tarihli harcamalar limitten düşer.
        used = max(0, -account_balance(connection, card, today.isoformat()) + spent(today, date(9999, 1, 1)))
    else:
        used = max(0, statement - paid + spent(last, date(9999, 1, 1)))
    limit = card["credit_limit_minor"]
    due = due_after(last, card["payment_day"])
    next_due = due_after(upcoming, card["payment_day"])
    return {
        "statement_date": last.isoformat(),
        "due_date": due.isoformat() if due else None,
        "statement_minor": statement,
        "paid_minor": paid,
        "remaining_minor": statement - paid,
        "period_start": (last + timedelta(days=1)).isoformat(),
        "period_end": upcoming.isoformat(),
        "period_due_date": next_due.isoformat() if next_due else None,
        "period_spent_minor": spent(last, upcoming),
        "used_minor": used,
        "available_minor": None if limit is None else limit - used,
        "periods": [{"start": (start + timedelta(days=1)).isoformat(), "end": end.isoformat(), "spent_minor": spent(start, end)}
                    for start, end in zip(cuts, cuts[1:])],
    }


def kasa_summary(connection: sqlite3.Connection, today: str) -> list[dict[str, object]]:
    """Aile kasasının ay ay dökümü, ilk kasa hareketinden bu aya.

    Katkı: kasa dışı hesaptan kasaya transfer (kaynak hesabın sahibine, sahibi yoksa işlemdeki üyeye yazılır)
    ve kasaya doğrudan girilen gelir. Kasadan bir üyenin kendi hesabına dönen para o üyenin geri aldığıdır.
    Kasa hesapları arasındaki transfer ve ileri tarihli kayıtlar sayılmaz. Üye bilinmiyorsa anahtar "0"dır."""
    accounts = {row["id"]: dict(row) for row in connection.execute("SELECT * FROM accounts")}
    kasa = [account for account in accounts.values() if account["is_kasa"]]
    if not kasa:
        return []
    ids = [account["id"] for account in kasa]
    marks = ", ".join("?" * len(ids))
    rows = connection.execute(
        "SELECT t.*, COALESCE(c.name, t.category) AS category_name FROM transactions t LEFT JOIN categories c ON c.id = t.category_id"
        f" WHERE t.transaction_date <= ? AND (t.account_id IN ({marks}) OR t.target_account_id IN ({marks}))",
        (today, *ids, *ids)).fetchall()
    months: dict[str, dict] = {}

    def month_entry(month: str) -> dict:
        return months.setdefault(month, {"month": month, "contributions": {}, "withdrawals": {}, "spent_minor": 0,
                                         "card_paid_minor": 0, "moved_minor": 0, "categories": {}, "balance_minor": None,
                                         "family_paid": {}, "saved": {}, "from_savings_minor": 0})

    def add(totals: dict, key: str, amount: int) -> None:
        totals[key] = totals.get(key, 0) + amount

    for row in rows:
        entry = month_entry(row["transaction_date"][:7])
        amount, source, target = row["amount_minor"], row["account_id"], row["target_account_id"]
        if row["transaction_type"] == "income" and source in ids:
            add(entry["contributions"], str(row["member_id"] or 0), amount)
        elif row["transaction_type"] == "expense" and source in ids:
            entry["spent_minor"] += amount
            add(entry["categories"], row["category_name"], amount)
        elif row["transaction_type"] == "transfer" and (source in ids) != (target in ids):
            if target in ids:
                # Birikimden kasaya dönen para bir üyenin katkısı değildir.
                if accounts.get(source, {}).get("saving_category_id"):
                    entry["from_savings_minor"] += amount
                    continue
                owner = accounts.get(source, {}).get("owner_member_id")
                add(entry["contributions"], str(owner or row["member_id"] or 0), amount)
                continue
            other = accounts.get(target, {})
            if other.get("kind") == "kredi_karti":
                entry["card_paid_minor"] += amount
            elif other.get("saving_category_id"):
                add(entry["saved"], str(other["saving_category_id"]), amount)
            elif other.get("owner_member_id"):
                add(entry["withdrawals"], str(other["owner_member_id"]), amount)
            else:
                entry["moved_minor"] += amount

    # Üyenin kendi hesabından ya da kartından ödediği aile harcaması (kasaya katkıdan ayrı gösterilir).
    for row in connection.execute(
            "SELECT t.transaction_date, t.amount_minor, COALESCE(a.owner_member_id, t.member_id) AS payer"
            " FROM transactions t LEFT JOIN accounts a ON a.id = t.account_id"
            " WHERE t.transaction_type = 'expense' AND t.is_family = 1 AND COALESCE(a.is_kasa, 0) = 0 AND t.transaction_date <= ?",
            (today,)):
        add(month_entry(row["transaction_date"][:7])["family_paid"], str(row["payer"] or 0), row["amount_minor"])

    month = min(months, default=today[:7])
    while month <= today[:7]:
        entry = month_entry(month)
        year, number = int(month[:4]), int(month[5:])
        end = min(day_of_month(year, number, 31).isoformat(), today)
        tracked = [a for a in kasa if a["track_balance"] and (a["opening_date"] or "") <= end]
        if tracked:
            entry["balance_minor"] = sum(account_balance(connection, a, end) for a in tracked)
        month = next_month(month)
    return [months[month] for month in sorted(months)]


def savings_summary(connection: sqlite3.Connection, today: str) -> dict[str, dict[str, int]]:
    """Ay ay birikim kutularına ayrılan tutar: {ay: {kategori kimliği: kuruş}}.

    Kutunun hesaplarına dışarıdan gelen transfer eksi dışarıya giden. Aynı kutunun hesapları arasındaki
    aktarım sayılmaz; kutudan yapılan harcama bakiyeyi düşürür ama "ayrılan" tutarı değiştirmez."""
    boxes = {row["id"]: row["saving_category_id"] for row in connection.execute("SELECT id, saving_category_id FROM accounts")}
    months: dict[str, dict[str, int]] = {}
    for row in connection.execute(
            "SELECT transaction_date, amount_minor, account_id, target_account_id FROM transactions"
            " WHERE transaction_type = 'transfer' AND transaction_date <= ?", (today,)):
        source, target = boxes.get(row["account_id"]), boxes.get(row["target_account_id"])
        if source == target:
            continue
        month = months.setdefault(row["transaction_date"][:7], {})
        for box, amount in ((source, -row["amount_minor"]), (target, row["amount_minor"])):
            if box is not None:
                month[str(box)] = month.get(str(box), 0) + amount
    return months


def distribute_savings(connection: sqlite3.Connection, payload: object, viewer: access.Viewer | None) -> dict[str, object]:
    """Kasadaki parayı birikim kutularına ayırır: her kutu için kasa hesabından kutunun hesabına bir transfer.
    Hepsi birlikte kaydedilir; henüz kutusu olmayan hesap o kutuya bağlanır."""
    payload = require_object(payload)

    def account_of(value: object, label: str) -> sqlite3.Row:
        clean_int(value, label, 1, 2**62)
        row = connection.execute("SELECT * FROM accounts WHERE id = ?", (value,)).fetchone()
        if row is None:
            raise ApiError(400, f"{label} bulunamadı")
        return row

    source = account_of(payload.get("source_account_id"), "Kaynak hesap")
    if not source["is_kasa"]:
        raise ApiError(400, "Dağıtım bir aile kasası hesabından yapılır")
    items = payload.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 20:
        raise ApiError(400, "Dağıtılacak en az bir tutar girin")
    # Yönetici hesabı aile üyesi değildir; kayıtlar ilk üyenin adına yazılır.
    member = viewer.id if viewer is not None and not viewer.sees_all else access.first_member_id(connection)
    ids = []
    for item in items:
        item = require_object(item)
        clean_int(item.get("category_id"), "Birikim kutusu", 1, 2**62)
        category = connection.execute("SELECT * FROM categories WHERE id = ? AND active = 1", (item["category_id"],)).fetchone()
        if category is None or category["behavior"] not in SAVING_BEHAVIORS:
            raise ApiError(400, "Birikim kutusu bulunamadı")
        account = account_of(item.get("account_id"), "Birikim hesabı")
        if account["id"] == source["id"] or account["owner_member_id"] is not None or account["kind"] == "kredi_karti":
            raise ApiError(400, "Birikim hesabı, kaynaktan farklı bir aile hesabı olmalıdır")
        if account["saving_category_id"] not in (None, category["id"]):
            raise ApiError(400, f"{account['name']} başka bir birikim kutusunda")
        connection.execute("UPDATE accounts SET saving_category_id = ? WHERE id = ?", (category["id"], account["id"]))
        _, body = RequestHandler.apply(connection, "POST", "transactions", None, {
            "title": f"{category['name']} birikimi"[:TEXT_LIMITS["title"]], "transaction_date": payload.get("date"),
            "amount_minor": item.get("amount_minor"), "transaction_type": "transfer", "member_id": member,
            "account_id": source["id"], "target_account_id": account["id"]}, viewer)
        ids.append(body["id"])
    return {"ids": ids}


def load_settings(connection: sqlite3.Connection, viewer: access.Viewer | None = None) -> dict[str, object]:
    result = {}
    today = date.today().isoformat()
    for key, (table, _, usage_sql) in RESOURCES.items():
        order = {"categories": "sort_order, id", "recurring": "active DESC, next_date, id",
                 "investment_trades": "trade_date DESC, id DESC", "assets": "active DESC, name",
                 "scenarios": "id", "goals": "active DESC, target_date IS NULL, target_date, id",
                 "goal_entries": "entry_date DESC, id DESC"}.get(table, "id")
        rows = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY {order}")]
        for row in rows:
            if "active" in row:
                row["active"] = bool(row["active"])
            row["used"] = connection.execute(usage_sql, {"id": row["id"]}).fetchone()[0] > 0
            created = row.pop("created_at", None)
            if table == "members":
                row["has_pin"] = row.pop("pin_hash") is not None
                row["can_manage"] = bool(row["can_manage"])
                row["share_wealth"] = bool(row["share_wealth"])
                row["share_categories"] = [share[0] for share in connection.execute(
                    "SELECT category_id FROM member_shares WHERE member_id = ? ORDER BY category_id", (row["id"],))]
            if table == "categories":
                row["is_family"] = bool(row["is_family"])
            if table == "accounts":
                row["created_on"] = (created or "")[:10] or None
            if table == "recurring":
                row["due"] = bool(row["active"]) and row["next_date"] <= today
            if table == "scenarios":
                row["rules"] = {str(rule["category_id"]): rule["cut_bp"] for rule in connection.execute(
                    "SELECT category_id, cut_bp FROM scenario_rules WHERE scenario_id = ?", (row["id"],))}
            if table == "goals":
                row.update(goal_summary(connection, row, date.fromisoformat(today)))
            if table == "investment_trades":
                row["cash_try_minor"] = to_try(trade_cash_minor(row), row["fx_rate_micro"])
            if table == "accounts":
                row["balance_minor"] = account_balance(connection, row, today)
                row["track_balance"] = bool(row["track_balance"])
                row["is_kasa"] = bool(row["is_kasa"])
                if row["kind"] == "kredi_karti":
                    row["card"] = card_summary(connection, row, date.fromisoformat(today))
        result[key] = rows
    result["member_incomes"] = [dict(row) for row in connection.execute(
        "SELECT member_id, effective_month, monthly_income_minor FROM member_incomes ORDER BY member_id, effective_month")]
    # Bugün geçerli gelir her istekte geçmişten hesaplanır (zam ayı geldiğinde kendiliğinden güncellenir).
    this_month = today[:7]
    for member in result["members"]:
        valid = [row for row in result["member_incomes"] if row["member_id"] == member["id"] and row["effective_month"] <= this_month]
        if valid:
            member["monthly_income_minor"] = valid[-1]["monthly_income_minor"]
    result["kasa"] = kasa_summary(connection, today)
    result["savings"] = savings_summary(connection, today)
    result["closings"] = [dict(row) for row in connection.execute("SELECT * FROM year_closings ORDER BY year")]
    plan_rates: dict[str, dict[str, int]] = {}
    for row in connection.execute("SELECT year, category_id, rate_bp FROM plan_rates"):
        plan_rates.setdefault(str(row["year"]), {})[str(row["category_id"])] = row["rate_bp"]
    result["plan_rates"] = plan_rates
    year_rates: dict[str, dict[str, int]] = {}
    for row in connection.execute("SELECT year, category_id, rate_bp FROM year_rates"):
        year_rates.setdefault(str(row["year"]), {})[str(row["category_id"])] = row["rate_bp"]
    result["year_rates"] = year_rates
    household = connection.execute("SELECT name, owner_name, setup_completed, auto_fx FROM household WHERE id = 1").fetchone()
    result["household"] = {"name": household["name"], "owner_name": household["owner_name"],
                           "setup_completed": bool(household["setup_completed"]), "auto_fx": bool(household["auto_fx"])} if household else \
        {"name": "Bizim Aile", "owner_name": "", "setup_completed": True, "auto_fx": True}
    result["today"] = today
    result["app_version"] = APP_VERSION
    result["viewer_id"] = viewer.id if viewer else None
    result["is_admin"] = viewer.is_admin if viewer else True
    result["can_manage"] = viewer.can_manage if viewer else True
    account = access.admin_account(connection)
    result["admin"] = {"name": account["name"]} if account else None
    result["join_requests"] = [dict(row) for row in connection.execute(
        "SELECT id, name, created_at FROM join_requests ORDER BY id")] if viewer is not None and viewer.is_admin else []
    result["hidden_daily"] = []
    if viewer is not None:
        access.filter_settings(viewer, result)
        rows = [dict(row) for row in connection.execute(TRANSACTION_QUERY + " WHERE t.transaction_type = 'expense'")]
        daily = access.hidden_totals(viewer, rows)[2]
        result["hidden_daily"] = [{"date": day, "amount_minor": daily[day]} for day in sorted(daily)]
    return result


def may_create_admin(connection: sqlite3.Connection, viewer: access.Viewer | None) -> bool:
    """Yönetici hesabı bir kez kurulur. PIN kullanan eski kurulumda yalnız PIN'li ilk üye kurabilir;
    yoksa giriş ekranına gelen herkes yönetici olup başkasının kayıtlarını açabilirdi."""
    if access.admin_account(connection) is not None:
        return False
    if not access.is_locked(connection):
        return True
    return viewer is not None and viewer.is_admin and access.has_pin(connection, viewer.id)


def create_join_request(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    """Giriş ekranından "yeni kullanıcı": yönetici onaylayana kadar üye sayılmaz."""
    payload = require_object(payload)
    if access.admin_account(connection) is None:
        raise ApiError(409, "Önce yönetici hesabı kurulmalı")
    name = clean_name(payload.get("name"), "Ad")
    pin_hash = access.hash_pin(payload.get("pin"))
    taken = [row[0] for row in connection.execute("SELECT name FROM members UNION ALL SELECT name FROM join_requests")]
    if turkish_fold(name) in {turkish_fold(other) for other in taken}:
        raise ApiError(409, "Bu adda bir üye ya da bekleyen istek var; giriş ekranında adınıza tıklayın")
    if connection.execute("SELECT COUNT(*) FROM join_requests").fetchone()[0] >= MAX_JOIN_REQUESTS:
        raise ApiError(429, "Bekleyen istek sayısı dolu; yöneticinin onaylamasını bekleyin")
    cursor = connection.execute("INSERT INTO join_requests (name, pin_hash) VALUES (?, ?)", (name, pin_hash))
    return {"id": cursor.lastrowid}


def approve_join_request(connection: sqlite3.Connection, request_id: int, viewer: access.Viewer) -> dict[str, object]:
    row = connection.execute("SELECT * FROM join_requests WHERE id = ?", (request_id,)).fetchone()
    if row is None:
        raise ApiError(404, "İstek bulunamadı")
    _, body = RequestHandler.apply(connection, "POST", "members", None, {"name": row["name"]}, viewer)
    connection.execute("UPDATE members SET pin_hash = ? WHERE id = ?", (row["pin_hash"], body["id"]))
    connection.execute("DELETE FROM join_requests WHERE id = ?", (request_id,))
    return {"id": body["id"]}


def session_info(connection: sqlite3.Connection, viewer: access.Viewer | None) -> dict[str, object]:
    account = access.admin_account(connection)
    return {
        "locked": access.is_locked(connection),
        "member_id": viewer.id if viewer else None,
        "admin": {"name": account["name"]} if account else None,
        "can_create_admin": may_create_admin(connection, viewer),
        "hint": os.environ.get("AILE_BUTCESI_DEMO_HINT", ""),
        "family": (connection.execute("SELECT name FROM household WHERE id = 1").fetchone() or ["Bizim Aile"])[0],
        "members": [{"id": row["id"], "name": row["name"], "has_pin": row["pin_hash"] is not None}
                    for row in connection.execute("SELECT id, name, pin_hash FROM members WHERE active = 1 ORDER BY id")],
    }


def save_me(connection: sqlite3.Connection, viewer: access.Viewer, payload: object) -> dict[str, object]:
    """Üyenin yalnız kendisinin değiştirebildiği ayarlar: paylaşım tercihi ve PIN."""
    if viewer.sees_all:
        raise ApiError(400, "Yönetici hesabının paylaşım tercihi ve PIN'i yoktur")
    payload = require_object(payload)
    current = connection.execute("SELECT * FROM members WHERE id = ?", (viewer.id,)).fetchone()
    details = payload.get("share_details", current["share_details"])
    if details not in ("none", "categories", "all"):
        raise ApiError(400, "Paylaşım seçimi none, categories ya da all olmalıdır")
    wealth = payload.get("share_wealth", bool(current["share_wealth"]))
    if wealth not in (True, False):
        raise ApiError(400, "share_wealth alanı true/false olmalıdır")
    connection.execute("UPDATE members SET share_details = ?, share_wealth = ? WHERE id = ?", (details, int(wealth), viewer.id))
    if "share_categories" in payload:
        chosen = payload["share_categories"]
        if not isinstance(chosen, list) or any(isinstance(c, bool) or not isinstance(c, int) for c in chosen):
            raise ApiError(400, "share_categories kategori kimliklerinden oluşan liste olmalıdır")
        known = {row[0] for row in connection.execute("SELECT id FROM categories WHERE behavior IN ('expense', 'donation')")}
        if set(chosen) - known:
            raise ApiError(400, "Kategori bulunamadı")
        connection.execute("DELETE FROM member_shares WHERE member_id = ?", (viewer.id,))
        connection.executemany("INSERT INTO member_shares (member_id, category_id) VALUES (?, ?)",
                               [(viewer.id, category) for category in sorted(set(chosen))])
    if "pin" in payload:
        if current["pin_hash"] is not None:
            access.SESSIONS.require_pin(viewer.id, payload.get("current_pin"), current["pin_hash"])
        if payload["pin"] is None and access.admin_account(connection) is not None:
            raise ApiError(400, "PIN kaldırılamaz; unuttuysanız yönetici sıfırlayabilir")
        stored = None if payload["pin"] is None else access.hash_pin(payload["pin"])
        connection.execute("UPDATE members SET pin_hash = ? WHERE id = ?", (stored, viewer.id))
    return {"id": viewer.id}


def save_household(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    payload = require_object(payload)
    current = connection.execute("SELECT * FROM household WHERE id = 1").fetchone()
    name = clean_name(payload.get("name", current["name"] if current else "Bizim Aile"), "Aile adı")
    owner = payload.get("owner_name", current["owner_name"] if current else "")
    owner = "" if owner is None else owner
    if not isinstance(owner, str) or len(owner.strip()) > NAME_LIMIT:
        raise ApiError(400, f"Ad en fazla {NAME_LIMIT} karakter olmalıdır")
    completed = payload.get("setup_completed", bool(current["setup_completed"]) if current else False)
    if not isinstance(completed, bool):
        raise ApiError(400, "setup_completed true ya da false olmalıdır")
    auto_fx = payload.get("auto_fx", bool(current["auto_fx"]) if current else True)
    if not isinstance(auto_fx, bool):
        raise ApiError(400, "auto_fx true ya da false olmalıdır")
    connection.execute(
        "INSERT INTO household (id, name, owner_name, setup_completed, auto_fx, updated_at) VALUES (1, ?, ?, ?, ?, CURRENT_TIMESTAMP)"
        " ON CONFLICT (id) DO UPDATE SET name = excluded.name, owner_name = excluded.owner_name,"
        " setup_completed = excluded.setup_completed, auto_fx = excluded.auto_fx, updated_at = excluded.updated_at",
        (name, owner.strip(), int(completed), int(auto_fx)))
    return {"name": name, "owner_name": owner.strip(), "setup_completed": completed, "auto_fx": auto_fx}


def guarded(handler):
    """Beklenmeyen girdi ya da hata bağlantıyı yanıtsız koparmasın. Yarım yazma database() bağlamında geri alınır.
    Günlüğe yalnız hatanın türü ve satırı yazılır; kayıt içeriği yazılmaz."""
    def wrapper(self) -> None:
        try:
            handler(self)
        except ConnectionError:
            raise
        except Exception as error:
            last = traceback.extract_tb(error.__traceback__)[-1]
            print(f"Beklenmeyen hata: {self.command} {urlparse(self.path).path}: "
                  f"{type(error).__name__} ({Path(last.filename).name}:{last.lineno})", file=sys.stderr)
            self.close_connection = True
            wrong_shape = isinstance(error, (TypeError, OverflowError))
            self.send_json(400 if wrong_shape else 500,
                           {"error": "İstek beklenen biçimde değil" if wrong_shape else "İstek işlenemedi; kayıt değişmedi"})
    return wrapper


class RequestHandler(BaseHTTPRequestHandler):
    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        if INGRESS_PROXY and self.client_address[0] != INGRESS_PROXY:
            self.close_connection = True
            self.send_error(403)
            return False
        return True

    def session_cookie(self, token: str) -> str:
        # Home Assistant altında çerez yalnız bu uygulamanın adresine gönderilsin.
        prefix = self.headers.get("X-Ingress-Path") or "" if INGRESS_PROXY else ""
        path = f"{prefix}/" if INGRESS_PATH_PATTERN.fullmatch(prefix) else "/"
        return f"ab_oturum_{PORT}={token}; HttpOnly; SameSite=Strict; Path={path}"

    def session_token(self) -> str | None:
        try:
            cookie = SimpleCookie(self.headers.get("Cookie") or "").get(f"ab_oturum_{PORT}")
        except CookieError:
            return None
        return cookie.value if cookie else None

    def current_viewer(self, connection: sqlite3.Connection) -> access.Viewer | None:
        member = access.SESSIONS.member_for(self.session_token())
        if member is None:
            return None
        if member == access.ADMIN_ID:
            return access.Viewer(connection, member) if access.admin_account(connection) is not None else None
        if connection.execute("SELECT 1 FROM members WHERE id = ? AND active = 1", (member,)).fetchone() is None:
            return None
        return access.Viewer(connection, member)

    def require_manager(self, connection: sqlite3.Connection) -> access.Viewer | None:
        viewer = self.current_viewer(connection)
        if viewer is not None and not viewer.can_manage:
            raise ApiError(403, access.NOT_ALLOWED)
        return viewer

    def authorized(self, path: str) -> bool:
        """PIN kullanılıyorsa veri yolları oturum ister; yedek ve dışa aktarma yalnız yöneticiye açıktır."""
        if not path.startswith("/api/") or path == "/api/session":
            return True
        with database() as connection:
            viewer = self.current_viewer(connection)
            locked = access.is_locked(connection)
        if viewer is None and locked:
            self.close_connection = True
            self.send_json(401, {"error": "Önce giriş yapın", "login": True})
            return False
        if viewer is None:
            return True
        data_file = path in ("/api/export", "/api/restore") or path.startswith("/api/backups")
        if data_file and not viewer.is_admin:
            self.close_connection = True
            self.send_json(403, {"error": "Yedek ve dışa aktarma yalnız yöneticiye açıktır"})
            return False
        # Verinin tamamını okuyan ya da değiştiren istekler: PIN kullanılıyorsa yöneticide de PIN olmalı.
        if data_file and locked and path != "/api/backups" and not viewer.sees_all:
            with database() as connection:
                protected = access.has_pin(connection, viewer.id)
            if not protected:
                self.close_connection = True
                self.send_json(403, {"error": access.ADMIN_NEEDS_PIN})
                return False
        return True

    def session_action(self, method: str) -> None:
        if not self.host_allowed() or (method != "GET" and not self.same_origin()):
            return
        if method == "DELETE":
            access.SESSIONS.drop(self.session_token())
            self.close_connection = True
            self.send_json(200, {"member_id": None}, {"Set-Cookie": self.session_cookie("") + "; Max-Age=0"})
            return
        if method == "GET":
            with database() as connection:
                self.send_json(200, session_info(connection, self.current_viewer(connection)))
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            data = require_object(payload)
            member_id = data.get("member_id")
            if isinstance(member_id, bool) or not isinstance(member_id, int):
                raise ApiError(400, "Üye bulunamadı")
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                account = access.admin_account(connection)
                if member_id == access.ADMIN_ID:
                    if account is None:
                        raise ApiError(400, "Yönetici hesabı kurulmamış")
                    access.SESSIONS.require_pin(member_id, data.get("password"), account["password_hash"], "Şifre yanlış")
                else:
                    row = connection.execute("SELECT id, pin_hash FROM members WHERE id = ? AND active = 1", (member_id,)).fetchone()
                    if row is None:
                        raise ApiError(400, "Üye bulunamadı")
                    if row["pin_hash"] is not None:
                        access.SESSIONS.require_pin(row["id"], data.get("pin"), row["pin_hash"])
                    elif account is not None:
                        # İlk giriş: üye kendi PIN'ini belirler.
                        if data.get("new_pin") is None:
                            raise ApiError(409, "Önce kendinize bir PIN belirleyin")
                        connection.execute("UPDATE members SET pin_hash = ? WHERE id = ?", (access.hash_pin(data["new_pin"]), member_id))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.start_session(200, member_id)

    def start_session(self, status: int, member_id: int) -> None:
        access.SESSIONS.drop(self.session_token())
        cookie = self.session_cookie(access.SESSIONS.create(member_id))
        self.send_json(status, {"member_id": member_id}, {"Set-Cookie": cookie})

    def admin_action(self, method: str) -> None:
        """Yönetici hesabını kurar (POST, bir kez) ya da adını ve şifresini değiştirir (PUT)."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            data = require_object(payload)
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.current_viewer(connection)
                account = access.admin_account(connection)
                if method == "POST":
                    if not may_create_admin(connection, viewer):
                        raise ApiError(403, "Yönetici hesabı zaten var" if account is not None
                                       else "Yönetici hesabını PIN'i olan ilk üye kurabilir")
                    connection.execute("INSERT INTO admin_account (id, name, password_hash) VALUES (1, ?, ?)",
                                       (clean_name(data.get("name") or "Yönetici", "Yönetici adı"),
                                        access.hash_password(data.get("password"))))
                else:
                    if viewer is None or not viewer.sees_all:
                        raise ApiError(403, "Yönetici hesabını yalnız yönetici değiştirebilir")
                    access.SESSIONS.require_pin(access.ADMIN_ID, data.get("current_password"), account["password_hash"], "Şifre yanlış")
                    connection.execute("UPDATE admin_account SET name = ?, password_hash = ? WHERE id = 1", (
                        clean_name(data.get("name") or account["name"], "Yönetici adı"),
                        access.hash_password(data["password"]) if data.get("password") else account["password_hash"]))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        if method == "POST":
            self.start_session(201, access.ADMIN_ID)
            return
        access.SESSIONS.drop_member(access.ADMIN_ID, keep=self.session_token())
        self.send_json(200, {"member_id": access.ADMIN_ID})

    def join_action(self, method: str, request_id: int | None) -> None:
        """Katılma isteği: giriş yapmadan açılır (id yok); yönetici onaylar (POST) ya da reddeder (DELETE)."""
        if not self.host_allowed() or not self.same_origin():
            return
        payload = None
        if request_id is None:
            payload = self.read_json_body()
            if payload is None:
                return
        else:
            self.close_connection = True  # gövde kullanılmaz
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if request_id is None:
                    status, body = 201, create_join_request(connection, payload)
                else:
                    viewer = self.current_viewer(connection)
                    if viewer is None or not viewer.is_admin:
                        raise ApiError(403, "Katılma isteklerini yalnız yönetici onaylar")
                    if method == "POST":
                        status, body = 201, approve_join_request(connection, request_id, viewer)
                    else:
                        connection.execute("DELETE FROM join_requests WHERE id = ?", (request_id,))
                        status, body = 200, {"deleted_id": request_id}
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        except sqlite3.IntegrityError:
            self.send_json(409, {"error": "Bu adla bir üye zaten var"})
            return
        self.send_json(status, body)

    def me_action(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                viewer = self.current_viewer(connection)
                if viewer is None:
                    raise ApiError(401, "Önce giriş yapın")
                body = save_me(connection, viewer, payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        if "pin" in payload:
            access.SESSIONS.drop_member(viewer.id, keep=self.session_token())
        self.send_json(200, body)

    def pin_reset(self, member_id: int) -> None:
        """Yönetici, PIN'ini unutan üyenin PIN'ini kaldırır."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True
        with database() as connection:
            viewer = self.current_viewer(connection)
            if viewer is None or not viewer.is_admin:
                self.send_json(403, {"error": "PIN sıfırlamak yalnız yöneticiye açıktır"})
                return
            # PIN'siz yönetici hesabına herkes girebilir; o zaman başkasının PIN'i kaldırılamamalı.
            if not viewer.sees_all and not access.has_pin(connection, viewer.id):
                self.send_json(403, {"error": access.ADMIN_NEEDS_PIN})
                return
            changed = connection.execute("UPDATE members SET pin_hash = NULL WHERE id = ?", (member_id,)).rowcount
        if not changed:
            self.send_json(404, {"error": "Üye bulunamadı"})
            return
        access.SESSIONS.drop_member(member_id, keep=self.session_token())
        self.send_json(200, {"id": member_id})

    def send_json(self, status: int, payload: object, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_download(self, body: bytes, content_type: str, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def same_origin(self) -> bool:
        """Başka bir siteden gelen form ya da betik isteklerini reddeder (tarayıcı Origin gönderir)."""
        origin = self.headers.get("Origin")
        fetch_site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        hosts = {(self.headers.get("Host") or "").strip().lower()}
        if INGRESS_PROXY:
            hosts.add((self.headers.get("X-Forwarded-Host") or "").strip().lower())
        if fetch_site in ("cross-site", "same-site") or (origin and urlparse(origin).netloc.lower() not in hosts):
            self.close_connection = True
            self.send_json(403, {"error": "Bu istek uygulamanın kendi sayfasından gelmedi"})
            return False
        return True

    def host_allowed(self) -> bool:
        if INGRESS_PROXY:  # adresi Home Assistant belirler; bağlantı zaten yalnız ara sunucudan gelir
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            name = host.split("]", 1)[0] + "]"
        else:
            name = host.rsplit(":", 1)[0] if ":" in host else host
        if name in ALLOWED_HOSTS:
            return True
        self.close_connection = True
        self.send_json(421, {"error": "Bu adres üzerinden erişime izin verilmiyor"})
        return False

    def route(self) -> tuple[str, int | None] | None:
        """/api/{kaynak} ya da /api/{kaynak}/{id} yolunu çözer; tanınmayan yolda 404 gönderir."""
        parts = urlparse(self.path).path.strip("/").split("/")
        action = parts.pop() if len(parts) == 4 and parts[1] == "recurring" and parts[3] in ("post", "skip") else None
        if len(parts) not in (2, 3) or parts[0] != "api" or (parts[1] != "transactions" and parts[1] not in RESOURCES):
            self.send_error(404)
            return None
        if len(parts) == 2:
            return parts[1], None
        if not parts[2].isdecimal() or int(parts[2]) <= 0:
            self.send_json(400, {"error": "Kimlik pozitif tam sayı olmalıdır"})
            return None
        return (f"recurring/{action}" if action else parts[1]), int(parts[2])

    def write(self, method: str) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        route = self.route()
        if route is None:
            return
        resource, item_id = route
        is_action = resource.startswith("recurring/")
        if (method == "POST") != (item_id is None or is_action) or (is_action and method != "POST"):
            self.send_json(405, {"error": "Bu yöntem bu adreste kullanılamaz"})
            return
        payload = None
        if is_action and int(self.headers.get("Content-Length") or 0) == 0:
            payload = {}
        elif method != "DELETE":
            payload = self.read_json_body()
            if payload is None:
                return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                status, body = self.apply(connection, method, resource, item_id, payload, self.current_viewer(connection))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        except sqlite3.IntegrityError:
            self.send_json(409, {"error": "Bu adla bir kayıt zaten var"})
            return
        self.send_json(status, body)

    @staticmethod
    def apply(connection: sqlite3.Connection, method: str, resource: str, item_id: int | None, payload: object,
              viewer: access.Viewer | None = None) -> tuple[int, dict]:
        if resource.startswith("recurring/"):
            rule = connection.execute("SELECT * FROM recurring WHERE id = ?", (item_id,)).fetchone()
            if rule is not None:
                access.check_write(connection, viewer, method, resource, rule, payload)
            return post_recurring(connection, item_id, require_object(payload), resource.endswith("skip"))
        table = "transactions" if resource == "transactions" else RESOURCES[resource][0]
        current = None
        if item_id is not None:
            current = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()
            if current is None:
                raise ApiError(404, "Kayıt bulunamadı")
            if resource == "transactions":
                ensure_year_open(connection, current["transaction_date"])
        access.check_write(connection, viewer, method, resource, current, payload)

        if resource == "transactions" and method != "DELETE":
            installments = payload.get("installments") if isinstance(payload, dict) else None
            grouped = current is not None and current["installment_group"] is not None
            if grouped and installments is None:
                raise ApiError(400, "Taksitli alışveriş bütün olarak düzenlenir (installments)")
            if grouped or installments not in (None, 1):
                return save_installments(connection, payload, current)
        if resource == "transactions" and method != "DELETE" and (
                (isinstance(payload, dict) and "splits" in payload) or (current is not None and current["split_group"] is not None)):
            if not (isinstance(payload, dict) and "splits" in payload):
                raise ApiError(400, "Bölünmüş işlem parçalarıyla birlikte düzenlenir (splits)")
            return save_split(connection, payload, current)
        if method == "DELETE" and resource == "transactions" and current["installment_group"] is not None:
            rows = installment_rows(connection, current)
            for row in rows:
                ensure_year_open(connection, row["transaction_date"])
            connection.execute("DELETE FROM transactions WHERE installment_group = ?", (current["installment_group"],))
            return 200, {"deleted_id": item_id, "deleted_ids": [row["id"] for row in rows]}
        if method == "DELETE" and resource == "transactions" and current["split_group"] is not None:
            ids = [row[0] for row in connection.execute("SELECT id FROM transactions WHERE split_group = ?", (current["split_group"],))]
            connection.execute("DELETE FROM transactions WHERE split_group = ?", (current["split_group"],))
            return 200, {"deleted_id": item_id, "deleted_ids": ids}
        if method == "DELETE" and resource == "trades":
            ensure_year_open(connection, current["trade_date"])
            check_positions([dict(row) for row in connection.execute(
                "SELECT * FROM investment_trades WHERE asset_id = ? AND id != ?", (current["asset_id"], item_id))])
        if method == "DELETE":
            if resource != "transactions":
                usage_sql = RESOURCES[resource][2]
                if connection.execute(usage_sql, {"id": item_id}).fetchone()[0]:
                    # Kullanılmış üye, hesap ya da kategori silinmez, pasifleştirilir.
                    connection.execute(f"UPDATE {table} SET active = 0 WHERE id = ?", (item_id,))
                    return 200, {"id": item_id, "deactivated": True}
            connection.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))
            return 200, {"deleted_id": item_id}

        if resource == "transactions":
            values = validate_transaction(connection, payload, current)
        else:
            values = RESOURCES[resource][1](connection, payload, current)
        income_from = values.pop("_income_from", None)
        remove_income_from = values.pop("_remove_income_from", None)
        was_active = values.pop("_was_active", True)
        rules = values.pop("_rules", None)
        year_rate = values.pop("_year_rate", None)
        rate_year = values.pop("_rate_year", None)
        columns = list(values)

        def save_rate(category_id: int) -> None:
            if year_rate is not None:
                connection.execute(
                    "INSERT INTO year_rates (year, category_id, rate_bp) VALUES (?, ?, ?)"
                    " ON CONFLICT (year, category_id) DO UPDATE SET rate_bp = excluded.rate_bp", (year_rate[0], category_id, year_rate[1]))
            check_rate_totals(connection, rate_year)
        if method == "POST":
            cursor = connection.execute(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values
            )
            result = {"id": cursor.lastrowid}
            repeat = payload.get("repeat") if resource == "transactions" else None
            if repeat not in (None, "", "none"):
                # İlk işlem kaydedilir, sonraki tarihten itibaren tekrar kuralı oluşturulur.
                if repeat not in FREQUENCIES:
                    raise ApiError(400, "Tekrar sıklığı weekly, monthly ya da yearly olmalıdır")
                first = date.fromisoformat(values["transaction_date"])
                rule = {field: values[field] for field in RECURRING_TX_FIELDS}
                rule.update(frequency=repeat, anchor_day=first.day, next_date=shift_date(first, repeat, first.day).isoformat())
                rule_cursor = connection.execute(
                    f"INSERT INTO recurring ({', '.join(rule)}) VALUES ({', '.join(':' + c for c in rule)})", rule
                )
                connection.execute("UPDATE transactions SET recurring_id = ? WHERE id = ?", (rule_cursor.lastrowid, cursor.lastrowid))
                result["recurring_id"] = rule_cursor.lastrowid
            if resource == "assets" and payload.get("first_trade") is not None:
                # Varlık ve ilk alımı birlikte kaydedilir; alım geçersizse varlık da eklenmez.
                first_trade = {**require_object(payload["first_trade"]), "asset_id": cursor.lastrowid, "trade_type": "buy"}
                trade = validate_trade(connection, first_trade, None)
                trade_cursor = connection.execute(
                    f"INSERT INTO investment_trades ({', '.join(trade)}) VALUES ({', '.join(':' + c for c in trade)})", trade)
                result["trade_id"] = trade_cursor.lastrowid
            if resource == "members":
                sync_member_income(connection, cursor.lastrowid, values["monthly_income_minor"], income_from, True)
            if rules is not None:
                save_scenario_rules(connection, cursor.lastrowid, rules)
            if resource == "categories":
                save_rate(cursor.lastrowid)
            return 201, result
        extra = ", updated_at = CURRENT_TIMESTAMP" if resource == "transactions" else ""
        connection.execute(
            f"UPDATE {table} SET {', '.join(f'{c} = :{c}' for c in columns)}{extra} WHERE id = :id", {**values, "id": item_id}
        )
        if resource == "members":
            sync_member_income(connection, item_id, values["monthly_income_minor"], income_from,
                               isinstance(payload, dict) and "monthly_income_minor" in payload,
                               remove_income_from, was_active, bool(values["active"]))
        if rules is not None:
            save_scenario_rules(connection, item_id, rules)
        if resource == "categories":
            save_rate(item_id)
        return 200, {"id": item_id}

    def read_json_body(self) -> object | None:
        if self.headers.get_content_type() != "application/json":
            self.close_connection = True
            self.send_json(415, {"error": "Content-Type application/json olmalıdır"})
            return None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            self.send_json(400, {"error": "Content-Length geçersiz"})
            return None
        if length <= 0:
            self.send_json(400, {"error": "İstek gövdesi boş olamaz"})
            return None
        if length > MAX_REQUEST_BYTES:
            self.close_connection = True
            self.send_json(413, {"error": "İstek gövdesi izin verilen boyutu aşıyor"})
            return None
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json(400, {"error": "Geçersiz JSON"})
            return None
        if body is None:  # "null": yanıtsız kalmasın
            self.send_json(400, {"error": "İstek gövdesi JSON nesnesi olmalıdır"})
        return body

    @guarded
    def do_GET(self) -> None:
        if not self.host_allowed():
            return
        path = urlparse(self.path).path
        if path == "/api/session":
            self.session_action("GET")
            return
        if not self.authorized(path):
            return
        if path == "/api/transactions":
            with database() as connection:
                rows = [dict(row) for row in connection.execute(TRANSACTION_QUERY + " ORDER BY t.transaction_date DESC, t.id DESC")]
                viewer = self.current_viewer(connection)
            if viewer is not None:
                shown, totals, _ = access.hidden_totals(viewer, rows)
                rows = shown + totals
            self.send_json(200, rows)
            return
        if path == "/api/settings":
            with database() as connection:
                self.send_json(200, load_settings(connection, self.current_viewer(connection)))
            return
        year = self.year_route(path)
        if year is not None:
            with database() as connection:
                self.send_json(200, year_summary(connection, year))
            return
        match = re.fullmatch(r"/api/reports/(\d{4})(\.csv)?", path)
        if match:
            report_year = int(match.group(1))
            if not MIN_DATE.year <= report_year <= MAX_DATE.year:
                self.send_json(400, {"error": "Yıl 2000-2100 aralığında olmalıdır"})
                return
            with database() as connection:
                report = year_report(connection, report_year, self.current_viewer(connection))
            if match.group(2):
                self.send_download(report_csv(report), "text/csv; charset=utf-8", f"aile-butcesi-rapor-{report_year}.csv")
            else:
                self.send_json(200, report)
            return
        if path == "/api/portfolio":
            with database() as connection:
                self.send_json(200, portfolio(connection, date.today().isoformat(), self.current_viewer(connection)))
            return
        if path == "/api/export":
            with database() as connection:
                data = export_data(connection)
            body = json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")
            self.send_download(body, "application/json; charset=utf-8", f"aile-butcesi-{date.today().isoformat()}.json")
            return
        if path == "/api/backups":
            self.send_json(200, [
                {"name": p.name, "size": p.stat().st_size, "manual": p.name.endswith("-elle.sqlite3")} for p in backup_files()
            ])
            return
        if path.startswith("/api/backups/"):
            name = path.rsplit("/", 1)[1]
            target = backup_dir() / name
            if not BACKUP_NAME.match(name) or not target.is_file():
                self.send_json(404, {"error": "Yedek bulunamadı"})
                return
            self.send_download(target.read_bytes(), "application/vnd.sqlite3", name)
            return

        if path == "/":
            path = "/index.html"
        requested = (WEB_ROOT / path.lstrip("/")).resolve()
        if WEB_ROOT.resolve() not in requested.parents or not requested.is_file():
            self.send_error(404)
            return

        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".woff2": "font/woff2",
            ".txt": "text/plain; charset=utf-8",
        }
        body = requested.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_types.get(requested.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def year_route(path: str) -> int | None:
        parts = path.strip("/").split("/")
        if len(parts) == 4 and parts[:2] == ["api", "years"] and parts[3] == "close" and parts[2].isdecimal() and len(parts[2]) == 4:
            year = int(parts[2])
            return year if MIN_DATE.year <= year <= MAX_DATE.year else None
        return None

    def year_action(self, year: int, method: str) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True  # gövde kullanılmaz
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                self.require_manager(connection)
                body = close_year(connection, year) if method == "POST" else reopen_year(connection, year)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    def market_action(self, path: str) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if path == "/api/prices":
                    access.check_price_write(self.current_viewer(connection), require_object(payload).get("asset_id"))
                    body = upsert_price(connection, payload)
                else:
                    self.require_manager(connection)  # kur bütün ailenin değerlemesini değiştirir
                    body = upsert_fx(connection, payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    @guarded
    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/session":
            self.session_action("POST")
            return
        # Giriş yapmadan kullanılan iki adres: yönetici kurulumu ve katılma isteği.
        if path == "/api/admin":
            self.admin_action("POST")
            return
        if path == "/api/join":
            self.join_action("POST", None)
            return
        if not self.authorized(path):
            return
        join = re.fullmatch(r"/api/join/([0-9]{1,9})", path)
        if join:
            self.join_action("POST", int(join.group(1)))
            return
        if path in ("/api/fx/tcmb", "/api/prices/fetch"):
            self.tcmb_action(path)
            return
        if path in ("/api/prices", "/api/fx"):
            self.market_action(path)
            return
        if path == "/api/prices/check":
            self.price_check_action()
            return
        year = self.year_route(path)
        if year is not None:
            self.year_action(year, "POST")
            return
        if path in ("/api/backups", "/api/restore") or (path.startswith("/api/backups/") and path.endswith("/restore")):
            self.data_action(path)
            return
        if path == "/api/kasa/distribute":
            self.distribute_action()
            return
        self.write("POST")

    def distribute_action(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                body = distribute_savings(connection, payload, self.require_manager(connection))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(201, body)

    def data_action(self, path: str) -> None:
        """Yedek alma ve geri yükleme. Geri yüklemeden önce mevcut veri her zaman yedeklenir."""
        if not self.host_allowed() or not self.same_origin():
            return
        query = urlparse(self.path).query
        dry_run = query == "dry_run=1"
        try:
            if path == "/api/backups":
                self.close_connection = True  # gövde kullanılmaz; bağlantı kapatılarak okunmadan bırakılır
                self.send_json(201, {"name": create_backup("elle").name})
                return
            if path == "/api/restore":
                content_type = self.headers.get_content_type()
                kinds = {"application/json": "json", "application/vnd.sqlite3": "sqlite", "application/octet-stream": "sqlite"}
                if content_type not in kinds:
                    self.close_connection = True
                    self.send_json(415, {"error": "Dosya .json ya da .sqlite3 olmalıdır"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = -1
                if length <= 0 or length > MAX_RESTORE_BYTES:
                    self.close_connection = True
                    self.send_json(413 if length > 0 else 400, {"error": "Dosya boş ya da 50 MB'tan büyük"})
                    return
                body = self.rfile.read(length)
                self.send_json(200, restore_from(kinds[content_type], body, dry_run))
                return
            name = path.split("/")[3]
            target = backup_dir() / name
            if not BACKUP_NAME.match(name) or not target.is_file():
                self.send_json(404, {"error": "Yedek bulunamadı"})
                return
            self.send_json(200, restore_from("sqlite", target.read_bytes(), dry_run))
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})

    def price_check_action(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            body = check_price(payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    def tcmb_action(self, path: str) -> None:
        """Merkez Bankası kurlarını ya da varlık fiyatlarını kaynaklarından alır."""
        if not self.host_allowed() or not self.same_origin():
            return
        self.close_connection = True  # gövde kullanılmaz
        automatic = urlparse(self.path).query == "auto=1"
        try:
            body = fetch_tcmb(automatic) if path == "/api/fx/tcmb" else fetch_prices(automatic)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    def household_action(self) -> None:
        if not self.host_allowed() or not self.same_origin():
            return
        payload = self.read_json_body()
        if payload is None:
            return
        try:
            with database() as connection:
                connection.execute("BEGIN IMMEDIATE")
                self.require_manager(connection)
                body = save_household(connection, payload)
        except ApiError as error:
            self.send_json(error.status, {"error": str(error)})
            return
        self.send_json(200, body)

    @guarded
    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if not self.authorized(path):
            return
        if path == "/api/me":
            self.me_action()
            return
        if path == "/api/admin":
            self.admin_action("PUT")
            return
        if path == "/api/household":
            self.household_action()
            return
        self.write("PUT")

    @guarded
    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/session":
            self.session_action("DELETE")
            return
        if not self.authorized(path):
            return
        join = re.fullmatch(r"/api/join/([0-9]{1,9})", path)
        if join:
            self.join_action("DELETE", int(join.group(1)))
            return
        reset = re.fullmatch(r"/api/members/([0-9]{1,9})/pin", path)
        if reset:
            self.pin_reset(int(reset.group(1)))
            return
        year = self.year_route(path)
        if year is not None:
            self.year_action(year, "DELETE")
            return
        self.write("DELETE")

    def log_message(self, format: str, *args: object) -> None:
        # Yalnız yöntem, yol ve durum kodu yazılır; tutar ve açıklama loglanmaz.
        print(f"{self.address_string()} - {format % args}")


BACKUP_CHECK_SECONDS = 60 * 60


def keep_daily_backups(stop: threading.Event) -> None:
    """Uygulama günlerce açık kalırsa (ev sunucusu) her günün yedeği yine alınır."""
    while not stop.wait(BACKUP_CHECK_SECONDS):
        try:
            daily_backup()
        except (OSError, sqlite3.Error) as error:
            print(f"Günlük yedek alınamadı: {type(error).__name__}", file=sys.stderr)


def apply_addon_options() -> None:
    """Eklenti ayarı "yonetici_sifirla" açıldıysa yönetici hesabını bir kez kaldırır; kapatılınca yeniden kurulur."""
    done = DATA_DIR / "yonetici-sifirlandi"
    try:
        options = json.loads((DATA_DIR / "options.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(options, dict) or options.get("yonetici_sifirla") is not True:
        done.unlink(missing_ok=True)
    elif not done.exists():
        reset_admin()
        done.touch()


def run() -> None:
    initialize_database()
    if INGRESS_PROXY:
        apply_addon_options()
    daily_backup()
    stop = threading.Event()
    threading.Thread(target=keep_daily_backups, args=(stop,), daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), RequestHandler)
    print(f"Aile Bütçesi: http://{HOST}:{PORT}" + (f" (yalnız {INGRESS_PROXY} adresinden)" if INGRESS_PROXY else ""))
    print("Veritabanı:", DATABASE_PATH)
    print("Yedekler:", backup_dir())
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


def reset_pin(name: str) -> None:
    """Yönetici PIN'ini unutursa: python app/src/server/server.py --pin-sifirla "Ad" """
    initialize_database()
    with database() as connection:
        changed = connection.execute("UPDATE members SET pin_hash = NULL WHERE name = ?", (name,)).rowcount
    print(f"{name} adlı üyenin PIN'i kaldırıldı." if changed else f"{name} adlı üye bulunamadı.")


def reset_admin() -> None:
    """Yönetici şifresi unutulursa: python app/src/server/server.py --yonetici-sifirla"""
    initialize_database()
    with database() as connection:
        connection.execute("DELETE FROM admin_account")
    print("Yönetici hesabı kaldırıldı. Uygulama açılışta yeniden kurmanızı isteyecek.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--pin-sifirla"] and len(sys.argv) == 3:
        reset_pin(sys.argv[2])
    elif sys.argv[1:] == ["--yonetici-sifirla"]:
        reset_admin()
    else:
        run()
