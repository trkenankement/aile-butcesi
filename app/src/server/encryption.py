"""Ayarlar'daki şifreleme seçeneği ve yeniden başlatmadan sonraki kilit."""

from __future__ import annotations

import os
import secrets
import sys
import time

import access
import config
import db
import security_log
import vault
from access import ApiError

UNLOCK_ID = -1  # yanlış deneme sayacındaki yeri
CONFIRM_SECONDS = 30 * 60
WRONG = "Şifre ya da kurtarma anahtarı yanlış"
_waiting: dict[str, object] = {}


def _prepare_database() -> None:
    with db.using(config.DATABASE_PATH):
        db.initialize_database()


# Kilit açılınca çalışır; sunucu buraya açılış adımlarını (şema, eklenti ayarı, günlük yedek) yazar.
after_unlock = _prepare_database


def status() -> dict[str, object]:
    on = vault.encrypted()
    return {"available": vault.sqlcipher is not None, "on": on, "auto_open": on and vault.device_file().exists(),
            "plain_backups": sum(path.suffix == ".sqlite3" for path in db.backup_files()),
            "unreadable": sum(path.suffix == ".sqlite3" for path in db.unreadable_files())}


def check_password(connection, viewer: access.Viewer | None, password: object) -> str:
    """Şifrelemeyi yalnız kendi şifresini yeniden yazan yönetici değiştirir; şifrenin özetini döner."""
    if viewer is None or not viewer.is_admin:
        raise ApiError(403, "Şifrelemeyi yalnız yönetici değiştirebilir")
    if db.demo_active():
        raise ApiError(409, "Önce demo verisini silin")
    if vault.sqlcipher is None:
        raise ApiError(409, vault.UNAVAILABLE)
    if viewer.account:
        stored = access.admin_account(connection)["password_hash"]
    else:
        stored, is_password = connection.execute("SELECT pin_hash, has_password FROM members WHERE id = ?", (viewer.id,)).fetchone()
        if stored is None or not is_password:
            raise ApiError(403, access.ADMIN_NEEDS_PIN)
    access.SESSIONS.require_pin(viewer.id, password, stored, "Şifre yanlış")
    return stored


def start(stored: str, password: str) -> str:
    """Anahtarı bellekte hazırlar ve kurtarma anahtarını döner; `finish` onaylanana kadar hiçbir dosya değişmez."""
    if vault.encrypted():
        raise ApiError(409, "Kayıtlar zaten şifreli")
    key, recovery = secrets.token_bytes(32), vault.new_recovery_key()
    keys = {"format": 1, "key_id": vault.key_id(key), "slots": [
        vault.wrap(key, vault.plain_recovery(recovery), "kurtarma"),
        vault.wrap(key, password, "yonetici", vault.fingerprint(stored))]}
    _waiting.clear()
    _waiting.update(key=key, keys=keys, last=recovery[-4:], until=time.monotonic() + CONFIRM_SECONDS)
    return recovery


def finish(last: object, understood: object) -> dict[str, object]:
    """Kurtarma anahtarının saklandığı onaylanınca kayıtları ve var olan yedekleri şifreler."""
    if understood is not True:
        raise ApiError(400, "Şifreler ve kurtarma anahtarı kaybolursa kayıtların açılamayacağını onaylayın")
    if not _waiting or time.monotonic() > _waiting["until"]:
        _waiting.clear()
        raise ApiError(409, "Süre doldu; şifrelemeyi yeniden başlatın")
    if not isinstance(last, str) or vault.plain_recovery(last) != _waiting["last"]:
        raise ApiError(400, "Kurtarma anahtarının son 4 karakteri uyuşmuyor")
    key, keys = _waiting["key"], _waiting["keys"]
    temporary = config.DATA_DIR / "aile-butcesi.donusum.tmp"
    with db.exclusive():
        if vault.encrypted():
            raise ApiError(409, "Kayıtlar zaten şifreli")
        db.require_space(2, 2 * max((db.size_of(path) for path in db.backup_files()), default=0))
        try:
            vault.convert(config.DATABASE_PATH, None, temporary, key)
            vault.write_keys(keys)  # önce anahtar, sonra veri: arada kesilirse kayıtlar şifresiz kalır, kaybolmaz
            os.replace(temporary, config.DATABASE_PATH)
        finally:
            temporary.unlink(missing_ok=True)
        vault.set_key(key)
    _waiting.clear()
    with db.database() as connection:
        vault.sync(connection)
    failed = encrypt_backups()
    return {**status(), "failed_backups": failed}


