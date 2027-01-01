"""Şifreleme: veri anahtarı, anahtarı koruyan şifreler ve şifreli dosyalar.

Kayıtlar rastgele 256 bitlik bir veri anahtarıyla şifrelenir (SQLCipher, AES-256).
Anahtar diskte açık durmaz: her yöneticinin şifresiyle ve bir kez gösterilen kurtarma anahtarıyla ayrı ayrı
sarılmış kopyaları (Argon2id + AES-256-GCM) `sifre-anahtarlari.json` dosyasındadır. Şifre değişince yalnız o
yöneticinin kopyası yenilenir; kayıtlar yeniden şifrelenmez. Üyelerin PIN'i kısa olduğundan anahtarı açamaz.

Şifreleme Ayarlar'dan açılır; açılmayan kurulumda uygulama Python'un kendi sqlite3 modülüyle çalışır.
Veritabanının şifreli olup olmadığı dosyanın başlığından anlaşılır; ayrı bir işaret tutulmaz."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import threading
from pathlib import Path

import access
import config
from access import ApiError

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
    from sqlcipher3 import dbapi2 as sqlcipher
except ImportError:  # kaynak koddan, ek kitaplıklar kurulmadan çalıştırma
    sqlcipher = None

AnyError = (sqlite3.Error, sqlcipher.Error) if sqlcipher else (sqlite3.Error,)
DatabaseError = (sqlite3.DatabaseError, sqlcipher.DatabaseError) if sqlcipher else (sqlite3.DatabaseError,)
OperationalError = (sqlite3.OperationalError, sqlcipher.OperationalError) if sqlcipher else (sqlite3.OperationalError,)
IntegrityError = (sqlite3.IntegrityError, sqlcipher.IntegrityError) if sqlcipher else (sqlite3.IntegrityError,)
# Sorguya bağlanamayan değerin (liste, nesne) hatası; Python sürümüne ve kitaplığa göre türü değişir.
BindingError = (sqlite3.ProgrammingError, sqlite3.InterfaceError)
BindingError += (sqlcipher.ProgrammingError, sqlcipher.InterfaceError) if sqlcipher else ()

SQLITE_HEADER = b"SQLite format 3\x00"
BACKUP_HEADER = b"AILE-YEDEK-1\n"
BACKUP_SUFFIX = ".aile-yedek"
KDF = {"iterations": 3, "lanes": 4, "memory_cost": 64 * 1024}  # Argon2id, 64 MB
# Karışan harf ve rakamlar (0/O, 1/I/L, U) yoktur; 32 karakter yaklaşık 157 bittir.
RECOVERY_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
RECOVERY_LENGTH = 32
LOCKED = "Kayıtlar kilitli; yönetici şifresi ya da kurtarma anahtarı gerekir"
UNAVAILABLE = "Bu kurulumda şifreleme kitaplığı yok; app/requirements.txt içindekileri kurun"

_lock = threading.RLock()
_kdf_lock = threading.Lock()  # Argon2id bellek ister; aynı anda bir hesap yapılır
_key: bytes | None = None
_ready = True
_pending: dict[str, dict] = {}


# ---- Dosyalar ----
def key_file() -> Path:
    return config.DATA_DIR / "sifre-anahtarlari.json"


def device_file() -> Path:
    return config.DATA_DIR / "cihaz-anahtari"


def is_plain(path: Path) -> bool:
    """Dosya yoksa ya da boşsa da True: yeni veritabanı şifresiz kurulur."""
    try:
        with open(path, "rb") as file:
            return file.read(len(SQLITE_HEADER)) in (b"", SQLITE_HEADER)
    except FileNotFoundError:
        return True


def encrypted() -> bool:
    return not is_plain(config.DATABASE_PATH)


def locked() -> bool:
    return encrypted() and (_key is None or not _ready)


def current_key() -> bytes:
    if _key is None:
        raise ApiError(401, LOCKED)
    return _key


def set_key(key: bytes | None, ready: bool = True) -> None:
    global _key, _ready
    with _lock:
        _key, _ready = key, ready
        _pending.clear()


def write_file(path: Path, data: bytes, private: bool = False) -> None:
    """Yarım kalmış dosya bırakmadan yazar."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if private else 0o644), "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def connect(path: Path, key: bytes | None = None, **options):
    """Şifreli dosyayı SQLCipher'la, ötekini sqlite3 ile açar."""
    if key is None:
        connection = sqlite3.connect(path, **options)
        connection.row_factory = sqlite3.Row
        return connection
    if sqlcipher is None:
        raise ApiError(500, UNAVAILABLE)
    connection = sqlcipher.connect(str(path), **options)
    connection.execute(f"PRAGMA key = \"x'{key.hex()}'\"")
    connection.row_factory = sqlcipher.Row
    return connection


