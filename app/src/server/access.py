"""Giriş (isteğe bağlı PIN) ve görünürlük kuralları. HTTP'den bağımsızdır; server.py kullanır.

Kimin ne gördüğü:
- Aile harcaması, gelirler, aile kasasından geçen her şey ve birikim kutularına transferler herkese açıktır.
- Kişisel harcamanın satırını yalnız sahibi görür; kategori toplamı herkese açıktır.
  Sahibi isterse bütün satırlarını ya da seçtiği kategorileri açar.
- Kişisel hesap, kart, yatırım ve hedefler, sahibi paylaşmadıkça görünmez.
Yöneticinin (en küçük kimlikli etkin üye) başkasının kayıtlarında ek bir görme hakkı yoktur.
Veritabanı dosyasına erişebilen biri her şeyi okuyabilir; bu kurallar uygulama ekranı içindir."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time

PIN_PATTERN = re.compile(r"[0-9]{4,8}")
PIN_ITERATIONS = 210_000
MAX_PIN_FAILURES = 5
LOCKOUT_SECONDS = 60
DENIED = "Bu kayıt başka bir üyeye ait; yalnız sahibi değiştirebilir"
ADMIN_NEEDS_PIN = "Bunun için yönetici olarak önce kendi PIN'inizi belirleyin (Benim Sayfam)"


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def hash_pin(pin: object) -> str:
    if not isinstance(pin, str) or not PIN_PATTERN.fullmatch(pin):
        raise ApiError(400, "PIN 4-8 rakam olmalıdır")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha512", pin.encode("ascii"), salt, PIN_ITERATIONS)
    return f"pbkdf2-sha512${PIN_ITERATIONS}${salt.hex()}${digest.hex()}"


def pin_matches(pin: object, stored: str) -> bool:
    if not isinstance(pin, str) or not PIN_PATTERN.fullmatch(pin):
        return False
    try:
        _, iterations, salt, digest = stored.split("$")
        actual = hashlib.pbkdf2_hmac("sha512", pin.encode("ascii"), bytes.fromhex(salt), int(iterations))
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

    def require_pin(self, member_id: int, pin: object, stored: str) -> None:
        """Yanlış PIN denemeleri sayılır; üst üste 5 yanlıştan sonra bir dakika beklenir."""
        with self._lock:
            count, until = self._failures.get(member_id, (0, 0.0))
            if count >= MAX_PIN_FAILURES and time.monotonic() < until:
                raise ApiError(429, "Çok fazla yanlış deneme. Bir dakika sonra yeniden deneyin.")
        if pin_matches(pin, stored):
            with self._lock:
                self._failures.pop(member_id, None)
            return
        with self._lock:
            count = count + 1 if count < MAX_PIN_FAILURES else 1
            self._failures[member_id] = (count, time.monotonic() + LOCKOUT_SECONDS)
        raise ApiError(401, "PIN yanlış")


SESSIONS = SessionStore()


def admin_id(connection: sqlite3.Connection) -> int | None:
    return connection.execute("SELECT MIN(id) FROM members WHERE active = 1").fetchone()[0]


def is_locked(connection: sqlite3.Connection) -> bool:
    """Bir üye PIN belirlediyse oturum açmadan veriye erişilemez."""
    return connection.execute("SELECT 1 FROM members WHERE active = 1 AND pin_hash IS NOT NULL LIMIT 1").fetchone() is not None


def has_pin(connection: sqlite3.Connection, member_id: int) -> bool:
    return connection.execute("SELECT 1 FROM members WHERE id = ? AND pin_hash IS NOT NULL", (member_id,)).fetchone() is not None


class Viewer:
    """Oturumdaki üyenin gözünden görünürlük."""

    def __init__(self, connection: sqlite3.Connection, member_id: int) -> None:
        self.id = member_id
        self.is_admin = member_id == admin_id(connection)
        shared: dict[int, set[int]] = {}
        for row in connection.execute("SELECT member_id, category_id FROM member_shares"):
            shared.setdefault(row["member_id"], set()).add(row["category_id"])
        self.shares = {row["id"]: (row["share_details"], bool(row["share_wealth"]), shared.get(row["id"], set()))
                       for row in connection.execute("SELECT id, share_details, share_wealth FROM members")}
        self.accounts = {row["id"]: (row["owner_member_id"], bool(row["is_kasa"]))
                         for row in connection.execute("SELECT id, owner_member_id, is_kasa FROM accounts")}
        self.boxes = {row["id"] for row in connection.execute("SELECT id FROM accounts WHERE saving_category_id IS NOT NULL")}
        self.assets = {row["id"]: row["owner_member_id"] or self.accounts.get(row["account_id"], (None, False))[0]
                       for row in connection.execute("SELECT id, owner_member_id, account_id FROM assets")}

    def owns(self, owner: object) -> bool:
        return owner is None or owner == self.id

    def shares_wealth(self, owner: int | None) -> bool:
        return self.owns(owner) or self.shares.get(owner, ("none", False, set()))[1]

    def sees_account(self, account_id: int | None) -> bool:
        owner, kasa = self.accounts.get(account_id, (None, False))
        return kasa or self.shares_wealth(owner)

    def controls_account(self, account_id: object) -> bool:
        """Bu hesaptan kayıt girebilir mi: kendi hesabı, sahipsiz hesap ya da aile kasası."""
        owner, kasa = self.accounts.get(account_id, (None, False))
        return kasa or self.owns(owner)

    def sees_asset(self, asset_id: int) -> bool:
        return self.shares_wealth(self.assets.get(asset_id))

    def sees_movement(self, row) -> bool:
        """İşlem ya da tekrar kuralının satır ayrıntısı görülebilir mi."""
        source_owner, source_kasa = self.accounts.get(row["account_id"], (None, False))
        target_owner, target_kasa = self.accounts.get(row["target_account_id"], (None, False))
        if self.id in (row["member_id"], source_owner, target_owner):
            return True
        if row["is_family"] or row["transaction_type"] == "income" or source_kasa or target_kasa:
            return True
        if row["transaction_type"] == "transfer" and (row["account_id"] in self.boxes or row["target_account_id"] in self.boxes):
            return True
        owner = source_owner or row["member_id"]
        if owner is None or owner == self.id:
            return True
        details, _, categories = self.shares.get(owner, ("none", False, set()))
        return details == "all" or (details == "categories" and row["category_id"] in categories)


def check_write(connection: sqlite3.Connection, viewer: Viewer | None, method: str, resource: str,
                current: sqlite3.Row | None, payload: object) -> None:
    """Başkasına ait kayıt ya da hesap üzerinde değişiklik engellenir."""
    if viewer is None:
        return
    data = payload if isinstance(payload, dict) else {}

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


def filter_settings(viewer: Viewer, result: dict) -> None:
    """Ayar yanıtından başkasına ait, paylaşılmayan bilgileri çıkarır."""
    for account in result["accounts"]:
        if not viewer.sees_account(account["id"]):
            account.update(private=True, balance_minor=None, track_balance=False, opening_balance_minor=0, opening_date=None,
                           credit_limit_minor=None, statement_day=None, payment_day=None, used=True)
            account.pop("card", None)
    result["assets"] = [row for row in result["assets"] if viewer.sees_asset(row["id"])]
    result["trades"] = [row for row in result["trades"] if viewer.sees_asset(row["asset_id"])]
    result["goals"] = [row for row in result["goals"] if viewer.shares_wealth(row["member_id"])]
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