def remove_leftovers() -> None:
    """Elektrik kesilince yarım kalan dönüştürmenin kopyası şifresiz olabilir; açılışta silinir. Asıl dosya yerindedir."""
    # Dizin kullanıcıya ait olabilir. Yalnız uygulamanın oluşturduğu geçici dosya adlarını temizle.
    copies = [config.DATA_DIR / "aile-butcesi.donusum.tmp", db.backup_dir() / "hazirlanan-yedek.tmp"]
    for path in db.backup_dir().glob("aile-butcesi-*.tmp*"):
        name, _, suffix = path.name.partition(".tmp")
        if suffix not in ("", "-journal", "-wal", "-shm"):
            continue
        original = name if name.endswith(vault.BACKUP_SUFFIX) else name + ".sqlite3"
        if config.BACKUP_NAME.fullmatch(original):
            copies.append(path.with_name(name + ".tmp"))
    for copy in copies:
        for suffix in ("", "-journal", "-wal", "-shm"):
            path = copy.with_name(copy.name + suffix)
            try:
                path.unlink(missing_ok=True)
            except OSError as error:
                print(f"Geçici dosya silinemedi: {path.name} ({type(error).__name__})", file=sys.stderr)


def encrypt_backups() -> int:
    """Şifresiz yedekleri şifreli kopyalarıyla değiştirir; çevrilemeyen yedek olduğu gibi kalır ve sayılır."""
    key, keys, failed = vault.current_key(), vault.read_keys(), 0
    for path in db.backup_files():
        if path.suffix != ".sqlite3":
            continue
        temporary = path.with_suffix(".tmp")
        try:
            vault.convert(path, None, temporary, key)
            vault.pack_backup(temporary, path.with_suffix(vault.BACKUP_SUFFIX), keys)
            path.unlink()
        except (OSError, ApiError, *vault.AnyError) as error:
            failed += 1
            print(f"Yedek şifrelenemedi: {type(error).__name__}", file=sys.stderr)
        finally:
            temporary.unlink(missing_ok=True)
    return failed


def turn_off() -> dict[str, object]:
    """Kayıtları yeniden şifresiz yazar. Eski şifreli yedekler kendi anahtarlarını taşır; olduğu gibi kalır."""
    temporary = config.DATA_DIR / "aile-butcesi.donusum.tmp"
    with db.exclusive():
        if not vault.encrypted():
            raise ApiError(409, "Kayıtlar zaten şifresiz")
        db.require_space(2)
        try:
            vault.convert(config.DATABASE_PATH, vault.current_key(), temporary, None)
            os.replace(temporary, config.DATABASE_PATH)
        finally:
            temporary.unlink(missing_ok=True)
        vault.set_key(None)
        vault.device_file().unlink(missing_ok=True)
        vault.key_file().unlink(missing_ok=True)
    return status()


def change(data: dict[str, object]) -> dict[str, object]:
    """Şifreleme açıkken: kapatma, kendiliğinden açılma ve yeni kurtarma anahtarı."""
    if data.get("on") is False:
        return turn_off()
    if not vault.encrypted():
        raise ApiError(409, "Önce şifrelemeyi açın")
    if isinstance(data.get("auto_open"), bool):
        if data["auto_open"]:
            vault.write_file(vault.device_file(), vault.current_key().hex().encode("ascii"), private=True)
        else:
            vault.device_file().unlink(missing_ok=True)
        return status()
    if data.get("new_recovery_key") is True:
        recovery = vault.new_recovery_key()
        slot = vault.wrap(vault.current_key(), vault.plain_recovery(recovery), "kurtarma")
        with vault._lock:
            keys = vault.read_keys()
            vault.write_keys({**keys, "slots": [slot] + [s for s in keys["slots"] if s["kind"] != "kurtarma"]})
        return {**status(), "recovery_key": recovery}
    raise ApiError(400, "Yapılacak değişiklik belirtilmedi")


def unlock(secret: object, reset_admin: bool) -> int | None | list[tuple[str, str]]:
    """Yeniden başlatmadan sonra kayıtları açar. Şifresiyle açan yöneticinin kimliğini döner; o doğrudan girer.
    `reset_admin`: şifresini unutan yönetici kurtarma anahtarıyla açarken şifresini de sıfırlar; giriş kodları döner."""
    if vault.sqlcipher is None:
        raise ApiError(409, vault.UNAVAILABLE)
    keys = vault.read_keys()
    found: list = []

    def check() -> bool:
        found[:] = [vault.open_with(keys, secret)]
        return found[0] is not None

    access.SESSIONS.require(UNLOCK_ID, check, WRONG)
    key, slot = found[0]
    if reset_admin and slot["kind"] != "kurtarma":
        raise ApiError(400, "Yönetici şifresi yalnız kurtarma anahtarıyla sıfırlanır")
    with vault._lock:
        if vault.locked():
            vault.set_key(key, ready=False)
            try:
                after_unlock()
            except BaseException:
                vault.set_key(None)
                raise
            vault.set_key(key)
    with db.using(config.DATABASE_PATH), db.database() as connection:
        if slot["kind"] == "kurtarma":
            security_log.add(connection, "recovery_key_used")
        if reset_admin:
            security_log.add(connection, "admin_reset")
            return access.clear_admin_secrets(connection)
        for row in access.admin_members(connection):
            if row["pin_hash"] and vault.fingerprint(row["pin_hash"]) == slot["for"]:
                return row["id"] if not db.demo_active() else None
        account = access.admin_account(connection)
        if account and vault.fingerprint(account["password_hash"]) == slot["for"] and not db.demo_active():
            return access.ADMIN_ID
    return None
