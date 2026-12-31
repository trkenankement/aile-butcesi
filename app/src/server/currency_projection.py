"""Read-side projection for the inactive account currency migration candidate.

Native balances and date-specific report valuations are deliberately distinct.
Missing rates never make a foreign balance zero. No external price lookup.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from collections.abc import Iterable, Mapping

from access import ApiError
from account_currency import DatedRate, currency, rate_for
from currency_ledger import native_movements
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
        return BalanceValue(unit,native_minor,base,None,None,None)
    used=rate_for(unit,base,as_of,DatedRate(rate["rate_micro"],rate["rate_date"]))
    result=div_round(native_minor*used.rate_micro,MICRO)
    clean_int(result,"Raporlama bakiyesi",-MAX_SAFE_MINOR,MAX_SAFE_MINOR)
    return BalanceValue(unit,native_minor,base,result,used.rate_micro,used.rate_date)


def valuation(connection: sqlite3.Connection, native_minor: int, unit: str, as_of: str) -> BalanceValue:
    """Value the balance at the latest known rate on or before its date."""
    unit=currency(unit)
    parse_iso_date(as_of,"Değerleme tarihi")
    base=base_currency(connection)
    rate=connection.execute("SELECT rate_micro,rate_date FROM fx_rates WHERE currency=? AND rate_date<=? ORDER BY rate_date DESC LIMIT 1",
                            (unit,as_of)).fetchone() if unit!=base and native_minor else None
    return value_with_rate(native_minor,unit,base,as_of,rate)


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
