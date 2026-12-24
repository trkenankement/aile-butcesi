"""Giriş, yetki ve görünürlük kuralları. HTTP'den bağımsızdır; server.py kullanır.

Hesaplar:
- Yönetici hesabı aileden bağımsızdır (üye listesinde yoktur), şifreyle girer ve bütün kayıtları görür.
- Her üye kendi adı ve PIN'iyle girer. `can_manage` olan üye aile ayarlarını da değiştirebilir.
- Yönetici hesabı kurulmamış eski kurulumda en küçük kimlikli etkin üye yönetici sayılır ve PIN isteğe bağlıdır.

Üyelerin ne gördüğü:
- Aile harcaması, gelirler, aile kasasından geçen her şey ve birikim kutularına transferler herkese açıktır.
- Her üye tek bir seçim yapar: paylaşıyorum ya da paylaşmıyorum.
  Paylaşmayanın kişisel harcama satırları, hesapları, kartları, yatırımları ve hedefleri görünmez;
  yalnız ay içinde kategori başına ne kadar harcadığı görünür.
Veritabanı dosyasına erişebilen biri her şeyi okuyabilir; bu kurallar uygulama ekranı içindir."""
from __future__ import annotations

import calendar
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time

# Yönetici hesabının oturum kimliği; üye kimlikleri 1'den başlar.
ADMIN_ID = 0
PIN_PATTERN = re.compile(r"[0-9]{4,8}")
PASSWORD_MIN, PASSWORD_MAX = 6, 64
PIN_ITERATIONS = 210_000
MAX_PIN_FAILURES = 5
# Her 5 yanlış denemede bekleme uzar: 1 dakika, 5 dakika, 15 dakika, sonra hep 1 saat.
LOCKOUT_SECONDS = (60, 300, 900, 3600)
DENIED = "Bu kayıt başka bir üyeye ait; yalnız sahibi değiştirebilir"
ADMIN_NEEDS_PIN = "Bunun için yönetici olarak önce kendi PIN'inizi belirleyin (Benim Sayfam)"
NOT_ALLOWED = "Aile ayarlarını değiştirme yetkiniz yok; yöneticiden isteyin"
NOT_OWN_RECORD = "Yalnız kendi adınıza yazılmış kayıtları değiştirebilirsiniz; ortak hesapta yalnız harcamalarınızı"
OWN_MONEY_ONLY = "Yalnız kendi adınıza kayıt girebilirsiniz; ortak hesaba yalnız harcama yazılır, oradan para aktarılamaz"
SELF_ACTIVE = "Kendinizi pasifleştiremezsiniz; yöneticiden isteyin"


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _hash(secret: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha512", secret.encode("utf-8"), salt, PIN_ITERATIONS)
    return f"pbkdf2-sha512${PIN_ITERATIONS}${salt.hex()}${digest.hex()}"


def hash_pin(pin: object) -> str:
    if not isinstance(pin, str) or not PIN_PATTERN.fullmatch(pin):
        raise ApiError(400, "PIN 4-8 rakam olmalıdır")
    return _hash(pin)


def hash_password(password: object) -> str:
    if not isinstance(password, str) or not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise ApiError(400, f"Şifre {PASSWORD_MIN}-{PASSWORD_MAX} karakter olmalıdır")
    return _hash(password)


def secret_matches(secret: object, stored: str) -> bool:
    if not isinstance(secret, str) or not 1 <= len(secret) <= PASSWORD_MAX:
        return False
    try:
        _, iterations, salt, digest = stored.split("$")
        actual = hashlib.pbkdf2_hmac("sha512", secret.encode("utf-8"), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(actual.hex(), digest)
    except ValueError:
        return False


class SessionStore:
    """Oturumlar bellekte tutulur; sunucu yeniden başlayınca herkes yeniden girer."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tokens: dict[str, int] = {}
        self._failures: dict[int, tuple[int, float]] = {}

    def create(self, member_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._tokens[token] = member_id
        return token

    def member_for(self, token: str | None) -> int | None:
        with self._lock:
            return self._tokens.get(token) if token else None

    def drop(self, token: str | None) -> None:
        with self._lock:
            self._tokens.pop(token or "", None)

    def drop_member(self, member_id: int, keep: str | None = None) -> None:
        with self._lock:
            for token in [t for t, m in self._tokens.items() if m == member_id and t != keep]:
                del self._tokens[token]

    def clear(self) -> None:
        with self._lock:
            self._tokens.clear()
            self._failures.clear()

    def require_pin(self, member_id: int, pin: object, stored: str, wrong: str = "PIN yanlış") -> None:
        """Yanlış PIN ya da şifre denemeleri sayılır; her 5 yanlışta bekleme süresi uzar. Doğru giriş sayacı sıfırlar."""
        with self._lock:
            count, until = self._failures.get(member_id, (0, 0.0))
            remaining = until - time.monotonic()
        if remaining > 0:
            minutes = int(remaining // 60) + (remaining % 60 > 0)
            raise ApiError(429, f"Çok fazla yanlış deneme. {minutes} dakika sonra yeniden deneyin.")
        if secret_matches(pin, stored):
            with self._lock:
                self._failures.pop(member_id, None)
            return
        with self._lock:
            count = self._failures.get(member_id, (0, 0.0))[0] + 1
            wait = 0
            if count % MAX_PIN_FAILURES == 0:
                wait = LOCKOUT_SECONDS[min(count // MAX_PIN_FAILURES, len(LOCKOUT_SECONDS)) - 1]
            self._failures[member_id] = (count, time.monotonic() + wait if wait else 0.0)
        raise ApiError(401, wrong)


SESSIONS = SessionStore()


def admin_account(connection: sqlite3.Connection) -> sqlite3.Row | None:
    return connection.execute("SELECT name, password_hash FROM admin_account WHERE id = 1").fetchone()


def first_member_id(connection: sqlite3.Connection) -> int | None:
    """Yönetici hesabı olmayan kurulumda yönetici sayılan üye; dağıtım kayıtlarının varsayılan üyesi."""
    return connection.execute("SELECT MIN(id) FROM members WHERE active = 1").fetchone()[0]


def is_locked(connection: sqlite3.Connection) -> bool:
    """Yönetici hesabı varsa ya da bir üye PIN belirlediyse oturum açmadan veriye erişilemez."""
    return admin_account(connection) is not None or connection.execute(
        "SELECT 1 FROM members WHERE active = 1 AND pin_hash IS NOT NULL LIMIT 1").fetchone() is not None


def has_pin(connection: sqlite3.Connection, member_id: int) -> bool:
    return connection.execute("SELECT 1 FROM members WHERE id = ? AND pin_hash IS NOT NULL", (member_id,)).fetchone() is not None


class Viewer:
    """Oturumdaki üyenin gözünden görünürlük."""

    def __init__(self, connection: sqlite3.Connection, member_id: int) -> None:
        self.id = member_id
        # Yönetici hesabı bütün kayıtları görür ve değiştirir.
        self.sees_all = member_id == ADMIN_ID
        self.is_admin = self.sees_all or (admin_account(connection) is None and member_id == first_member_id(connection))
        allowed = connection.execute("SELECT can_manage FROM members WHERE id = ?", (member_id,)).fetchone()
        self.can_manage = self.is_admin or bool(allowed and allowed["can_manage"])
        self.sharing = {row["id"] for row in connection.execute("SELECT id FROM members WHERE sharing = 1")}
        self.accounts = {row["id"]: (row["owner_member_id"], bool(row["is_kasa"]))
                         for row in connection.execute("SELECT id, owner_member_id, is_kasa FROM accounts")}
        self.boxes = {row["id"] for row in connection.execute("SELECT id FROM accounts WHERE saving_category_id IS NOT NULL")}
        self.assets = {row["id"]: row["owner_member_id"] or self.accounts.get(row["account_id"], (None, False))[0]
                       for row in connection.execute("SELECT id, owner_member_id, account_id FROM assets")}

    def owns(self, owner: object) -> bool:
        return self.sees_all or owner is None or owner == self.id

    def is_open(self, owner: int | None) -> bool:
        """Sahibinin kayıtları bu kişiye açık mı: kendisininki, ailenin olanlar ya da paylaşan üyenin kayıtları."""
        return self.owns(owner) or owner in self.sharing

    def sees_account(self, account_id: int | None) -> bool:
        owner, kasa = self.accounts.get(account_id, (None, False))
        return kasa or self.is_open(owner)

    def controls_account(self, account_id: object) -> bool:
        """Bu hesaptan kayıt girebilir mi: kendi hesabı, sahipsiz hesap ya da aile kasası."""
        owner, kasa = self.accounts.get(account_id, (None, False))
        return kasa or self.owns(owner)

    def sees_asset(self, asset_id: int) -> bool:
        return self.is_open(self.assets.get(asset_id))

    def sees_movement(self, row) -> bool:
        """İşlem ya da tekrar kuralının satır ayrıntısı görülebilir mi."""
        if self.sees_all:
            return True
        source_owner, source_kasa = self.accounts.get(row["account_id"], (None, False))
        target_owner, target_kasa = self.accounts.get(row["target_account_id"], (None, False))
        if self.id in (row["member_id"], source_owner, target_owner):
            return True
        if row["is_family"] or row["transaction_type"] == "income" or source_kasa or target_kasa:
            return True
        if row["transaction_type"] == "transfer" and (row["account_id"] in self.boxes or row["target_account_id"] in self.boxes):
            return True
        return self.is_open(source_owner or row["member_id"])


def check_write(connection: sqlite3.Connection, viewer: Viewer | None, method: str, resource: str,
                current: sqlite3.Row | None, payload: object) -> None:
    """Başkasına ait kayıt ya da hesap üzerinde değişiklik engellenir."""
    if viewer is None or viewer.sees_all:
        return
    data = payload if isinstance(payload, dict) else {}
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
            if claims or opens:
                rows = connection.execute("SELECT * FROM transactions WHERE account_id = ? AND transaction_type = 'expense'",
                                          (current["id"],))
                if not all(viewer.sees_movement(row) for row in rows):
                    raise ApiError(403, "Bu hesapta başka üyelerin paylaşmadığı harcamaları var; sahibi ya da kasa işareti değiştirilemez")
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
        if not viewer.is_admin and "can_manage" in data:
            raise ApiError(403, "Yetkileri yalnız yönetici değiştirebilir")
        if not viewer.is_admin and data.get("active", True) is not True:
            raise ApiError(403, SELF_ACTIVE)


def check_price_write(viewer: Viewer | None, asset_id: object) -> None:
    """Elle fiyat: kişiye ait varlıkta yalnız sahibi, aile varlığında aile ayarlarını değiştirebilen üye."""
    if viewer is None or viewer.sees_all or isinstance(asset_id, bool) or not isinstance(asset_id, int):
        return
    owner = viewer.assets.get(asset_id)
    if owner is not None and owner != viewer.id:
        raise ApiError(403, DENIED)
    if owner is None and not viewer.can_manage:
        raise ApiError(403, NOT_ALLOWED)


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
        if changed or data.get("income_from") is not None or data.get("remove_income_from") is not None:
            raise ApiError(403, NOT_ALLOWED)

    def require_own_account(account_id: object) -> None:
        if isinstance(account_id, int) and not isinstance(account_id, bool):
            require_own(viewer.accounts.get(account_id, (None, False))[0])

    if resource == "accounts":
        if current is not None:
            require_own(current["owner_member_id"])
        if method != "DELETE":
            require_own(data.get("owner_member_id", current["owner_member_id"] if current is not None else None))
            if data.get("is_kasa") is True or data.get("saving_category_id") is not None:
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


def filter_settings(viewer: Viewer, result: dict) -> None:
    """Ayar yanıtından başkasına ait, paylaşılmayan bilgileri çıkarır."""
    for account in result["accounts"]:
        if not viewer.sees_account(account["id"]):
            account.update(private=True, balance_minor=None, track_balance=False, opening_balance_minor=0, opening_date=None,
                           credit_limit_minor=None, statement_day=None, payment_day=None, used=True)
            account.pop("card", None)
    result["assets"] = [row for row in result["assets"] if viewer.sees_asset(row["id"])]
    result["trades"] = [row for row in result["trades"] if viewer.sees_asset(row["asset_id"])]
    result["goals"] = [row for row in result["goals"] if viewer.is_open(row["member_id"])]
    goals = {row["id"] for row in result["goals"]}
    result["goal_entries"] = [row for row in result["goal_entries"] if row["goal_id"] in goals]
    result["recurring"] = [row for row in result["recurring"] if viewer.sees_movement(row)]


def hidden_totals(viewer: Viewer, rows: list[dict]) -> tuple[list[dict], list[dict], dict[str, int]]:
    """(görünen satırlar, gizli harcamaların ay-üye-kategori toplamları, gizli harcamaların günlük toplamı).

    Toplam satırları `private` işaretlidir; bütçe ve kategori hesapları doğru kalsın diye istemciye
    verilir ama tek tek işlem, açıklama ve hesap içermez."""
    shown: list[dict] = []
    groups: dict[tuple, dict] = {}
    daily: dict[str, int] = {}
    for row in rows:
        if viewer.sees_movement(row):
            shown.append(row)
            continue
        if row["transaction_type"] != "expense":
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
