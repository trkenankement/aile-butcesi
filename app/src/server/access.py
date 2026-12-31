"""Giriş, yetki ve görünürlük kuralları. HTTP'den bağımsızdır; server.py kullanır.

Hesaplar:
- Yönetici bir aile üyesidir: "Yönetici" rolündeki üye şifreyle girer, bütün kayıtları görür ve kullanıcıları yönetir.
  Birden fazla yönetici olabilir; en az biri kalmalıdır.
- Diğer üyeler kendi adı ve PIN'iyle girer. Neyi göreceğini ve değiştireceğini yöneticinin verdiği rol belirler.
- Aileden bağımsız yönetici hesabı (kimliği 0) kaldırılana kadar çalışmaya devam eder.
- Hiç yöneticisi olmayan eski kurulumda en küçük kimlikli etkin üye yönetici sayılır ve PIN isteğe bağlıdır.

Üyelerin ne gördüğü (herkes kendi kayıtlarını her zaman görür):
- Rol, aileye ait üç alanı ayrı ayrı açar:
  bütçe: aile harcamaları, gelirler, yıllık plan, raporlar, senaryolar ve diğer üyelerin paylaştığı kayıtlar;
  kasa: aile kasası, ortak hesaplar, birikim kutuları ve aile hedefleri;
  yatırım: ailenin yatırımları ve üyelerin paylaştığı yatırımlar.
- Her üye ayrıca tek bir seçim yapar: paylaşıyorum ya da paylaşmıyorum.
  Paylaşmayanın kişisel harcama satırları, hesapları, kartları, yatırımları ve hedefleri görünmez;
  bütçeyi görenler yalnız ay içinde kategori başına ne kadar harcadığını görür.
Bu kurallar uygulama ekranı içindir: Ayarlar'dan şifreleme açılmadıysa veritabanı dosyasına erişen biri her şeyi okuyabilir."""
from __future__ import annotations

import calendar
import clock
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from datetime import timedelta

# Aileden bağımsız (eski) yönetici hesabının oturum kimliği; üye kimlikleri 1'den başlar.
ADMIN_ID = 0
ROLE_PERMISSIONS = ("see_budget", "see_kasa", "see_investments", "manage_settings")
# Eklenen üye ve onaylanan katılma isteği "Üye" rolüyle başlar; bu rol silinmez.
DEFAULT_ROLE_ID = 2
PIN_PATTERN = re.compile(r"[0-9]{4,8}")
PASSWORD_MIN, PASSWORD_MAX = 6, 64
PIN_ITERATIONS = 210_000
MAX_PIN_FAILURES = 5
MAX_TOTAL_FAILURES = 20
# Her 5 yanlış denemede bekleme uzar: 1 dakika, 5 dakika, 15 dakika, sonra hep 1 saat.
LOCKOUT_SECONDS = (60, 300, 900, 3600)
SESSION_MAX_SECONDS = 30 * 24 * 60 * 60
LOGIN_CODE_DAYS = 7
DENIED = "Bu kayıt başka bir üyeye ait; yalnız sahibi değiştirebilir"
ADMIN_NEEDS_PIN = "Bunun için yönetici olarak önce kendi PIN'inizi belirleyin (Benim Sayfam)"
NOT_ALLOWED = "Aile ayarlarını değiştirme yetkiniz yok; yöneticiden isteyin"
OTHERS_ACCOUNT = "Bu kişi kendi girişini yapıyor; kartını ve hesabını yalnız kendisi ekleyip değiştirebilir"
NOT_OWN_RECORD = "Yalnız kendi adınıza yazılmış kayıtları değiştirebilirsiniz; ortak hesapta yalnız harcamalarınızı"
OWN_MONEY_ONLY = "Yalnız kendi adınıza kayıt girebilirsiniz; ortak hesaba yalnız harcama yazılır, oradan para aktarılamaz"
SELF_ACTIVE = "Kendinizi pasifleştiremezsiniz; yöneticiden isteyin"
ROLES_ADMIN_ONLY = "Rolleri yalnız yönetici değiştirebilir"
ADMIN_ONLY_GRANT = "Yönetici rolünü yalnız yönetici verir; ilk yönetici kurulum ekranından oluşturulur"
LAST_ADMIN = "En az bir yönetici kalmalıdır; önce başka bir üyeye Yönetici rolü verin"
BUDGET_HIDDEN = "Aile bütçesini görme yetkiniz yok; yöneticiden isteyin"


class ApiError(Exception):
    def __init__(self, status: int, message: str, **details: object) -> None:
        super().__init__(message)
        self.status = status
        self.details = details


# Özet bilerek yavaştır; ağdan gelen çok sayıda deneme bütün işlemcileri tutmasın.
_hashing = threading.BoundedSemaphore(2)
# İsteğin geldiği cihaz (web.py yazar); yanlış denemeler cihaz başına sayılır.
client = threading.local()


def _digest(secret: str, salt: bytes, iterations: int) -> bytes:
    with _hashing:
        return hashlib.pbkdf2_hmac("sha512", secret.encode("utf-8"), salt, iterations)


