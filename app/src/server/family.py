"""Ayar yanıtı, oturum bilgisi, katılma isteği ve kişinin kendi ayarları."""

from __future__ import annotations

import os
import sqlite3
from datetime import date

import access
import clock
import db
import encryption
from access import ApiError
from balances import account_balance, card_summary, investment_flow, kasa_summary, savings_summary
from config import APP_VERSION, MAX_JOIN_REQUESTS
from fields import NAME_LIMIT, TRANSACTION_QUERY, clean_name, require_object, turkish_fold
from investments import asset_kind, linked_transfer, portfolio, to_try, trade_cash_minor
from market import CURRENCIES, TCMB_STATE
from plan import personal_limits, plan_years
from records import goal_summary, shaped_past
from writes import RESOURCES, apply_write

# Yöneticinin menüden kaldırabildiği sayfalar; kaldırmak hiçbir kaydı silmez.
OPTIONAL_PAGES = ("cards", "calendar", "kasa", "investments", "goals", "scenarios", "reports")
SESSION_CHOICES = (15, 60, 720, 10080)  # dakika


# Her kaynak için kullanımda olan kimlikler tek sorguda toplanır (satır başına ayrı sorgu yapılmaz).
USED_IDS_SQL = {
    "roles": "SELECT DISTINCT role_id FROM members WHERE role_id IS NOT NULL",
    "members": "SELECT member_id FROM transactions WHERE member_id IS NOT NULL"
               " UNION SELECT owner_member_id FROM accounts WHERE owner_member_id IS NOT NULL"
               " UNION SELECT member_id FROM recurring WHERE member_id IS NOT NULL"
               " UNION SELECT owner_member_id FROM assets WHERE owner_member_id IS NOT NULL"
               " UNION SELECT member_id FROM goals WHERE member_id IS NOT NULL"
               " UNION SELECT member_id FROM scenarios WHERE member_id IS NOT NULL",
    "accounts": "SELECT account_id FROM transactions WHERE account_id IS NOT NULL"
                " UNION SELECT target_account_id FROM transactions WHERE target_account_id IS NOT NULL"
                " UNION SELECT account_id FROM recurring WHERE account_id IS NOT NULL"
                " UNION SELECT target_account_id FROM recurring WHERE target_account_id IS NOT NULL"
                " UNION SELECT account_id FROM assets WHERE account_id IS NOT NULL"
                " UNION SELECT account_id FROM goals WHERE account_id IS NOT NULL",
    "categories": "SELECT category_id FROM transactions WHERE category_id IS NOT NULL"
                  " UNION SELECT category_id FROM recurring WHERE category_id IS NOT NULL"
                  " UNION SELECT category_id FROM plan_rates WHERE category_id IS NOT NULL"
                  " UNION SELECT target_category_id FROM year_closings WHERE target_category_id IS NOT NULL"
                  " UNION SELECT saving_category_id FROM accounts WHERE saving_category_id IS NOT NULL",
    "recurring": "SELECT DISTINCT recurring_id FROM transactions WHERE recurring_id IS NOT NULL",
    "assets": "SELECT DISTINCT asset_id FROM investment_trades",
    "goals": "SELECT DISTINCT goal_id FROM goal_entries",
}


