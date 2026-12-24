"""Dışa aktarma ve yedekten geri yükleme."""

from __future__ import annotations

import json
import re
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

import access
import vault
from access import ApiError
from config import APP_VERSION, DATA_TABLES, EXPORT_FORMAT, IMPORT_TABLES
from db import apply_migrations, create_backup, database, has_data_tables, latest_version
from fields import FIRST_MONTH, require_object, turkish_fold

def export_data(connection: sqlite3.Connection) -> dict[str, object]:
    tables = {}
    for table in DATA_TABLES:
        tables[table] = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid")]
    # Dosya elden ele dolaşabilir: PIN ve şifre özetleri yazılmaz. Geri yüklerken o cihazdaki girişler korunur.
    tables["admin_account"] = []
    for row in tables["members"]:
        row.update(pin_hash=None, has_password=0, login_code_hash=None)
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
    if not isinstance(tables, dict) or set(tables) - set(IMPORT_TABLES):
        raise ApiError(400, "Dosyadaki tablo listesi tanınmadı")
    apply_migrations(work, upto=version)
    work.execute("PRAGMA foreign_keys = OFF")
    work.execute("BEGIN")
    present = [t for t in IMPORT_TABLES if work.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone()[0]]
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
            except vault.IntegrityError:
                raise ApiError(400, f"{table} tablosunda kurallara uymayan ya da yinelenen kayıt var") from None
    if "member_incomes" in present:
        work.execute("INSERT INTO member_incomes (member_id, effective_month, monthly_income_minor)"
                     " SELECT id, ?, monthly_income_minor FROM members WHERE id NOT IN (SELECT member_id FROM member_incomes)", (FIRST_MONTH,))
    work.execute("COMMIT")
    work.execute("PRAGMA foreign_keys = ON")
    apply_migrations(work)


def open_copy(body: bytes, secret: object, work_path: Path, key: bytes | None) -> None:
    """Yüklenen veritabanını geçici dosyaya, bugünkü kayıtlarla aynı biçimde (şifreli ya da şifresiz) yazar."""
    body_key = None
    if body.startswith(vault.BACKUP_HEADER):
        if vault.sqlcipher is None:
            raise ApiError(409, vault.UNAVAILABLE)
        keys, body = vault.unpack_backup(body)
        if key is not None and vault.key_id(key) == keys["key_id"]:
            body_key = key
        else:
            opened = vault.open_with(keys, secret)
            if opened is None:
                raise ApiError(428, "Yanlış şifre ya da kurtarma anahtarı" if secret else "Bu yedek şifreli; alındığı günkü yönetici şifresini ya da kurtarma anahtarını yazın")
            body_key = opened[0]
    elif not body.startswith(vault.SQLITE_HEADER):
        raise ApiError(400, "Bu dosya bir SQLite veritabanı ya da Aile Bütçesi yedeği değil")
    if body_key == key:
        work_path.write_bytes(body)
        return
    received = work_path.with_name("gelen.sqlite3")
    received.write_bytes(body)
    vault.convert(received, body_key, work_path, key)


def prepare_restore(kind: str, body: bytes, work_path: Path, secret: object = None) -> sqlite3.Connection:
    """Yüklenen dosyayı geçici bir veritabanında hazırlar ve doğrular; asıl veriye dokunmaz."""
    if kind == "json":
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "Geçersiz JSON dosyası") from None
    key = vault.current_key() if vault.encrypted() else None
    if kind != "json":
        try:
            open_copy(body, secret, work_path, key)
        except vault.DatabaseError:
            raise ApiError(400, "Dosya okunamadı ya da kurallara uymayan kayıt içeriyor") from None
    work = vault.connect(work_path, key, isolation_level=None)
    work.row_factory = None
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
        # Varsayılan rolü olmayan ya da üyesi tanımsız role bağlı (elle düzenlenmiş) dosya da açılabilmeli.
        work.execute("INSERT OR IGNORE INTO roles (id, name) VALUES (?, 'Üye')", (access.DEFAULT_ROLE_ID,))
        if work.execute("SELECT COUNT(*) FROM roles WHERE is_admin = 1").fetchone()[0] == 0:
            work.execute("INSERT OR IGNORE INTO roles (name, manage_settings, is_admin) VALUES ('Yönetici', 1, 1)")
        work.execute("UPDATE members SET role_id = ? WHERE role_id NOT IN (SELECT id FROM roles)", (access.DEFAULT_ROLE_ID,))
        # Senaryo kuralı yalnız harcama kategorilerine ait olabilir; elle düzenlenmiş dosyadaki gelir kuralları atılır.
        work.execute("DELETE FROM scenario_rules WHERE category_id IN (SELECT id FROM categories WHERE behavior = 'income')")
        check_restored(work)
    except vault.DatabaseError:
        work.close()
        raise ApiError(400, "Dosya okunamadı ya da kurallara uymayan kayıt içeriyor") from None
    except BaseException:
        work.close()
        raise
    work.row_factory = sqlite3.Row if key is None else vault.sqlcipher.Row
    return work


def keep_admins(connection: sqlite3.Connection, work: sqlite3.Connection) -> None:
    """Yöneticisi olmayan eski bir dosya bugünkü yöneticileri düşürmez: aynı adlı üye yönetici kalır,
    ad bulunamazsa o şifreyle girilen ayrı bir yönetici hesabı bırakılır."""
    # Dışa aktarma dosyasında giriş özeti yoktur; aynı adlı üyenin bu cihazdaki girişi sürer.
    current = {turkish_fold(row["name"]): row for row in connection.execute(
        "SELECT name, pin_hash, has_password FROM members WHERE active = 1 AND pin_hash IS NOT NULL")}
    work_admins = {row["id"] for row in access.admin_members(work)}
    for row in work.execute("SELECT id, name FROM members WHERE active = 1 AND pin_hash IS NULL").fetchall():
        login = current.get(turkish_fold(row["name"]))
        if login is not None and (login["has_password"] or row["id"] not in work_admins):
            access.store_secret(work, row["id"], login["pin_hash"], password=bool(login["has_password"]))
    if access.admin_can_sign_in(work):
        return
    keep = access.admin_account(connection)
    admins = [row for row in access.admin_members(connection) if row["pin_hash"] is not None]
    if keep is None:
        names = {turkish_fold(row["name"]): row["id"]
                 for row in work.execute("SELECT id, name FROM members WHERE active = 1")}
        matched = [(row["pin_hash"], names[turkish_fold(row["name"])]) for row in admins if turkish_fold(row["name"]) in names]
        for pin_hash, member_id in matched:
            work.execute("UPDATE members SET role_id = ? WHERE id = ?", (access.admin_role_id(work), member_id))
            access.store_secret(work, member_id, pin_hash, password=True)
        if matched or not admins:
            return
        keep = {"name": admins[0]["name"], "password_hash": admins[0]["pin_hash"]}
    work.execute("INSERT INTO admin_account (id, name, password_hash) VALUES (1, ?, ?)", (keep["name"], keep["password_hash"]))


def restore_from(kind: str, body: bytes, dry_run: bool, secret: object = None) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as folder:
        work = prepare_restore(kind, body, Path(folder) / "geri-yukleme.sqlite3", secret)
        try:
            result: dict[str, object] = {"counts": counts(work)}
            if dry_run:
                return result
            result["backup"] = create_backup("geri-yukleme-oncesi").name
            with database() as connection:
                keep_admins(connection, work)
                work.backup(connection)
                vault.sync(connection)
            # Üye kimlikleri değişmiş olabilir; herkes yeniden girer.
            access.SESSIONS.clear()
            return result
        finally:
            work.close()
