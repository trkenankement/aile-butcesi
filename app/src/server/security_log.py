"""Yöneticinin gördüğü güvenlik kaydı: girişle, yetkiyle ve verinin tamamıyla ilgili işler.

Tutar, açıklama, şifre, PIN ve kod yazılmaz; kim, ne zaman, hangi cihazdan yaptığı yazılır. Kayıt dışa aktarılmaz ve
indirilen yedekte bulunmaz."""

from __future__ import annotations

import sqlite3
import sys
import threading
from collections import deque
from datetime import datetime, timedelta, timezone

import access
import db
import recovery
import vault

KINDS = {
    "new_device", "lockout", "first_login", "admin_created", "secret_changed", "secret_reset", "code_given", "admin_reset",
    "second_factor_on", "second_factor_off", "second_factor_reset", "backup_codes_renewed", "backup_code_used",
    "member_added", "member_off", "member_on", "member_deleted", "admin_role_given", "admin_role_taken", "role_changed", "role_rights",
    "exported", "backup_taken", "backup_downloaded", "backup_deleted", "restored", "encryption_on", "encryption_off", "auto_open_on", "auto_open_off",
    "recovery_key_renewed", "recovery_key_used", "interest_auto_on", "interest_auto_off", "interest_auto_post"}
# Dışarıdan çok sayıda yanlış deneme yapılsa da öteki satırlar silinmesin diye beklemeler ayrı sayılır.
KEEP, KEEP_LOCKOUTS = 500, 200
SHOWN = 200
ALERT_HOURS = 24

_lock = threading.Lock()
_queue: deque[tuple] = deque(maxlen=100)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _name(connection: sqlite3.Connection, who: int | str | None) -> str:
    """Ad, silinen ya da adı değişen üyede de anlaşılsın diye metin olarak yazılır."""
    if isinstance(who, str) or who is None:
        return who or ""
    row = access.admin_account(connection) if who == access.ADMIN_ID else \
        connection.execute("SELECT name FROM members WHERE id = ?", (who,)).fetchone()
    return row["name"] if row is not None else ""


def _insert(connection: sqlite3.Connection, moment: str, kind: str, member, actor, device: str, detail: str) -> None:
    if kind not in KINDS:
        raise ValueError(kind)
    connection.execute("INSERT INTO security_events (happened_at, kind, member, actor, device, detail) VALUES (?, ?, ?, ?, ?, ?)",
                       (moment, kind, _name(connection, member), _name(connection, actor), device, detail))
    for condition, keep in (("kind = 'lockout'", KEEP_LOCKOUTS), ("kind <> 'lockout'", KEEP)):
        connection.execute(f"DELETE FROM security_events WHERE {condition} AND id NOT IN"
                           f" (SELECT id FROM security_events WHERE {condition} ORDER BY id DESC LIMIT ?)", (keep,))


def add(connection: sqlite3.Connection, kind: str, member: int | str | None = None, actor: int | str | None = None, detail: str = "") -> None:
    """Olayı, onu doğuran değişiklikle aynı işlemde yazar: değişiklik geri alınırsa kaydı da kalmaz.
    `actor` verilmezse üye işi kendisi yapmıştır."""
    _insert(connection, _now(), kind, member, actor if actor != member else None, getattr(access.client, "label", ""), detail)


def later(kind: str, member: int | str | None = None, actor: int | str | None = None, detail: str = "") -> None:
    """Olayı, yanıt gönderilmeden hemen önce yazar. Yanlış denemeler geri alınacak bir işlemin içinde olur; veritabanı
    kilitli ya da kapalı da olabilir."""
    with _lock:
        _queue.append((_now(), kind, member, actor if actor != member else None, getattr(access.client, "label", ""), detail))


