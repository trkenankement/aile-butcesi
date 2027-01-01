"""Ayar yanıtı, oturum bilgisi, katılma isteği ve kişinin kendi ayarları."""

from __future__ import annotations

import os
import sqlite3

import access
import clock
import config
import checkup
import db
import encryption
import second_factor
import security_log
import interest
from access import ApiError
from balances import card_summary, investment_flow, kasa_summary, movement_history, savings_summary
from config import APP_VERSION, MAX_JOIN_REQUESTS
from currency_ledger import account_has_foreign_transfer, candidate_schema, is_foreign_account
from currency_projection import value_with_rate
from fx_bank_contract import bank_transfer_eligible, linked_bank_ids
from fields import NAME_LIMIT, TRANSACTION_QUERY, clean_name, require_object, turkish_fold
from investments import asset_kind, linked_transfer, to_try, trade_cash_minor
from market import CURRENCIES, TCMB_STATE
from plan import personal_limits, plan_years
from records import shaped_past, summarize_goals
from writes import RESOURCES, apply_write, used_ids

# Yöneticinin menüden kaldırabildiği sayfalar; kaldırmak hiçbir kaydı silmez.
OPTIONAL_PAGES = ("cards", "calendar", "kasa", "investments", "goals", "scenarios", "reports")
SESSION_CHOICES = (15, 60, 720, 10080)  # dakika


def load_settings(connection: sqlite3.Connection, viewer: access.Viewer | None = None) -> dict[str, object]:
    result = {}
    today_date = clock.today()
    today = today_date.isoformat()
    fx_enabled = candidate_schema(connection)
    family_unit = household_settings(connection)["currency"] if fx_enabled else None
    fx_linked_ids = linked_bank_ids(connection) if fx_enabled else set()
    foreign_history = set()
    rates = {}
    if fx_enabled:
        for source,target in connection.execute("SELECT account_id,target_account_id FROM transactions WHERE transaction_type='transfer' AND reporting_currency IS NOT NULL AND (source_currency<>reporting_currency OR target_currency<>reporting_currency)"):
            foreign_history.update((source,target))
        rates = {row["currency"]:row for row in connection.execute("SELECT f.* FROM fx_rates f WHERE f.rate_date=(SELECT MAX(rate_date) FROM fx_rates WHERE currency=f.currency AND rate_date<=?)",(today,))}
    second = {row[0] for row in connection.execute("SELECT member_id FROM second_factors")}
    scenario_rules: dict[int, dict[str, int]] = {}
    for rule in connection.execute("SELECT scenario_id, category_id, cut_bp FROM scenario_rules"):
        scenario_rules.setdefault(rule["scenario_id"], {})[str(rule["category_id"])] = rule["cut_bp"]
    for key, (table, _, _) in RESOURCES.items():
        order = {"roles": "is_admin DESC, id", "categories": "sort_order, id", "recurring": "active DESC, next_date, id",
                 "investment_trades": "trade_date DESC, id DESC", "assets": "active DESC, name",
                 "scenarios": "id", "goals": "active DESC, target_date IS NULL, target_date, id",
                 "goal_entries": "entry_date DESC, id DESC"}.get(table, "id")
        used = used_ids(connection, key)
        rows = [dict(row) for row in connection.execute(f"SELECT * FROM {table} ORDER BY {order}")]
        if table == "accounts":
            movements, _ = movement_history(connection, [a for a in rows if a["track_balance"]], today)
        for row in rows:
            if "active" in row:
                row["active"] = bool(row["active"])
            row["used"] = row["id"] in used
            created = row.pop("created_at", None)
            if table == "members":
                row["used"] = row["used"] or shaped_past(connection, row["id"])
                row.pop("login_code_hash")
                row.pop("login_code_date")
                row["has_pin"] = row.pop("pin_hash") is not None
                row["second_factor"] = row["id"] in second if viewer is not None and (viewer.is_admin or viewer.id == row["id"]) else None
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
            if table == "investment_trades":
                row["cash_try_minor"] = to_try(trade_cash_minor(row), row["fx_rate_micro"])
                transfer = linked_transfer(connection, row)
                row["moved_to_account_id"] = transfer["target_account_id"] if transfer is not None else None
            if table == "accounts":
                row["balance_minor"] = row["opening_balance_minor"] + sum(movements[row["id"]].values()) if row["track_balance"] else None
                if fx_enabled:
                    row["foreign_transfer_history"]=row["id"] in foreign_history
                    row["fx_transfer_eligible"]=bank_transfer_eligible(row) and row["id"] not in fx_linked_ids
                if fx_enabled and row.get("currency") not in (None,family_unit):
                    value=value_with_rate(row["balance_minor"],row["currency"],family_unit,today,rates.get(row["currency"])) if row["balance_minor"] is not None else None
                    row["native_balance_minor"]=value.native_minor if value else None
                    row["balance_minor"]=value.reporting_minor if value else None
                    row["valuation_rate_date"]=value.rate_date if value else None
                    row["valuation_missing"]=bool(value and value.reporting_minor is None)
                    if value and value.problem == "out_of_range":
                        row["valuation_problem"] = value.problem
                row["track_balance"] = bool(row["track_balance"])
                row["is_kasa"] = bool(row["is_kasa"])
                raw_rule = row.pop("interest_rule")
                rule = interest.decode_rule(raw_rule, row["kind"], row["track_balance"], row["opening_date"])
                row["interest"] = interest.account_estimate(connection, row, rule, today_date) if rule is not None else None
                if rule is not None:
                    row["interest_auto"] = interest.auto_status(connection, row["id"], viewer)
                if row["kind"] == "kredi_karti":
                    row["card"] = card_summary(connection, row, today_date, row["balance_minor"])
        result[key] = rows
    summarize_goals(connection, result, today_date)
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
    if fx_enabled:
        result["account_currency_candidate"]=True
    result["demo"] = db.demo_active()
    if viewer is None or viewer.is_admin:
        result["currency_change_allowed"] = currency_change_allowed(connection)
        result["encryption"] = encryption.status()
        result["backup_problem"] = db.backup_problem
    if viewer is not None and viewer.is_admin:
        result["lockout"] = security_log.last_lockout(connection)
    if viewer is not None and viewer.is_admin and not db.demo_active():
        result["record_problems"] = list(checkup.problems)
    result["today"] = today
    result["app_version"] = APP_VERSION
    result["market_enabled"] = config.MARKET_ENABLED
    result["viewer_id"] = viewer.id if viewer else None
    result["second_factor"] = second_factor.status(connection, viewer.id) if viewer is not None and not viewer.account else None
    result.update(viewer_access(viewer))
    result["has_admin"] = access.has_admin(connection)
    account = access.admin_account(connection)
    result["admin"] = {"name": account["name"]} if account else None
    result["join_requests"] = [dict(row) for row in connection.execute(
        "SELECT id, name, created_at FROM join_requests ORDER BY id")] if viewer is not None and viewer.is_admin else []
    result["hidden_daily"] = []
    if viewer is not None:
        access.filter_settings(viewer, result, access.own_categories(connection, viewer))
        # Her şeyi görenin gizli harcaması, bütçeyi görmeyenin de toplamı yoktur; bütün giderler boşuna okunmaz.
        if viewer.sees_budget and not viewer.sees_all:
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


