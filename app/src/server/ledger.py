"""İşlemler: tek kayıt, bölme, taksit ve tekrar eden kurallar."""

from __future__ import annotations

import sqlite3
from datetime import date

import clock
from access import ApiError
from balances import account_balance, day_of_month
from currency_ledger import is_foreign_account, is_foreign_movement, candidate_schema, METADATA
from fx_bank_contract import preview_bank_transfer, preview_foreign_movement
from fields import (EXPENSE_BEHAVIORS, MAX_AMOUNT_MINOR, MAX_DATE, MIN_DATE, TEXT_LIMITS, TRANSACTION_TYPES,
    clean_active, clean_int, clean_name, ensure_year_open, parse_iso_date, require_object, resolve, shift_date)

def owes(connection: sqlite3.Connection, account: sqlite3.Row) -> bool:
    """Kullanımdan kaldırılan kartın kalan borcu ödenebilir."""
    return account["kind"] == "kredi_karti" and bool(account["track_balance"]) and account_balance(connection, account, clock.today().isoformat()) < 0


def balance_without_transfer(connection: sqlite3.Connection, account: sqlite3.Row, day: str,
                             existing: sqlite3.Row | None = None) -> int:
    """İzlenen bakiyeyi, varsa düzenlenen eski transferin etkisi olmadan döndür."""
    available = account_balance(connection, account, day)
    if existing is not None and existing["transaction_type"] == "transfer" and existing["transaction_date"] <= day and (
            not account["opening_date"] or existing["transaction_date"] >= account["opening_date"]):
        if existing["account_id"] == account["id"]:
            available += existing["amount_minor"]
        if existing["target_account_id"] == account["id"]:
            available -= existing["amount_minor"]
    return available


def require_transfer_funds(connection: sqlite3.Connection, account: sqlite3.Row, day: str, amount: int,
                           existing: sqlite3.Row | None = None) -> None:
    """İzlenen kaynak nakdini kayıt tarihindeki bakiyeyle karşılaştır."""
    if not account["track_balance"]:
        raise ApiError(400, "Kaynak hesabın bakiyesi izlenmiyor; önce bakiyeyi tanımlayın")
    if account["opening_date"] and day < account["opening_date"]:
        raise ApiError(400, "Aktarım tarihi kaynak hesabın bakiye izleme tarihinden önce")
    if balance_without_transfer(connection, account, day, existing) < amount:
        raise ApiError(400, "Kaynak hesabın bakiyesi bu aktarım için yetersiz")


def require_card_payment(connection: sqlite3.Connection, source: sqlite3.Row, card: sqlite3.Row,
                         day: str, amount: int, existing: sqlite3.Row | None = None) -> None:
    """Özel borç ödeme işlemi gerçek izlenen borç ve nakit ile sınırlıdır.
    Fazla kredi yüklemek veya izlenmeyen hesabı muhasebeleştirmek açıkça ayrı hesap transferidir."""
    if not card["track_balance"]:
        raise ApiError(400, "Kart borcu izlenmiyor; önce bakiyesini tanımlayın veya hesap transferi kullanın")
    if card["opening_date"] and day < card["opening_date"]:
        raise ApiError(400, "Ödeme tarihi kartın bakiye izleme tarihinden önce")
    debt = max(0, -balance_without_transfer(connection, card, day, existing))
    if amount > debt:
        raise ApiError(400, "Ödeme kalan kart borcunu aşamaz; fazla kredi yüklemek için hesap transferi kullanın")
    require_transfer_funds(connection, source, day, amount, existing)


