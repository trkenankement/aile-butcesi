"""Dışa aktarma ve yedekten geri yükleme."""

from __future__ import annotations

import contextlib
import json
import re
import sqlite3
import tempfile
from datetime import date, datetime
from pathlib import Path

import access
import interest
import once
import security_log
import undo
import vault
from access import ApiError
from config import APP_VERSION, DATA_TABLES, EXPORT_FORMAT, IMPORT_TABLES
from db import apply_migrations, create_backup, database, exclusive, has_data_tables, healthy, latest_version, renew_records_id, require_space
from fields import FIRST_MONTH, MAX_DATE, MIN_DATE, NAME_LIMIT, TEXT_LIMITS, clean_name, require_object, turkish_fold
from plan import keep_old_limits

# Bu tablolar eski dışa aktarma dosyalarında bulunmayabilir; öteki eksik tablo dosyanın yarım olduğunu gösterir.
OPTIONAL_TABLES = {"member_incomes", "member_shares"}
# Kimlik doğrulama verileri dışa aktarma dosyasına girmez.
PRIVATE_TABLES = ("second_factors", "security_events", "interest_auto_rules")

def export_data(connection: sqlite3.Connection) -> dict[str, object]:
    if not connection.in_transaction:
        connection.execute("BEGIN")  # bütün tablolar aynı andan okunur; arada giren kayıt dosyayı tutarsız yapmaz
    tables = {}
    for table in DATA_TABLES:
        tables[table] = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY rowid")]
    # Dosya elden ele dolaşabilir: PIN ve şifre özetleri yazılmaz. Geri yüklerken o cihazdaki girişler korunur.
    tables["admin_account"] = []
    for row in tables["members"]:
        row.update(pin_hash=None, has_password=0, login_code_hash=None, login_code_date=None)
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
    if not healthy(connection):
        raise ApiError(400, "Dosya bozuk görünüyor (bütünlük kontrolü geçmedi)")
    if connection.execute("PRAGMA foreign_key_check").fetchall():
        raise ApiError(400, "Dosyada birbirine bağlanamayan kayıtlar var (üye, hesap ya da kategori eksik)")
    if connection.execute("PRAGMA user_version").fetchone()[0] != latest_version():
        raise ApiError(400, "Dosya bu uygulamanın sürümüne taşınamadı")
    with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as fresh:
        apply_migrations(fresh)
        for table in (*DATA_TABLES, *PRIVATE_TABLES):
            # Tek baytı değişmiş dosya bütünlük denetiminden geçebilir; eksik sütun ya da yanlış türde değer uygulamayı açılmaz kılardı.
            declared = {row[1]: "integer" if "INT" in row[2].upper() else "text" for row in fresh.execute(f"PRAGMA table_info({table})")}
            found = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
            if set(declared) - found or connection.execute(
                    f"SELECT 1 FROM {table} WHERE " + " OR ".join(f"typeof({c}) NOT IN ('{kind}', 'null')" for c, kind in declared.items())).fetchone():
                raise ApiError(400, "Dosyanın içindeki tablolar uygulamanınkiyle uyuşmuyor; dosya bozulmuş olabilir")
            # Kimlikler sınıra dayanırsa sonraki kayıt eklenemez, tarayıcı da numarayı yuvarlar.
            if "id" in declared and connection.execute(f"SELECT 1 FROM {table} WHERE id >= :top UNION ALL"
                                                       " SELECT 1 FROM sqlite_sequence WHERE name = :table AND seq >= :top",
                                                       {"top": 2**52, "table": table}).fetchone():
                raise ApiError(400, f"{table} tablosunda geçersiz kimlik var")
    for rule in connection.execute("SELECT interest_rule, kind, track_balance, opening_date FROM accounts WHERE interest_rule IS NOT NULL"):
        interest.decode_rule(rule[0], rule[1], bool(rule[2]), rule[3])
    interest.check_postings(connection)
    # A database can pass SQLite's structural checks while containing values the
    # application never writes. Validate the durable financial invariants before
    # taking a safety backup or replacing current records. Historic free-standing
    # refunds are negative expenses; they do not need a refund_of link.
    if connection.execute(
            "SELECT 1 FROM transactions WHERE amount_minor = 0"
            " OR (amount_minor < 0 AND transaction_type <> 'expense')"
            " OR (refund_of IS NOT NULL AND (transaction_type <> 'expense' OR amount_minor >= 0))"
            " LIMIT 1").fetchone():
        raise ApiError(400, "Dosyada geçersiz işlem tutarı veya iade işareti var")
    for table, column, label, limit in (
            ("members", "name", "Üye adı", NAME_LIMIT),
            ("accounts", "name", "Hesap adı", NAME_LIMIT),
            ("transactions", "title", "İşlem başlığı", TEXT_LIMITS["title"])):
        for value, in connection.execute(f"SELECT DISTINCT {column} FROM {table}"):
            # Check the visible value but retain historical spelling/spacing.
            # Length caps were tightened over time: historical real values remain
            # readable, even if they cannot be entered today.
            clean_name(value, label, max(limit, len(value)) if isinstance(value, str) else limit)
    # Toplamı 64 bite sığmayan tutarlar burada hata verir; yüklenseydi hiçbir sayfa açılmazdı.
    connection.execute("SELECT SUM(ABS(amount_minor)) FROM transactions").fetchone()
    connection.execute("SELECT SUM(ABS(amount_minor)) FROM goal_entries").fetchone()
    # Geri çekimler eksi olabilir, ancak hedef birikiminin toplamı eksi olamaz.
    # Geçersiz kopyayı reddet; geri yükleme için kayıt ekleme veya silme.
    if connection.execute("SELECT 1 FROM goal_entries GROUP BY goal_id HAVING SUM(amount_minor) < 0 LIMIT 1").fetchone():
        raise ApiError(400, "Dosyada bir hedefin birikim toplamı eksi. Mevcut veriniz değişmedi; sağlam bir yedek kullanın veya katkı ve çekim kayıtlarını düzeltip yeniden dışa aktarın")
    for table in DATA_TABLES:
        for column in [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]:
            if column.endswith(("_date", "_month")) and not all(
                    valid_day(row[0], column.endswith("_month")) for row in connection.execute(f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL")):
                raise ApiError(400, f"{table} tablosunda geçersiz tarih var ({column})")
    if connection.execute("SELECT 1 FROM member_incomes WHERE monthly_income_minor < 0").fetchone():
        raise ApiError(400, "Dosyada eksi tutarlı gelir var")


def valid_day(value: object, month: bool) -> bool:
    text = f"{value}-01" if month else value
    try:
        day = date.fromisoformat(text) if isinstance(text, str) else None
    except ValueError:
        return False
    return day is not None and day.isoformat() == text and MIN_DATE <= day <= MAX_DATE


def refuse_rules(work: sqlite3.Connection) -> None:
    """Uygulama tetikleyici ya da görünüm kullanmaz; dosyada varsa biri dosyayı değiştirmiştir ve o kural sonraki
    kayıtlarda sessizce çalışırdı."""
    if work.execute("SELECT 1 FROM sqlite_master WHERE type NOT IN ('table', 'index') OR sql LIKE 'CREATE VIRTUAL%'").fetchone():
        raise ApiError(400, "Dosyada uygulamanın koymadığı gizli kurallar var; güvenli olmadığı için yüklenmedi")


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
    household = tables.get("household")
    if version == 37 and isinstance(household, list) and any(isinstance(row, dict) and "currency" in row for row in household):
        version = 38  # Para birimi alanı olan alternatif şema (bkz. db.adopt_unpublished_currency)
    apply_migrations(work, upto=version)
    work.execute("PRAGMA foreign_keys = OFF")
    work.execute("BEGIN")
    present = [t for t in IMPORT_TABLES if work.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)).fetchone()[0]]
    if set(tables) - set(present):
        raise ApiError(400, "Dosyadaki tablo listesi şema sürümüyle uyuşmuyor")
    if set(present) - set(tables) - OPTIONAL_TABLES:
        raise ApiError(400, "Dosya eksik: " + ", ".join(sorted(set(present) - set(tables) - OPTIONAL_TABLES)) + " bölümü yok")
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
                if isinstance(value, str):
                    try:
                        value.encode("utf-8")
                    except UnicodeEncodeError:
                        raise ApiError(400, f"{table} tablosunda geçersiz Unicode metni var ({column})") from None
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
    # Uygulama bu dosyaya giriş bilgisi yazmaz; varsa sonradan eklenmiştir ve ekleyene yönetici girişi verirdi.
    # Bu cihazdaki girişler `keep_admins` ile sürer.
    work.execute("UPDATE members SET pin_hash = NULL, has_password = 0, login_code_hash = NULL, login_code_date = NULL")
    work.execute("DELETE FROM admin_account")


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
        except (ValueError, RecursionError):  # bozuk yazım, aşırı uzun sayı, aşırı iç içe dizi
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
            refuse_rules(work)
            apply_migrations(work)
        # Aile satırı olmayan (elle düzenlenmiş) dosyada varsayılan satır kurulur; kurulum tamamlanmış sayılır.
        work.execute("INSERT OR IGNORE INTO household (id, name, setup_completed) VALUES (1, 'Bizim Aile', 1)")
        # Varsayılan rolü olmayan ya da üyesi tanımsız role bağlı (elle düzenlenmiş) dosya da açılabilmeli.
        work.execute("INSERT OR IGNORE INTO roles (id, name) VALUES (?, 'Üye')", (access.DEFAULT_ROLE_ID,))
        if work.execute("SELECT COUNT(*) FROM roles WHERE is_admin = 1").fetchone()[0] == 0:
            work.execute("INSERT OR IGNORE INTO roles (name, see_budget, see_kasa, see_investments, manage_settings, is_admin)"
                         " VALUES ('Yönetici', 1, 1, 1, 1, 1)")
        work.execute("UPDATE members SET role_id = ? WHERE role_id NOT IN (SELECT id FROM roles)", (access.DEFAULT_ROLE_ID,))
        # Senaryo kuralı yalnız harcama kategorilerine ait olabilir; elle düzenlenmiş dosyadaki gelir kuralları atılır.
        work.execute("DELETE FROM scenario_rules WHERE category_id IN (SELECT id FROM categories WHERE behavior = 'income')")
        # Eski sürüm, 2100'ün sonundaki tekrarı takvimin dışına taşıyabiliyordu.
        work.execute("UPDATE recurring SET next_date = ?, active = 0 WHERE next_date LIKE '2101-%'", (MAX_DATE.isoformat(),))
        # Automatic finance authorizations are local and cannot travel in a backup.
        work.execute("DELETE FROM interest_auto_rules")
        check_restored(work)
        # Dormant until the account currency migration is explicitly activated.
        from currency_ledger import candidate_schema
        if candidate_schema(work):
            from fx_bank_contract import check_restored_scope
            work.row_factory = sqlite3.Row if key is None else vault.sqlcipher.Row
            check_restored_scope(work)
        counts(work)  # her tablonun sayfaları okunabiliyor mu
        work.row_factory = sqlite3.Row if key is None else vault.sqlcipher.Row
        keep_old_limits(work)
    except (*vault.DatabaseError, UnicodeDecodeError):
        work.close()
        raise ApiError(400, "Dosya okunamadı ya da kurallara uymayan kayıt içeriyor") from None
    except BaseException:
        work.close()
        raise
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


