"""Ortak sabitler, gelen alanların doğrulanması ve küçük ortak denetimler."""

from __future__ import annotations

import calendar
import re
import sqlite3
import unicodedata
from datetime import date, timedelta

import clock
from access import ApiError

TRANSACTION_TYPES = {"income", "expense", "transfer"}


MIN_DATE = date(2000, 1, 1)


MAX_DATE = date(2100, 12, 31)


TEXT_LIMITS = {"title": 80}


NAME_LIMIT = 40


ACCOUNT_KINDS = {"nakit", "banka", "ortak", "kredi_karti", "birikim", "yatirim"}


KASA_KINDS = {"nakit", "banka", "ortak", "birikim"}  # aile kasası sayılabilen hesap türleri


CATEGORY_BEHAVIORS = {"expense", "donation", "reserve", "investment_allocation", "personal_goal", "income"}


# Kişisel hedef, kişinin kendisi için yaptığı harcamadır.
EXPENSE_BEHAVIORS = {"expense", "donation", "personal_goal"}


# Aile Kasası'nda kutusu olan birikimler: sağlık / acil durum ve yatırım.
SAVING_BEHAVIORS = {"reserve", "investment_allocation"}


# Tek tutarın üst sınırı (10 milyar). Daha büyüğüne izin verilseydi binlerce kayıtta SQLite'ın 64 bitlik toplamı taşar
# ve hiçbir sayfa açılmazdı.
MAX_AMOUNT_MINOR = 1_000_000_000_000


# Adet, birim fiyat ve kur gibi ölçekli sayıların üst sınırı; bunlar SQL'de toplanmaz.
MAX_SCALED = 9_000_000_000_000_000


TRANSACTION_QUERY = """
    SELECT t.id, t.title,
        COALESCE(c.name, t.category) AS category, t.category_id,
        COALESCE(m.name, t.member_name) AS member_name, t.member_id,
        COALESCE(a.name, t.account_name) AS account_name, t.account_id,
        COALESCE(ta.name, t.target_account_name) AS target_account_name, t.target_account_id,
        t.transaction_date, t.amount_minor, t.transaction_type, t.recurring_id, t.split_group, t.refund_of,
        t.installment_group, t.installment_no, t.installment_count, t.is_family, t.outside_budget, t.version
    FROM transactions t
    LEFT JOIN categories c ON c.id = t.category_id
    LEFT JOIN members m ON m.id = t.member_id
    LEFT JOIN accounts a ON a.id = t.account_id
    LEFT JOIN accounts ta ON ta.id = t.target_account_id
"""


UNSEEN_MARKS = re.compile("[\u034f\u180b-\u180f\u200d\ufe00-\ufe0f]")


def turkish_fold(value: str) -> str:
    """Türkçe büyük/küçük harf farkını yok sayarak karşılaştırma anahtarı üretir (İ→i, I→ı). Aynı görünen farklı
    yazımlar da eşittir: "Ö" ile "O + iki nokta", tam genişlikte harf, ekranda görünmeyen birleştirme karakteri."""
    value = unicodedata.normalize("NFKC", UNSEEN_MARKS.sub("", value))
    return value.replace("İ", "i").replace("I", "ı").lower()


BLANK_LETTERS = "\u115f\u1160\u3164\uffa0"  # harf sayılan boş karakterler


def visible(text: str) -> str:
    """Bankadan ya da internetten kopyalanan yazıdaki görünmez biçim karakterlerini (sıfır genişlik, yön değiştirme) atar;
    böylece başka üyenin adı da taklit edilemez. U+200D yalnız birleşik emojiler için kalır."""
    return "".join(letter for letter in text if letter == "\u200d" or unicodedata.category(letter) != "Cf")


def clean_name(value: object, field: str, limit: int = NAME_LIMIT) -> str:
    text = " ".join(visible(value).split()) if isinstance(value, str) else ""  # yapıştırılan satır sonu ve sekme boşluk olur
    if not 1 <= len(text) <= limit:
        raise ApiError(400, f"{field} 1-{limit} karakter olmalıdır")
    kinds = [unicodedata.category(letter) for letter in text]
    if "Cc" in kinds or all(kind in ("Cf", "Zs", "Mn") or letter in BLANK_LETTERS for kind, letter in zip(kinds, text)):
        raise ApiError(400, f"{field} görünmez karakterden oluşamaz")
    return text


def clean_new_name(connection: sqlite3.Connection, table: str, value: object, field: str, current: sqlite3.Row | None) -> str:
    """Aynı ad, harf büyüklüğü farklı yazılsa da ("Ömer" ve "ömer") ikinci kez eklenmez. Değişmeyen ada dokunulmaz."""
    name = clean_name(value, field)
    if current is None or name != current["name"]:
        for row in connection.execute(f"SELECT id, name, {'1 AS active' if table == 'roles' else 'active'} FROM {table}"):
            if (current is None or row["id"] != current["id"]) and turkish_fold(row["name"]) == turkish_fold(name):
                raise ApiError(409, "Bu adla bir kayıt zaten var" if row["active"] else "Bu adla pasif bir kayıt var; onu yeniden etkinleştirebilirsiniz")
    return name