def refund_original(connection: sqlite3.Connection, refund_of: object, amount: int, transaction_date: str, existing: sqlite3.Row | None) -> sqlite3.Row:
    """İadesi yapılan harcama. İade harcamadan önce olamaz; iadeler toplamı harcamayı (taksitlide bütün taksitleri) aşamaz."""
    original = connection.execute("SELECT * FROM transactions WHERE id = ?", (refund_of,)).fetchone() \
        if isinstance(refund_of, int) and not isinstance(refund_of, bool) else None
    if original is None or original["transaction_type"] != "expense" or original["amount_minor"] <= 0 \
            or (existing is not None and original["id"] == existing["id"]):
        raise ApiError(400, "İadesi yapılan harcama bulunamadı")
    if is_foreign_movement(original):
        raise ApiError(409,"Döviz işleminin iadesi bu kapsamda desteklenmiyor.")
    cap = original["amount_minor"]
    if original["installment_group"] is not None:
        if original["id"] != original["installment_group"]:
            raise ApiError(400, "Taksitli alışverişin iadesi ilk taksite bağlanır")
        cap = connection.execute("SELECT SUM(amount_minor) FROM transactions WHERE installment_group = ?", (refund_of,)).fetchone()[0]
    if transaction_date < original["transaction_date"]:
        raise ApiError(400, "İade, harcamadan önceki bir tarihe girilemez")
    refunded = connection.execute(
        "SELECT COALESCE(SUM(-amount_minor), 0) FROM transactions WHERE refund_of = ? AND id IS NOT ?",
        (refund_of, existing["id"] if existing is not None else None)).fetchone()[0]
    if refunded + amount > cap:
        raise ApiError(400, "İadeler toplamı harcama tutarını aşamaz")
    return original


