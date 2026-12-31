"""Database-row contract for the inactive account-currency candidate.

These helpers are intentionally not connected to production write paths yet.
A caller must perform existing ownership, year and version validation in the
same database transaction; this module supplies amount/unit validation only.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass

from access import ApiError
from account_currency import DatedRate, TransferQuote, convert_minor, currency, quote_transfer, rate_for
from fields import MAX_AMOUNT_MINOR, clean_int, parse_iso_date


# Every transaction row keeps legacy amount_minor in the family reporting unit.
# Native balance and card queries must instead consume the signed native legs.
METADATA = (
    "source_currency", "target_currency", "reporting_currency", "source_native_minor",
    "target_native_minor", "transfer_rate_micro", "transfer_rate_date",
    "source_reporting_rate_micro", "source_reporting_rate_date",
    "target_reporting_rate_micro", "target_reporting_rate_date", "target_reporting_minor",
)


@dataclass(frozen=True)
class MovementQuote:
    source_currency: str
    reporting_currency: str
    source_native_minor: int
    reporting_minor: int
    reporting_rate: DatedRate

    def row(self) -> dict[str, object]:
        return {
            **dict.fromkeys(METADATA),
            "source_currency": self.source_currency,
            "reporting_currency": self.reporting_currency,
            "source_native_minor": self.source_native_minor,
            "source_reporting_rate_micro": self.reporting_rate.rate_micro,
            "source_reporting_rate_date": self.reporting_rate.rate_date,
            "amount_minor": self.reporting_minor,
        }


def quote_movement(*, kind: str, source_currency: str, reporting_currency: str, day: str,
                   native_minor: int, reporting_rate: DatedRate | None = None,
                   opening_date: str | None = None) -> MovementQuote:
    """Expense refunds use a negative native amount; income must be positive."""
    if kind not in ("income", "expense"):
        raise ApiError(400, "Geçersiz hareket türü.")
    day_value = parse_iso_date(day, "İşlem tarihi")
    if opening_date and day_value < parse_iso_date(opening_date, "Açılış tarihi"):
        raise ApiError(400, "Hareket hesap açılışından önce olamaz.")
    clean_int(native_minor, "Yerel tutar", -MAX_AMOUNT_MINOR, MAX_AMOUNT_MINOR)
    if not native_minor or (kind == "income" and native_minor < 0):
        raise ApiError(400, "Hareket tutarı geçersiz.")
    used = rate_for(source_currency, reporting_currency, day, reporting_rate)
    report = convert_minor(native_minor, source_currency, reporting_currency, day, used)
    # Existing transaction storage and accounting require a nonzero report value.
    # Reject explicitly rather than making a real movement disappear from reports.
    if not report:
        raise ApiError(400, "Raporlama tutarı sıfıra yuvarlanıyor.")
    return MovementQuote(source_currency, reporting_currency, native_minor, report, used)


def transfer_row(quote: TransferQuote) -> dict[str, object]:
    if not quote.source_reporting_minor or not quote.target_reporting_minor:
        raise ApiError(400, "Raporlama tutarı sıfıra yuvarlanıyor.")
    return {
        "amount_minor": quote.source_reporting_minor,
        "source_currency": quote.source_currency,
        "target_currency": quote.target_currency,
        "reporting_currency": quote.reporting_currency,
        "source_native_minor": quote.source_minor,
        "target_native_minor": quote.target_minor,
        "transfer_rate_micro": quote.transfer_rate.rate_micro,
        "transfer_rate_date": quote.transfer_rate.rate_date,
        "source_reporting_rate_micro": quote.source_reporting_rate.rate_micro,
        "source_reporting_rate_date": quote.source_reporting_rate.rate_date,
        "target_reporting_rate_micro": quote.target_reporting_rate.rate_micro,
        "target_reporting_rate_date": quote.target_reporting_rate.rate_date,
        "target_reporting_minor": quote.target_reporting_minor,
    }


def _rate(row: Mapping, prefix: str) -> DatedRate:
    return DatedRate(row[prefix + "_rate_micro"], row[prefix + "_rate_date"])


def validate_row(row: Mapping, source: Mapping, target: Mapping | None, reporting: str) -> None:
    """Recalculate every persisted minor amount and verify its account association.

    Useful before restoring a candidate-format backup or after candidate writes.
    No silent metadata repair; absent legacy fields require a real migration.
    """
    reporting = currency(reporting)
    if row["source_currency"] != source["currency"] or row["reporting_currency"] != reporting:
        raise ApiError(400, "Para birimi bilgisi hesaplarla uyuşmuyor.")
    kind = row["transaction_type"]
    if kind == "transfer":
        if target is None or source["id"] == target["id"] or row["target_currency"] != target["currency"]:
            raise ApiError(400, "Para birimi bilgisi hedef hesapla uyuşmuyor.")
        expected = transfer_row(quote_transfer(
            source_currency=source["currency"], target_currency=target["currency"], reporting_currency=reporting,
            transaction_date=row["transaction_date"], source_minor=row["source_native_minor"],
            target_minor=row["target_native_minor"], transfer_rate=_rate(row, "transfer"),
            source_reporting_rate=_rate(row, "source_reporting"), target_reporting_rate=_rate(row, "target_reporting"),
        ))
    else:
        if target is not None:
            raise ApiError(400, "Hedef hesap yalnız transferde kullanılabilir.")
        expected = quote_movement(
            kind=kind, source_currency=source["currency"], reporting_currency=reporting,
            day=row["transaction_date"], native_minor=row["source_native_minor"],
            reporting_rate=_rate(row, "source_reporting"),
        ).row()
    if any(type(row[key]) is not type(wanted) or row[key] != wanted for key, wanted in expected.items()):
        raise ApiError(400, "Saklanan tutar ve kur bilgisi uyuşmuyor.")


def check_candidate_ledger(connection: sqlite3.Connection) -> None:
    """Validate a candidate database without changing a byte of financial data.

    Legacy rows without account IDs remain denominated in the family currency,
    matching the original migration semantics. New write paths must require IDs.
    """
    base_row = connection.execute("SELECT currency FROM household WHERE id=1").fetchone()
    base = currency(base_row[0] if base_row else "TRY")
    accounts = {row["id"]: dict(row) for row in connection.execute("SELECT * FROM accounts")}
    for account in accounts.values():
        account["currency"] = currency(account["currency"] or base)
    for row in connection.execute("SELECT * FROM transactions"):
        source = accounts.get(row["account_id"], {"id": row["account_id"], "currency": base})
        target = accounts.get(row["target_account_id"])
        if row["transaction_type"] == "transfer" and target is None:
            # A historical orphan has no local target balance. It must not
            # masquerade as a valid cross-currency record in a candidate backup.
            if row["target_currency"] not in (None,base):
                raise ApiError(400, "Geçmiş transferin hedef para birimi bilinmiyor.")
            target = {"id": row["target_account_id"], "currency": base}
        if all(row[field] is None for field in METADATA):
            if (source["currency"] not in (None,base) or (target is not None and target["currency"] not in (None,base))):
                raise ApiError(400,"Döviz hareketinin para birimi bilgisi eksik.")
            # Generated base-only transactions retain the old amount_minor contract.
            continue
        validate_row(dict(row), source, target, base)


def native_movements(connection: sqlite3.Connection, account_id: int, start: str, end: str) -> int:
    """Native transaction effects only; investment trade cash is a distinct consumer."""
    if parse_iso_date(start, "Başlangıç") > parse_iso_date(end, "Bitiş"):
        return 0
    account=connection.execute("SELECT * FROM accounts WHERE id=?",(account_id,)).fetchone()
    if account is None:
        raise ApiError(400, "Hesap bulunamadı.")
    foreign=is_foreign_account(connection,account)
    if connection.execute("""
            SELECT 1 FROM transactions
            WHERE transaction_date BETWEEN :start AND :end
              AND ((account_id=:id AND source_native_minor IS NULL) OR
                  (transaction_type='transfer' AND target_account_id=:id AND target_native_minor IS NULL))
              AND (:foreign OR reporting_currency IS NOT NULL)
            LIMIT 1""", {"id": account_id, "start": start, "end": end,"foreign":foreign}).fetchone():
        raise ApiError(409, "Yerel tutar bilgisi eksik; bakiye hesaplanamıyor.")
    return connection.execute("""
        SELECT COALESCE(SUM(CASE
            WHEN transaction_type = 'income' AND account_id = :id THEN COALESCE(source_native_minor,amount_minor)
            WHEN transaction_type IN ('expense', 'transfer') AND account_id = :id THEN -COALESCE(source_native_minor,amount_minor)
            WHEN transaction_type = 'transfer' AND target_account_id = :id THEN COALESCE(target_native_minor,amount_minor)
            ELSE 0 END),0)
        FROM transactions
        WHERE transaction_date BETWEEN :start AND :end
          AND (account_id = :id OR target_account_id = :id)
        """, {"id": account_id, "start": start, "end": end}).fetchone()[0]

def candidate_schema(connection: sqlite3.Connection) -> bool:
    return "currency" in {row[1] for row in connection.execute("PRAGMA table_info(accounts)")}


def effective_account_currency(connection: sqlite3.Connection, account: Mapping) -> str:
    row=connection.execute("SELECT currency FROM household WHERE id=1").fetchone()
    base=currency(row[0] if row else "TRY")
    account=dict(account)
    unit=account.get("currency")
    return base if unit is None else currency(unit)


def is_foreign_account(connection: sqlite3.Connection, account: Mapping | None) -> bool:
    if account is None:
        return False
    raw=dict(account).get("currency")
    if raw is None:
        return False  # Old schemas and generated base-only accounts.
    row=connection.execute("SELECT currency FROM household WHERE id=1").fetchone()
    base=currency(row[0] if row else "TRY")
    return currency(raw)!=base

def is_foreign_transfer(row: Mapping) -> bool:
    data=dict(row)
    report=data.get("reporting_currency")
    return (data.get("transaction_type")=="transfer" and report is not None
            and (data.get("source_currency")!=report or data.get("target_currency")!=report))


def account_has_foreign_transfer(connection: sqlite3.Connection, account_id: int) -> bool:
    if not candidate_schema(connection):
        return False
    return bool(connection.execute("SELECT 1 FROM transactions WHERE transaction_type='transfer' "
                                   "AND (account_id=? OR target_account_id=?) AND reporting_currency IS NOT NULL "
                                   "AND (source_currency<>reporting_currency OR target_currency<>reporting_currency) LIMIT 1",
                                   (account_id,account_id)).fetchone())

def is_foreign_movement(row: Mapping) -> bool:
    data=dict(row)
    report=data.get("reporting_currency")
    return report is not None and (data.get("source_currency")!=report or
                                   (data.get("target_currency") not in (report,None)))
