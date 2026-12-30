"""Opt-in simple interest estimate; never creates a ledger movement."""

from __future__ import annotations

import json
from datetime import date

from access import ApiError
from fields import MAX_AMOUNT_MINOR, clean_date, clean_int, div_round, require_object

KINDS = {"kredi_karti": "card_late", "banka": "term_deposit", "birikim": "term_deposit"}
RULE_FIELDS = {"kind", "principal_minor", "annual_rate_bp", "start_date", "end_date", "day_basis", "withholding_bp"}


def validate_rule(value: object, kind: str, tracked: bool, opening_date: str | None) -> dict | None:
    if value is None:
        return None
    value = require_object(value)
    if not tracked or kind not in KINDS or value.get("kind") != KINDS[kind]:
        raise ApiError(400, "Faiz tahmini yalnız izlenen uygun hesapta tanımlanabilir")
    if set(value) - RULE_FIELDS:
        raise ApiError(400, "Faiz tahmini alanları geçersiz")
    principal = clean_int(value.get("principal_minor"), "Faiz anaparası", 1, MAX_AMOUNT_MINOR)
    rate = clean_int(value.get("annual_rate_bp"), "Yıllık faiz (baz puan)", 0, 100_000)
    start = clean_date(value.get("start_date"), "Faiz başlangıcı")
    end = clean_date(value.get("end_date"), "Faiz bitişi")
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days
    if not 1 <= days <= 3660 or (opening_date and start < opening_date):
        raise ApiError(400, "Faiz dönemi açılış tarihinden önce başlayamaz ve 1-3660 gün olmalıdır")
    basis = value.get("day_basis")
    if type(basis) is not int or basis not in (360, 365, 366):
        raise ApiError(400, "Faiz gün esası 360, 365 veya 366 olmalıdır")
    tax = clean_int(value.get("withholding_bp", 0), "Stopaj (baz puan)", 0, 10_000)
    if kind == "kredi_karti" and tax:
        raise ApiError(400, "Kart faiz tahmininde stopaj uygulanmaz")
    if div_round(principal * rate * days, 10_000 * basis) > MAX_AMOUNT_MINOR:
        raise ApiError(400, "Faiz tahmini izin verilen üst sınırı aşıyor")
    return {"kind": KINDS[kind], "principal_minor": principal, "annual_rate_bp": rate,
            "start_date": start, "end_date": end, "day_basis": basis, "withholding_bp": tax}


def decode_rule(raw: str | None, kind: str, tracked: bool, opening_date: str | None) -> dict | None:
    if raw is None:
        return None
    try:
        rule = json.loads(raw)
    except (ValueError, TypeError):
        raise ApiError(400, "Faiz tahmini kaydı geçersiz") from None
    if rule is None:
        raise ApiError(400, "Faiz tahmini kaydı geçersiz")
    return validate_rule(rule, kind, tracked, opening_date)


def encode_rule(rule: dict | None) -> str | None:
    return None if rule is None else json.dumps(rule, separators=(",", ":"), sort_keys=True)


def estimate(rule: dict, as_of: date) -> dict:
    # Half-open [start,end): no days on start, no accrual beyond maturity; simple interest.
    start, end = date.fromisoformat(rule["start_date"]), date.fromisoformat(rule["end_date"])
    days = max(0, (min(as_of, end) - start).days)
    gross = div_round(rule["principal_minor"] * rule["annual_rate_bp"] * days, 10_000 * rule["day_basis"])
    withheld = div_round(gross * rule["withholding_bp"], 10_000)
    return {**rule, "elapsed_days": days, "gross_minor": gross, "withholding_minor": withheld,
            "net_minor": gross - withheld, "as_of_date": as_of.isoformat(), "matured": as_of >= end}
