"""Private bank/cash FX transfer validation.

Scope intentionally excludes cards, joint cash, goals, investments, settlement,
installments and recurring writes. Integrate this with the existing generic
write authorization/transaction/undo pipeline only after all read paths are
currency-aware. This module itself never modifies production data.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping

import clock
from access import ApiError
from account_currency import DatedRate, quote_transfer
from currency_ledger import quote_movement, transfer_row, is_foreign_account
from currency_projection import base_currency, tracked_balance, valuation
from fields import ensure_year_open, parse_iso_date

NO_RATE = ("Bu para biriminin o güne ait kuru girilmemiş. Kuru, Yatırımlar'daki \"Fiyat / kur gir\" ile yönetici ya da"
           " aile ayarlarını değiştirebilen bir üye yazar; sonra yeniden deneyin.")


def bank_transfer_eligible(account: Mapping) -> bool:
    """Non-sensitive account capability; record linkage is checked separately."""
    return (account["kind"] in ("banka","nakit") and bool(account["track_balance"]) and bool(account["active"])
            and account["owner_member_id"] is not None and not account["is_kasa"]
            and account["saving_category_id"] is None and bool(account["opening_date"]))


def linked_bank_ids(connection: sqlite3.Connection) -> set[int]:
    """Same linked-record policy as bank_account, batched for selectors.

    Recurring payments stay in the family currency and never touch the FX record, so they do not block the account.
    """
    return {row[0] for row in connection.execute(
        "SELECT account_id FROM assets UNION SELECT account_id FROM goals") if row[0] is not None}


def bank_account(connection: sqlite3.Connection, account: Mapping) -> None:
    """Keep unsupported purposes and nontracked/joint accounts out of this first scope."""
    if not bank_transfer_eligible(account):
        raise ApiError(409,"Döviz transferi için etkin, bakiyesi izlenen kişisel banka/nakit hesapları gerekir.")
    if not account["opening_date"]:
        raise ApiError(409,"Hesap açılış tarihi zorunludur.")
    for table, col in (("assets","account_id"),("goals","account_id")):
        if connection.execute(f"SELECT 1 FROM {table} WHERE {col}=? LIMIT 1",(account["id"],)).fetchone():
            raise ApiError(409,"Bağlı kayıtları olan hesaplarda döviz transferi desteklenmiyor.")


def supplied_rate(payload: Mapping, prefix: str) -> DatedRate | None:
    micro=payload.get(prefix+"_rate_micro")
    day=payload.get(prefix+"_rate_date")
    if micro is None and day is None:
        return None
    if micro is None or day is None:
        raise ApiError(400,"Kur ve kur tarihi zorunludur.")
    return DatedRate(micro,day)


def minimum_native_balance(connection: sqlite3.Connection, account: Mapping, since: str, until: str) -> int:
    """Minimum end-day balance over the historical interval.

    A backdated transfer may change each subsequent balance. Reject if adding
    it would overdraw any known end-of-day balance.
    """
    start=tracked_balance(connection,account,since)
    if start is None:
        raise ApiError(409,"Kaynak hesabın bakiyesi izlenmiyor.")
    rows=connection.execute("""
        SELECT transaction_date,SUM(CASE
            WHEN transaction_type='income' AND account_id=:id THEN COALESCE(source_native_minor,amount_minor)
            WHEN transaction_type IN ('expense','transfer') AND account_id=:id THEN -COALESCE(source_native_minor,amount_minor)
            WHEN transaction_type='transfer' AND target_account_id=:id THEN COALESCE(target_native_minor,amount_minor)
            ELSE 0 END),SUM(CASE
            WHEN account_id=:id AND source_native_minor IS NULL AND (:foreign OR reporting_currency IS NOT NULL) THEN 1
            WHEN transaction_type='transfer' AND target_account_id=:id AND target_native_minor IS NULL AND (:foreign OR reporting_currency IS NOT NULL) THEN 1
            ELSE 0 END)
        FROM transactions
        WHERE transaction_date>:since AND transaction_date<=:until AND (account_id=:id OR target_account_id=:id)
        GROUP BY transaction_date ORDER BY transaction_date
        """,{"id":account["id"],"since":since,"until":until,"foreign":is_foreign_account(connection,account)})
    running=minimum=start
    for _,change,missing in rows:
        if missing:
            raise ApiError(409,"Yerel bakiye hesaplanamıyor.")
        running+=change
        minimum=min(minimum,running)
    return minimum


def preview_bank_transfer(connection: sqlite3.Connection, payload: Mapping, source: Mapping, target: Mapping) -> dict[str, object]:
    """Return a consistent ledger payload, including both local and reporting legs."""
    if payload.get("transaction_type")!="transfer":
        raise ApiError(400,"Yalnız transfer desteklenir.")
    if (payload.get("repeat") not in (None,"","none") or payload.get("installments") not in (None,1)
            or payload.get("splits") is not None or payload.get("refund_of") is not None):
        raise ApiError(400,"Bu transfer tek açık işlem olmalıdır.")
    bank_account(connection,source)
    bank_account(connection,target)
    if source["id"]==target["id"] or source["owner_member_id"]!=target["owner_member_id"]:
        raise ApiError(409,"Döviz transferi yalnız aynı üyeye ait iki hesap arasında desteklenir.")
    if (type(payload.get("account_id")) is not int or payload.get("account_id") != source["id"]
            or type(payload.get("target_account_id")) is not int or payload.get("target_account_id") != target["id"]):
        raise ApiError(400,"Seçilen hesaplar transferle eşleşmelidir.")
    if type(payload.get("member_id")) is not int or payload.get("member_id")!=source["owner_member_id"]:
        raise ApiError(400,"Transfer üyesi iki hesabın da sahibi olmalıdır.")
    day=payload.get("transaction_date")
    parse_iso_date(day,"Transfer tarihi")
    today=clock.today().isoformat()
    if day>today:
        raise ApiError(400,"İleri tarihli döviz transferi desteklenmiyor.")
    ensure_year_open(connection,day)
    base=base_currency(connection)
    if source["currency"]==base and target["currency"]==base:
        raise ApiError(400,"Aynı baz para birimi için normal transferi kullanın.")
    values=transfer_row(quote_transfer(
        source_currency=source["currency"],target_currency=target["currency"],reporting_currency=base,
        transaction_date=day,source_minor=payload.get("source_native_minor"),
        target_minor=payload.get("target_native_minor"),transfer_rate=supplied_rate(payload,"transfer"),
        source_reporting_rate=supplied_rate(payload,"source_reporting"),target_reporting_rate=supplied_rate(payload,"target_reporting"),
        source_opening_date=source["opening_date"],target_opening_date=target["opening_date"]))
    if payload.get("amount_minor")!=values["amount_minor"] or type(payload.get("amount_minor")) is not int:
        raise ApiError(400,"Rapor tutarı hesaplanan kaynak tutarına eşit olmalıdır.")
    # A mark-to-market quote must exist at the movement date. Explicit execution
    # rates are not automatically written into historical market-rate rows.
    for account in (source,target):
        if valuation(connection,100,account["currency"],day).reporting_minor is None:
            raise ApiError(409,NO_RATE)
    if minimum_native_balance(connection,source,day,today)<values["source_native_minor"]:
        raise ApiError(409,"Etkilenen dönemde yeterli yerel bakiye yok.")
    return values

def preview_foreign_movement(connection: sqlite3.Connection, payload: Mapping, account: Mapping) -> dict[str, object]:
    kind=payload.get("transaction_type")
    if kind not in ("income","expense") or payload.get("refund_of") is not None:
        raise ApiError(409,"Bu kapsamda yalnız tekil gelir ve gider desteklenir.")
    if payload.get("repeat") not in (None,"","none") or payload.get("splits") is not None or payload.get("installments") not in (None,1):
        raise ApiError(409,"Bölünmüş, taksitli ve tekrar eden döviz işlemleri desteklenmiyor.")
    bank_account(connection,account)
    if type(payload.get("account_id")) is not int or payload["account_id"]!=account["id"] or payload.get("target_account_id") is not None:
        raise ApiError(400,"Kaynak hesap hareketle eşleşmelidir.")
    if type(payload.get("member_id")) is not int or payload["member_id"]!=account["owner_member_id"]:
        raise ApiError(400,"İşlem üyesi hesabın sahibi olmalıdır.")
    day=payload.get("transaction_date")
    parse_iso_date(day,"İşlem tarihi")
    today=clock.today().isoformat()
    if day>today:
        raise ApiError(400,"İleri tarihli döviz işlemi desteklenmiyor.")
    ensure_year_open(connection,day)
    if not isinstance(payload.get("source_native_minor"),int) or isinstance(payload.get("source_native_minor"),bool) or payload["source_native_minor"]<=0:
        raise ApiError(400,"Pozitif yerel tutar gereklidir.")
    values=quote_movement(kind=kind,source_currency=account["currency"],reporting_currency=base_currency(connection),
             day=day,native_minor=payload["source_native_minor"],reporting_rate=supplied_rate(payload,"source_reporting"),
             opening_date=account["opening_date"]).row()
    if payload.get("amount_minor")!=values["amount_minor"] or type(payload.get("amount_minor")) is not int:
        raise ApiError(400,"Rapor tutarı hesaplanan kaynak tutarına eşit olmalıdır.")
    if valuation(connection,100,account["currency"],day).reporting_minor is None:
        raise ApiError(409,NO_RATE)
    if kind=="expense" and minimum_native_balance(connection,account,day,today)<values["source_native_minor"]:
        raise ApiError(409,"Etkilenen dönemde yeterli yerel bakiye yok.")
    return values

def check_restored_scope(connection: sqlite3.Connection) -> None:
    """Reject candidate-format backup data that could bypass the first-scope invariants."""
    from currency_ledger import check_candidate_ledger, is_foreign_movement, is_foreign_transfer
    check_candidate_ledger(connection)
    base=base_currency(connection)
    accounts={row["id"]:dict(row) for row in connection.execute("SELECT * FROM accounts")}
    for account in accounts.values():
        account["currency"]=account["currency"] or base
    def eligible(account):
        return (account is not None and account["kind"] in ("banka","nakit") and account["track_balance"]
                and account["owner_member_id"] is not None and not account["is_kasa"] and
                account["saving_category_id"] is None and account["opening_date"])
    native={}
    for account in accounts.values():
        if account["currency"]!=base:
            if (not eligible(account) or account["opening_balance_minor"]!=0
                    or account.get("interest_rule") is not None):
                raise ApiError(400,"Yedekte desteklenmeyen döviz hesabı var.")
            for table,col in (("assets","account_id"),("goals","account_id"),("recurring","account_id"),("recurring","target_account_id")):
                if connection.execute(f"SELECT 1 FROM {table} WHERE {col}=? LIMIT 1",(account["id"],)).fetchone():
                    raise ApiError(400,"Döviz hesabına desteklenmeyen kayıt bağlı.")
            if connection.execute("SELECT 1 FROM sqlite_master WHERE name='interest_postings'").fetchone() and connection.execute("SELECT 1 FROM interest_postings WHERE account_id=? LIMIT 1",(account["id"],)).fetchone():
                raise ApiError(400,"Yedekte döviz hesabına faiz kaydı bağlı.")
            native[account["id"]]={}
    refunded_ids = {row[0] for row in connection.execute(
        "SELECT DISTINCT refund_of FROM transactions WHERE refund_of IS NOT NULL")}
    for row in connection.execute("SELECT * FROM transactions ORDER BY transaction_date,id"):
        if not is_foreign_movement(row):
            continue
        # Older edited rows may contain links that the new FX write path rejects.
        # Preserve the backup as supplied, never silently strip links or alter amounts.
        if row["recurring_id"] is not None:
            raise ApiError(400, "Yedekte tekrar kuralına bağlı döviz işlemi var; bağlantıyı kaynakta düzeltin.")
        if row["refund_of"] is not None or row["id"] in refunded_ids:
            raise ApiError(400, "Yedekte iade bağlantısı olan döviz işlemi var; bağlantıyı kaynakta düzeltin.")
        source=accounts.get(row["account_id"])
        target=accounts.get(row["target_account_id"])
        if (not eligible(source) or row["member_id"]!=source["owner_member_id"]
            or any(row[field] is not None for field in ("recurring_id","split_group","installment_group","refund_of"))):
            raise ApiError(400,"Yedekte desteklenmeyen döviz hareketi var.")
        day=row["transaction_date"]
        if day<source["opening_date"]:
            raise ApiError(400,"Döviz kaydı hesabın açılışından önce.")
        if is_foreign_transfer(row):
            if (not eligible(target) or target["owner_member_id"]!=source["owner_member_id"] or day<target["opening_date"]):
                raise ApiError(400,"Yedekte desteklenmeyen döviz transfer hedefi var.")
        elif row["transaction_type"] not in ("income","expense") or row["source_native_minor"]<=0:
            raise ApiError(400,"Yedekte desteklenmeyen döviz hareket türü var.")
        for account in (source,target):
            if account is None or account["currency"]==base:
                continue
            if valuation(connection,100,account["currency"],day).reporting_minor is None:
                raise ApiError(400,"Yedekte geçmiş değerleme kuru eksik.")
        if source["id"] in native:
            by_day=native[source["id"]]
            by_day[day]=by_day.get(day,0)+row["source_native_minor"]*(1 if row["transaction_type"]=="income" else -1)
        if target is not None and target["id"] in native:
            by_day=native[target["id"]]
            by_day[day]=by_day.get(day,0)+row["target_native_minor"]
    for daily in native.values():
        balance=0
        for day in sorted(daily):
            balance+=daily[day]
            if balance<0:
                raise ApiError(400,"Yedekte döviz hesabı bakiyesi eksiye düşüyor.")