def convert(source: Path, source_key: bytes | None, target: Path, target_key: bytes | None) -> None:
    """Veritabanını şifreli ya da şifresiz bir kopyaya yazar ve kopyayı doğrular; kaynağa dokunmaz."""
    def contents(connection, schema: str) -> list:
        names = [row[0] for row in connection.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table' ORDER BY name")]
        return [connection.execute(f"PRAGMA {schema}.user_version").fetchone()[0],
                [(name, connection.execute(f'SELECT COUNT(*) FROM {schema}."{name}"').fetchone()[0]) for name in names]]

    target.unlink(missing_ok=True)
    connection = sqlcipher.connect(str(source), isolation_level=None)
    try:
        if source_key:
            connection.execute(f"PRAGMA key = \"x'{source_key.hex()}'\"")
        expected = contents(connection, "main")
        records = connection.execute("PRAGMA main.application_id").fetchone()[0]
        literal = f"\"x'{target_key.hex()}'\"" if target_key else "''"
        connection.execute(f"ATTACH DATABASE ? AS kopya KEY {literal}", (str(target),))
        connection.execute("SELECT sqlcipher_export('kopya')")
        connection.execute(f"PRAGMA kopya.user_version = {expected[0]}")
        connection.execute(f"PRAGMA kopya.application_id = {records}")
        connection.execute("DETACH DATABASE kopya")
    finally:
        connection.close()
    check = connect(target, target_key)
    try:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or contents(check, "main") != expected:
            raise ApiError(500, "Kopya doğrulanamadı; kayıtlar değiştirilmedi")
    finally:
        check.close()
    with open(target, "rb+") as file:
        os.fsync(file.fileno())


# ---- Anahtar ve onu açan şifreler ----
def key_id(key: bytes) -> str:
    return hashlib.sha256(b"aile-butcesi veri anahtari" + key).hexdigest()[:16]


def fingerprint(secret_hash: str) -> str:
    """Sarılmış kopyanın hangi şifreye ait olduğunu, şifre özetini açığa vurmadan belirtir."""
    return hashlib.sha256(secret_hash.encode("utf-8")).hexdigest()[:32]


def _derive(secret: str, salt: bytes, costs: dict) -> bytes:
    with _kdf_lock:
        return Argon2id(salt=salt, length=32, iterations=costs["iterations"], lanes=costs["lanes"],
                        memory_cost=costs["memory_cost"]).derive(secret.encode("utf-8"))


def wrap(key: bytes, secret: str, kind: str, belongs: str = "") -> dict:
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    sealed = AESGCM(_derive(secret, salt, KDF)).encrypt(nonce, key, kind.encode("ascii"))
    return {"kind": kind, "for": belongs, "kdf": {"name": "argon2id", **KDF}, "salt": salt.hex(), "nonce": nonce.hex(), "key": sealed.hex()}


def new_recovery_key() -> str:
    letters = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(RECOVERY_LENGTH))
    return "-".join(letters[i:i + 4] for i in range(0, RECOVERY_LENGTH, 4))


def plain_recovery(secret: str) -> str:
    return "".join(letter for letter in secret.upper() if letter.isalnum())


def open_with(keys: dict, secret: object) -> tuple[bytes, dict] | None:
    """Şifre ya da kurtarma anahtarı hangi kopyayı açıyorsa veri anahtarını ve o kopyayı döner."""
    if not isinstance(secret, str) or not 1 <= len(secret) <= 100:
        return None
    recovery = plain_recovery(secret)
    for slot in keys["slots"]:
        if slot["kind"] == "kurtarma" and len(recovery) != RECOVERY_LENGTH:
            continue
        given = recovery if slot["kind"] == "kurtarma" else secret
        try:
            key = AESGCM(_derive(given, bytes.fromhex(slot["salt"]), slot["kdf"])).decrypt(
                bytes.fromhex(slot["nonce"]), bytes.fromhex(slot["key"]), slot["kind"].encode("ascii"))
        except InvalidTag:
            continue
        if key_id(key) == keys["key_id"]:
            return key, slot
    return None