def new_admins(connection: sqlite3.Connection, work: sqlite3.Connection) -> list[str]:
    """Dosyada yönetici olup bugün olmayanların adları: geri yükleyen, kime yetki verdiğini önceden görsün."""
    def names(source: sqlite3.Connection) -> list[str]:
        account = access.admin_account(source)
        return [row["name"] for row in access.admin_members(source)] + ([account["name"]] if account else [])

    today = {turkish_fold(name) for name in names(connection)}
    return [name for name in names(work) if turkish_fold(name) not in today] if today else []


def has_logins(connection: sqlite3.Connection) -> bool:
    return access.admin_account(connection) is not None or connection.execute(
        "SELECT 1 FROM members WHERE pin_hash IS NOT NULL LIMIT 1").fetchone() is not None


def without_logins(path: Path) -> bytes:
    """İndirilen şifresiz yedek elden ele dolaşabilir: PIN ve şifre özetleri çıkarılır. Geri yüklerken o cihazdaki
    girişler korunur; klasördeki yedek değişmez."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "indirilen.sqlite3"
        copy.write_bytes(path.read_bytes())
        connection = sqlite3.connect(copy, isolation_level=None)
        try:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            columns = {row[1] for row in connection.execute("PRAGMA table_info(members)")}
            for column, empty in (("pin_hash", "NULL"), ("has_password", "0"), ("login_code_hash", "NULL")):
                if column in columns:
                    connection.execute(f"UPDATE members SET {column} = {empty}")
            for table in {"admin_account", "join_requests", *PRIVATE_TABLES} & tables:
                connection.execute(f"DELETE FROM {table}")
            connection.execute("VACUUM")  # silinen özetler dosyanın boş sayfalarında da kalmasın
        except sqlite3.DatabaseError:
            raise ApiError(409, "Bu yedek bozuk; başka bir yedek seçin") from None
        finally:
            connection.close()
        return copy.read_bytes()


def keep_join_requests(connection: sqlite3.Connection, work: sqlite3.Connection) -> None:
    """Dışa aktarma dosyasında bekleyen katılma istekleri bulunmaz; bu cihazdakiler kalır."""
    known = {turkish_fold(row[0]) for row in work.execute("SELECT name FROM members")}
    for row in connection.execute("SELECT name, pin_hash, created_at FROM join_requests ORDER BY id").fetchall():
        if turkish_fold(row[0]) not in known:
            work.execute("INSERT INTO join_requests (name, pin_hash, created_at) VALUES (?, ?, ?)", tuple(row))


def keep_second_factors(connection: sqlite3.Connection, work: sqlite3.Connection) -> None:
    """Yedek yeni bir giriş yolu açamaz; bu cihazdaki etkin ikinci faktörler korunur."""
    work.execute("DELETE FROM second_factors")
    members = {turkish_fold(row["name"]): row["id"] for row in work.execute("SELECT id, name FROM members")}
    for row in connection.execute("SELECT m.name, f.secret, f.last_step, f.backup_codes, f.created_at"
                                  " FROM second_factors f JOIN members m ON m.id = f.member_id").fetchall():
        member_id = members.get(turkish_fold(row["name"]))
        if member_id is not None:
            work.execute("INSERT INTO second_factors (member_id, secret, last_step, backup_codes, created_at)"
                         " VALUES (?, ?, ?, ?, ?)", (member_id, *tuple(row)[1:]))


def restore_from(kind: str, body: bytes, dry_run: bool, secret: object = None, actor: str = "") -> dict[str, object]:
    require_space(3, len(body))
    with tempfile.TemporaryDirectory() as folder:
        work = prepare_restore(kind, body, Path(folder) / "geri-yukleme.sqlite3", secret)
        try:
            result: dict[str, object] = {"counts": counts(work)}
            if dry_run:
                with database() as connection:
                    result["current"] = counts(connection)
                    result["new_admins"] = new_admins(connection, work)
                    # Dışa aktarılan dosyada giriş bilgisi yoktur; soruda girişlere ne olacağı ona göre yazılır.
                    result["logins"] = "file" if has_logins(work) else "device" if has_logins(connection) else None
                return result
            slots = vault.backup_slots(body, secret)
            with exclusive():  # güvenlik yedeği ile değişim arasında kimse kayıt giremez
                result["backup"] = create_backup("geri-yukleme-oncesi", damaged_ok=True).name
                with database() as connection:
                    keep_admins(connection, work)
                    if kind == "json":
                        keep_join_requests(connection, work)
                    keep_second_factors(connection, work)
                    security_log.keep(connection, work)
                    security_log.add(work, "restored", actor, detail="json" if kind == "json" else "")
                    renew_records_id(work)
                    work.backup(connection)
                    vault.sync(connection, slots)
            # Üye kimlikleri değişmiş olabilir; herkes yeniden girer.
            access.SESSIONS.clear()
            undo.forget_all()  # eski kayıtların silinenleri yeni kayıtlara karışmaz
            once.forget_all()
            from checkup import invalidate
            invalidate()
            return result
        finally:
            work.close()