def flush() -> None:
    """Bekleyen olayları yazar; yazılamazsa sonraki isteğe kalır. İsteği hiçbir durumda düşürmez. Bu iş parçacığında
    açık bir veritabanı işlemi varken yazmaz: kendi kilidini beklerdi."""
    if not _queue or db.is_open_here() or recovery.problem is not None or vault.locked():
        return
    with _lock:
        waiting = list(_queue)
        _queue.clear()
    try:
        with db.database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            for event in waiting:
                _insert(connection, *event)
    except (OSError, access.ApiError, *vault.AnyError) as error:
        print(f"Güvenlik kaydı yazılamadı: {type(error).__name__}", file=sys.stderr)
        with _lock:
            _queue.extendleft(reversed(waiting))


def on_lockout(member_id: int, seconds: int) -> None:
    """Sayaç kimliği üyenin girişi, iki adımlı kodu ya da şifreli kayıtların kilidi olabilir."""
    second = member_id <= access.second_step_id(0)
    later("lockout", access.second_step_id(member_id) if second else member_id, None,
          f"{'code' if second else 'lock' if member_id < 0 else ''}:{seconds // 60}")


def member_changed(connection: sqlite3.Connection, viewer: access.Viewer | None, before: sqlite3.Row | None, member_id: int) -> None:
    """Üye kaydındaki yetki, etkinlik ve giriş değişiklikleri; ad, gelir ve pay değişikliği güvenlik kaydına girmez."""
    after = connection.execute("SELECT * FROM members WHERE id = ?", (member_id,)).fetchone()
    actor = viewer.id if viewer is not None else None
    if after is None:
        add(connection, "member_deleted", before["name"], actor)
        return
    if before is None:
        add(connection, "member_added", member_id, actor)
    elif before["active"] != after["active"]:
        add(connection, "member_on" if after["active"] else "member_off", member_id, actor)
    old_role, admin_role = before["role_id"] if before is not None else access.DEFAULT_ROLE_ID, access.admin_role_id(connection)
    if old_role != after["role_id"]:
        role = connection.execute("SELECT name FROM roles WHERE id = ?", (after["role_id"],)).fetchone()
        add(connection, "admin_role_given" if after["role_id"] == admin_role else "admin_role_taken" if old_role == admin_role else "role_changed",
            member_id, actor, role["name"] if role is not None else "")
    if before is not None and before["pin_hash"] != after["pin_hash"]:
        add(connection, "secret_reset", member_id, actor)


def role_changed(connection: sqlite3.Connection, viewer: access.Viewer | None, before: sqlite3.Row | None, role_id: int) -> None:
    """Rolün yetkileri değişince o roldeki bütün üyelerin yetkisi değişir; yalnız ad değişikliği kayda girmez."""
    after = connection.execute("SELECT * FROM roles WHERE id = ?", (role_id,)).fetchone()
    if before is None or after is None or all(before[key] == after[key] for key in access.ROLE_PERMISSIONS):
        return
    add(connection, "role_rights", None, viewer.id if viewer is not None else None, after["name"])


def events(connection: sqlite3.Connection) -> list[dict[str, object]]:
    return [dict(row) for row in connection.execute(
        "SELECT happened_at, kind, member, actor, device, detail FROM security_events ORDER BY id DESC LIMIT ?", (SHOWN,))]


def last_lockout(connection: sqlite3.Connection) -> dict[str, object] | None:
    """Son bir gündeki yanlış giriş denemeleri; yönetici Genel Bakış'ta görür."""
    since = (datetime.now(timezone.utc) - timedelta(hours=ALERT_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    row = connection.execute("SELECT happened_at, member FROM security_events WHERE kind = 'lockout' AND happened_at >= ?"
                             " ORDER BY id DESC LIMIT 1", (since,)).fetchone()
    return dict(row) if row is not None else None


def keep(connection: sqlite3.Connection, work: sqlite3.Connection) -> None:
    """Geri yüklemede bu cihazın güvenlik kaydı sürer; yedekten gelen satırlar onun yerine geçmez."""
    work.execute("DELETE FROM security_events")
    work.executemany("INSERT INTO security_events (happened_at, kind, member, actor, device, detail) VALUES (?, ?, ?, ?, ?, ?)",
                     [tuple(row) for row in connection.execute("SELECT happened_at, kind, member, actor, device, detail FROM security_events ORDER BY id")])


access.on_lockout = on_lockout