def viewer_access(viewer: access.Viewer | None) -> dict[str, object]:
    # Arayüz izinlere göre yenilenir; veriyi ve yazmayı asıl sunucu denetler.
    return {"is_admin": viewer.is_admin if viewer else True,
            "sees_all": viewer.sees_all if viewer else True,
            "can_manage": viewer.can_manage if viewer else True,
            "permissions": {"budget": viewer.sees_budget if viewer else True,
                            "kasa": viewer.sees_kasa if viewer else True,
                            "investments": viewer.sees_investments if viewer else True}}


def session_info(connection: sqlite3.Connection, viewer: access.Viewer | None) -> dict[str, object]:
    account = access.admin_account(connection)
    admins = {row["id"] for row in access.admin_members(connection)}
    return {
        "locked": access.is_locked(connection),
        "member_id": viewer.id if viewer else None,
        "access": viewer_access(viewer) if viewer else None,
        "admin": {"name": account["name"]} if account else None,
        "has_admin": access.has_admin(connection),
        "can_create_admin": may_create_admin(connection, viewer),
        "demo": db.demo_active(),
        "records": db.records_id(connection),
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
        if stored is None and second_factor.is_on(connection, viewer.id):
            raise ApiError(409, "Önce iki adımlı girişinizi kapatın")
        access.store_secret(connection, viewer.id, stored, password=admin)
    return {"id": viewer.id}


def currency_change_allowed(connection: sqlite3.Connection) -> bool:
    """Yalnız tutar içeren kayıt bulunmadığında baz para birimi seçilebilir.

    Kullanıcının daha önce girdiği para hiçbir hesaplama yapılmadan başka
    birimle gösterilmemelidir. Pasif hesap, iade ve kapatılan yıl da korunur.
    Kur ayarı tek başına parasal kayıt değildir; boş kurulumda sıfırlanabilir.
    """
    money = (
        "SELECT 1 FROM transactions",
        "SELECT 1 FROM recurring",
        "SELECT 1 FROM investment_trades",
        "SELECT 1 FROM interest_postings",
        "SELECT 1 FROM accounts WHERE interest_rule IS NOT NULL",
        "SELECT 1 FROM asset_prices",
        "SELECT 1 FROM year_closings",
        "SELECT 1 FROM goals WHERE target_minor <> 0",
        "SELECT 1 FROM goal_entries WHERE amount_minor <> 0",
        "SELECT 1 FROM accounts WHERE opening_balance_minor <> 0 OR credit_limit_minor <> 0",
        "SELECT 1 FROM members WHERE monthly_income_minor <> 0 OR kasa_expected_minor <> 0",
        "SELECT 1 FROM member_incomes WHERE monthly_income_minor <> 0",
        "SELECT 1 FROM kasa_expectations WHERE amount_minor <> 0",
        "SELECT 1 FROM member_limits WHERE amount_minor <> 0",
        "SELECT 1 FROM plan_limits WHERE amount_minor <> 0",
        "SELECT 1 FROM scenarios WHERE extra_income_minor <> 0",
    )
    if candidate_schema(connection):
        base=household_settings(connection)["currency"]
        if connection.execute("SELECT 1 FROM accounts WHERE currency IS NOT NULL AND currency<>? LIMIT 1",(base,)).fetchone():
            return False
    return not any(connection.execute(query + " LIMIT 1").fetchone() for query in money)


def change_currency(connection: sqlite3.Connection, old: str, new: str) -> None:
    """Boş ailede birimi seç; dolu aile için açık ve ayrı bir dönüşüm gerekir."""
    if connection.execute("SELECT 1 FROM interest_postings LIMIT 1").fetchone() or connection.execute("SELECT 1 FROM accounts WHERE interest_rule IS NOT NULL LIMIT 1").fetchone():
        raise ApiError(409, "Faiz kuralı ya da kaydı varken para birimi değiştirilemez")
    if not currency_change_allowed(connection):
        raise ApiError(409, "Parasal kayıtlar bulunduğu için para birimi değiştirilemez. Mevcut tutarlar ve kurlar korunur.")
    connection.execute("DELETE FROM fx_rates")
    if candidate_schema(connection):
        connection.execute("UPDATE accounts SET currency=? WHERE currency=?",(new,old))
    # Eski birimdeki varlıklar (nakit, mevduat) yeni birime geçer; eski birimdeki fiyatları anlamını yitirir.
    connection.execute("DELETE FROM asset_prices WHERE asset_id IN (SELECT id FROM assets WHERE currency = ?)", (old,))
    connection.execute("UPDATE assets SET currency = ? WHERE currency = ?", (new, old))
    TCMB_STATE["last_attempt"] = 0.0


def save_household(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    payload = require_object(payload)
    current = connection.execute("SELECT * FROM household WHERE id = 1").fetchone()
    saved = household_settings(connection)
    # Edit clients compare only the fields they actually changed. Check inside the
    # same write transaction before changing currency or any other persisted value.
    if "expected" in payload:
        expected = require_object(payload["expected"])
        editable = {"name", "owner_name", "currency"}
        changed = editable & payload.keys()
        if not expected or set(expected) != changed or any(not isinstance(value, str) for value in expected.values()):
            raise ApiError(400, "Aile bilgisi karşılaştırması geçersiz.")
        if any(saved[key] != value for key, value in expected.items()):
            raise ApiError(409, "Aile bilgisi başka bir oturumda değişti. Formu kapatıp yeniden açın.", code="household_conflict")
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
    hidden = payload.get("hidden_pages", saved["hidden_pages"])
    # Tek anahtarı yazma işlemi içinde uygula. İki sekme eski bir listeyi birbirinin üzerine yazmasın.
    if "page_visibility" in payload:
        change = require_object(payload["page_visibility"])
        page = change.get("page")
        if "hidden_pages" in payload or page not in OPTIONAL_PAGES or not isinstance(change.get("visible"), bool):
            raise ApiError(400, "Gizlenecek sayfa tanınmadı")
        hidden = [name for name in hidden if name != page]
        if not change["visible"]:
            hidden.append(page)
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
