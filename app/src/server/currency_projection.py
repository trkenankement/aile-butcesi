"""Read-side projection for native balances and date-specific reporting.

Native balances and date-specific report valuations are deliberately distinct.
Missing rates never make a foreign balance zero. No external price lookup.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from collections.abc import Iterable, Mapping

from access import ApiError
from account_currency import DatedRate, currency, rate_for
from currency_ledger import candidate_schema, native_movements
from fields import clean_int, div_round, parse_iso_date
from market import MICRO

MAX_SAFE_MINOR = 2**53 - 1


@dataclass(frozen=True)
class BalanceValue:
    currency: str
    native_minor: int
    reporting_currency: str
    reporting_minor: int | None
    rate_micro: int | None
    rate_date: str | None
    problem: str | None = None


def base_currency(connection: sqlite3.Connection) -> str:
    row = connection.execute("SELECT currency FROM household WHERE id = 1").fetchone()
    return currency(row[0] if row else "TRY")


def value_with_rate(native_minor: int, unit: str, base: str, as_of: str, rate: Mapping | None) -> BalanceValue:
    """Pure conversion of a date-matched rate already loaded by the caller."""
    parse_iso_date(as_of,"Değerleme tarihi")
    unit,base=currency(unit),currency(base)
    clean_int(native_minor,"Bakiye",-MAX_SAFE_MINOR,MAX_SAFE_MINOR)
    if unit==base:
        return BalanceValue(unit,native_minor,base,native_minor,MICRO,as_of)
    if not native_minor:
        return BalanceValue(unit,0,base,0,None,None)
    if rate is None:
        return BalanceValue(unit,native_minor,base,None,None,None,"missing_rate")
    used=rate_for(unit,base,as_of,DatedRate(rate["rate_micro"],rate["rate_date"]))
    result=div_round(native_minor*used.rate_micro,MICRO)
    if abs(result) > MAX_SAFE_MINOR:
        # A historical quote may be out of range despite valid original ledger amounts.
        # Keep the exact local balance; never return an unsafe JSON integer or zero.
        return BalanceValue(unit,native_minor,base,None,used.rate_micro,used.rate_date,"out_of_range")
    return BalanceValue(unit,native_minor,base,result,used.rate_micro,used.rate_date)


def valuation(connection: sqlite3.Connection, native_minor: int, unit: str, as_of: str) -> BalanceValue:
    """Value the balance at the latest known rate on or before its date."""
    unit=currency(unit)
    parse_iso_date(as_of,"Değerleme tarihi")
    base=base_currency(connection)
    rate=connection.execute("SELECT rate_micro,rate_date FROM fx_rates WHERE currency=? AND rate_date<=? ORDER BY rate_date DESC LIMIT 1",
                            (unit,as_of)).fetchone() if unit!=base and native_minor else None
    return value_with_rate(native_minor,unit,base,as_of,rate)


def validate_market_rate(connection: sqlite3.Connection, unit: str, day: str, rate_micro: int, today: str) -> None:
    """Reject a manual rate that would overflow a known native account valuation.

    Evaluate the interval governed by this quote (through the day before the next
    quote) and every dated movement in that interval, including inactive accounts.
    No balances, transaction amounts or rates are modified by this check.
    """
    if not candidate_schema(connection):
        return
    next_rate = connection.execute("SELECT MIN(rate_date) FROM fx_rates WHERE currency=? AND rate_date>?",
                                   (unit,day)).fetchone()[0]
    end = min(today, (date.fromisoformat(next_rate)-timedelta(days=1)).isoformat()) if next_rate else today
    for account in connection.execute("SELECT * FROM accounts WHERE track_balance=1 AND currency=?", (unit,)):
        start = max(day, account["opening_date"] or day)
        if start > end:
            continue
        amount = tracked_balance(connection, dict(account), start)
        if amount is None:
            continue
        def check(value):
            if abs(div_round(value*rate_micro,MICRO)) > MAX_SAFE_MINOR:
                raise ApiError(400, "Kur bu hesabın değerlemesini güvenli sayısal sınırın dışına çıkarıyor.")
        check(amount)
        for _, change in connection.execute("""
                SELECT transaction_date, SUM(CASE
                    WHEN transaction_type='income' AND account_id=:id THEN source_native_minor
                    WHEN transaction_type IN ('expense','transfer') AND account_id=:id THEN -source_native_minor
                    WHEN transaction_type='transfer' AND target_account_id=:id THEN target_native_minor
                    ELSE 0 END)
                FROM transactions WHERE transaction_date>:start AND transaction_date<=:end
                AND (account_id=:id OR target_account_id=:id)
                GROUP BY transaction_date ORDER BY transaction_date
                """, {"id":account["id"],"start":start,"end":end}):
            if change is None:
                raise ApiError(409, "Yerel tutar bilgisi eksik; bakiye hesaplanamıyor.")
            amount += change
            check(amount)


def reporting_total(values: Iterable[BalanceValue], expected_base: str) -> dict[str, object]:
    """Report known subtotal, per-currency native totals and completeness separately."""
    expected_base = currency(expected_base)
    native: dict[str,int] = {}
    missing: set[str] = set()
    known = 0
    for item in values:
        if item.reporting_currency != expected_base:
            raise ApiError(400, "Farklı raporlama para birimleri toplanamaz.")
        native[item.currency] = native.get(item.currency,0)+item.native_minor
        if item.reporting_minor is None:
            missing.add(item.currency)
        else:
            known += item.reporting_minor
    for total in (*native.values(),known):
        clean_int(total,"Toplam",-MAX_SAFE_MINOR,MAX_SAFE_MINOR)
    return {
        "reporting_currency":expected_base,
        "reporting_total_minor":None if missing else known,
        "known_subtotal_minor":known,
        "native_totals":native,
        "missing_currencies":sorted(missing),
        "complete":not missing,
    }


def tracked_balance(connection: sqlite3.Connection, account: Mapping, as_of: str) -> int | None:
    """Compute transaction-native balance with explicit unsupported trade guard.

    Foreign linked investment trades have their own native conversion policy;
    until that is implemented the candidate cannot silently count them.
    """
    if not account["track_balance"]:
        return None
    day = parse_iso_date(as_of,"Bakiye tarihi")
    start=account["opening_date"]
    if start and parse_iso_date(start,"Açılış tarihi")>day:
        return 0
    if connection.execute("SELECT 1 FROM assets a JOIN investment_trades t ON t.asset_id=a.id "
                          "WHERE a.account_id=? AND t.trade_date<=? LIMIT 1",(account["id"],as_of)).fetchone():
        raise ApiError(409,"Döviz hesabında bağlı yatırım nakdi desteklenmiyor.")
    balance=account["opening_balance_minor"]+native_movements(connection,account["id"],start or "2000-01-01",as_of)
    return clean_int(balance,"Yerel bakiye",-MAX_SAFE_MINOR,MAX_SAFE_MINOR)


def tracked_value(connection: sqlite3.Connection, account: Mapping, as_of: str) -> BalanceValue | None:
    result=tracked_balance(connection,account,as_of)
    return None if result is None else valuation(connection,result,account["currency"],as_of)
