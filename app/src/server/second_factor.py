"""İki adımlı giriş: şifreden sonra telefondaki doğrulama uygulamasının 30 saniyede bir değişen kodu (RFC 6238).

İsteğe bağlıdır; her üye kendi girişi için Benim Sayfam'dan açar. Telefon kaybolursa bir kez gösterilen yedek kodlar
kullanılır, onlar da yoksa yönetici iki adımlı girişi kaldırır. Hiçbir sunucuya istek gitmez."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from urllib.parse import quote

import access
from access import ApiError

STEP_SECONDS = 30
DRIFT_STEPS = 1  # telefonla sunucunun saati bir dilim (30 saniye) farklı olabilir
SETUP_SECONDS = 10 * 60
BACKUP_COUNT = 10
BACKUP_LENGTH = 8
# Karışan harf ve rakamlar (0/O, 1/I/L, U) yoktur.
BACKUP_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
ISSUER = "Aile Bütçesi"
WRONG = "Kod yanlış ya da süresi geçti; uygulamadaki yeni kodu yazın"
NEEDED = "Doğrulama uygulamasındaki kodu yazın"
NOT_ON = "İki adımlı giriş açık değil"

_lock = threading.Lock()
_owners: dict[int, tuple[str | None, str | None]] = {}
_setup_ids: dict[int, str] = {}
_waiting: dict[int, tuple[str, float]] = {}  # kurulumu süren üye: anahtar, bitiş


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def matching_step(secret: str, code: str, after: int) -> int | None:
    """Kodun ait olduğu zaman dilimi; yanlışsa ya da o dilimin kodu daha önce kullanıldıysa None."""
    now = int(time.time()) // STEP_SECONDS
    found = None
    for step in range(now - DRIFT_STEPS, now + DRIFT_STEPS + 1):
        if hmac.compare_digest(code_at(secret, step), code) and step > after:
            found = step
    return found


def plain(code: object) -> str:
    """Boşluk ve çizgi sayılmaz; yalnız ASCII harf ve rakam kalır."""
    if not isinstance(code, str) or len(code) > 40:
        return ""
    return "".join(letter for letter in code.upper() if letter.isascii() and letter.isalnum())


def _digest(secret: str, code: str) -> str:
    return hmac.new(secret.encode("ascii"), code.encode("ascii"), hashlib.sha256).hexdigest()


def status(connection: sqlite3.Connection, member_id: int) -> dict[str, object]:
    row = connection.execute("SELECT backup_codes FROM second_factors WHERE member_id = ?", (member_id,)).fetchone()
    return {"on": row is not None, "backup_left": len(row[0].split()) if row is not None else 0}


def is_on(connection: sqlite3.Connection, member_id: int) -> bool:
    return connection.execute("SELECT 1 FROM second_factors WHERE member_id = ?", (member_id,)).fetchone() is not None


def identity(connection: sqlite3.Connection, member_id: int) -> str | None:
    """Sunucu içi kurulum kimliği; ikinci adım sırasında değişirse istek reddedilir."""
    row = connection.execute("SELECT secret FROM second_factors WHERE member_id = ?", (member_id,)).fetchone()
    return hashlib.sha256(row[0].encode("ascii")).hexdigest() if row is not None else None


def use(connection: sqlite3.Connection, member_id: int, given: object) -> str | None:
    """Kodu denetler ve bir daha kullanılamaz yapar; `connection` yazma işlemi içinde olmalıdır (iki istek aynı kodla
    giremesin). Uygulamanın koduysa "code", yedek kodsa "backup" döner; yanlışsa None."""
    row = connection.execute("SELECT secret, last_step, backup_codes FROM second_factors WHERE member_id = ?", (member_id,)).fetchone()
    code = plain(given)
    if row is None or not code:
        return None
    if len(code) == 6 and code.isdecimal():
        step = matching_step(row["secret"], code, row["last_step"])
        if step is None:
            return None
        connection.execute("UPDATE second_factors SET last_step = ? WHERE member_id = ?", (step, member_id))
        return "code"
    kept, wanted = row["backup_codes"].split(), _digest(row["secret"], code)
    left = [digest for digest in kept if not hmac.compare_digest(digest, wanted)]
    if len(left) == len(kept):
        return None
    connection.execute("UPDATE second_factors SET backup_codes = ? WHERE member_id = ?", (" ".join(left), member_id))
    return "backup"


def _new_backup_codes(secret: str) -> tuple[list[str], str]:
    codes = set()
    while len(codes) < BACKUP_COUNT:
        codes.add("".join(secrets.choice(BACKUP_ALPHABET) for _ in range(BACKUP_LENGTH)))
    codes = sorted(codes)
    return [f"{code[:4]}-{code[4:]}" for code in codes], " ".join(_digest(secret, code) for code in codes)


def setup_address(name: str, secret: str) -> str:
    """Doğrulama uygulamalarının okuduğu adres. QR kodu sığsın diye uzun ad kısaltılır."""
    while len(quote(name, safe="")) > 90:
        name = name[:-1]
    issuer = quote(ISSUER, safe="")
    return f"otpauth://totp/{issuer}:{quote(name, safe='')}?secret={secret}&issuer={issuer}"


def begin(connection: sqlite3.Connection, member_id: int, session: str | None = None, stored: str | None = None) -> dict[str, str]:
    """Kurulumu başlatır; telefondaki kod `finish` ile doğrulanana kadar girişte hiçbir şey değişmez."""
    if is_on(connection, member_id):
        raise ApiError(409, "İki adımlı giriş zaten açık")
    name = connection.execute("SELECT name FROM members WHERE id = ?", (member_id,)).fetchone()[0]
    secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
    now = time.monotonic()
    with _lock:
        for other in [key for key, (_, until) in _waiting.items() if until < now]:
            del _waiting[other]
            _owners.pop(other, None)
            _setup_ids.pop(other, None)
        _waiting[member_id] = secret, now + SETUP_SECONDS
        _owners[member_id] = (hashlib.sha256(session.encode()).hexdigest() if session else None,
                              hashlib.sha256(stored.encode()).hexdigest() if stored else None)
        setup_id = secrets.token_urlsafe(16)
        _setup_ids[member_id] = setup_id
    return {"secret": secret, "address": setup_address(name, secret), "setup_id": setup_id}


def finish(connection: sqlite3.Connection, member_id: int, given: object, session: str | None = None, stored: str | None = None) -> list[str]:
    """Telefondaki kod doğruysa iki adımlı girişi açar; yedek kodlar yalnız bu yanıtta görünür."""
    with _lock:
        secret, until = _waiting.get(member_id, ("", 0.0))
        owner = _owners.get(member_id)
    context = (hashlib.sha256(session.encode()).hexdigest() if session else None,
               hashlib.sha256(stored.encode()).hexdigest() if stored else None)
    if not secret or until < time.monotonic() or owner != context:
        raise ApiError(409, "Kurulumun süresi doldu; yeniden başlatın")
    if is_on(connection, member_id):
        raise ApiError(409, "İki adımlı giriş zaten açık")
    step = matching_step(secret, plain(given), 0)
    if step is None:
        raise ApiError(400, "Kod uyuşmadı. Uygulamadaki yeni kodu yazın; sürerse telefonun ve sunucunun saatini denetleyin")
    codes, digests = _new_backup_codes(secret)
    connection.execute("INSERT INTO second_factors (member_id, secret, last_step, backup_codes) VALUES (?, ?, ?, ?)",
                       (member_id, secret, step, digests))
    with _lock:
        _waiting.pop(member_id, None)
        _owners.pop(member_id, None)
        _setup_ids.pop(member_id, None)
    return codes


def cancel_pending(member_id: int, session: str | None, stored: str | None, setup_id: object) -> None:
    """Kurulum iptal edildiğinde yalnız bu oturuma ait geçici anahtarı unut."""
    context = (hashlib.sha256(session.encode()).hexdigest() if session else None,
               hashlib.sha256(stored.encode()).hexdigest() if stored else None)
    with _lock:
        if isinstance(setup_id, str) and _owners.get(member_id) == context and _setup_ids.get(member_id) == setup_id:
            _waiting.pop(member_id, None)
            _owners.pop(member_id, None)
            _setup_ids.pop(member_id, None)


def renew_backup_codes(connection: sqlite3.Connection, member_id: int) -> list[str]:
    row = connection.execute("SELECT secret FROM second_factors WHERE member_id = ?", (member_id,)).fetchone()
    if row is None:
        raise ApiError(409, NOT_ON)
    codes, digests = _new_backup_codes(row["secret"])
    connection.execute("UPDATE second_factors SET backup_codes = ? WHERE member_id = ?", (digests, member_id))
    return codes


def remove(connection: sqlite3.Connection, member_id: int) -> bool:
    with _lock:
        _waiting.pop(member_id, None)
        _owners.pop(member_id, None)
        _setup_ids.pop(member_id, None)
    return connection.execute("DELETE FROM second_factors WHERE member_id = ?", (member_id,)).rowcount > 0


def require(member_id: int, given: object, check) -> None:
    """Kodu yanlış deneme sınırıyla denetler. `check`: kodu kendi yazma işleminde `use` ile deneyen işlev."""
    if not plain(given):
        raise ApiError(400, NEEDED)
    access.SESSIONS.require(access.second_step_id(member_id), check, WRONG)