def load_settings(connection: sqlite3.Connection, viewer: access.Viewer | None = None) -> dict[str, object]:
    result = {}
    today = clock.today().isoformat()
    today_date = date.fromisoformat(today)
    portfolio_data = None
    scenario_rules: dict[int, dict[str, int]] = {}
    for rule in connection.execute("SELECT scenario_id, category_id, cut_bp FROM scenario_rules"):
        scenario_rules.setdefault(rule["scenario_id"], {})[str(rule["category_id"])] = rule["cut_bp"]
    for key, (table, _, _) in RESOURCES.items():
        order = {"roles": "is_admin DESC, id", "categories": "sort_order, id", "recurring": "active DESC, next_date, id",
                 "investment_trades": "trade_date DESC, id DESC", "assets": "active DESC, name",
                 "scenarios": "id", "goals": "active DESC, target_date IS NULL, target_date, id",
                 "goal_entries": "entry_date DESC, id DESC"}.get(table, "id")
        used_sql = USED_IDS_SQL.get(key)
        used_ids = {r[0] for r in connection.execute(used_sql)} if used_sql else set()
        rows = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY {order}")]
        for row in rows:
            if "active" in row:
                row["active"] = bool(row["active"])
            row["used"] = row["id"] in used_ids
            created = row.pop("created_at", None)
            if table == "members":
                row["used"] = row["used"] or shaped_past(connection, row["id"])
                row.pop("login_code_hash")
                row.pop("login_code_date")
                row["has_pin"] = row.pop("pin_hash") is not None
                row["sharing"] = bool(row["sharing"])
                row["has_password"] = bool(row["has_password"])
            if table == "roles":
                row.update({key: bool(row[key]) for key in (*access.ROLE_PERMISSIONS, "is_admin")})
            if table == "categories":
                row["is_family"] = bool(row["is_family"])
                row["is_regular"] = bool(row["is_regular"])
            if table == "assets":
                row["asset_type"] = asset_kind(row)
            if table == "accounts":
                row["created_on"] = (created or "")[:10] or None
            if table == "recurring":
                row["due"] = bool(row["active"]) and row["next_date"] <= today
            if table == "scenarios":
                row["rules"] = scenario_rules.get(row["id"], {})
            if table == "goals":
                if row["account_id"] is not None and portfolio_data is None:
                    portfolio_data = portfolio(connection, today)
                row.update(goal_summary(connection, row, today_date, portfolio_data))
            if table == "investment_trades":
                row["cash_try_minor"] = to_try(trade_cash_minor(row), row["fx_rate_micro"])
                transfer = linked_transfer(connection, row)
                row["moved_to_account_id"] = transfer["target_account_id"] if transfer is not None else None
            if table == "accounts":
                row["balance_minor"] = account_balance(connection, row, today)
                row["track_balance"] = bool(row["track_balance"])
                row["is_kasa"] = bool(row["is_kasa"])
                if row["kind"] == "kredi_karti":
                    row["card"] = card_summary(connection, row, today_date)
        result[key] = rows
    result["member_incomes"] = [dict(row) for row in connection.execute(
        "SELECT member_id, effective_month, monthly_income_minor FROM member_incomes ORDER BY member_id, effective_month")]
    result["kasa_expectations"] = [dict(row) for row in connection.execute("SELECT * FROM kasa_expectations ORDER BY member_id, effective_month")]
    # Bugün geçerli gelir her istekte geçmişten hesaplanır (zam ayı geldiğinde kendiliğinden güncellenir).
    this_month = today[:7]
    for member in result["members"]:
        valid = [row for row in result["member_incomes"] if row["member_id"] == member["id"] and row["effective_month"] <= this_month]
        if valid:
            member["monthly_income_minor"] = valid[-1]["monthly_income_minor"]
    result["kasa"] = kasa_summary(connection, today)
    result["savings"] = savings_summary(connection, today)
    result["investment_flow"] = investment_flow(connection, today)
    result["plan_years"] = plan_years(connection)
    result["limits"], result["fixed_limits"] = personal_limits(connection, today)
    result["closings"] = [dict(row) for row in connection.execute("SELECT * FROM year_closings ORDER BY year")]
    plan_rates: dict[str, dict[str, int]] = {}
    for row in connection.execute("SELECT year, category_id, rate_bp FROM plan_rates"):
        plan_rates.setdefault(str(row["year"]), {})[str(row["category_id"])] = row["rate_bp"]
    result["plan_rates"] = plan_rates
    year_rates: dict[str, dict[str, int]] = {}
    for row in connection.execute("SELECT year, category_id, rate_bp FROM year_rates"):
        year_rates.setdefault(str(row["year"]), {})[str(row["category_id"])] = row["rate_bp"]
    result["year_rates"] = year_rates
    result["household"] = household_settings(connection)
    result["demo"] = db.demo_active()
    if viewer is None or viewer.is_admin:
        result["encryption"] = encryption.status()
        result["backup_problem"] = db.backup_problem
    result["today"] = today
    result["app_version"] = APP_VERSION
    result["viewer_id"] = viewer.id if viewer else None
    result["is_admin"] = viewer.is_admin if viewer else True
    result["sees_all"] = viewer.sees_all if viewer else True
    result["has_admin"] = access.has_admin(connection)
    result["can_manage"] = viewer.can_manage if viewer else True
    # Arayüz, görülemeyen sayfaları gizler; veriyi asıl sunucu süzer (filter_settings).
    result["permissions"] = {"budget": viewer.sees_budget if viewer else True, "kasa": viewer.sees_kasa if viewer else True,
                             "investments": viewer.sees_investments if viewer else True}
    account = access.admin_account(connection)
    result["admin"] = {"name": account["name"]} if account else None
    result["join_requests"] = [dict(row) for row in connection.execute(
        "SELECT id, name, created_at FROM join_requests ORDER BY id")] if viewer is not None and viewer.is_admin else []
    result["hidden_daily"] = []
    if viewer is not None:
        access.filter_settings(viewer, result, access.own_categories(connection, viewer))
        rows = [dict(row) for row in connection.execute(TRANSACTION_QUERY + " WHERE t.transaction_type = 'expense'")]
        daily = access.spread_evenly(access.hidden_totals(viewer, rows)[2], today)
        result["hidden_daily"] = [{"date": day, "amount_minor": daily[day]} for day in sorted(daily)]
    return result


