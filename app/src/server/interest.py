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

# Onay ve kayıt: mevcut tahmin kuralını değiştirerek yeni bir geçmiş dönem açılamaz.
import hashlib
import re
from datetime import timedelta
import access
import clock
from balances import account_balance, card_summary, statement_cuts
from fields import ensure_year_open, clean_int


def permitted_account(connection, viewer, account_id):
    account_id = clean_int(account_id, "Hesap", 1, 2**62)
    raw = connection.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone()
    if raw is None or (viewer is not None and not viewer.sees_account(account_id)):
        raise ApiError(404, "Hesap bulunamadı")
    account = dict(raw)
    from currency_ledger import is_foreign_account
    if is_foreign_account(connection,account):
        raise ApiError(409,"Döviz hesabında faiz kuralı desteklenmiyor.")
    owner = account["owner_member_id"]
    if viewer is not None and not viewer.owns(owner):
        raise ApiError(403, access.DENIED)
    if not account["active"] or not account["track_balance"] or account["is_kasa"] or owner is None:
        raise ApiError(400, "Faiz kaydı yalnız aktif, izlenen, kişisel hesapta yapılabilir")
    if not connection.execute("SELECT 1 FROM members WHERE id=? AND active=1", (owner,)).fetchone():
        raise ApiError(400, "Faiz hesabının sahibi etkin olmalıdır")
    return account


def prior_period(connection, account_id, start, end):
    return connection.execute(
        "SELECT * FROM interest_postings WHERE account_id=? AND period_start < ? AND period_end > ? ORDER BY id LIMIT 1",
        (account_id, end, start)).fetchone()


def principal_days(connection, account, rule, end):
    start = date.fromisoformat(rule["start_date"])
    principal = rule["principal_minor"]
    days = (end - start).days
    if days <= 0:
        return 0
    if rule["kind"] == "card_late":
        if account["payment_day"] is None:
            raise ApiError(400, "Kart gecikme faizi için ödeme günü gereklidir")
        summary = card_summary(connection, account, start)
        last_is_overdue = bool(summary["due_date"] and summary["due_date"] < start.isoformat())
        overdue = summary["remaining_minor"] if last_is_overdue else summary["overdue_minor"]
        # Yalnız gecikmiş ekstrenin kesimine dahil olmuş faizleri anaparadan çıkar.
        # Daha yeni (henüz vadesi gelmemiş) faiz, bu borcun zaten parçası değildir.
        overdue_cut = summary["statement_date"] if last_is_overdue else statement_cuts(account["statement_day"], start)[-3].isoformat()
        earlier_interest = connection.execute(
            "SELECT COALESCE(SUM(net_minor),0) FROM interest_postings WHERE account_id=? AND kind='card_late' AND posted_date <= ?",
            (account["id"], overdue_cut)).fetchone()[0]
        if principal > max(0, overdue - earlier_interest):
            raise ApiError(400, "Faiz anaparası başlangıç günündeki uygun gecikmiş kart borcunu aşıyor")
        # Sabit eski borç yöntemi: daha sonraki ödeme, gelir ve iadeler bu borcu azaltır; yeni harcamalar
        # anaparayı artırmaz. Başlangıç günündeki hareketler başlangıç borcunda zaten hesaba katılmıştır.
        credits = {day: amount for day, amount in connection.execute("""
            SELECT transaction_date, SUM(CASE WHEN transaction_type='transfer' AND target_account_id=? THEN amount_minor
                   WHEN transaction_type='income' AND account_id=? THEN amount_minor
                   WHEN transaction_type='expense' AND account_id=? AND amount_minor<0 THEN -amount_minor ELSE 0 END)
            FROM transactions WHERE transaction_date > ? AND transaction_date < ?
            AND (account_id=? OR target_account_id=?) GROUP BY transaction_date
            """, (account["id"], account["id"], account["id"], start.isoformat(), end.isoformat(), account["id"], account["id"]))}
        total = 0
        for step in range(days):
            principal = max(0, principal - credits.get((start + timedelta(days=step)).isoformat(), 0))
            total += principal
        return total
    # Vadeli hesap sabit anapara. Değişen anapara veya bağlantılı yatırım nakit hareketi bu basit modelde
    # otomatik olarak tahmin edilmez. Her günün gerçek gün sonu bakiyesi anaparayı karşılamalıdır.
    if connection.execute("SELECT 1 FROM assets WHERE account_id=?", (account["id"],)).fetchone():
        raise ApiError(400, "Bağlı yatırımı olan hesapta sabit vadeli faiz kaydı desteklenmiyor")
    balance = account_balance(connection, account, start.isoformat())
    changes = {day: amount for day, amount in connection.execute("""
        SELECT transaction_date, SUM(CASE WHEN transaction_type='income' AND account_id=? THEN amount_minor
               WHEN transaction_type IN ('expense','transfer') AND account_id=? THEN -amount_minor
               WHEN transaction_type='transfer' AND target_account_id=? THEN amount_minor ELSE 0 END)
        FROM transactions WHERE transaction_date > ? AND transaction_date < ?
          AND (account_id=? OR target_account_id=?) GROUP BY transaction_date
        """, (account["id"],account["id"],account["id"],start.isoformat(),end.isoformat(),account["id"],account["id"]))}
    for step in range(days):
        balance += changes.get((start + timedelta(days=step)).isoformat(), 0)
        if balance < principal:
            raise ApiError(400, "Vadeli anapara dönem içinde bakiyeyi aşıyor; dönem veya anaparayı düzeltin")
    return principal * days


