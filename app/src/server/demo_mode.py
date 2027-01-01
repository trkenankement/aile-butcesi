"""Uygulama içindeki demo: örnek aile ayrı bir veritabanında açılır, ailenin kendi kayıtlarına dokunulmaz."""

from __future__ import annotations

import sqlite3
import threading

import access
import db
import seed_demo_data
from access import ApiError

_switching = threading.Lock()
BLOCKED = "Demo verisi açıkken yedek, dışa aktarma ve geri yükleme kapalıdır; önce demo verisini silin"


def secret_of(connection: sqlite3.Connection, viewer: access.Viewer | None) -> str:
    """Demoyu açan yöneticinin şifre özeti: örnek üyelerin hepsine bu şifreyle girilir, bilinen bir şifre kalmaz."""
    if viewer is None or not viewer.is_admin:
        raise ApiError(403, "Demo verisini yalnız yönetici açıp silebilir")
    if viewer.account:
        return access.admin_account(connection)["password_hash"]
    stored = connection.execute("SELECT pin_hash FROM members WHERE id = ?", (viewer.id,)).fetchone()[0]
    if stored is None:
        raise ApiError(403, access.ADMIN_NEEDS_PIN)
    return stored


def open_demo(secret_hash: str) -> int:
    """Örnek aileyi kurup ona geçer; demoda açılacak üyenin kimliğini döner."""
    with _switching:
        if db.demo_active():
            raise ApiError(409, "Demo verisi zaten açık")
        folder = db.demo_folder()
        folder.mkdir(parents=True, exist_ok=True)
        remove_files()
        with db.using(db.demo_path()):
            seed_demo_data.seed_family_demo()
            with db.database() as connection:
                connection.execute("UPDATE members SET pin_hash = ?, has_password = 1", (secret_hash,))
                connection.execute("UPDATE join_requests SET pin_hash = ?", (secret_hash,))
                member_id = access.admin_members(connection)[0]["id"]
                db.renew_records_id(connection)
        db.demo_marker().touch()
        access.SESSIONS.clear()
        return member_id


def close_demo() -> None:
    """Demo verisini siler ve ailenin kendi kayıtlarına döner."""
    with _switching:
        db.demo_marker().unlink(missing_ok=True)
        access.SESSIONS.clear()
        remove_files()


def remove_files() -> None:
    for path in db.demo_folder().glob("demo.sqlite3*"):
        try:
            path.unlink()
        except PermissionError:  # Windows'ta süren bir istek dosyayı tutabilir; sonraki açılışta silinir.
            pass
