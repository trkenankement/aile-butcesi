"""Kayıt ekleme, düzeltme ve silmenin tek kapısı: yetki denetimi burada yapılır."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

import access
import undo
import clock
from access import ApiError
from balances import account_balance, savings_summary
from fields import MAX_AMOUNT_MINOR, MAX_DATE, SAVING_BEHAVIORS, TEXT_LIMITS, clean_int, ensure_year_open, next_month, require_object, shift_date
from currency_ledger import is_foreign_account, is_foreign_movement, is_foreign_transfer
from fx_bank_contract import minimum_native_balance
from investments import check_positions, linked_transfer, to_try, trade_cash_minor, validate_asset, validate_trade
from ledger import (FREQUENCIES, RECURRING_TX_FIELDS, installment_rows, post_recurring, save_installments,
    require_transfer_funds, save_split, validate_recurring, validate_transaction)
from plan import check_rate_totals, close_year, set_year_rate
from records import (save_kasa_expectation, save_member_limits, save_scenario_rules, closed_incomes, keep_closed_incomes, shaped_past, sync_member_income, validate_account, validate_category, validate_goal,
    validate_goal_entry, validate_member, validate_role, validate_scenario)

# Aynı bağlantılar hem Ayarlar'daki "kullanılıyor" bilgisi hem silme kararı için geçerlidir.
RESOURCES = {
    "roles": ("roles", validate_role, (("members", "role_id"),)),
    "members": ("members", validate_member, (
        ("transactions", "member_id"), ("accounts", "owner_member_id"), ("recurring", "member_id"),
        ("assets", "owner_member_id"), ("goals", "member_id"), ("scenarios", "member_id"))),
    "accounts": ("accounts", validate_account, (
        ("transactions", "account_id"), ("transactions", "target_account_id"),
        ("recurring", "account_id"), ("recurring", "target_account_id"), ("assets", "account_id"), ("goals", "account_id"))),
    "categories": ("categories", validate_category, (
        ("transactions", "category_id"), ("recurring", "category_id"), ("plan_rates", "category_id"),
        ("year_closings", "target_category_id"), ("accounts", "saving_category_id"))),
    "recurring": ("recurring", validate_recurring, (("transactions", "recurring_id"),)),
    # Yalnız fiyatı olan varlık kullanılmış sayılmaz. Silinince fiyatları da gider.
    "assets": ("assets", validate_asset, (("investment_trades", "asset_id"),)),
    "trades": ("investment_trades", validate_trade, ()),
    "scenarios": ("scenarios", validate_scenario, ()),
    "goals": ("goals", validate_goal, (("goal_entries", "goal_id"),)),
    "goal_entries": ("goal_entries", validate_goal_entry, ()),
}


def table_of(resource: str) -> str:
    return resource if resource == "transactions" else RESOURCES[resource][0]


def used_ids(connection: sqlite3.Connection, resource: str, item_id: int | None = None) -> set[int]:
    """Liste için bütün kimlikleri tek sorguda al. Silmede yalnız seçili kaydın ilk bağlantısını ara."""
    references = RESOURCES[resource][2]
    if not references:
        return set()
    condition = "IS NOT NULL" if item_id is None else "= :id"
    query = " UNION ALL ".join(f"SELECT DISTINCT {column} FROM {table} WHERE {column} {condition}" for table, column in references)
    if item_id is not None:
        query += " LIMIT 1"
    return {row[0] for row in connection.execute(query, {"id": item_id})}


# Formu açan kişi, kaydın o andaki sürümünü geri gönderir; arada başkası değiştirdiyse onun düzeltmesi silinmez.
CHANGED = "Bu kayıt siz açtıktan sonra değiştirilmiş. Sayfayı yenileyip yeniden deneyin."


def apply_write(connection: sqlite3.Connection, method: str, resource: str, item_id: int | None, payload: object,
                viewer: access.Viewer | None = None) -> tuple[int, dict]:
    if resource.startswith("recurring/"):
        rule = connection.execute("SELECT * FROM recurring WHERE id = ?", (item_id,)).fetchone()
        if rule is None or (viewer is not None and not viewer.sees_record(connection, "recurring", rule)):
            raise ApiError(404, "Kayıt bulunamadı")
        access.check_write(connection, viewer, method, resource, rule, payload)
        return post_recurring(connection, item_id, require_object(payload), resource.endswith("skip"),
                              viewer.hidden_accounts() if viewer is not None else {})
    current = None
    if item_id is not None:
        current = connection.execute(f"SELECT * FROM {table_of(resource)} WHERE id = ?", (item_id,)).fetchone()
        if current is None:
            raise ApiError(404, "Kayıt bulunamadı")
        if viewer is not None and not viewer.sees_record(connection, resource, current):
            raise ApiError(404, "Kayıt bulunamadı")
        opened = payload.get("version") if isinstance(payload, dict) else None
        if opened is not None and "version" in current.keys() and opened != current["version"]:
            raise ApiError(409, CHANGED)
        if resource == "transactions":
            ensure_year_open(connection, current["transaction_date"])
    access.check_write(connection, viewer, method, resource, current, payload)
    secret = None
    if resource == "transactions":
        from interest import protect_transaction
        protect_transaction(connection, item_id)
        if isinstance(payload, dict) and type(payload.get("refund_of")) is int:
            protect_transaction(connection, payload["refund_of"])
    if resource == "members":
        secret = check_admin_change(connection, viewer, method, current, payload)
        if isinstance(payload, dict) and "limits" in payload and viewer is not None and not viewer.can_manage:
            raise ApiError(403, access.NOT_ALLOWED)

    if resource == "transactions" and method != "DELETE":
        installments = payload.get("installments") if isinstance(payload, dict) else None
        if isinstance(payload,dict) and ("splits" in payload or installments not in (None,1)):
            account=connection.execute("SELECT * FROM accounts WHERE id=?",(payload.get("account_id"),)).fetchone()
            if is_foreign_account(connection,account):
                raise ApiError(409,"Döviz hesabında bölme ve taksit desteklenmiyor.")
        grouped = current is not None and current["installment_group"] is not None
        if grouped and installments is None:
            raise ApiError(400, "Taksitli alışveriş bütün olarak düzenlenir (installments)")
        if grouped or installments not in (None, 1):
            return next_version(connection, save_installments(connection, payload, current), current)
    if resource == "transactions" and method != "DELETE" and (
            (isinstance(payload, dict) and "splits" in payload) or (current is not None and current["split_group"] is not None)):
        if not (isinstance(payload, dict) and "splits" in payload):
            raise ApiError(400, "Bölünmüş işlem parçalarıyla birlikte düzenlenir (splits)")
        return next_version(connection, save_split(connection, payload, current), current)
    if resource == "roles" and current is not None and current["is_admin"]:
        raise ApiError(409, "Yönetici rolü değiştirilemez ve silinemez")
    if method == "DELETE":
        return delete_record(connection, resource, item_id, current, viewer)
    if resource == "transactions":
        values = validate_transaction(connection, payload, current)
    else:
        values = RESOURCES[resource][1](connection, payload, current)
    if resource == "categories" and current is not None and viewer is not None and not viewer.is_admin \
            and values["is_family"] and not current["is_family"]:
        # Birikim türleri kendiliğinden aileye aittir: türü değiştirip geri almak da kategoriyi aileye çevirirdi.
        raise ApiError(403, access.FAMILY_ADMIN_ONLY)
    # Kendi tablosunda durmayan değerler (gelir geçmişi, senaryo kuralları, yıl oranı) alt çizgiyle başlar.
    extras = {key: values.pop(key) for key in list(values) if key.startswith("_")}
    if current is None:
        return create_record(connection, resource, payload, values, extras, viewer, secret)
    return update_record(connection, resource, payload, current, values, extras, viewer, secret)


def insert(connection: sqlite3.Connection, table: str, values: dict[str, object]) -> int:
    return connection.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join(':' + c for c in values)})", values).lastrowid


def save_rate(connection: sqlite3.Connection, category_id: int, extras: dict[str, object]) -> None:
    if extras.get("_year_rate") is not None:
        year, rate = extras["_year_rate"]
        set_year_rate(connection, year, category_id, rate)
    check_rate_totals(connection, extras.get("_rate_year"))


def create_record(connection: sqlite3.Connection, resource: str, payload: dict, values: dict[str, object], extras: dict[str, object],
                  viewer: access.Viewer | None, secret: str | None) -> tuple[int, dict]:
    item_id = insert(connection, table_of(resource), values)
    result = {"id": item_id}
    repeat = payload.get("repeat") if resource == "transactions" else None
    if repeat not in (None, "", "none"):
        # İlk işlem kaydedilir, sonraki tarihten itibaren tekrar kuralı oluşturulur.
        if repeat not in FREQUENCIES:
            raise ApiError(400, "Tekrar sıklığı weekly, monthly ya da yearly olmalıdır")
        first = date.fromisoformat(values["transaction_date"])
        rule = {field: values[field] for field in RECURRING_TX_FIELDS}
        following = shift_date(first, repeat, first.day)
        if following > MAX_DATE:
            raise ApiError(400, "Bu tarihten sonra tekrar oluşturulamaz; yılı kontrol edin")
        rule.update(frequency=repeat, anchor_day=first.day, next_date=following.isoformat())
        result["recurring_id"] = insert(connection, "recurring", rule)
        connection.execute("UPDATE transactions SET recurring_id = ? WHERE id = ?", (result["recurring_id"], item_id))
    if resource == "assets" and payload.get("first_trade") is not None:
        # Varlık ve ilk alımı birlikte kaydedilir; alım geçersizse varlık da eklenmez.
        first_trade = {**require_object(payload["first_trade"]), "asset_id": item_id, "trade_type": "buy"}
        result["trade_id"] = insert(connection, "investment_trades", validate_trade(connection, first_trade, None))
    if resource == "trades":
        move_proceeds(connection, item_id, payload, None, viewer)
    if resource == "members":
        # Katıldığı ay yerel tarihtir; veritabanının saati (UTC) ayın ilk gecesinde önceki ayı yazardı.
        connection.execute("UPDATE members SET created_at = ? WHERE id = ?",
                           (f"{clock.today().isoformat()} {datetime.now():%H:%M:%S}", item_id))
        sync_member_income(connection, item_id, values["monthly_income_minor"], extras.get("_income_from"), True, new=True, incomes=extras.get("_incomes"))
        keep_closed_incomes(connection, item_id, [])
        save_member_limits(connection, item_id, extras.get("_limits") or {})
        save_kasa_expectation(connection, item_id, values["kasa_expected_minor"])
        set_admin_secret(connection, item_id, secret)
    if extras.get("_rules") is not None:
        save_scenario_rules(connection, item_id, extras["_rules"])
    if resource == "categories":
        save_rate(connection, item_id, extras)
    return 201, result


def record_account_activity(connection: sqlite3.Connection, current: sqlite3.Row, active: bool) -> None:
    """Gün sonundaki etkinliği saklar; ilk bilinen tarihten öncesini uydurmaz."""
    if bool(current["active"]) == active:
        return
    today = clock.today().isoformat()
    # Önceden pasif olup tarihi bilinmeyen hesaplarda eski grafiğin davranışı korunur.
    balance = account_balance(connection, dict(current), today) if current["track_balance"] else 0
    prior_visible = bool(current["active"]) or not balance or (current["kind"] == "kredi_karti" and balance < 0)
    connection.execute("""INSERT INTO account_activity(account_id, effective_date, active, prior_visible)
                          VALUES (?, ?, ?, ?) ON CONFLICT(account_id, effective_date)
                          DO UPDATE SET active = excluded.active""",
                       (current["id"], today, int(active), int(prior_visible)))


def update_record(connection: sqlite3.Connection, resource: str, payload: dict, current: sqlite3.Row, values: dict[str, object],
                  extras: dict[str, object], viewer: access.Viewer | None, secret: str | None) -> tuple[int, dict]:
    item_id = current["id"]
    was_active = extras.get("_was_active", True)
    extra = ", updated_at = CURRENT_TIMESTAMP" if resource == "transactions" else ""
    if "version" in current.keys():
        extra += ", version = version + 1"
    transfer = linked_transfer(connection, current) if resource == "trades" else None
    if resource == "accounts":
        record_account_activity(connection, current, bool(values["active"]))
    connection.execute(
        f"UPDATE {table_of(resource)} SET {', '.join(f'{c} = :{c}' for c in values)}{extra} WHERE id = :id", {**values, "id": item_id}
    )
    if resource in ("accounts", "members", "categories", "roles"):
        from interest import revoke_auto
        revoke_auto(connection, resource, current, values)
    if resource == "members":
        closed_before = closed_incomes(connection, item_id)
        sync_member_income(connection, item_id, values["monthly_income_minor"], extras.get("_income_from"),
                           "monthly_income_minor" in payload,
                           extras.get("_remove_income_from"), was_active, bool(values["active"]), incomes=extras.get("_incomes"))
        keep_closed_incomes(connection, item_id, closed_before)
        if was_active and not values["active"]:
            access.SESSIONS.drop_member(item_id)
        save_member_limits(connection, item_id, extras.get("_limits") or {})
        save_kasa_expectation(connection, item_id, values["kasa_expected_minor"])
        set_admin_secret(connection, item_id, secret)
    if resource == "trades":
        move_proceeds(connection, item_id, payload, transfer, viewer)
    if extras.get("_rules") is not None:
        save_scenario_rules(connection, item_id, extras["_rules"])
    if resource == "categories":
        save_rate(connection, item_id, extras)
        keep_regular_income(connection, current)
        if current["is_family"] and not values["is_family"]:
            # Kişiye çevrilen kategorinin tekrar eden ödemeleri de artık kişinindir; kasadan ödenen ailede kalır.
            connection.execute("UPDATE recurring SET is_family = 0 WHERE category_id = ?"
                               " AND account_id NOT IN (SELECT id FROM accounts WHERE is_kasa = 1)", (item_id,))
    return 200, {"id": item_id, **({"version": current["version"] + 1} if "version" in current.keys() else {})}


def delete_record(connection: sqlite3.Connection, resource: str, item_id: int, current: sqlite3.Row, viewer: access.Viewer | None) -> tuple[int, dict]:
    """Kullanılmış kayıt silinmez, pasifleştirilir; silinen işlem kısa süre geri alınabilir."""
    table = table_of(resource)
    if resource in ("accounts", "members", "categories", "roles"):
        from interest import revoke_auto
        revoke_auto(connection, resource, current)
    if resource == "transactions" and is_foreign_movement(current):
        if is_foreign_transfer(current) or current["transaction_type"]=="income":
            target_id=current["target_account_id"] if is_foreign_transfer(current) else current["account_id"]
            debit=current["target_native_minor"] if is_foreign_transfer(current) else current["source_native_minor"]
            target=connection.execute("SELECT * FROM accounts WHERE id=?",(target_id,)).fetchone()
            if target is None or minimum_native_balance(connection,dict(target),current["transaction_date"],clock.today().isoformat()) < debit:
                raise ApiError(409,"Bu döviz işleminin silinmesi hesabı eksiye düşürür.")
    if resource == "transactions" and current["installment_group"] is not None:
        rows = installment_rows(connection, current)
        for row in rows:
            ensure_year_open(connection, row["transaction_date"])
        token = undo.remember(connection, viewer, [row["id"] for row in rows])
        connection.execute("DELETE FROM transactions WHERE installment_group = ?", (current["installment_group"],))
        return 200, {"deleted_id": item_id, "deleted_ids": [row["id"] for row in rows], "undo": token}
    if resource == "transactions" and current["split_group"] is not None:
        ids = [row[0] for row in connection.execute("SELECT id FROM transactions WHERE split_group = ?", (current["split_group"],))]
        token = undo.remember(connection, viewer, ids)
        connection.execute("DELETE FROM transactions WHERE split_group = ?", (current["split_group"],))
        return 200, {"deleted_id": item_id, "deleted_ids": ids, "undo": token}
    if resource == "trades":
        ensure_year_open(connection, current["trade_date"])
        check_positions([dict(row) for row in connection.execute(
            "SELECT * FROM investment_trades WHERE asset_id = ? AND id != ?", (current["asset_id"], item_id))], removing=True)
        transfer = linked_transfer(connection, current)
        if transfer is not None:
            apply_write(connection, "DELETE", "transactions", transfer["id"], {}, viewer)
    if resource == "goal_entries":
        left = connection.execute("SELECT COALESCE(SUM(amount_minor), 0) FROM goal_entries WHERE goal_id = ? AND id != ?",
                                  (current["goal_id"], item_id)).fetchone()[0]
        if left < 0:
            raise ApiError(409, "Bu kayıt silinirse hedefteki birikim eksiye düşer; önce sonraki çekimi silin")
    if resource == "roles":
        if item_id == access.DEFAULT_ROLE_ID:
            raise ApiError(409, "Yeni üyelere verilen rol silinmez; adını ve izinlerini değiştirebilirsiniz")
        if used_ids(connection, resource, item_id):
            raise ApiError(409, "Bu rol kullanılıyor; önce o üyelere başka bir rol verin")
    used = resource not in ("transactions", "roles") and bool(used_ids(connection, resource, item_id))
    if used or (resource == "members" and shaped_past(connection, item_id)):
        used = True
        # Kullanılmış üye, hesap ya da kategori silinmez, pasifleştirilir.
        if resource == "accounts":
            record_account_activity(connection, current, False)
        connection.execute(f"UPDATE {table} SET active = 0 WHERE id = ?", (item_id,))
        if resource == "categories" and current["active"]:
            connection.execute("UPDATE categories SET inactive_from = ? WHERE id = ?", (clock.today().year, item_id))
        if resource == "members" and current["active"]:
            connection.execute("UPDATE members SET inactive_from = ? WHERE id = ?",
                               (next_month(clock.today().strftime("%Y-%m")), item_id))
            sync_member_income(connection, item_id, 0, "", False, was_active=True, active=False)
            access.SESSIONS.drop_member(item_id)
    else:
        token = undo.remember(connection, viewer, [item_id]) if resource == "transactions" else None
        connection.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))
        if token:
            return 200, {"deleted_id": item_id, "undo": token}
    if resource == "categories":
        keep_regular_income(connection, current)
    return 200, {"id": item_id, "deactivated": True} if used else {"deleted_id": item_id}


def move_proceeds(connection: sqlite3.Connection, trade_id: int, payload: dict, transfer: sqlite3.Row | None,
                  viewer: access.Viewer | None) -> None:
    """Satış ya da temettü parasını varlığın hesabından seçilen hesaba (`move_to_account_id`) aynı adımda aktarır.
    `transfer`: daha önce birlikte girilen aktarma. Alan gönderilmezse hedef hesap değişmez, null aktarmayı kaldırır."""
    trade = connection.execute("SELECT t.*, a.name AS asset_name, a.account_id, a.owner_member_id FROM investment_trades t"
                               " JOIN assets a ON a.id = t.asset_id WHERE t.id = ?", (trade_id,)).fetchone()
    pays = trade["trade_type"] in ("sell", "dividend")
    target = payload.get("move_to_account_id", transfer["target_account_id"] if transfer is not None and pays else None)
    if target is None:
        if transfer is not None:
            apply_write(connection, "DELETE", "transactions", transfer["id"], {}, viewer)
        return
    if not pays:
        raise ApiError(400, "Yalnız satış ve temettü parası başka hesaba aktarılır")
    if trade["account_id"] is None:
        raise ApiError(400, "Varlık bir hesaba bağlı değil; para aktarılamaz")
    amount = to_try(trade_cash_minor(trade), trade["fx_rate_micro"])
    if amount <= 0:
        raise ApiError(400, "Bu işlemden hesaba para girmiyor; aktarılacak tutar yok")
    if transfer is not None:
        member = transfer["member_id"]
    elif viewer is not None and not viewer.account:
        member = viewer.id
    else:
        member = trade["owner_member_id"] or access.first_member_id(connection)
    label = "satışı" if trade["trade_type"] == "sell" else "temettüsü"
    _, answer = apply_write(connection, "PUT" if transfer is not None else "POST", "transactions", transfer["id"] if transfer is not None else None, {
        "title": transfer["title"] if transfer is not None else f"{trade['asset_name']} {label}",
        "transaction_date": trade["trade_date"], "amount_minor": amount, "transaction_type": "transfer", "member_id": member,
        "account_id": trade["account_id"], "target_account_id": target}, viewer)
    connection.execute("UPDATE investment_trades SET transfer_id = ? WHERE id = ?", (answer["id"], trade_id))


def next_version(connection: sqlite3.Connection, result: tuple[int, dict], current: sqlite3.Row | None) -> tuple[int, dict]:
    """Bölünmüş ya da taksitli kaydın bütün parçaları aynı sürümü taşır."""
    if current is not None:
        ids = result[1]["ids"]
        connection.execute(f"UPDATE transactions SET version = ? WHERE id IN ({', '.join('?' * len(ids))})", (current["version"] + 1, *ids))
    return result


def keep_regular_income(connection: sqlite3.Connection, before: sqlite3.Row) -> None:
    """Beklenen maaş, düzenli gelir türüyle girilen gelirle karşılaştırılır; o tür tamamen kalkamaz."""
    if before["is_regular"] and connection.execute("SELECT 1 FROM categories WHERE is_regular = 1 AND active = 1").fetchone() is None:
        raise ApiError(409, "En az bir düzenli gelir türü kalmalıdır; önce başka bir gelir türünü düzenli gelir olarak işaretleyin")


def check_admin_change(connection: sqlite3.Connection, viewer: access.Viewer | None, method: str,
                       current: sqlite3.Row | None, payload: object) -> str | None:
    """Yönetici rolü verme, alma ve yönetici şifresi belirleme kuralları. Belirlenecek şifrenin özetini döndürür."""
    data = payload if isinstance(payload, dict) else {}
    role_id = access.admin_role_id(connection)
    was_admin = current is not None and current["role_id"] == role_id
    active_admin = was_admin and bool(current["active"])
    will_be_admin = method != "DELETE" and data.get("role_id", current["role_id"] if current else None) == role_id
    stays_active = method != "DELETE" and data.get("active", True if current is None else bool(current["active"])) is not False
    if active_admin and not (will_be_admin and stays_active) and access.admin_account(connection) is None \
            and len(access.admin_members(connection)) == 1:
        raise ApiError(409, access.LAST_ADMIN)
    password = data.get("new_password")
    granting = will_be_admin and not was_admin
    if granting and not (access.has_admin(connection) and viewer is not None and viewer.sees_all):
        raise ApiError(403, access.ADMIN_ONLY_GRANT)
    if password in (None, ""):
        if granting:
            raise ApiError(400, "Yönetici rolü için bu kişiye en az 6 karakterlik bir şifre belirleyin")
        return None
    if not will_be_admin or viewer is None or not viewer.sees_all:
        raise ApiError(400, "Şifre yalnız yönetici rolündeki üye için, bir yönetici tarafından belirlenir")
    if current is not None and current["id"] == viewer.id:
        raise ApiError(400, "Kendi şifrenizi Benim Sayfam'dan değiştirin")
    return access.hash_password(password)


def set_admin_secret(connection: sqlite3.Connection, member_id: int, secret: str | None) -> None:
    if secret is None:
        return
    access.store_secret(connection, member_id, secret, password=True)
    access.SESSIONS.drop_member(member_id)  # eski PIN'le açılmış oturumlar kapanır


def close_and_move(connection: sqlite3.Connection, year: int, payload: object, viewer: access.Viewer | None) -> dict[str, object]:
    """Yılı kapatır; istenirse önce harcanmayan ve ayrılmamış parayı 31 Aralık tarihiyle o yılın birikimlerine aktarır."""
    payload = require_object(payload)
    moved = 0
    if payload.get("items"):
        distribute_savings(connection, {**payload, "date": f"{year:04d}-12-31"}, viewer, closing=True)
        moved = sum(item["amount_minor"] for item in payload["items"])
    return close_year(connection, year, moved)


def distribute(connection: sqlite3.Connection, viewer: access.Viewer | None, payload: object) -> dict[str, object]:
    access.check_manager(viewer)
    return distribute_savings(connection, payload, viewer)


def distribute_savings(connection: sqlite3.Connection, payload: object, viewer: access.Viewer | None, closing: bool = False) -> dict[str, object]:
    """Kasadaki parayı birikim kutularına ayırır: her kutu için kasa hesabından kutunun hesabına bir transfer.
    Hepsi birlikte kaydedilir; henüz kutusu olmayan hesap o kutuya bağlanır. Yıl kapanırken para kasa dışındaki bir
    hesaptan da çıkabilir."""
    payload = require_object(payload)

    def account_of(value: object, label: str) -> sqlite3.Row:
        clean_int(value, label, 1, 2**62)
        row = connection.execute("SELECT * FROM accounts WHERE id = ?", (value,)).fetchone()
        if row is None:
            raise ApiError(400, f"{label} bulunamadı")
        return row

    def check_closing_date(account: sqlite3.Row) -> None:
        if closing and account["track_balance"] and account["opening_date"] and payload["date"] < account["opening_date"]:
            raise ApiError(400, f"{account['name']}: kapanış tarihi hesap açılışından önce olamaz")

    source = account_of(payload.get("source_account_id"), "Kaynak hesap")
    check_closing_date(source)
    if closing and (source["kind"] == "kredi_karti" or source["saving_category_id"] is not None):
        raise ApiError(400, "Para, kredi kartı ya da birikim hesabı olmayan bir hesaptan aktarılır")
    if not closing and not source["is_kasa"]:
        raise ApiError(400, "Dağıtım bir aile kasası hesabından yapılır")
    items = payload.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 20:
        raise ApiError(400, "Dağıtılacak en az bir tutar girin")
    if closing:
        # Otomatik kapanış, izlenmeyen bakiyeden veya bugün/tarihinde yetersiz paradan aktarım yapmaz.
        # Kapanış ve bütün hedefler tek yazma işlemi: toplamı hiçbir hesap bağlantısını değiştirmeden denetle.
        if not source["active"] or not source["track_balance"]:
            raise ApiError(400, "Kapanış aktarımı için etkin ve bakiyesi izlenen bir kaynak hesap seçin")
        day = payload["date"]
        if source["opening_date"] and day < source["opening_date"]:
            raise ApiError(400, "Kapanış tarihi kaynak hesabın bakiye izleme tarihinden önce")
        closing_total = sum(clean_int(require_object(item).get("amount_minor"), "Tutar", 1, MAX_AMOUNT_MINOR) for item in items)
        for balance_day in (day, clock.today().isoformat()):
            if account_balance(connection, source, balance_day) < closing_total:
                raise ApiError(400, "Kaynak hesabın kapanış tarihindeki veya bugünkü bakiyesi bu aktarım için yetersiz")
    else:
        if not source["active"] or source["kind"] == "kredi_karti":
            raise ApiError(400, "Dağıtım için etkin, kredi kartı olmayan kasa hesabı seçin")
        day = payload.get("date")
        if not isinstance(day, str):
            raise ApiError(400, "Dağıtım tarihi zorunludur")
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            raise ApiError(400, "Dağıtım tarihi geçersiz") from None
        total = sum(clean_int(require_object(item).get("amount_minor"), "Tutar", 1, MAX_AMOUNT_MINOR) for item in items)
    # Aileden bağımsız yönetici hesabı üye değildir; kayıtlar ilk üyenin adına yazılır.
    member = viewer.id if viewer is not None and not viewer.account else access.first_member_id(connection)
    saved = savings_summary(connection, clock.today().isoformat()).get(str(payload.get("date"))[:7], {})
    if not closing:
        for item in items:
            if item.get("saved_minor") not in (None, saved.get(str(item.get("category_id")), 0)):
                raise ApiError(409, "Birisi az önce para ayırmış; güncel tutarlar için pencereyi yeniden açın")
        require_transfer_funds(connection, source, day, total)
    ids = []
    for item in items:
        item = require_object(item)
        clean_int(item.get("category_id"), "Birikim kutusu", 1, 2**62)
        category = connection.execute("SELECT * FROM categories WHERE id = ? AND active = 1", (item["category_id"],)).fetchone()
        if category is None or category["behavior"] not in SAVING_BEHAVIORS:
            raise ApiError(400, "Birikim kutusu bulunamadı")
        # İstemci o ay ayrılmış gördüğü tutarı gönderir; arada başka biri dağıttıysa para ikinci kez ayrılmaz.
        if item.get("saved_minor") not in (None, saved.get(str(category["id"]), 0)):
            raise ApiError(409, f"{category['name']} için az önce başka biri para ayırmış. Güncel tutarları görmek için pencereyi kapatıp yeniden açın.")
        account = account_of(item.get("account_id"), "Birikim hesabı")
        check_closing_date(account)
        if account["id"] == source["id"] or account["owner_member_id"] is not None or account["kind"] == "kredi_karti":
            raise ApiError(400, "Birikim hesabı, kaynaktan farklı bir aile hesabı olmalıdır")
        if account["saving_category_id"] not in (None, category["id"]):
            raise ApiError(400, f"{account['name']} başka bir birikim kutusunda")
        connection.execute("UPDATE accounts SET saving_category_id = ? WHERE id = ?", (category["id"], account["id"]))
        _, body = apply_write(connection, "POST", "transactions", None, {
            "title": f"{category['name']} birikimi"[:TEXT_LIMITS["title"]], "transaction_date": payload.get("date"),
            "amount_minor": item.get("amount_minor"), "transaction_type": "transfer", "member_id": member,
            "account_id": source["id"], "target_account_id": account["id"]}, viewer)
        ids.append(body["id"])
    return {"ids": ids}