def accrued(connection, account, rule, as_of):
    end = min(as_of, date.fromisoformat(rule["end_date"]))
    start = date.fromisoformat(rule["start_date"])
    value = estimate(rule, as_of)
    value.update(period_end=end.isoformat(), posted=False, eligible=True)
    if not account["active"] or not account["track_balance"] or account["is_kasa"] or account["owner_member_id"] is None:
        raise ApiError(400, "Faiz kaydı yalnız aktif, izlenen, kişisel hesapta yapılabilir")
    existing = prior_period(connection, account["id"], rule["start_date"], max(end, start).isoformat())
    if existing is not None:
        if existing["period_start"] != rule["start_date"] or existing["kind"] != rule["kind"]:
            raise ApiError(409,"Faiz dönemleri çakışıyor")
        value.update(posted=True, eligible=False, period_end=existing["period_end"], gross_minor=existing["gross_minor"],
                     withholding_minor=existing["withholding_minor"], net_minor=existing["net_minor"],
                     elapsed_days=(date.fromisoformat(existing["period_end"])-date.fromisoformat(existing["period_start"])).days)
        return value
    weighted = principal_days(connection, account, rule, end)
    gross = div_round(weighted * rule["annual_rate_bp"], 10_000 * rule["day_basis"])
    withheld = div_round(gross * rule["withholding_bp"], 10_000)
    value.update(principal_days=weighted, gross_minor=gross, withholding_minor=withheld, net_minor=gross-withheld)
    return value


def account_estimate(connection, account, rule, as_of):
    try:
        return accrued(connection, account, rule, as_of)
    except ApiError as error:
        # Rule remains editable, but invalid history is not displayed as a payable estimate.
        return {**rule, "eligible": False, "posted": False, "error": str(error), "as_of_date": as_of.isoformat()}