def clean_int(value: object, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        if maximum >= MAX_AMOUNT_MINOR and isinstance(value, int) and abs(value) > maximum:
            raise ApiError(400, f"{field} izin verilen üst sınırı aşıyor")  # kuruş cinsinden sınır aileye bir şey anlatmaz
        raise ApiError(400, f"{field} {minimum}-{maximum} aralığında tam sayı olmalıdır")
    return value


def clean_active(payload: dict, current: int = 1) -> int:
    value = payload.get("active", bool(current))
    if not isinstance(value, bool):
        raise ApiError(400, "active alanı true/false olmalıdır")
    return int(value)


def require_object(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ApiError(400, "İstek gövdesi JSON nesnesi olmalıdır")
    return payload


def resolve(connection: sqlite3.Connection, table: str, payload: dict, id_field: str, name_field: str,
            label: str, allowed_inactive_id: int | None = None) -> sqlite3.Row | None:
    """Kimlik ya da (eski istemciler için) adla tablo satırını bulur. Pasif kayıt yalnız
    düzenlenen işlem zaten ona bağlıysa kabul edilir."""
    if payload.get(id_field) is not None:
        ref = payload[id_field]
        if isinstance(ref, bool) or not isinstance(ref, int):
            raise ApiError(400, f"{id_field} tam sayı olmalıdır")
        row = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (ref,)).fetchone()
    elif isinstance(payload.get(name_field), str) and payload[name_field].strip():
        row = connection.execute(f"SELECT * FROM {table} WHERE name = ?", (payload[name_field].strip(),)).fetchone()
    else:
        return None
    if row is None:
        raise ApiError(400, f"{label} bulunamadı")
    if not row["active"] and row["id"] != allowed_inactive_id:
        raise ApiError(400, f"{label} pasif; önce etkinleştirin")
    return row


def ensure_year_open(connection: sqlite3.Connection, iso_date: str) -> None:
    year = int(iso_date[:4])
    if connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
        raise ApiError(409, f"{year} yılı kapatıldı; bu yıla kayıt eklemek ya da değiştirmek için önce yılı yeniden açın")


FIRST_MONTH = "2000-01"


def clean_month(value: object, label: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value) or not "2000-01" <= value <= "2100-12":
        raise ApiError(400, f"{label} YYYY-AA biçiminde olmalıdır")
    return value


def next_month(month: str) -> str:
    year, number = int(month[:4]), int(month[5:])
    return f"{year + number // 12:04d}-{number % 12 + 1:02d}"


def shift_date(value: date, frequency: str, anchor_day: int) -> date:
    """Bir sonraki tekrar tarihi. Ayın 31'i gibi günler kısa aylarda ayın son gününe kayar."""
    if frequency == "weekly":
        return value + timedelta(days=7)
    year, month = value.year, value.month
    if frequency == "monthly":
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    else:
        year += 1
    return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))


def parse_iso_date(value: object, label: str) -> date:
    try:
        parsed = date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        parsed = None
    if parsed is None or parsed.isoformat() != value or not MIN_DATE <= parsed <= MAX_DATE:
        raise ApiError(400, f"{label} YYYY-MM-DD biçiminde, 2000-2100 aralığında olmalıdır")
    return parsed


def clean_date(value: object, label: str, future_ok: bool = True) -> str:
    if not isinstance(value, str):
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde olmalıdır")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde olmalıdır") from None
    if parsed.isoformat() != value or not MIN_DATE <= parsed <= MAX_DATE:
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde ve 2000-2100 aralığında olmalıdır")
    if not future_ok and parsed > clock.today():
        raise ApiError(400, f"{label} bugünden ileri olamaz")
    return value


def optional_ref(connection: sqlite3.Connection, table: str, value: object, label: str, allowed_inactive_id: int | None = None) -> int | None:
    """İsteğe bağlı kimlik; pasif kayıt yalnız düzenlenen kayıt zaten ona bağlıysa kabul edilir."""
    if value in (None, ""):
        return None
    row = connection.execute(f"SELECT active FROM {table} WHERE id = ?", (value,)).fetchone() \
        if not isinstance(value, bool) and isinstance(value, int) else None
    if row is None:
        raise ApiError(400, f"{label} bulunamadı")
    if not row["active"] and value != allowed_inactive_id:
        raise ApiError(400, f"{label} pasif; önce etkinleştirin")
    return value


def div_round(numerator: int, denominator: int) -> int:
    """Tam sayı bölmesi, yarımlar sıfırdan uzağa yuvarlanır (tarayıcıdaki hesapla aynı sonuç)."""
    sign = -1 if (numerator < 0) != (denominator < 0) else 1
    numerator, denominator = abs(numerator), abs(denominator)
    return sign * ((2 * numerator + denominator) // (2 * denominator))