def household_settings(connection: sqlite3.Connection) -> dict[str, object]:
    row = connection.execute("SELECT * FROM household WHERE id = 1").fetchone()
    if row is None:
        return {"name": "Bizim Aile", "owner_name": "", "setup_completed": True, "auto_fx": True, "hidden_pages": [], "session_minutes": 720, "currency": "TRY"}
    return {"name": row["name"], "owner_name": row["owner_name"], "setup_completed": bool(row["setup_completed"]),
            "auto_fx": bool(row["auto_fx"]), "hidden_pages": [p for p in row["hidden_pages"].split(",") if p],
            "session_minutes": row["session_minutes"], "currency": row["currency"]}


def may_create_admin(connection: sqlite3.Connection, viewer: access.Viewer | None) -> bool:
    """İlk yönetici bir kez kurulur. PIN kullanan eski kurulumda yalnız PIN'li ilk üye kurabilir;
    yoksa giriş ekranına gelen herkes yönetici olup başkasının kayıtlarını açabilirdi."""
    if access.has_admin(connection):
        return False
    if not access.is_locked(connection):
        return True
    return viewer is not None and viewer.is_admin and access.has_pin(connection, viewer.id)


def create_first_admin(connection: sqlite3.Connection, viewer: access.Viewer | None, payload: dict) -> int:
    """Kurulumdaki ilk yönetici bir aile üyesidir: giriş yapmış olan, adı yazılan mevcut üye ya da yeni üye."""
    if not may_create_admin(connection, viewer):
        raise ApiError(403, "Yönetici zaten var" if access.has_admin(connection) else "İlk yöneticiyi PIN'i olan ilk üye kurabilir")
    password_hash = access.hash_password(payload.get("password"))
    if viewer is not None:
        member_id = viewer.id
    else:
        name = clean_name(payload.get("name"), "Ad")
        members = {turkish_fold(row["name"]): row for row in connection.execute("SELECT id, name, active FROM members")}
        row = members.get(turkish_fold(name))
        if row is None:
            member_id = apply_write(connection, "POST", "members", None, {"name": name}, None)[1]["id"]
        elif row["active"]:
            member_id = row["id"]
        else:
            raise ApiError(409, "Bu adda pasif bir üye var; başka bir ad yazın")
    connection.execute("UPDATE members SET role_id = ? WHERE id = ?", (access.admin_role_id(connection), member_id))
    access.store_secret(connection, member_id, password_hash, password=True)
    return member_id