def validate_transaction(connection: sqlite3.Connection, payload: object, existing: sqlite3.Row | None = None,
                         check_year: bool = True, rule: sqlite3.Row | None = None) -> dict[str, object]:
    """existing düzenlenen işlemdir. rule tekrar eden kuraldır: pasif üye, hesap ve kategorisi korunur,
    ama numarası işlem numarası değildir; iade denetimlerine girmez."""
    payload = require_object(payload)
    source = rule if rule is not None else existing
    for field in ("title", "transaction_date", "amount_minor", "transaction_type"):
        if field not in payload:
            raise ApiError(400, f"{field} alanı zorunludur")

    amount = payload["amount_minor"]
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise ApiError(400, "Tutar kuruş cinsinden pozitif tam sayı olmalıdır")
    if amount > MAX_AMOUNT_MINOR:
        raise ApiError(400, "Tutar izin verilen üst sınırı aşıyor")

    transaction_type = payload["transaction_type"]
    # İade, eksi tutarlı gider olarak saklanır; istemci "refund" türüyle ve artı tutarla gönderir.
    refund = transaction_type == "refund"
    if refund:
        transaction_type = "expense"
        if payload.get("repeat") not in (None, "", "none"):
            raise ApiError(400, "İade tekrar eden kurala bağlanamaz")
    if transaction_type not in TRANSACTION_TYPES:
        raise ApiError(400, "Geçersiz işlem türü")

    title = clean_name(payload["title"], "title", TEXT_LIMITS["title"])

    transaction_date = payload["transaction_date"]
    if not isinstance(transaction_date, str):
        raise ApiError(400, "Tarih YYYY-MM-DD biçiminde olmalıdır")
    try:
        parsed_date = date.fromisoformat(transaction_date)
    except ValueError:
        raise ApiError(400, "Tarih YYYY-MM-DD biçiminde olmalıdır") from None
    if parsed_date.isoformat() != transaction_date:
        raise ApiError(400, "Tarih YYYY-MM-DD biçiminde olmalıdır")
    if not MIN_DATE <= parsed_date <= MAX_DATE:
        raise ApiError(400, "Tarih 2000-2100 aralığında olmalıdır")
    if check_year:
        ensure_year_open(connection, transaction_date)

    keep = (lambda field: source[field] if source is not None else None)
    member = resolve(connection, "members", payload, "member_id", "member_name", "Üye", keep("member_id"))
    if member is None:
        raise ApiError(400, "Üye seçilmelidir")
    account = resolve(connection, "accounts", payload, "account_id", "account_name", "Hesap", keep("account_id"))
    if account is None:
        raise ApiError(400, "Hesap seçilmelidir")

    target = None
    category = None
    if transaction_type == "transfer":
        debt = connection.execute("SELECT * FROM accounts WHERE id = ? AND active = 0", (payload.get("target_account_id"),)).fetchone() \
            if isinstance(payload.get("target_account_id"), int) else None
        target = resolve(connection, "accounts", payload, "target_account_id", "target_account_name", "Hedef hesap",
                         debt["id"] if debt is not None and owes(connection, debt) else keep("target_account_id"))
        if target is None:
            raise ApiError(400, "Transfer için hedef hesap seçilmelidir")
        if target["id"] == account["id"]:
            raise ApiError(400, "Transferde kaynak ve hedef hesap farklı olmalıdır")
        # Katkının üyesi ile kaynak hesabın sahibi çelişemez.
        contribution = bool(target["is_kasa"] and not account["is_kasa"] and not account["saving_category_id"])
        card_payment = target["kind"] == "kredi_karti"
        if contribution and account["kind"] == "kredi_karti":
            raise ApiError(400, "Kredi kartından kasaya katkı yapılamaz; nakit avansı ayrı kaydedin")
        if payload.get("contribution") and (not contribution or account["owner_member_id"] != member["id"]):
            raise ApiError(400, "Kasaya katkı için seçilen üyenin kendi hesabını seçin")
        if (contribution or card_payment) and account["owner_member_id"] is not None and account["owner_member_id"] != member["id"]:
            raise ApiError(400, "Seçilen üye kaynak hesabın sahibi değil")
        if payload.get("card_payment") and (not card_payment or account["kind"] == "kredi_karti" or account["saving_category_id"] is not None or not account["active"] or
                (account["owner_member_id"] is not None and account["owner_member_id"] != target["owner_member_id"])):
            raise ApiError(400, "Kart ödemesi için kart sahibinin hesabını veya yetkili ortak hesabı seçin")
        if payload.get("card_payment") and check_year:
            require_card_payment(connection, account, target, transaction_date, amount, existing)
        if contribution and check_year and (account["owner_member_id"] is not None or account["track_balance"]):
            require_transfer_funds(connection, account, transaction_date, amount, existing)
        if payload.get("category_id") is not None:
            raise ApiError(400, "Transferde kategori kullanılmaz")
    else:
        if payload.get("target_account_id") is not None or payload.get("target_account_name") not in (None, ""):
            raise ApiError(400, "Hedef hesap yalnız transferde kullanılır")
        category = resolve(connection, "categories", payload, "category_id", "category", "Kategori", keep("category_id"))
        if category is None:
            raise ApiError(400, "Kategori seçilmelidir")
        allowed = EXPENSE_BEHAVIORS if transaction_type == "expense" else {"income"}
        if category["behavior"] not in allowed:
            raise ApiError(400, "Kategori bu işlem türüne uygun değil")

    refund_of = original = None
    if refund:
        refund_of = payload.get("refund_of")
        if refund_of is not None:
            original = refund_original(connection, refund_of, amount, transaction_date, existing)
    elif payload.get("refund_of") is not None:
        raise ApiError(400, "refund_of yalnız iadede kullanılır")
    if existing is not None:
        ensure_refunds_fit(connection, existing["id"], amount if transaction_type == "expense" and not refund else 0, transaction_date)

    # Harcamanın aileye mi kişiye mi ait olduğunu kategori belirler; kasadan ödenen her zaman ailenindir.
    # Kategorisi ve hesabı değişmeyen eski kaydın işareti korunur: gizli duran bir satır düzeltmeyle açılmaz.
    family = 0
    if transaction_type == "expense":
        if account["is_kasa"]:
            family = 1
        elif original is not None:
            family = original["is_family"]
        elif source is not None and source["transaction_type"] == "expense" \
                and (source["category_id"], source["account_id"]) == (category["id"], account["id"]):
            family = source["is_family"]
        else:
            family = category["is_family"]

    # Tek seferlik gelir hesaba girer ama bütçeyle dağıtılmaz; maaş türü gelir her zaman bütçededir.
    outside = payload.get("outside_budget")
    if outside not in (None, True, False):
        raise ApiError(400, "outside_budget true ya da false olmalıdır")
    extra = transaction_type == "income" and not category["is_regular"]
    if outside and not extra and rule is not None:
        outside = 0  # kuralın gelir türü sonradan düzenli gelir yapılmış
    if outside and not extra:
        raise ApiError(400, "Yalnız maaş dışındaki gelir bütçe dışında tutulabilir")
    if outside is None and extra and existing is not None:
        outside = existing["outside_budget"]

    # The migrated schema supports narrow personal bank/cash FX movements only.
    metadata = {}
    existing_foreign = existing is not None and ("reporting_currency" in existing.keys()
                        and existing["reporting_currency"] is not None
                        and (existing["source_currency"] != existing["reporting_currency"]
                             or existing["target_currency"] not in (None,existing["reporting_currency"])))
    if existing_foreign:
        raise ApiError(409, "Döviz işlemi yerinde düzenlenemez; gerekiyorsa güvenli silip yeniden girin.")
    if is_foreign_account(connection,account) or is_foreign_account(connection,target):
        # Existing base records may retain links not present in the edit payload.
        # A conversion must not create an unsupported FX record or unreadable backup.
        if existing is not None:
            if existing["recurring_id"] is not None:
                raise ApiError(409, "Tekrar kuralına bağlı işlem döviz işlemine dönüştürülemez.")
            if existing["refund_of"] is not None or connection.execute(
                    "SELECT 1 FROM transactions WHERE refund_of = ? LIMIT 1", (existing["id"],)).fetchone():
                raise ApiError(409, "İade bağlantısı olan işlem döviz işlemine dönüştürülemez.")
        if refund or rule is not None:
            raise ApiError(409, "Döviz hesaplarında iade ve tekrar eden işlem desteklenmiyor.")
        metadata = (preview_bank_transfer(connection,payload,dict(account),dict(target)) if transaction_type=="transfer"
                    else preview_foreign_movement(connection,payload,dict(account)))
    elif any(payload.get(key) is not None and (existing is None or payload.get(key)!=dict(existing).get(key))
             for key in ("source_native_minor","target_native_minor","transfer_rate_micro")):
        raise ApiError(400, "Baz para birimi işlemlerinde döviz bilgisi kullanılamaz.")
    elif candidate_schema(connection):
        metadata = dict.fromkeys(METADATA)
    return {
        **metadata,
        "title": title,
        "transaction_date": transaction_date,
        "amount_minor": -amount if refund else amount,
        "refund_of": refund_of,
        "transaction_type": transaction_type,
        "member_id": member["id"], "member_name": member["name"],
        "account_id": account["id"], "account_name": account["name"],
        "target_account_id": target["id"] if target else None,
        "target_account_name": target["name"] if target else None,
        "category_id": category["id"] if category else None,
        "category": category["name"] if category else "Transfer",
        "is_family": family,
        "outside_budget": int(bool(outside)),
    }


