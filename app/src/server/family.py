"""Ayar yanıtı, oturum bilgisi, katılma isteği ve kişinin kendi ayarları."""

from __future__ import annotations

import os
import sqlite3
from datetime import date

import access
import clock
from access import ApiError
from balances import account_balance, card_summary, kasa_summary, savings_summary
from config import APP_VERSION, MAX_JOIN_REQUESTS
from fields import NAME_LIMIT, TRANSACTION_QUERY, clean_name, require_object, turkish_fold
from investments import to_try, trade_cash_minor
from records import goal_summary
from writes import RESOURCES, apply_write

def load_settings(connection: sqlite3.Connection, viewer: access.Viewer | None = None) -> dict[str, object]:
    result = {}
    today = clock.today().isoformat()
    for key, (table, _, usage_sql) in RESOURCES.items():
        order = {"categories": "sort_order, id", "recurring": "active DESC, next_date, id",
                 "investment_trades": "trade_date DESC, id DESC", "assets": "active DESC, name",
                 "scenarios": "id", "goals": "active DESC, target_date IS NULL, target_date, id",
                 "goal_entries": "entry_date DESC, id DESC"}.get(table, "id")
        rows = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY {order}")]
        for row in rows:
            if "active" in row:
                row["active"] = bool(row["active"])
            row["used"] = connection.execute(usage_sql, {"id": row["id"]}).fetchone()[0] > 0
            created = row.pop("created_at", None)
            if table == "members":
                row["has_pin"] = row.pop("pin_hash") is not None
                row["can_manage"] = bool(row["can_manage"])
                row["share_wealth"] = bool(row["share_wealth"])
                row["share_categories"] = [share[0] for share in connection.execute(
                    "SELECT category_id FROM member_shares WHERE member_id = ? ORDER BY category_id", (row["id"],))]
            if table == "categories":
                row["is_family"] = bool(row["is_family"])
            if table == "accounts":
                row["created_on"] = (created or "")[:10] or None
            if table == "recurring":
                row["due"] = bool(row["active"]) and row["next_date"] <= today
            if table == "scenarios":
                row["rules"] = {str(rule["category_id"]): rule["cut_bp"] for rule in connection.execute(
                    "SELECT category_id, cut_bp FROM scenario_rules WHERE scenario_id = ?", (row["id"],))}
            if table == "goals":
                row.update(goal_summary(connection, row, date.fromisoformat(today)))
            if table == "investment_trades":
                row["cash_try_minor"] = to_try(trade_cash_minor(row), row["fx_rate_micro"])
            if table == "accounts":
                row["balance_minor"] = account_balance(connection, row, today)
                row["track_balance"] = bool(row["track_balance"])
                row["is_kasa"] = bool(row["is_kasa"])
                if row["kind"] == "kredi_karti":
                    row["card"] = card_summary(connection, row, date.fromisoformat(today))
        result[key] = rows
    result["member_incomes"] = [dict(row) for row in connection.execute(
        "SELECT member_id, effective_month, monthly_income_minor FROM member_incomes ORDER BY member_id, effective_month")]
    # Bugün geçerli gelir her istekte geçmişten hesaplanır (zam ayı geldiğinde kendiliğinden güncellenir).
    this_month = today[:7]
    for member in result["members"]:
        valid = [row for row in result["member_incomes"] if row["member_id"] == member["id"] and row["effective_month"] <= this_month]
        if valid:
            member["monthly_income_minor"] = valid[-1]["monthly_income_minor"]
    result["kasa"] = kasa_summary(connection, today)
    result["savings"] = savings_summary(connection, today)
    result["closings"] = [dict(row) for row in connection.execute("SELECT * FROM year_closings ORDER BY year")]
    plan_rates: dict[str, dict[str, int]] = {}
    for row in connection.execute("SELECT year, category_id, rate_bp FROM plan_rates"):
        plan_rates.setdefault(str(row["year"]), {})[str(row["category_id"])] = row["rate_bp"]
    result["plan_rates"] = plan_rates
    year_rates: dict[str, dict[str, int]] = {}
    for row in connection.execute("SELECT year, category_id, rate_bp FROM year_rates"):
        year_rates.setdefault(str(row["year"]), {})[str(row["category_id"])] = row["rate_bp"]
    result["year_rates"] = year_rates
    household = connection.execute("SELECT name, owner_name, setup_completed, auto_fx FROM household WHERE id = 1").fetchone()
    result["household"] = {"name": household["name"], "owner_name": household["owner_name"],
                           "setup_completed": bool(household["setup_completed"]), "auto_fx": bool(household["auto_fx"])} if household else \
        {"name": "Bizim Aile", "owner_name": "", "setup_completed": True, "auto_fx": True}
    result["today"] = today
    result["app_version"] = APP_VERSION
    result["viewer_id"] = viewer.id if viewer else None
    result["is_admin"] = viewer.is_admin if viewer else True
    result["can_manage"] = viewer.can_manage if viewer else True
    account = access.admin_account(connection)
    result["admin"] = {"name": account["name"]} if account else None
    result["join_requests"] = [dict(row) for row in connection.execute(
        "SELECT id, name, created_at FROM join_requests ORDER BY id")] if viewer is not None and viewer.is_admin else []
    result["hidden_daily"] = []
    if viewer is not None:
        access.filter_settings(viewer, result)
        rows = [dict(row) for row in connection.execute(TRANSACTION_QUERY + " WHERE t.transaction_type = 'expense'")]
        daily = access.hidden_totals(viewer, rows)[2]
        result["hidden_daily"] = [{"date": day, "amount_minor": daily[day]} for day in sorted(daily)]
    return result