def _hash(secret: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _digest(secret, salt, PIN_ITERATIONS)
    return f"pbkdf2-sha512${PIN_ITERATIONS}${salt.hex()}${digest.hex()}"


def hash_pin(pin: object) -> str:
    if not isinstance(pin, str) or not PIN_PATTERN.fullmatch(pin):
        raise ApiError(400, "PIN 4-8 rakam olmalıdır")
    return _hash(pin)


def hash_password(password: object) -> str:
    if not isinstance(password, str) or not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise ApiError(400, f"Şifre {PASSWORD_MIN}-{PASSWORD_MAX} karakter olmalıdır")
    secret_hash = _hash(password)
    on_admin_password(secret_hash, password)
    return secret_hash


def on_admin_password(secret_hash: str, password: str) -> None:
    """Şifreleme açıksa vault bu işlevin yerine geçer: yeni yönetici şifresi de veri anahtarını açabilsin."""


def secret_matches(secret: object, stored: str) -> bool:
    if not isinstance(secret, str) or not 1 <= len(secret) <= PASSWORD_MAX:
        return False
    try:
        _, iterations, salt, digest = stored.split("$")
        actual = _digest(secret, bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(actual.hex(), digest)
    except ValueError:
        return False


# TOTP denemeleri farklı bir sayaçta izlenir; doğru PIN bu sayacı sıfırlamaz.
def second_step_id(member_id: int) -> int:
    return -1000 - member_id


def on_lockout(member_id: int, seconds: int) -> None:
    """Güvenlik kaydı için bekleme bildirimi; giriş denetimini değiştirmez."""

class SessionStore:
    """Oturumlar bellekte tutulur; sunucu yeniden başlayınca herkes yeniden girer. Kullanılmayan oturum ayardaki
    süre sonunda, kullanılan da en geç 30 günde kapanır."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tokens: dict[str, tuple[int, float, float]] = {}  # üye, açılış, son kullanım
        self._failures: dict[tuple[str | None, int], tuple[int, float]] = {}  # (cihaz, üye): deneme, bekleme sonu
        self._known: set[tuple[str, int]] = set()  # üyenin doğru şifreyle girdiği cihazlar

    def create(self, member_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = time.monotonic()
            # Süresi dolmuş, bir daha kullanılmayan oturumlar uzun süre açık kalan sunucuda birikmesin.
            self._tokens = {key: entry for key, entry in self._tokens.items() if now - entry[1] <= SESSION_MAX_SECONDS}
            self._tokens[token] = (member_id, now, now)
        return token

    def member_for(self, token: str | None, idle_minutes: int = 720, touch: bool = True) -> int | None:
        with self._lock:
            entry = self._tokens.get(token or "")
            if entry is None:
                return None
            member_id, created, used = entry
            now = time.monotonic()
            if now - used > idle_minutes * 60 or now - created > SESSION_MAX_SECONDS:
                del self._tokens[token]
                return None
            if touch:
                self._tokens[token] = (member_id, created, now)
            return member_id

    def drop(self, token: str | None) -> None:
        with self._lock:
            self._tokens.pop(token or "", None)

    def drop_member(self, member_id: int, keep: str | None = None) -> None:
        with self._lock:
            for token in [t for t, entry in self._tokens.items() if entry[0] == member_id and t != keep]:
                del self._tokens[token]

    def forgive(self, member_id: int) -> None:
        """Yönetici PIN'i sıfırlayınca ya da yeni kod verince üyenin bekleme süresi de biter."""
        with self._lock:
            self._failures = {key: value for key, value in self._failures.items() if key[1] not in (member_id, second_step_id(member_id))}

    def clear(self) -> None:
        with self._lock:
            self._tokens.clear()
            self._failures.clear()

    def recognize(self, member_id: int) -> None:
        with self._lock:
            self._known.add((getattr(client, "address", ""), member_id))

    def knows(self, member_id: int) -> bool:
        with self._lock:
            return (getattr(client, "address", ""), member_id) in self._known

    def require_pin(self, member_id: int, pin: object, stored: str, wrong: str = "PIN yanlış") -> None:
        self.require(member_id, lambda: secret_matches(pin, stored), wrong)

    def require(self, member_id: int, check, wrong: str) -> None:
        """Yanlış denemeler cihaz başına sayılır; her 5 yanlışta o cihazın bekleme süresi uzar. Cihaz değiştirerek
        denemeyi sürdürmek de engellenir: toplam 20 yanlışta, üyenin daha önce girdiği cihazlar dışındakiler bekler.
        Deneme, denetimden önce sayılır; aynı anda gelen istekler sınırı aşamaz."""
        device = getattr(client, "address", "")
        own, total = (device, member_id), (None, member_id)
        waits = 0
        with self._lock:
            now = time.monotonic()
            blocks = [(own, MAX_PIN_FAILURES)] + ([] if own in self._known else [(total, MAX_TOTAL_FAILURES)])
            remaining = max(self._failures.get(key, (0, 0.0))[1] for key, _ in blocks) - now
            if remaining > 0:
                minutes = int(remaining // 60) + (remaining % 60 > 0)
                raise ApiError(429, f"Çok fazla yanlış deneme. {minutes} dakika sonra yeniden deneyin.")
            if len(self._failures) > 5000:
                self._failures = {key: value for key, value in self._failures.items() if key[0] is None or value[1] > now}
            for key, limit in blocks:
                count = self._failures.get(key, (0, 0.0))[0] + 1
                wait = LOCKOUT_SECONDS[min(count // limit, len(LOCKOUT_SECONDS)) - 1] if count % limit == 0 else 0
                self._failures[key] = (count, now + wait if wait else 0.0)
                waits = max(waits, wait)
        if not check():
            if waits:
                on_lockout(member_id, waits)
            raise ApiError(401, wrong)
        with self._lock:
            mine = self._failures.pop(own, (0, 0.0))[0]
            if own not in self._known and total in self._failures:
                count, until = self._failures[total]
                self._failures[total] = (max(0, count - mine), until)
            self._known.add(own)


SESSIONS = SessionStore()


def admin_account(connection: sqlite3.Connection) -> sqlite3.Row | None:
    return connection.execute("SELECT name, password_hash FROM admin_account WHERE id = 1").fetchone()


def current_secret(connection: sqlite3.Connection, member_id: int) -> tuple[str | None] | None:
    """Üyenin (ya da yönetici hesabının) şu anki giriş özeti, tek elemanlı; üye yoksa ya da pasifse None."""
    if member_id == ADMIN_ID:
        row = connection.execute("SELECT password_hash FROM admin_account WHERE id = 1").fetchone()
    else:
        row = connection.execute("SELECT pin_hash FROM members WHERE id = ? AND active = 1", (member_id,)).fetchone()
    return tuple(row) if row is not None else None


def admin_role_id(connection: sqlite3.Connection) -> int:
    return connection.execute("SELECT id FROM roles WHERE is_admin = 1").fetchone()[0]


def admin_members(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute("SELECT m.id, m.name, m.pin_hash FROM members m JOIN roles r ON r.id = m.role_id"
                              " WHERE r.is_admin = 1 AND m.active = 1 ORDER BY m.id").fetchall()


def is_admin_member(connection: sqlite3.Connection, member_id: int) -> bool:
    return any(row["id"] == member_id for row in admin_members(connection))


def has_admin(connection: sqlite3.Connection) -> bool:
    return admin_account(connection) is not None or bool(admin_members(connection))


def hash_secret(secret: object, admin: bool) -> str:
    """Yönetici en az 6 karakterlik şifre, diğer üyeler 4-8 rakamlık PIN kullanır."""
    return hash_password(secret) if admin else hash_pin(secret)


def store_secret(connection: sqlite3.Connection, member_id: int, secret_hash: str | None, password: bool = False) -> None:
    """Üyenin giriş özetini yazar; `password` girişin PIN değil şifre olduğunu belirtir. None girişi kaldırır."""
    connection.execute("UPDATE members SET pin_hash = ?, has_password = ?, login_code_hash = NULL WHERE id = ?",
                       (secret_hash, int(password and secret_hash is not None), member_id))


def clear_admin_secrets(connection: sqlite3.Connection) -> list[tuple[str, str]]:
    """Unutulan yönetici şifresini kaldırır; yönetici giriş ekranında yenisini belirler. Ağdaki başka biri ondan önce
    davranamasın diye yöneticilerin tek kullanımlık giriş kodlarını (ad, kod) döner. Kayıtlara dokunulmaz."""
    connection.execute("DELETE FROM admin_account")
    connection.execute("UPDATE members SET pin_hash = NULL, has_password = 0"
                       " WHERE role_id IN (SELECT id FROM roles WHERE is_admin = 1)")
    waiting = [(row["id"], row["name"]) for row in admin_members(connection)]
    if not waiting and is_locked(connection):
        # Yöneticisi olmayan eski kurulumda ilk yöneticiyi ilk üye kurar; PIN'i yoksa o da kodla girer.
        waiting = [tuple(row) for row in connection.execute("SELECT id, name FROM members WHERE id = ? AND pin_hash IS NULL",
                                                            (first_member_id(connection),))]
    for member_id, _ in waiting:
        connection.execute("DELETE FROM second_factors WHERE member_id = ?", (member_id,))
    return [(name, new_login_code(connection, member_id)) for member_id, name in waiting]


def admin_can_sign_in(connection: sqlite3.Connection) -> bool:
    return admin_account(connection) is not None or any(row["pin_hash"] for row in admin_members(connection))


def needs_login_code(connection: sqlite3.Connection, member_id: int) -> bool:
    """Girişi olmayan üyenin adına dokunan herkes PIN belirleyemesin diye ilk giriş, yöneticinin verdiği kodu ister.
    Şifresi sıfırlanan yönetici kodu sıfırlama komutundan ya da kilit ekranından alır."""
    waiting = connection.execute("SELECT 1 FROM members WHERE id = ? AND login_code_hash IS NOT NULL", (member_id,)).fetchone()
    return waiting is not None or admin_can_sign_in(connection) or (has_admin(connection) and not is_admin_member(connection, member_id))


def codes_for_waiting_admins(connection: sqlite3.Connection) -> list[tuple[str, str]]:
    """İndirilen yedekte giriş bilgisi yoktur: onunla açılan yeni cihazda yöneticinin şifresini, sayfayı ilk açan
    belirleyebilirdi. Hiçbir yönetici giremiyorsa ve geçerli kodu yoksa (ad, kod) döner; kod günlüğe yazılır."""
    if admin_can_sign_in(connection):
        return []
    oldest = (clock.today() - timedelta(days=LOGIN_CODE_DAYS)).isoformat()
    waiting = [(row["id"], row["name"]) for row in admin_members(connection) if connection.execute(
        "SELECT 1 FROM members WHERE id = ? AND login_code_hash IS NOT NULL AND login_code_date >= ?", (row["id"], oldest)).fetchone() is None]
    return [(name, new_login_code(connection, member_id)) for member_id, name in waiting]


def new_login_code(connection: sqlite3.Connection, member_id: int) -> str:
    """Bir kez gösterilen 6 haneli ilk giriş kodu; yenisi eskisini geçersiz kılar."""
    row = connection.execute("SELECT pin_hash FROM members WHERE id = ? AND active = 1", (member_id,)).fetchone()
    if row is None:
        raise ApiError(404, "Üye bulunamadı")
    if row["pin_hash"] is not None:
        raise ApiError(409, "Bu üyenin girişi zaten var; önce PIN'ini sıfırlayın")
    code = f"{secrets.randbelow(1_000_000):06d}"
    connection.execute("UPDATE members SET login_code_hash = ?, login_code_date = ? WHERE id = ?",
                       (_hash(code), clock.today().isoformat(), member_id))
    return code


def first_member_id(connection: sqlite3.Connection) -> int | None:
    """Hiç yöneticisi olmayan kurulumda yönetici sayılan üye; dağıtım kayıtlarının varsayılan üyesi."""
    return connection.execute("SELECT MIN(id) FROM members WHERE active = 1").fetchone()[0]


def is_locked(connection: sqlite3.Connection) -> bool:
    """Yönetici varsa ya da bir üye PIN belirlediyse oturum açmadan veriye erişilemez."""
    return has_admin(connection) or connection.execute(
        "SELECT 1 FROM members WHERE active = 1 AND pin_hash IS NOT NULL LIMIT 1").fetchone() is not None


def has_pin(connection: sqlite3.Connection, member_id: int) -> bool:
    return connection.execute("SELECT 1 FROM members WHERE id = ? AND pin_hash IS NOT NULL", (member_id,)).fetchone() is not None


class Viewer:
    """Oturumdaki üyenin gözünden görünürlük."""

    def __init__(self, connection: sqlite3.Connection, member_id: int) -> None:
        self.id = member_id
        # Aileden bağımsız hesap; üyeye bağlı işler (paylaşım, PIN) onun için geçerli değildir.
        self.account = member_id == ADMIN_ID
        role = connection.execute("SELECT r.* FROM members m JOIN roles r ON r.id = m.role_id WHERE m.id = ?",
                                  (member_id,)).fetchone()
        # Yönetici bütün kayıtları görür ve değiştirir.
        self.sees_all = self.account or bool(role and role["is_admin"])
        self.is_admin = self.sees_all or (not has_admin(connection) and member_id == first_member_id(connection))
        # Rolü bulunamayan üye hiçbir aile bilgisini görmez.
        allows = {key: self.is_admin or bool(role and role[key]) for key in ROLE_PERMISSIONS}
        self.can_manage = allows["manage_settings"]
        self.sees_budget = allows["see_budget"]
        self.sees_kasa = allows["see_kasa"]
        self.sees_investments = allows["see_investments"]
        self.names = {row["id"]: row["name"] for row in connection.execute("SELECT id, name FROM members")}
        self.sharing = {row["id"] for row in connection.execute("SELECT id FROM members WHERE sharing = 1")}
        self.accounts = {row["id"]: (row["owner_member_id"], bool(row["is_kasa"]))
                         for row in connection.execute("SELECT id, owner_member_id, is_kasa FROM accounts")}
        self.boxes = {row["id"] for row in connection.execute("SELECT id FROM accounts WHERE saving_category_id IS NOT NULL")}
        self.investment_accounts = {row["id"] for row in connection.execute("SELECT id FROM accounts WHERE kind = 'yatirim'")}
        self.assets = {row["id"]: row["owner_member_id"] or self.accounts.get(row["account_id"], (None, False))[0]
                       for row in connection.execute("SELECT id, owner_member_id, account_id FROM assets")}

    def owns(self, owner: object) -> bool:
        return self.sees_all or owner is None or owner == self.id

    def open_to(self, owner: int | None, allowed: bool) -> bool:
        """Kendisininki her zaman açıktır. Aileye ait olan rol izniyle; başka üyeninki izin ve paylaşımla açılır."""
        if self.sees_all or owner == self.id:
            return True
        return allowed and (owner is None or owner in self.sharing)

    def sees_investment(self, owner: int | None) -> bool:
        """Kişisel yatırımı yalnız sahibi ve yönetici görür; paylaşım bunu açmaz. Aileninki rol izniyle açılır."""
        return self.sees_all or owner == self.id or (owner is None and self.sees_investments)

    def sees_account(self, account_id: int | None) -> bool:
        owner, kasa = self.accounts.get(account_id, (None, False))
        if kasa:
            return self.sees_kasa or owner == self.id
        if account_id in self.investment_accounts:
            return self.sees_investment(owner)
        return self.open_to(owner, self.sees_kasa if owner is None else self.sees_budget)

    def hidden_accounts(self) -> dict[int, str]:
        """Paylaşmayan üyenin hesaplarında adın yerine geçen metin; ad ve tür de kişiseldir."""
        hidden: dict[int, str] = {}
        counts: dict[int, int] = {}
        for account_id, (owner, kasa) in sorted(self.accounts.items()):
            if owner is not None and not kasa and not self.sees_account(account_id):
                counts[owner] = counts.get(owner, 0) + 1
                hidden[account_id] = f"{self.names.get(owner, 'Üye')}, gizli hesap {counts[owner]}"
        return hidden

    def sees_record(self, connection: sqlite3.Connection, resource: str, row) -> bool:
        """Üye bu kaydın var olduğunu bilebilir mi; bilemiyorsa yanıt "bulunamadı" olur."""
        if resource in ("transactions", "recurring"):
            return self.sees_movement(row)
        if resource in ("assets", "trades"):
            return self.sees_asset(row["id" if resource == "assets" else "asset_id"])
        if resource == "goals":
            return self.sees_goal(row["member_id"])
        if resource == "goal_entries":
            return self.sees_goal(connection.execute("SELECT member_id FROM goals WHERE id = ?", (row["goal_id"],)).fetchone()[0])
        return True

    def sees_goal(self, member_id: int | None) -> bool:
        return self.open_to(member_id, self.sees_kasa if member_id is None else self.sees_budget)

    def controls_account(self, account_id: object) -> bool:
        """Bu hesaptan kayıt girebilir mi: kendi hesabı, sahipsiz hesap ya da aile kasası."""
        owner, kasa = self.accounts.get(account_id, (None, False))
        return kasa or self.owns(owner)

    def sees_asset(self, asset_id: int) -> bool:
        return self.sees_investment(self.assets.get(asset_id))

    def sees_movement(self, row) -> bool:
        """İşlem ya da tekrar kuralının satır ayrıntısı görülebilir mi."""
        if self.sees_all:
            return True
        source_owner, source_kasa = self.accounts.get(row["account_id"], (None, False))
        target_owner, target_kasa = self.accounts.get(row["target_account_id"], (None, False))
        if self.id in (row["member_id"], source_owner, target_owner):
            return True
        transfer = row["transaction_type"] == "transfer"
        shared_money = source_kasa or target_kasa or (
            transfer and (row["account_id"] in self.boxes or row["target_account_id"] in self.boxes))
        if shared_money and self.sees_kasa:
            return True
        # Kişisel yatırım hesabına aktarma, paylaşan üyede de yalnız sahibine ve yöneticiye açıktır.
        if transfer and any(key in self.investment_accounts and self.accounts[key][0] is not None
                            for key in (row["account_id"], row["target_account_id"])):
            return False
        # Kasaya ve kutulara aktarma yalnız kasayı görene açıktır; kasadan yapılan aile harcaması bütçeye de girer.
        if not self.sees_budget or (shared_money and transfer):
            return False
        if row["is_family"] or row["transaction_type"] == "income":
            return True
        return self.open_to(source_owner or row["member_id"], True)


def check_manager(viewer: Viewer | None) -> None:
    if viewer is not None and not viewer.can_manage:
        raise ApiError(403, NOT_ALLOWED)


FAMILY_ADMIN_ONLY = "Kategorinin aile ya da kişisel oluşunu yalnız yönetici değiştirir"


def check_write(connection: sqlite3.Connection, viewer: Viewer | None, method: str, resource: str,
                current: sqlite3.Row | None, payload: object) -> None:
    """Başkasına ait kayıt ya da hesap üzerinde değişiklik engellenir."""
    if viewer is None:
        return
    data = payload if isinstance(payload, dict) else {}
    if resource == "accounts":
        check_personal_account(connection, viewer, method, current, data)
    if viewer.sees_all:
        return
    check_hidden_references(connection, viewer, resource, data)
    if resource == "roles" and not viewer.is_admin:
        raise ApiError(403, ROLES_ADMIN_ONLY)
    if resource == "categories" and current is not None and not viewer.is_admin \
            and bool(data.get("is_family", current["is_family"])) != bool(current["is_family"]):
        # Aileye çevrilen kategoride paylaşmayan üyelerin sonraki harcamaları da görünür olurdu.
        raise ApiError(403, FAMILY_ADMIN_ONLY)
    if not viewer.can_manage:
        check_family_settings(connection, viewer, method, resource, current, data)

    def deny() -> None:
        raise ApiError(403, DENIED)

    def reference(key: str) -> int | None:
        value = data.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    if resource == "transactions" or resource == "recurring" or resource.startswith("recurring/"):
        if current is not None and not (viewer.controls_account(current["account_id"]) and viewer.sees_movement(current)):
            deny()
        # Bölünmüş harcama bir bütün olarak değişir; paylaşılmayan bir parçası varsa dokunulamaz.
        if current is not None and resource == "transactions" and current["split_group"] is not None:
            parts = connection.execute("SELECT * FROM transactions WHERE split_group = ?", (current["split_group"],))
            if not all(viewer.sees_movement(part) for part in parts):
                deny()
        account_id = reference("account_id")
        if account_id is None and isinstance(data.get("account_name"), str):
            row = connection.execute("SELECT id FROM accounts WHERE name = ?", (data["account_name"].strip(),)).fetchone()
            account_id = row["id"] if row else None
        if method != "DELETE" and account_id is not None and not viewer.controls_account(account_id):
            deny()
        original = reference("refund_of")
        if original is not None:
            row = connection.execute("SELECT * FROM transactions WHERE id = ?", (original,)).fetchone()
            if row is not None and not viewer.sees_movement(row):
                deny()
    elif resource == "accounts":
        if current is not None and not viewer.owns(current["owner_member_id"]):
            deny()
        if current is not None and method != "DELETE":
            # Ortak bir hesabı sahiplenmek ya da kasa yapmak, başkasının paylaşmadığı satırlarını açmamalı.
            claims = data.get("owner_member_id") == viewer.id and current["owner_member_id"] != viewer.id
            opens = data.get("is_kasa") is True and not current["is_kasa"]
            opens = opens or (data.get("saving_category_id") is not None and current["saving_category_id"] is None)
            if claims or opens:
                rows = connection.execute("SELECT * FROM transactions WHERE ? IN (account_id, target_account_id)", (current["id"],))
                if not all(viewer.sees_movement(row) for row in rows):
                    raise ApiError(403, "Bu hesapta başka üyelerin paylaşmadığı kayıtları var; sahibi, kasa ya da birikim kutusu işareti değiştirilemez")
    elif resource == "assets":
        if current is not None and not viewer.owns(viewer.assets.get(current["id"])):
            deny()
        if method != "DELETE" and (not viewer.owns(reference("owner_member_id")) or not viewer.controls_account(reference("account_id"))):
            deny()
    elif resource == "trades":
        for asset_id in (current["asset_id"] if current is not None else None, reference("asset_id")):
            if asset_id is not None and not viewer.owns(viewer.assets.get(asset_id)):
                deny()
    elif resource == "goals":
        if current is not None and not viewer.owns(current["member_id"]):
            deny()
        if method != "DELETE" and (not viewer.owns(reference("member_id")) or not viewer.controls_account(reference("account_id"))):
            deny()
    elif resource == "goal_entries":
        for goal_id in (current["goal_id"] if current is not None else None, reference("goal_id")):
            row = connection.execute("SELECT member_id FROM goals WHERE id = ?", (goal_id,)).fetchone()
            if row is not None and not viewer.owns(row["member_id"]):
                deny()
    elif resource == "members":
        if not viewer.is_admin and not (method == "PUT" and current is not None and current["id"] == viewer.id):
            raise ApiError(403, "Üye eklemek ve başka bir üyeyi değiştirmek yalnız yöneticiye açıktır")
        if not viewer.is_admin and "role_id" in data:
            raise ApiError(403, ROLES_ADMIN_ONLY)
        if not viewer.is_admin and data.get("active", True) is not True:
            raise ApiError(403, SELF_ACTIVE)


def check_hidden_references(connection: sqlite3.Connection, viewer: Viewer, resource: str, data: dict) -> None:
    """Üyenin göremediği kayda başvuru, olmayan kayda başvuruyla aynı yanıtı alır; yoksa numaraları deneyerek
    gizli kayıtların varlığı öğrenilirdi."""
    for owner, key, table, message in (("transactions", "refund_of", "transactions", "İadesi yapılan harcama bulunamadı"),
                                       ("trades", "asset_id", "assets", "Varlık bulunamadı"), ("goal_entries", "goal_id", "goals", "Hedef bulunamadı")):
        value = data.get(key)
        if resource == owner and isinstance(value, int) and not isinstance(value, bool):
            row = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (value,)).fetchone()
            if row is None or not viewer.sees_record(connection, table, row):
                raise ApiError(400, message)


def check_personal_account(connection: sqlite3.Connection, viewer: Viewer, method: str,
                           current: sqlite3.Row | None, data: dict) -> None:
    """Kendi girişi olan üyenin kartı ve kişisel hesabı yalnız kendisinindir: yönetici de onun adına açamaz,
    değiştiremez, silemez. Henüz girişi olmayan (ilk kurulum, çocuk) ya da ayrılmış üye için yetkili tanımlar."""
    owners = [current["owner_member_id"]] if current is not None else []
    if method != "DELETE":
        owners.append(data.get("owner_member_id"))
    for owner in owners:
        if not isinstance(owner, int) or isinstance(owner, bool) or owner == viewer.id:
            continue
        if connection.execute("SELECT 1 FROM members WHERE id = ? AND active = 1 AND pin_hash IS NOT NULL",
                              (owner,)).fetchone() is not None:
            raise ApiError(403, OTHERS_ACCOUNT)


def check_price_write(viewer: Viewer | None, asset_id: object) -> None:
    """Elle fiyat: kişiye ait varlıkta yalnız sahibi, aile varlığında aile ayarlarını değiştirebilen üye."""
    if viewer is None or viewer.sees_all or isinstance(asset_id, bool) or not isinstance(asset_id, int):
        return
    owner = viewer.assets.get(asset_id)
    if owner == viewer.id and owner is not None:
        return
    if not viewer.can_manage:
        raise ApiError(403, NOT_ALLOWED)
    if owner is not None:
        raise ApiError(400, "Varlık bulunamadı")  # olmayan varlıkla aynı yanıt


def check_restricted_movement(connection: sqlite3.Connection, viewer: Viewer, resource: str, method: str,
                              current: sqlite3.Row | None, data: dict) -> None:
    """Yetkisi olmayan üyenin işlem ve tekrar kuralı sınırı: yalnız kendi adına yazılı kaydı değiştirir.
    Kendi hesabında her kaydını, ortak hesapta (kasa dahil, birikim kutusu hariç) yalnız harcamasını ve iadesini
    ekler, düzeltir, siler; oradan para aktaramaz. Tekrar kuralları yalnız kendi hesabı içindir."""
    def own_account(account_id: object) -> bool:
        return viewer.accounts.get(account_id, (None, False))[0] == viewer.id

    def shared_spending(account_id: object) -> bool:
        if resource != "transactions" or account_id not in viewer.accounts or account_id in viewer.boxes:
            return False
        owner, kasa = viewer.accounts[account_id]
        return kasa or owner is None

    def found(key: str, name_key: str, table: str) -> int | None:
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if value is None and isinstance(data.get(name_key), str):
            row = connection.execute(f"SELECT id FROM {table} WHERE name = ?", (data[name_key].strip(),)).fetchone()
            return row["id"] if row else None
        return None

    if current is not None and not (current["member_id"] == viewer.id and (own_account(current["account_id"]) or (
            current["transaction_type"] == "expense" and shared_spending(current["account_id"])))):
        raise ApiError(403, NOT_OWN_RECORD)
    if method == "DELETE" or resource.startswith("recurring/"):
        return
    member_id = found("member_id", "member_name", "members")
    if member_id is not None and member_id != viewer.id:
        raise ApiError(403, OWN_MONEY_ONLY)
    original = None
    if isinstance(data.get("refund_of"), int):
        original = connection.execute("SELECT member_id FROM transactions WHERE id = ?", (data["refund_of"],)).fetchone()
        if original is not None and original["member_id"] != viewer.id:
            raise ApiError(403, OWN_MONEY_ONLY)
    account_id = found("account_id", "account_name", "accounts")
    if account_id is None and current is not None:
        account_id = current["account_id"]
    if account_id is None or own_account(account_id):
        return
    kind = data.get("transaction_type")
    spending = kind == "expense" or (kind == "refund" and original is not None)
    if shared_spending(account_id) and spending and data.get("repeat") in (None, "", "none"):
        return
    raise ApiError(403, OWN_MONEY_ONLY)


def check_family_settings(connection: sqlite3.Connection, viewer: Viewer, method: str, resource: str,
                          current: sqlite3.Row | None, data: dict) -> None:
    """Yetkisi olmayan üye yalnız kendi kayıtlarını değiştirir; aileye ait tanımlara dokunamaz."""
    def require_own(*owners: object) -> None:
        if any(owner != viewer.id for owner in owners):
            raise ApiError(403, NOT_ALLOWED)

    if resource in ("categories", "scenarios"):
        raise ApiError(403, NOT_ALLOWED)
    if resource == "transactions" or resource == "recurring" or resource.startswith("recurring/"):
        check_restricted_movement(connection, viewer, resource, method, current, data)
    if resource == "members" and current is not None:
        changed = any(key in data and data[key] != current[key] for key in ("monthly_income_minor", "kasa_expected_minor"))
        if changed or data.get("income_from") is not None or data.get("remove_income_from") is not None or data.get("incomes") is not None:
            raise ApiError(403, NOT_ALLOWED)

    def require_own_account(account_id: object) -> None:
        if isinstance(account_id, int) and not isinstance(account_id, bool):
            require_own(viewer.accounts.get(account_id, (None, False))[0])

    if resource == "accounts":
        if current is not None:
            require_own(current["owner_member_id"])
        if method != "DELETE":
            require_own(data.get("owner_member_id", current["owner_member_id"] if current is not None else None))
            # Türü "ortak" olan yeni hesap, işaret gönderilmese de kasa sayılır.
            kasa = data.get("is_kasa", bool(current["is_kasa"]) if current is not None else data.get("kind") == "ortak")
            if (kasa and not (current is not None and current["is_kasa"])) or data.get("saving_category_id") is not None:
                raise ApiError(403, NOT_ALLOWED)
    if resource == "assets":
        if current is not None:
            require_own(viewer.assets.get(current["id"]))
        if method != "DELETE":
            def chosen(key: str):
                return data.get(key, current[key] if current is not None else None)
            account_id = chosen("account_id")
            require_own_account(account_id)
            owner = chosen("owner_member_id")
            if not owner and isinstance(account_id, int):
                owner = viewer.accounts.get(account_id, (None, False))[0]
            require_own(owner)
    if resource == "trades":
        for asset_id in (current["asset_id"] if current is not None else None, data.get("asset_id")):
            if asset_id is not None:
                require_own(viewer.assets.get(asset_id))
    if resource == "goals":
        if current is not None:
            require_own(current["member_id"])
        if method != "DELETE":
            require_own(data.get("member_id", current["member_id"] if current is not None else None))
            require_own_account(data.get("account_id", current["account_id"] if current is not None else None))
    if resource == "goal_entries":
        for goal_id in (current["goal_id"] if current is not None else None, data.get("goal_id")):
            row = connection.execute("SELECT member_id FROM goals WHERE id = ?", (goal_id,)).fetchone()
            if row is not None:
                require_own(row["member_id"])


def own_kasa(viewer: Viewer, months: list[dict]) -> list[dict]:
    """Kasayı görmeyen üyeye kasa dökümünden yalnız kendi verdiği, geri aldığı ve cebinden ödediği döner
    ("Benim Sayfam" hesabı doğru kalsın diye)."""
    own, shown = str(viewer.id), []
    for entry in months:
        mine = {key: {own: entry[key][own]} if own in entry[key] else {} for key in ("contributions", "withdrawals", "family_paid")}
        if any(mine.values()):
            shown.append({**entry, **mine, "spent_minor": 0, "card_paid_minor": 0, "moved_minor": 0, "categories": {},
                          "saved": {}, "from_savings_minor": 0, "balance_minor": None})
    return shown


def own_categories(connection: sqlite3.Connection, viewer: Viewer) -> set[int]:
    """Üyenin kendi kayıtlarında geçen kategoriler; eski kaydını açtığında adı seçili kalmalıdır."""
    return {row[0] for row in connection.execute(
        "SELECT category_id FROM transactions WHERE member_id = :id UNION SELECT category_id FROM recurring WHERE member_id = :id", {"id": viewer.id})}


def filter_settings(viewer: Viewer, result: dict, own: set[int]) -> None:
    """Ayar yanıtından başkasına ait, paylaşılmayan bilgileri çıkarır. `own`: üyenin kendi kayıtlarındaki kategoriler."""
    hidden = viewer.hidden_accounts()
    for account in result["accounts"]:
        if account["id"] in hidden:
            account.update(name=hidden[account["id"]], kind=None, name_hidden=True, created_on=None)
        if not viewer.sees_account(account["id"]):
            account.update(private=True, balance_minor=None, track_balance=False, opening_balance_minor=0, opening_date=None,
                           credit_limit_minor=None, statement_day=None, payment_day=None, used=True)
            account.pop("card", None)
            account.pop("interest", None)
            account.pop("interest_auto", None)
            for field in ("native_balance_minor","valuation_rate_date","valuation_missing","valuation_problem","currency","foreign_transfer_history","fx_transfer_eligible"):
                account.pop(field,None)
    result["assets"] = [row for row in result["assets"] if viewer.sees_asset(row["id"])]
    result["trades"] = [row for row in result["trades"] if viewer.sees_asset(row["asset_id"])]
    for trade in result["trades"]:
        # Kasayı görmeyen üye, parasının oraya gittiğini zaten kendi transferinde görür; başkasının hesabı açıklanmaz.
        if trade["moved_to_account_id"] is not None and not viewer.owns(viewer.assets.get(trade["asset_id"])):
            trade["moved_to_account_id"] = None
    result["goals"] = [row for row in result["goals"] if viewer.sees_goal(row["member_id"])
                       and (row["account_id"] is None or viewer.sees_account(row["account_id"]))]
    if not (viewer.sees_kasa and viewer.sees_investments):
        result["investment_flow"] = []
    goals = {row["id"] for row in result["goals"]}
    result["goal_entries"] = [row for row in result["goal_entries"] if row["goal_id"] in goals]
    result["recurring"] = [row for row in result["recurring"] if viewer.sees_movement(row)]
    if not viewer.sees_budget:
        for entry in result["kasa"]:
            entry["family_paid"] = {key: value for key, value in entry["family_paid"].items() if key == str(viewer.id)}
    if not viewer.sees_kasa:
        result["kasa"], result["savings"] = own_kasa(viewer, result["kasa"]), {}
        result["kasa_expectations"] = [row for row in result["kasa_expectations"] if row["member_id"] == viewer.id]
        for member in result["members"]:
            if member["id"] != viewer.id:
                member["kasa_expected_minor"] = member["kasa_expected_from"] = None
    if not viewer.sees_budget:
        # Sınırlı üye gelir, maaş, oran ve aile kategorilerini görmez; yalnız kendi harcama sınırını tutar olarak görür.
        for member in result["members"]:
            member.update(monthly_income_minor=0, income_hidden=True)
        result["member_incomes"] = []
        if not viewer.sees_kasa:
            result["categories"] = [row for row in result["categories"] if not row["is_family"] or row["behavior"] == "income" or row["id"] in own]
        for category in result["categories"]:
            category["rate_bp"] = 0
        result["limits"] = {month: {**shares, **result["fixed_limits"].get(month, {}).get(str(viewer.id), {})}
                            for month, shares in result["limits"].items()}
        result["fixed_limits"] = {}
        result["scenarios"], result["plan_rates"], result["year_rates"] = [], {}, {}
        # Kapanan yıl bilinmeli (kayıt eklenemez), tutarları değil.
        result["closings"] = [{**row, "income_minor": 0, "allocated_minor": 0, "spent_minor": 0, "leftover_minor": 0,
                               "transfer_minor": 0, "moved_minor": 0, "target_category_id": None} for row in result["closings"]]


def filter_prices(connection: sqlite3.Connection, viewer: Viewer | None, result: dict) -> dict:
    """Fiyat alımı bütün varlıkları kapsar; üyeye yalnız görebildiği varlıkların adı döner."""
    if viewer is None or viewer.sees_all:
        return result
    names = {row["name"] for row in connection.execute("SELECT id, name FROM assets") if viewer.sees_asset(row["id"])}
    shown = dict(result)
    for key in ("updated", "failed"):
        if key in shown:
            shown[key] = [item for item in shown[key] if item["name"] in names]
    if "kept_manual" in shown:
        shown["kept_manual"] = [name for name in shown["kept_manual"] if name in names]
    failed = shown.get("failed") or []
    shown["last_error"] = (f"{len(failed)} varlığın fiyatı alınamadı: " + ", ".join(item["name"] for item in failed)) if failed else None
    return shown


def mask_accounts(row: dict, hidden: dict[int, str]) -> dict:
    """Satır görülebilse de (aile harcaması) paylaşmayan üyenin hesabı adıyla anılmaz."""
    for key in ("account", "target_account"):
        if row[f"{key}_id"] in hidden:
            row[f"{key}_name"] = hidden[row[f"{key}_id"]]
    return row


def hidden_totals(viewer: Viewer, rows: list[dict]) -> tuple[list[dict], list[dict], dict[str, int]]:
    """(görünen satırlar, gizli harcamaların ay-üye-kategori toplamları, gizli harcamaların günlük toplamı).

    Toplam satırları `private` işaretlidir; bütçe ve kategori hesapları doğru kalsın diye bütçeyi gören
    üyeye verilir ama tek tek işlem, açıklama ve hesap içermez. Bütçeyi görmeyene toplam da verilmez."""
    shown: list[dict] = []
    hidden = viewer.hidden_accounts()
    groups: dict[tuple, dict] = {}
    daily: dict[str, int] = {}
    for row in rows:
        if viewer.sees_movement(row):
            shown.append(mask_accounts(row, hidden))
            continue
        if row["transaction_type"] != "expense" or not viewer.sees_budget:
            continue
        day = row["transaction_date"]
        daily[day] = daily.get(day, 0) + row["amount_minor"]
        key = (day[:7], row["member_id"], row["category_id"])
        group = groups.get(key)
        if group is None:
            group = groups[key] = {
                "id": -(len(groups) + 1), "private": True, "title": "Ayrıntısı gizli harcamalar",
                "category": row["category"], "category_id": row["category_id"],
                "member_name": row["member_name"], "member_id": row["member_id"],
                "account_name": None, "account_id": None, "target_account_name": None, "target_account_id": None,
                "transaction_date": f"{day[:7]}-01", "amount_minor": 0, "transaction_type": "expense", "is_family": 0,
                "recurring_id": None, "split_group": None, "refund_of": None,
                "installment_group": None, "installment_no": None, "installment_count": None,
            }
        group["amount_minor"] += row["amount_minor"]
    return shown, [group for group in groups.values() if group["amount_minor"]], daily


def spread_evenly(daily: dict[str, int], today: str) -> dict[str, int]:
    """Gizli harcamaların günleri açıklanmaz: ayın geçen kısmındaki toplam o günlere eşit dağıtılır (grafik için).
    Günü henüz gelmemiş tutar ayın son gününe yazılır."""
    months: dict[str, list[int]] = {}
    for day, amount in daily.items():
        months.setdefault(day[:7], [0, 0])[1 if day > today else 0] += amount
    spread: dict[str, int] = {}
    for month, (past, later) in months.items():
        year, number = int(month[:4]), int(month[5:])
        last = calendar.monthrange(year, number)[1]
        upto = int(today[8:]) if month == today[:7] else last
        if past:
            each, rest = divmod(past, upto)
            for number_of_day in range(1, upto + 1):
                amount = each + (1 if number_of_day <= rest else 0)
                if amount:
                    spread[f"{month}-{number_of_day:02d}"] = amount
        if later:
            day = f"{month}-{last:02d}"
            spread[day] = spread.get(day, 0) + later
    return spread