# Ayar kaynakları: tablo, doğrulayıcı ve kullanımda olup olmadığını soran sorgu.
FREQUENCIES = {"weekly", "monthly", "yearly"}


MAX_SPLITS = 20


def ensure_refunds_fit(connection: sqlite3.Connection, transaction_id: int, new_amount: int, new_date: str | None) -> None:
    """İadesi girilmiş harcama, iadeler toplamının altına düşürülemez, türü değişemez, ilk iadeden sonraya taşınamaz.
    Harcama silinirse iadeleri bağımsız iade olarak kalır (refund_of boşalır)."""
    refunded, earliest = connection.execute(
        "SELECT COALESCE(SUM(-amount_minor), 0), MIN(transaction_date) FROM transactions WHERE refund_of = ?", (transaction_id,)).fetchone()
    if earliest is None:
        return
    if new_amount < refunded:
        raise ApiError(409, "Bu harcamaya girilmiş iadeler var; tutarı iadeler toplamının altına düşürülemez ya da türü değiştirilemez")
    if new_date is not None and new_date > earliest:
        raise ApiError(409, "Bu harcamaya girilmiş iadeler var; tarihi ilk iadeden sonraya taşınamaz")


def save_split(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> tuple[int, dict]:
    """Bölünmüş gider: ortak alanlar (başlık, tarih, üye, hesap) ve kategori başına tutarlar.
    Var olan grup yerinde güncellenir; tek parça kalırsa sıradan işleme döner."""
    payload = require_object(payload)
    splits = payload.get("splits")
    if not isinstance(splits, list) or not 1 <= len(splits) <= MAX_SPLITS or (current is None and len(splits) < 2):
        raise ApiError(400, f"Bölünmüş işlem 2-{MAX_SPLITS} parça olmalıdır")
    if payload.get("transaction_type") != "expense":
        raise ApiError(400, "Yalnız gider kategorilere bölünebilir")
    if payload.get("repeat") not in (None, "", "none"):
        raise ApiError(400, "Bölünmüş işlem tekrar eden kurala bağlanamaz")
    group = []
    if current is not None:
        group = [dict(row) for row in connection.execute(
            "SELECT * FROM transactions WHERE id = ? OR (split_group IS NOT NULL AND split_group = ?) ORDER BY id",
            (current["id"], current["split_group"]))]
        if any(row["amount_minor"] < 0 or row["transaction_type"] != "expense" for row in group):
            raise ApiError(400, "İade ya da gider olmayan işlem bölünemez")
    # Parça kategorisiyle eşlenir: aradaki bir parça silinince iadesi öteki parçalara kaymaz.
    rows, chosen = list(group), {}
    for index, split in enumerate(splits):
        same = [row for row in rows if isinstance(split, dict) and row["category_id"] == split.get("category_id")]
        if same:
            chosen[index] = next((row for row in same if row["amount_minor"] == split.get("amount_minor")), same[0])
            rows.remove(chosen[index])
    for index in range(len(splits)):
        if index not in chosen and rows:
            chosen[index] = rows.pop(0)
    parts = []
    for index, split in enumerate(splits):
        if not isinstance(split, dict):
            raise ApiError(400, "Her parça nesne olmalıdır")
        part = {**payload, "category_id": split.get("category_id"), "amount_minor": split.get("amount_minor")}
        part.pop("splits", None)
        part.pop("refund_of", None)
        part.pop("category", None)
        if split.get("title") not in (None, ""):
            part["title"] = split["title"]
        keep_row = chosen.get(index)
        parts.append(validate_transaction(connection, part, keep_row))
    total = sum(part["amount_minor"] for part in parts)
    if "amount_minor" in payload and payload["amount_minor"] != total:
        raise ApiError(400, "Parçaların toplamı işlem tutarına eşit olmalıdır")
    if total > MAX_AMOUNT_MINOR:
        raise ApiError(400, "Tutar izin verilen üst sınırı aşıyor")
    ids = []
    for index, values in enumerate(parts):
        columns = list(values)
        if index in chosen:
            connection.execute(
                f"UPDATE transactions SET {', '.join(f'{c} = :{c}' for c in columns)}, updated_at = CURRENT_TIMESTAMP WHERE id = :id",
                {**values, "id": chosen[index]["id"]})
            ids.append(chosen[index]["id"])
        else:
            cursor = connection.execute(
                f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values)
            ids.append(cursor.lastrowid)
    for row in rows:
        connection.execute("DELETE FROM transactions WHERE id = ?", (row["id"],))
    split_group = ids[0] if len(ids) > 1 else None
    connection.execute(f"UPDATE transactions SET split_group = ? WHERE id IN ({', '.join('?' * len(ids))})",
                       (split_group, *ids))
    return (201 if current is None else 200), {"id": ids[0], "ids": ids, "split_group": split_group}


MAX_INSTALLMENTS = 36


def installment_rows(connection: sqlite3.Connection, current: sqlite3.Row) -> list[dict]:
    """Düzenlenen ya da silinen kaydın taksit grubu (grup yoksa kaydın kendisi), sırayla."""
    return [dict(row) for row in connection.execute(
        "SELECT * FROM transactions WHERE id = ? OR (installment_group IS NOT NULL AND installment_group = ?) ORDER BY installment_no, id",
        (current["id"], current["installment_group"]))]


def save_installments(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> tuple[int, dict]:
    """Kartla taksitli alışveriş: toplam tutar aylara bölünür, her ay bir gider yazılır. Kuruş artığı ilk taksittedir.
    Grup bütün olarak düzenlenir; taksit sayısı 1 olursa sıradan işleme döner."""
    payload = require_object(payload)
    count = clean_int(payload.get("installments"), "Taksit sayısı", 1, MAX_INSTALLMENTS)
    if payload.get("transaction_type") != "expense":
        raise ApiError(400, "Yalnız kart harcaması taksitlendirilebilir")
    if "splits" in payload or (current is not None and current["split_group"] is not None):
        raise ApiError(400, "Bölünmüş harcama taksitlendirilemez")
    if payload.get("repeat") not in (None, "", "none"):
        raise ApiError(400, "Taksitli alışveriş tekrar eden kurala bağlanamaz")
    group = installment_rows(connection, current) if current is not None else []
    if any(row["amount_minor"] < 0 or row["transaction_type"] != "expense" for row in group):
        raise ApiError(400, "İade ya da gider olmayan işlem taksitlendirilemez")
    for row in group:
        ensure_year_open(connection, row["transaction_date"])
    purchase = {key: value for key, value in payload.items() if key not in ("installments", "refund_of", "repeat")}
    # Toplam tutar, tarih (ilk taksit), üye, hesap ve kategori sıradan işlem gibi doğrulanır.
    base = validate_transaction(connection, purchase, group[0] if group else None)
    if connection.execute("SELECT kind FROM accounts WHERE id = ?", (base["account_id"],)).fetchone()[0] != "kredi_karti":
        raise ApiError(400, "Taksit yalnız kredi kartı harcamasında kullanılır")
    total = base["amount_minor"]
    if total < count:
        raise ApiError(400, "Tutar taksit sayısına bölünemeyecek kadar küçük")
    each = total // count
    first = date.fromisoformat(base["transaction_date"])
    dates = [day_of_month(first.year, first.month + index, first.day) for index in range(count)]
    if dates[-1] > MAX_DATE:
        raise ApiError(400, "Son taksit izin verilen tarih aralığını aşıyor")
    ids = []
    for index, day in enumerate(dates):
        ensure_year_open(connection, day.isoformat())
        values = {**base, "transaction_date": day.isoformat(), "amount_minor": total - each * (count - 1) if index == 0 else each,
                  "installment_no": index + 1 if count > 1 else None, "installment_count": count if count > 1 else None}
        columns = list(values)
        if index < len(group):
            connection.execute(
                f"UPDATE transactions SET {', '.join(f'{c} = :{c}' for c in columns)}, updated_at = CURRENT_TIMESTAMP WHERE id = :id",
                {**values, "id": group[index]["id"]})
            ids.append(group[index]["id"])
        else:
            cursor = connection.execute(
                f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values)
            ids.append(cursor.lastrowid)
    for row in group[count:]:
        connection.execute("DELETE FROM transactions WHERE id = ?", (row["id"],))
    group_id = ids[0] if count > 1 else None
    connection.execute(f"UPDATE transactions SET installment_group = ? WHERE id IN ({', '.join('?' * len(ids))})", (group_id, *ids))
    return (201 if current is None else 200), {"id": ids[0], "ids": ids, "installment_group": group_id}


RECURRING_TX_FIELDS = ("title", "amount_minor", "transaction_type", "member_id", "account_id", "target_account_id", "category_id",
                       "is_family", "outside_budget")


def validate_recurring(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    merged = {**(dict(current) if current else {}), **payload}
    next_date = parse_iso_date(merged.get("next_date"), "Sonraki tarih")
    tx = {field: merged.get(field) for field in RECURRING_TX_FIELDS}
    for name_field in ("member_name", "account_name", "target_account_name", "category"):
        if name_field in payload:
            tx[name_field] = payload[name_field]
    tx["transaction_date"] = next_date.isoformat()
    if tx.get("transaction_type") not in TRANSACTION_TYPES:
        raise ApiError(400, "Tekrar eden kural gelir, gider ya da transfer olmalıdır")
    # Kural tanımı kapalı yıla kayıt yazmaz; kayıt "Kaydet" ile oluşurken yıl yine denetlenir.
    values = validate_transaction(connection, tx, check_year=False, rule=current)
    frequency = merged.get("frequency")
    if frequency not in FREQUENCIES:
        raise ApiError(400, "Tekrar sıklığı weekly, monthly ya da yearly olmalıdır")
    # Tarih değişmediyse ayın günü korunur: 31'indeki kural 28 Şubat'ta düzenlenince 28'ine kaymaz.
    if current is not None and next_date.isoformat() == current["next_date"] and "anchor_day" not in payload:
        anchor = current["anchor_day"]
    else:
        anchor = clean_int(payload.get("anchor_day", next_date.day), "Ayın günü", 1, 31)
    end_date = merged.get("end_date")
    if end_date in (None, ""):
        end_date = None
    elif parse_iso_date(end_date, "Bitiş tarihi") < next_date:
        raise ApiError(400, "Bitiş tarihi sonraki tarihten önce olamaz")
    return {
        **{field: values[field] for field in RECURRING_TX_FIELDS},
        "frequency": frequency,
        "anchor_day": anchor,
        "next_date": next_date.isoformat(),
        "end_date": end_date,
        "active": clean_active(payload, current["active"] if current else 1),
    }


def advance_recurring(connection: sqlite3.Connection, rule: sqlite3.Row) -> dict[str, object]:
    following = shift_date(date.fromisoformat(rule["next_date"]), rule["frequency"], rule["anchor_day"])
    active = int(rule["end_date"] is None or following.isoformat() <= rule["end_date"])
    if following > MAX_DATE:  # uygulamanın takvimi burada biter; daha ileri tarihli kural yedeği geri yüklenemez kılardı
        following, active = date.fromisoformat(rule["next_date"]), 0
    connection.execute("UPDATE recurring SET next_date = ?, active = ?, version = version + 1 WHERE id = ?", (following.isoformat(), active, rule["id"]))
    return {"next_date": following.isoformat(), "active": bool(active)}


def post_recurring(connection: sqlite3.Connection, rule_id: int, payload: dict, skip: bool,
                   hidden: dict[int, str]) -> tuple[int, dict]:
    """Vadesi gelen tekrarı işleme dönüştürür (ya da atlar) ve sonraki tarihe ilerletir."""
    rule = connection.execute("SELECT * FROM recurring WHERE id = ?", (rule_id,)).fetchone()
    if rule is None:
        raise ApiError(404, "Kayıt bulunamadı")
    # Görülen vade/tutar/tarih ile yapılan işlemler kuralın görülen sürümüne bağlıdır.
    # Parametresiz eski API çağrısı açıkça sunucudaki güncel kuralı işler.
    if any(key in payload for key in ("occurrence", "amount_minor", "transaction_date", "version")):
        if type(payload.get("version")) is not int or payload["version"] != rule["version"]:
            raise ApiError(409, "Bu kayıt siz açtıktan sonra değiştirilmiş. Sayfayı yenileyip yeniden deneyin.")
    if not rule["active"]:
        raise ApiError(400, "Bu tekrar eden işlem pasif")
    # İstemci hangi vadeyi gördüğünü söyler; başka bir ekrandan işlendiyse sonraki ayın kaydı yazılmaz.
    if payload.get("occurrence") not in (None, rule["next_date"]):
        raise ApiError(409, "Bu vade zaten işlendi; sayfa yenilendi")
    result: dict[str, object] = {"id": rule_id, "occurrence": rule["next_date"]}
    if not skip:
        tx = {field: rule[field] for field in RECURRING_TX_FIELDS}
        tx["transaction_date"] = payload.get("transaction_date", rule["next_date"])
        if "amount_minor" in payload:
            tx["amount_minor"] = payload["amount_minor"]
        values = validate_transaction(connection, tx, rule=rule)
        for account_id in (rule["account_id"], rule["target_account_id"]):
            account = connection.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
            if account is not None and not account["active"] and not owes(connection, account):
                name = hidden.get(account_id, account["name"])  # başkasının paylaşmadığı hesabı adıyla anılmaz
                raise ApiError(409, f"{name} pasif. İşlemler sayfasındaki Tekrar eden işlemler listesinde bu kaydı açıp hesabını değiştirin")
        values["recurring_id"] = rule_id
        columns = list(values)
        cursor = connection.execute(
            f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values
        )
        result["transaction_id"] = cursor.lastrowid
    result.update(advance_recurring(connection, rule))
    return (200 if skip else 201), result