def quote(connection, viewer, payload):
    payload = require_object(payload)
    account = permitted_account(connection, viewer, payload.get("account_id"))
    rule = decode_rule(account["interest_rule"], account["kind"], bool(account["track_balance"]), account["opening_date"])
    if rule is None:
        raise ApiError(400, "Faiz kuralı etkin değil")
    today = clock.today()
    value = accrued(connection, account, rule, today)
    if value["posted"] or not value["net_minor"]:
        raise ApiError(409, "Bu faiz dönemi kaydedilmiş veya kaydedilecek tutar yok")
    for year in range(date.fromisoformat(rule["start_date"]).year, (date.fromisoformat(value["period_end"])-timedelta(days=1)).year+1):
        ensure_year_open(connection, f"{year:04d}-01-01")
    ensure_year_open(connection, today.isoformat())
    category_id = clean_int(payload.get("category_id"), "Kategori", 1, 2**62)
    category = connection.execute("SELECT * FROM categories WHERE id=? AND active=1", (category_id,)).fetchone()
    kind = "expense" if rule["kind"] == "card_late" else "income"
    if category is None or category["behavior"] != kind or (kind == "income" and category["is_regular"]):
        raise ApiError(400, "Faiz kaydı için uygun gider veya ek gelir kategorisi seçin")
    # Household currency only; native account currency is a separate feature.
    currency = connection.execute("SELECT currency FROM household WHERE id=1").fetchone()
    info = {**value, "account_id": account["id"], "member_id": account["owner_member_id"],
            "category_id": category_id, "account_name": account["name"], "category_name": category["name"],
            "currency": currency[0] if currency else "TRY", "posted_date": today.isoformat(),
            "transaction_type": kind}
    info["fingerprint"] = hashlib.sha256(json.dumps(info,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
    return info


def post(connection, viewer, payload):
    payload = require_object(payload)
    account = permitted_account(connection, viewer, payload.get("account_id"))
    fingerprint = payload.get("fingerprint")
    if not isinstance(fingerprint,str) or not re.fullmatch(r"[a-f0-9]{64}",fingerprint):
        raise ApiError(400, "Faiz onay bilgisi geçersiz")
    if payload.get("confirmed") is not True:
        raise ApiError(400, "Faiz kaydı için açık onay gerekli")
    category = clean_int(payload.get("category_id"), "Kategori", 1, 2**62)
    existing = connection.execute("SELECT * FROM interest_postings WHERE fingerprint=? AND account_id=?", (fingerprint,account["id"])).fetchone()
    if existing is not None:
        if existing["member_id"] != account["owner_member_id"] or existing["category_id"] != category:
            raise ApiError(409,"Faiz kaydı bu hesap veya kategoriyle uyuşmuyor")
        return 200, {"id":existing["id"],"transaction_id":existing["transaction_id"],"already_posted":True}
    value = quote(connection, viewer, payload)
    if value["fingerprint"] != fingerprint:
        raise ApiError(409, "Faiz tahmini değişti; yeniden önizleyin")
    if prior_period(connection, account["id"],value["start_date"],value["period_end"]):
        raise ApiError(409,"Faiz dönemi daha önce kaydedildi")
    from writes import apply_write
    status, row = apply_write(connection,"POST","transactions",None,{
        "title":"Kart gecikme faizi" if value["kind"]=="card_late" else "Vadeli faiz (net)",
        "transaction_type":value["transaction_type"],"transaction_date":value["posted_date"],
        "amount_minor":value["net_minor"],"member_id":value["member_id"],
        "account_id":account["id"],"category_id":category,
        "outside_budget":value["transaction_type"]=="income",
    },viewer)
    keys=("account_id","member_id","category_id","period_end","posted_date","kind","currency","principal_minor","annual_rate_bp",
          "day_basis","withholding_bp","principal_days","gross_minor","withholding_minor","net_minor","fingerprint")
    values={k:value[k] for k in keys}
    values.update(period_start=value["start_date"],transaction_id=row["id"])
    item_id=connection.execute(f"INSERT INTO interest_postings ({','.join(values)}) VALUES ({','.join(':'+k for k in values)})",values).lastrowid
    return 201, {"id":item_id,"transaction_id":row["id"],"already_posted":False}


def protect_transaction(connection, transaction_id):
    if transaction_id is not None and connection.execute("SELECT 1 FROM interest_postings WHERE transaction_id=?", (transaction_id,)).fetchone():
        raise ApiError(409,"Onaylanmış faiz kaydı doğrudan değiştirilemez veya silinemez")


def check_postings(connection):
    # Yedek dışarıda değiştirilse bile bağlı gerçek defter satırını doğrula.
    rows=connection.execute("""SELECT p.*,t.account_id AS tx_account,t.member_id AS tx_member,t.category_id AS tx_category,
               t.transaction_date AS tx_date,t.transaction_type AS tx_type,t.amount_minor AS tx_amount
               FROM interest_postings p LEFT JOIN transactions t ON t.id=p.transaction_id""")
    names=[d[0] for d in rows.description]
    intervals={}
    for row in rows:
        p=dict(zip(names,row))
        start=clean_date(p["period_start"],"Faiz başlangıcı")
        end=clean_date(p["period_end"],"Faiz bitişi")
        posted=clean_date(p["posted_date"],"Faiz kayıt tarihi")
        days=(date.fromisoformat(end)-date.fromisoformat(start)).days
        principal=clean_int(p["principal_minor"],"Faiz anaparası",1,MAX_AMOUNT_MINOR)
        rate=clean_int(p["annual_rate_bp"],"Yıllık faiz",0,100_000)
        if not 1<=days<=3660 or posted<end or p["day_basis"] not in (360,365,366) or not 0<=p["principal_days"]<=principal*days or not re.fullmatch(r"[a-f0-9]{64}",p["fingerprint"]):
            raise ApiError(400,"Faiz kaydı dönemi geçersiz")
        gross=div_round(p["principal_days"]*rate,10_000*p["day_basis"])
        withheld=div_round(gross*p["withholding_bp"],10_000)
        if not 0<gross<=MAX_AMOUNT_MINOR or (gross,withheld,gross-withheld)!=(p["gross_minor"],p["withholding_minor"],p["net_minor"]):
            raise ApiError(400,"Faiz kaydı tutarı geçersiz")
        if p["kind"]=="card_late" and p["withholding_bp"] or p["kind"]=="term_deposit" and p["principal_days"]!=principal*days:
            raise ApiError(400,"Faiz kaydı hesaplama kuralı geçersiz")
        if (p["account_id"],p["member_id"],p["category_id"],p["posted_date"],"expense" if p["kind"]=="card_late" else "income",p["net_minor"])!=(p["tx_account"],p["tx_member"],p["tx_category"],p["tx_date"],p["tx_type"],p["tx_amount"]):
            raise ApiError(400,"Faiz kaydı bağlı defter işlemiyle uyuşmuyor")
        for previous_start,previous_end in intervals.setdefault(p["account_id"],[]):
            if start<previous_end and end>previous_start:
                raise ApiError(400,"Faiz dönemleri çakışıyor")
        intervals[p["account_id"]].append((start,end))