def may_create_admin(connection: sqlite3.Connection, viewer: access.Viewer | None) -> bool:
    """Yönetici hesabı bir kez kurulur. PIN kullanan eski kurulumda yalnız PIN'li ilk üye kurabilir;
    yoksa giriş ekranına gelen herkes yönetici olup başkasının kayıtlarını açabilirdi."""
    if access.admin_account(connection) is not None:
        return False
    if not access.is_locked(connection):
        return True
    return viewer is not None and viewer.is_admin and access.has_pin(connection, viewer.id)


def create_join_request(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    """Giriş ekranından "yeni kullanıcı": yönetici onaylayana kadar üye sayılmaz."""
    payload = require_object(payload)
    if access.admin_account(connection) is None:
        raise ApiError(409, "Önce yönetici hesabı kurulmalı")
    name = clean_name(payload.get("name"), "Ad")
    pin_hash = access.hash_pin(payload.get("pin"))
    taken = [row[0] for row in connection.execute("SELECT name FROM members UNION ALL SELECT name FROM join_requests")]
    if turkish_fold(name) in {turkish_fold(other) for other in taken}:
        raise ApiError(409, "Bu adda bir üye ya da bekleyen istek var; giriş ekranında adınıza tıklayın")
    if connection.execute("SELECT COUNT(*) FROM join_requests").fetchone()[0] >= MAX_JOIN_REQUESTS:
        raise ApiError(429, "Bekleyen istek sayısı dolu; yöneticinin onaylamasını bekleyin")
    cursor = connection.execute("INSERT INTO join_requests (name, pin_hash) VALUES (?, ?)", (name, pin_hash))
    return {"id": cursor.lastrowid}


def approve_join_request(connection: sqlite3.Connection, request_id: int, viewer: access.Viewer) -> dict[str, object]:
    row = connection.execute("SELECT * FROM join_requests WHERE id = ?", (request_id,)).fetchone()
    if row is None:
        raise ApiError(404, "İstek bulunamadı")
    _, body = apply_write(connection, "POST", "members", None, {"name": row["name"]}, viewer)
    connection.execute("UPDATE members SET pin_hash = ? WHERE id = ?", (row["pin_hash"], body["id"]))
    connection.execute("DELETE FROM join_requests WHERE id = ?", (request_id,))
    return {"id": body["id"]}


def session_info(connection: sqlite3.Connection, viewer: access.Viewer | None) -> dict[str, object]:
    account = access.admin_account(connection)
    return {
        "locked": access.is_locked(connection),
        "member_id": viewer.id if viewer else None,
        "admin": {"name": account["name"]} if account else None,
        "can_create_admin": may_create_admin(connection, viewer),
        "hint": os.environ.get("AILE_BUTCESI_DEMO_HINT", ""),
        "family": (connection.execute("SELECT name FROM household WHERE id = 1").fetchone() or ["Bizim Aile"])[0],
        "members": [{"id": row["id"], "name": row["name"], "has_pin": row["pin_hash"] is not None}
                    for row in connection.execute("SELECT id, name, pin_hash FROM members WHERE active = 1 ORDER BY id")],
    }


def save_me(connection: sqlite3.Connection, viewer: access.Viewer, payload: object) -> dict[str, object]:
    """Üyenin yalnız kendisinin değiştirebildiği ayarlar: paylaşım tercihi ve PIN."""
    if viewer.sees_all:
        raise ApiError(400, "Yönetici hesabının paylaşım tercihi ve PIN'i yoktur")
    payload = require_object(payload)
    current = connection.execute("SELECT * FROM members WHERE id = ?", (viewer.id,)).fetchone()
    details = payload.get("share_details", current["share_details"])
    if details not in ("none", "categories", "all"):
        raise ApiError(400, "Paylaşım seçimi none, categories ya da all olmalıdır")
    wealth = payload.get("share_wealth", bool(current["share_wealth"]))
    if wealth not in (True, False):
        raise ApiError(400, "share_wealth alanı true/false olmalıdır")
    connection.execute("UPDATE members SET share_details = ?, share_wealth = ? WHERE id = ?", (details, int(wealth), viewer.id))
    if "share_categories" in payload:
        chosen = payload["share_categories"]
        if not isinstance(chosen, list) or any(isinstance(c, bool) or not isinstance(c, int) for c in chosen):
            raise ApiError(400, "share_categories kategori kimliklerinden oluşan liste olmalıdır")
        known = {row[0] for row in connection.execute("SELECT id FROM categories WHERE behavior IN ('expense', 'donation')")}
        if set(chosen) - known:
            raise ApiError(400, "Kategori bulunamadı")
        connection.execute("DELETE FROM member_shares WHERE member_id = ?", (viewer.id,))
        connection.executemany("INSERT INTO member_shares (member_id, category_id) VALUES (?, ?)",
                               [(viewer.id, category) for category in sorted(set(chosen))])
    if "pin" in payload:
        if current["pin_hash"] is not None:
            access.SESSIONS.require_pin(viewer.id, payload.get("current_pin"), current["pin_hash"])
        if payload["pin"] is None and access.admin_account(connection) is not None:
            raise ApiError(400, "PIN kaldırılamaz; unuttuysanız yönetici sıfırlayabilir")
        stored = None if payload["pin"] is None else access.hash_pin(payload["pin"])
        connection.execute("UPDATE members SET pin_hash = ? WHERE id = ?", (stored, viewer.id))
    return {"id": viewer.id}


def save_household(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    payload = require_object(payload)
    current = connection.execute("SELECT * FROM household WHERE id = 1").fetchone()
    name = clean_name(payload.get("name", current["name"] if current else "Bizim Aile"), "Aile adı")
    owner = payload.get("owner_name", current["owner_name"] if current else "")
    owner = "" if owner is None else owner
    if not isinstance(owner, str) or len(owner.strip()) > NAME_LIMIT:
        raise ApiError(400, f"Ad en fazla {NAME_LIMIT} karakter olmalıdır")
    completed = payload.get("setup_completed", bool(current["setup_completed"]) if current else False)
    if not isinstance(completed, bool):
        raise ApiError(400, "setup_completed true ya da false olmalıdır")
    auto_fx = payload.get("auto_fx", bool(current["auto_fx"]) if current else True)
    if not isinstance(auto_fx, bool):
        raise ApiError(400, "auto_fx true ya da false olmalıdır")
    connection.execute(
        "INSERT INTO household (id, name, owner_name, setup_completed, auto_fx, updated_at) VALUES (1, ?, ?, ?, ?, CURRENT_TIMESTAMP)"
        " ON CONFLICT (id) DO UPDATE SET name = excluded.name, owner_name = excluded.owner_name,"
        " setup_completed = excluded.setup_completed, auto_fx = excluded.auto_fx, updated_at = excluded.updated_at",
        (name, owner.strip(), int(completed), int(auto_fx)))
    return {"name": name, "owner_name": owner.strip(), "setup_completed": completed, "auto_fx": auto_fx}