def read_keys(data: bytes | None = None) -> dict:
    """Anahtar dosyasını okur. Yedekteki kopyası da buradan geçer; hesap maliyeti sınır dışındaysa kabul edilmez."""
    try:
        keys = json.loads(key_file().read_bytes() if data is None else data)
        for slot in keys["slots"]:
            costs = slot["kdf"]
            if not (1 <= costs["iterations"] <= 20 and 1 <= costs["lanes"] <= 16 and 8 * costs["lanes"] <= costs["memory_cost"] <= 512 * 1024):
                raise ValueError
            [bytes.fromhex(slot[name]) for name in ("salt", "nonce", "key")]
            slot["kind"].encode("ascii")
        if not isinstance(keys["key_id"], str) or len(keys["slots"]) > 50:
            raise ValueError
        return keys
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ApiError(500 if data is None else 400, "Anahtar bilgisi okunamadı" + (
            f" ({key_file().name}); bir yedekten geri yükleyin" if data is None else "; yedek bozuk")) from None


def write_keys(keys: dict) -> None:
    write_file(key_file(), json.dumps(keys, indent=1).encode("ascii"), private=True)


def prepare(secret_hash: str, secret: str) -> None:
    """Yönetici şifresi bilindiği an (giriş ya da şifre değişikliği) kopyasını hazırlar; `sync` yazar."""
    key = _key
    if key is None or not encrypted():
        return
    belongs = fingerprint(secret_hash)
    if any(slot["for"] == belongs for slot in read_keys()["slots"]):
        return
    slot = wrap(key, secret, "yonetici", belongs)
    with _lock:
        if len(_pending) > 20:
            _pending.clear()
        _pending[belongs] = slot


def sync(connection, extra: list[dict] = ()) -> None:
    """Anahtarı yalnız bugünkü yöneticilerin bugünkü şifreleri ve kurtarma anahtarı açsın."""
    if _key is None:
        return
    account = access.admin_account(connection)
    hashes = [row["pin_hash"] for row in access.admin_members(connection)] + [account["password_hash"] if account else None]
    with _lock:
        keys = read_keys()
        current = {slot["for"]: slot for slot in (*extra, *keys["slots"]) if slot["kind"] == "yonetici"}
        wanted = [fingerprint(value) for value in hashes if value]
        slots = [slot for slot in keys["slots"] if slot["kind"] == "kurtarma"]
        slots += [current.get(name) or _pending[name] for name in dict.fromkeys(wanted) if name in current or name in _pending]
        if slots != keys["slots"]:
            write_keys({**keys, "slots": slots})
        for name in wanted:
            _pending.pop(name, None)


def open_from_device() -> None:
    """ "Kendiliğinden açılsın" seçildiyse anahtar bu cihazdaki dosyadan okunur."""
    if not encrypted() or sqlcipher is None:
        return
    try:
        key = bytes.fromhex(device_file().read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return
    if len(key) == 32 and key_file().exists() and key_id(key) == read_keys()["key_id"]:
        set_key(key)


# ---- Şifreli yedek: başlık + sarılmış anahtarlar + şifreli veritabanı, tek dosyada ----
def pack_backup(database: Path, target: Path, keys: dict) -> None:
    header = json.dumps(keys).encode("ascii")
    temporary = target.with_name(target.name + ".tmp")
    try:
        with open(temporary, "wb") as file, open(database, "rb") as source:
            file.write(BACKUP_HEADER + len(header).to_bytes(4, "big") + header)
            shutil.copyfileobj(source, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)  # disk doluyken yarım dosyalar birikmesin


def unpack_backup(body: bytes) -> tuple[dict, bytes]:
    start = len(BACKUP_HEADER) + 4
    size = int.from_bytes(body[len(BACKUP_HEADER):start], "big")
    if size > 200_000 or len(body) <= start + size:
        raise ApiError(400, "Yedek dosyası bozuk ya da yarım")
    return read_keys(body[start:start + size]), body[start + size:]


def backup_slots(body: bytes, secret: object) -> list[dict]:
    """Yedeğin alındığı günkü yönetici şifrelerini bugünkü anahtara bağlar: yedeğe dönünce kimse girmeden uygulama
    yeniden başlarsa kilidi o günkü şifre açar."""
    if _key is None or not body.startswith(BACKUP_HEADER):
        return []
    keys, _ = unpack_backup(body)
    if keys["key_id"] == key_id(_key):
        return keys["slots"]
    opened = open_with(keys, secret)
    return [wrap(_key, secret, "yonetici", opened[1]["for"])] if opened and opened[1]["kind"] == "yonetici" else []


access.on_admin_password = prepare