def check_join_request(connection: sqlite3.Connection, payload: object) -> str:
    """Giriş ekranından "yeni kullanıcı": yönetici onaylayana kadar üye sayılmaz. İsteğin adını döner."""
    payload = require_object(payload)
    if not access.has_admin(connection):
        raise ApiError(409, "Önce yönetici hesabı kurulmalı")
    name = clean_name(payload.get("name"), "Ad")
    taken = [row[0] for row in connection.execute("SELECT name FROM members UNION ALL SELECT name FROM join_requests")]
    if turkish_fold(name) in {turkish_fold(other) for other in taken}:
        raise ApiError(409, "Bu ad kullanılıyor. Giriş ekranında adınız varsa ona tıklayın; yoksa yöneticiden sizi yeniden etkinleştirmesini ya da isteğinizi onaylamasını isteyin")
    if connection.execute("SELECT COUNT(*) FROM join_requests").fetchone()[0] >= MAX_JOIN_REQUESTS:
        raise ApiError(429, "Bekleyen istek sayısı dolu; yöneticinin onaylamasını bekleyin")
    return name


def create_join_request(connection: sqlite3.Connection, payload: object, pin_hash: str) -> dict[str, object]:
    cursor = connection.execute("INSERT INTO join_requests (name, pin_hash) VALUES (?, ?)", (check_join_request(connection, payload), pin_hash))
    return {"id": cursor.lastrowid}


def approve_join_request(connection: sqlite3.Connection, request_id: int, viewer: access.Viewer,
                         payload: object = None) -> dict[str, object]:
    row = connection.execute("SELECT * FROM join_requests WHERE id = ?", (request_id,)).fetchone()
    if row is None:
        raise ApiError(404, "İstek bulunamadı")
    role_id = access.DEFAULT_ROLE_ID if payload is None else require_object(payload).get("role_id", access.DEFAULT_ROLE_ID)
    if role_id == access.admin_role_id(connection):
        raise ApiError(400, "Yönetici rolü üye eklendikten sonra verilir")
    _, body = apply_write(connection, "POST", "members", None, {"name": row["name"], "role_id": role_id}, viewer)
    access.store_secret(connection, body["id"], row["pin_hash"])
    connection.execute("DELETE FROM join_requests WHERE id = ?", (request_id,))
    return {"id": body["id"]}


def session_info(connection: sqlite3.Connection, viewer: access.Viewer | None) -> dict[str, object]:
    account = access.admin_account(connection)
    admins = {row["id"] for row in access.admin_members(connection)}
    return {
        "locked": access.is_locked(connection),
        "member_id": viewer.id if viewer else None,
        "admin": {"name": account["name"]} if account else None,
        "has_admin": access.has_admin(connection),
        "can_create_admin": may_create_admin(connection, viewer),
        "demo": db.demo_active(),
        "hint": os.environ.get("AILE_BUTCESI_DEMO_HINT", ""),
        "family": (connection.execute("SELECT name FROM household WHERE id = 1").fetchone() or ["Bizim Aile"])[0],
        "members": [{"id": row["id"], "name": row["name"], "has_pin": row["pin_hash"] is not None,
                     "password": bool(row["has_password"]), "admin": row["id"] in admins,
                     "needs_code": row["pin_hash"] is None and access.needs_login_code(connection, row["id"])}
                    for row in connection.execute("SELECT id, name, pin_hash, has_password FROM members WHERE active = 1 ORDER BY id")],
    }


def save_me(connection: sqlite3.Connection, viewer: access.Viewer, payload: object) -> dict[str, object]:
    """Üyenin yalnız kendisinin değiştirebildiği ayarlar: paylaşım tercihi ve PIN."""
    if viewer.account:
        raise ApiError(400, "Yönetici hesabının paylaşım tercihi ve PIN'i yoktur")
    payload = require_object(payload)
    current = connection.execute("SELECT * FROM members WHERE id = ?", (viewer.id,)).fetchone()
    sharing = payload.get("sharing", bool(current["sharing"]))
    if not isinstance(sharing, bool):
        raise ApiError(400, "sharing alanı true/false olmalıdır")
    connection.execute("UPDATE members SET sharing = ? WHERE id = ?", (int(sharing), viewer.id))
    if "pin" in payload:
        admin = access.is_admin_member(connection, viewer.id)
        if current["pin_hash"] is not None:
            access.SESSIONS.require_pin(viewer.id, payload.get("current_pin"), current["pin_hash"],
                                        "Şifre yanlış" if admin else "PIN yanlış")
        if payload["pin"] is None and access.has_admin(connection):
            raise ApiError(400, "Yönetici şifresi kaldırılamaz" if admin else "PIN kaldırılamaz; unuttuysanız yönetici sıfırlayabilir")
        stored = None if payload["pin"] is None else access.hash_secret(payload["pin"], admin)
        access.store_secret(connection, viewer.id, stored, password=admin)
    return {"id": viewer.id}


def change_currency(connection: sqlite3.Connection, old: str, new: str) -> None:
    """Tutarlar çevrilmez, yalnız birimi değişir. Yatırım alım satımları eski birimin kuruyla yazıldığından önce
    onların olmaması gerekir; eski birime göre kurlar silinir."""
    if connection.execute("SELECT 1 FROM investment_trades LIMIT 1").fetchone() is not None:
        raise ApiError(409, "Yatırım işlemi girilmişken para birimi değiştirilemez")
    connection.execute("DELETE FROM fx_rates")
    # Eski birimdeki varlıklar (nakit, mevduat) yeni birime geçer; eski birimdeki fiyatları anlamını yitirir.
    connection.execute("DELETE FROM asset_prices WHERE asset_id IN (SELECT id FROM assets WHERE currency = ?)", (old,))
    connection.execute("UPDATE assets SET currency = ? WHERE currency = ?", (new, old))
    TCMB_STATE["last_attempt"] = 0.0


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
    saved = household_settings(connection)
    hidden = payload.get("hidden_pages", saved["hidden_pages"])
    if not isinstance(hidden, list) or any(page not in OPTIONAL_PAGES for page in hidden):
        raise ApiError(400, "Gizlenecek sayfa tanınmadı")
    minutes = payload.get("session_minutes", saved["session_minutes"])
    if minutes not in SESSION_CHOICES or isinstance(minutes, bool):
        raise ApiError(400, "Oturum süresi listedekilerden biri olmalıdır")
    currency = payload.get("currency", saved["currency"])
    if currency not in CURRENCIES:
        raise ApiError(400, "Para birimi TRY, USD, EUR ya da GBP olmalıdır")
    if currency != saved["currency"]:
        change_currency(connection, saved["currency"], currency)
    connection.execute(
        "INSERT INTO household (id, name, owner_name, setup_completed, auto_fx, hidden_pages, session_minutes, currency, updated_at)"
        " VALUES (1, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)"
        " ON CONFLICT (id) DO UPDATE SET name = excluded.name, owner_name = excluded.owner_name,"
        " setup_completed = excluded.setup_completed, auto_fx = excluded.auto_fx,"
        " hidden_pages = excluded.hidden_pages, session_minutes = excluded.session_minutes, currency = excluded.currency, updated_at = excluded.updated_at",
        (name, owner.strip(), int(completed), int(auto_fx), ",".join(sorted(set(hidden))), minutes, currency))
    return household_settings(connection)
