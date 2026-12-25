from __future__ import annotations

import calendar
import json
import random
from datetime import date, timedelta
from pathlib import Path

import access
from access import ApiError
from balances import account_balance, statement_cuts
from db import database, initialize_database
from family import save_household
from fields import TRANSACTION_TYPES
from investments import upsert_fx, upsert_price
from ledger import validate_transaction
from plan import close_year
from records import sync_member_income
from writes import apply_write

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATASET_PATH = PROJECT_ROOT / "sample-data" / "demo-household.json"
NOT_EMPTY = "Yerel veritabanı boş değil; örnek veriler eklenmedi"


def seed_demo_data() -> int:
    """Testlerin kullandığı küçük, sabit tarihli veri kümesi."""
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    members = dataset.get("members")
    transactions = dataset.get("transactions")
    if not isinstance(members, list) or len(members) != 2:
        raise ValueError("Örnek veri tam olarak iki üye içermelidir")
    if not isinstance(transactions, list) or not transactions:
        raise ValueError("Örnek işlem listesi boş olamaz")

    member_names = {member["name"] for member in members}
    for transaction in transactions:
        if transaction["member_name"] not in member_names:
            raise ValueError("İşlemde bilinmeyen örnek üye var")
        if transaction["transaction_type"] not in TRANSACTION_TYPES:
            raise ValueError("Örnek işlem türü geçersiz")
        if isinstance(transaction["amount_minor"], bool) or not isinstance(transaction["amount_minor"], int) or transaction["amount_minor"] <= 0:
            raise ValueError("Örnek işlem tutarı kuruş cinsinden pozitif tam sayı olmalıdır")
        if date.fromisoformat(transaction["transaction_date"]).isoformat() != transaction["transaction_date"]:
            raise ValueError("Örnek işlem tarihi YYYY-MM-DD biçiminde olmalıdır")

    initialize_database()
    with database() as connection:
        existing_count = connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        if existing_count:
            raise RuntimeError(NOT_EMPTY)
        for member in members:
            connection.execute(
                "INSERT INTO members (name, monthly_income_minor) VALUES (?, ?) "
                "ON CONFLICT(name) DO UPDATE SET monthly_income_minor = excluded.monthly_income_minor",
                (member["name"], int(member["monthly_income"]) * 100),
            )
            member_id = connection.execute("SELECT id FROM members WHERE name = ?", (member["name"],)).fetchone()[0]
            sync_member_income(connection, member_id, int(member["monthly_income"]) * 100, "2000-01", True)
        account_kinds = {"Ortak banka hesabı": "ortak", "Kredi kartı": "kredi_karti", "Nakit": "nakit"}
        for name in dict.fromkeys(account for member in members for account in member["accounts"]):
            connection.execute(
                "INSERT OR IGNORE INTO accounts (name, kind, payment_day) VALUES (?, ?, ?)",
                (name, account_kinds.get(name, "banka"), 10 if account_kinds.get(name) == "kredi_karti" else None),
            )
        for transaction in transactions:
            values = validate_transaction(connection, transaction)
            columns = list(values)
            connection.execute(
                f"INSERT INTO transactions ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})", values
            )
    return len(transactions)


# ---------------------------------------------------------------------------
# Dolu örnek aile: tarihler bugüne göre üretilir, son üç yıl dolu görünür.
# Bütün adlar, tutarlar, fiyatlar, kurlar ve şifreler uydurmadır.

HISTORY_MONTHS = 36
FIRST = -(HISTORY_MONTHS - 1)
# Deneme girişleri; giriş ekranında da yazar.
DEMO_ADMIN_PASSWORD = "aile1234"
DEMO_PINS = {"Deniz": "3333"}
DEMO_ADMINS = ("Elif", "Mert")
DEMO_HINT = f"Deneme ailesi. Elif ve Mert yönetici, şifreleri {DEMO_ADMIN_PASSWORD}. Deniz'in PIN'i {DEMO_PINS['Deniz']}."

# İkisi de "kaç yıl önce" sırasıyladır (bu yıl, geçen yıl, ...), takvim yılına göre değil: hangi gün kurulursa
# kurulsun gelir ile giderin oranı aynı kalır, örnek hesaplar eksiye düşmez.
# Maaş, kira ve abonelik gibi yılda bir değişen tutarların düzeyi:
YEAR_LEVEL = (1.0, 0.76, 0.55, 0.42)
# Aylık fiyat artışı (uydurma, yaklaşık):
MONTHLY_INFLATION = (0.022, 0.024, 0.032, 0.032)


def tl(amount: float) -> int:
    return round(amount * 100)


def month_start(today: date, offset: int) -> date:
    index = today.year * 12 + today.month - 1 + offset
    return date(index // 12, index % 12 + 1, 1)


def day_in(start: date, day: int) -> date:
    return start.replace(day=min(day, calendar.monthrange(start.year, start.month)[1]))


def next_after(today: date, day: int) -> date:
    """Bugünden sonraki ilk `day` günü."""
    this_month = day_in(month_start(today, 0), day)
    return this_month if this_month > today else day_in(month_start(today, 1), day)


class Seeder:
    """Kayıtları API ile aynı doğrulamalardan geçirerek ekler."""

    def __init__(self, connection, today: date) -> None:
        self.connection = connection
        self.today = today
        self.random = random.Random(2026)
        self.members: dict[str, int] = {}
        self.accounts: dict[str, int] = {}
        self.categories = {row["name"]: row["id"] for row in connection.execute("SELECT id, name FROM categories")}

    def add(self, resource: str, payload: dict) -> int:
        _, body = apply_write(self.connection, "POST", resource, None, payload)
        return body["id"]

    def change(self, resource: str, item_id: int, payload: dict) -> None:
        apply_write(self.connection, "PUT", resource, item_id, payload)

    def month(self, offset: int) -> date:
        return month_start(self.today, offset)

    def years_back(self, offset: int) -> int:
        return min(self.today.year - self.month(offset).year, len(YEAR_LEVEL) - 1)

    def level(self, offset: int) -> float:
        """O yılın maaş ve sabit tutar düzeyi (bu yıl 1)."""
        return YEAR_LEVEL[self.years_back(offset)]

    def prices(self, offset: int) -> float:
        """O ayın fiyat düzeyi: aralıkta yılın düzeyine eşit, önceki aylarda enflasyon kadar düşük."""
        monthly = MONTHLY_INFLATION[self.years_back(offset)]
        return self.level(offset) / (1 + monthly) ** (12 - self.month(offset).month)

    def vary(self, amount: float) -> int:
        """Tutarı en fazla %12 oynatır, çeyrek liraya yuvarlar."""
        return round(amount * self.random.uniform(0.88, 1.12) * 4) * 25

    def fixed(self, offset: int, amount: float) -> int:
        """Yılda bir zamlanan tutar (kira, abonelik)."""
        return tl(amount if self.level(offset) == 1 else round(amount * self.level(offset), -1))

    def when(self, offset: int, day: int) -> date | None:
        value = day_in(self.month(offset), day)
        return value if value <= self.today else None

    def record(self, offset: int, day: int, kind: str, title: str, amount: int, member: str, account: str,
               category: str | None = None, target: str | None = None, **extra: object) -> int | None:
        value = self.when(offset, day)
        if value is None or amount <= 0:
            return None
        payload = {"title": title, "transaction_date": value.isoformat(), "amount_minor": amount, "transaction_type": kind,
                   "member_id": self.members[member], "account_id": self.accounts[account], **extra}
        if category:
            payload["category_id"] = self.categories[category]
        if target:
            payload["target_account_id"] = self.accounts[target]
        return self.add("transactions", payload)

    def balance(self, name: str, day: date) -> int:
        row = self.connection.execute("SELECT * FROM accounts WHERE id = ?", (self.accounts[name],)).fetchone()
        return account_balance(self.connection, dict(row), day.isoformat())


KASA, ELIF_BANK, MERT_BANK = "Ortak ev hesabı", "Elif maaş hesabı", "Mert maaş hesabı"
ELIF_CARD, MERT_CARD, CASH = "Elif kredi kartı", "Mert kredi kartı", "Nakit"
EMERGENCY, ELIF_SAVINGS, BROKER = "Acil durum birikimi", "Elif birikim hesabı", "Yatırım hesabı"
GOAL_SAVINGS, DENIZ_WALLET, DENIZ_SAVINGS = "Hedef birikimi", "Deniz cüzdanı", "Deniz kumbarası"
# Birikim kutuları: hesap -> kategori
SAVING_BOXES = {EMERGENCY: "Sağlık ve Acil Durum", BROKER: "Yatırım"}

# Kart: hesap kesim günü, son ödeme günü, limit (TL)
CARD_TERMS = {ELIF_CARD: (30, 10, 90000), MERT_CARD: (17, 27, 120000)}

# Bu yılki maaşlar ve kasaya aylık katkı (TL)
SALARIES = {"Elif": 62000, "Mert": 72000}
CONTRIBUTIONS = {"Elif": 32000, "Mert": 38000}

# (gün, başlık, kategori, tutar TL, hesap, üye, yılda bir mi zamlanır)
MONTHLY_EXPENSES = (
    (1, "Harçlık", "Harçlık", 1500, CASH, "Elif", True),
    (15, "Harçlık", "Harçlık", 1500, CASH, "Mert", True),
    (3, "Ev kirası", "Kira ve Aidat", 22000, KASA, "Elif", True),
    (5, "Apartman aidatı", "Kira ve Aidat", 2400, KASA, "Mert", True),
    (2, "Haftalık market", "Mutfak", 3400, KASA, "Mert", False),
    (6, "Pazar alışverişi", "Mutfak", 1200, CASH, "Elif", False),
    (9, "Market alışverişi", "Mutfak", 2900, ELIF_CARD, "Elif", False),
    (13, "Kasap", "Mutfak", 2400, KASA, "Mert", False),
    (20, "Haftalık market", "Mutfak", 3500, MERT_CARD, "Mert", False),
    (22, "Manav", "Mutfak", 900, CASH, "Elif", False),
    (8, "Elektrik faturası", "Faturalar", 2100, KASA, "Elif", False),
    (12, "Su faturası", "Faturalar", 850, KASA, "Elif", False),
    (18, "Telefon faturaları", "Faturalar", 1400, KASA, "Mert", False),
    (26, "İnternet", "Faturalar", 850, KASA, "Elif", True),
    (5, "Akaryakıt", "Ulaşım ve Araç", 1900, MERT_CARD, "Mert", False),
    (19, "Akaryakıt", "Ulaşım ve Araç", 1800, MERT_CARD, "Mert", False),
    (11, "Toplu taşıma kartı", "Ulaşım ve Araç", 600, CASH, "Elif", True),
    (7, "Temizlik malzemeleri", "Ev İçi Diğer Giderler", 950, ELIF_CARD, "Elif", False),
    (4, "Kurs ücreti", "Eğitim", 1600, KASA, "Mert", True),
    (8, "Kedi maması ve kumu", "Evcil Hayvan", 1900, ELIF_CARD, "Elif", False),
    (10, "Kuaför", "Kişisel Bakım", 950, ELIF_CARD, "Elif", False),
    (17, "Saç kesimi", "Kişisel Bakım", 430, CASH, "Mert", False),
    (14, "Sinema biletleri", "Tatil ve Eğlence", 560, MERT_CARD, "Mert", False),
    (21, "Dijital abonelik", "Tatil ve Eğlence", 229.99, ELIF_CARD, "Elif", True),
    (6, "Akşam yemeği", "Dışarıda Yemek", 2200, MERT_CARD, "Mert", False),
    (16, "Öğle yemeği", "Dışarıda Yemek", 900, ELIF_CARD, "Elif", False),
    (21, "Kahve ve tatlı", "Dışarıda Yemek", 600, CASH, "Elif", False),
    (3, "Spor salonu üyeliği", "Hobi/Spor Aktiviteleri", 2000, ELIF_CARD, "Elif", True),
    (16, "Yüzme havuzu", "Hobi/Spor Aktiviteleri", 1100, MERT_CARD, "Mert", False),
    (5, "Burs bağışı", "Burs", 2000, ELIF_BANK, "Elif", True),
    (7, "Kantin", "Harçlık", 320, DENIZ_WALLET, "Deniz", False),
    (18, "Oyun ve dergi", "Harçlık", 250, DENIZ_WALLET, "Deniz", False),
    (24, "Arkadaşlarla buluşma", "Harçlık", 230, DENIZ_WALLET, "Deniz", False),
)
# Doğalgaz faturası mevsime göre değişir (ocak..aralık).
GAS_BY_MONTH = (2600, 2400, 1900, 1300, 800, 500, 420, 400, 480, 900, 1600, 2150)
# Ramazan ve Kurban bayramının denk geldiği aylar (yaklaşık).
HOLIDAY_MONTHS = {2024: (4, 6), 2025: (3, 6), 2026: (3, 5), 2027: (3, 5)}


def seed_members(seeder: Seeder) -> None:
    years = sorted({seeder.month(offset).year for offset in range(FIRST, 1)})
    level = {year: YEAR_LEVEL[min(seeder.today.year - year, len(YEAR_LEVEL) - 1)] for year in years}
    for name in ("Elif", "Mert"):
        salary = SALARIES[name]
        member = seeder.add("members", {"name": name, "monthly_income_minor": tl(round(salary * level[years[0]], -2))})
        seeder.members[name] = member
        for year in years[1:]:
            seeder.change("members", member, {"monthly_income_minor": tl(round(salary * level[year], -2)), "income_from": f"{year}-01"})
        seeder.change("members", member, {"kasa_expected_minor": tl(CONTRIBUTIONS[name])})
    # Çocuk: geliri yok, aile ayarlarını değiştiremez.
    seeder.members["Deniz"] = seeder.add("members", {"name": "Deniz", "monthly_income_minor": 0, "role_id": 3})
    # Beklenen katkı bu yılın başından beri geçerli; eski yıllar "eksik" görünmez.
    seeder.connection.execute("UPDATE members SET kasa_expected_from = ? WHERE kasa_expected_minor IS NOT NULL",
                              (f"{seeder.today.year}-01",))
    seeder.connection.execute("UPDATE kasa_expectations SET effective_month = ?", (f"{seeder.today.year}-01",))


def seed_accounts(seeder: Seeder) -> None:
    opening = seeder.month(FIRST).isoformat()
    elif_id, mert_id, deniz_id = (seeder.members[name] for name in ("Elif", "Mert", "Deniz"))
    for name, kind, owner, balance in (
        (KASA, "ortak", None, 14000),
        (ELIF_BANK, "banka", elif_id, 9000),
        (MERT_BANK, "banka", mert_id, 8000),
        (ELIF_CARD, "kredi_karti", elif_id, -3600),
        (MERT_CARD, "kredi_karti", mert_id, -4200),
        (CASH, "nakit", None, 2500),
        (EMERGENCY, "birikim", None, 40000),
        (ELIF_SAVINGS, "birikim", elif_id, 45000),
        (GOAL_SAVINGS, "birikim", None, 12000),
        (BROKER, "yatirim", None, 30000),
        (DENIZ_WALLET, "nakit", deniz_id, 300),
        (DENIZ_SAVINGS, "birikim", deniz_id, 1200),
    ):
        statement_day, payment_day, limit = CARD_TERMS.get(name, (None, None, None))
        seeder.accounts[name] = seeder.add("accounts", {
            "name": name, "kind": kind, "owner_member_id": owner, "payment_day": payment_day,
            "statement_day": statement_day, "credit_limit_minor": None if limit is None else tl(limit),
            "track_balance": True, "opening_balance_minor": tl(balance), "opening_date": opening,
            "is_kasa": name == KASA,
            "saving_category_id": seeder.categories[SAVING_BOXES[name]] if name in SAVING_BOXES else None})


def seed_year_rates(seeder: Seeder) -> None:
    """İlk iki yılda kira ve mutfak payı daha yüksek, birikim payı daha düşüktü."""
    first_year = seeder.month(FIRST).year
    plans = (
        (first_year, (("Yatırım", 9), ("Özel Hedefler", 5), ("Kira ve Aidat", 22), ("Mutfak", 14))),
        (first_year + 1, (("Kira ve Aidat", 21), ("Mutfak", 13), ("Yatırım", 10), ("Özel Hedefler", 6))),
        (first_year + 2, (("Kira ve Aidat", 20), ("Mutfak", 12), ("Yatırım", 12))),
    )
    seeder.connection.execute("DELETE FROM plan_years")
    # Yıllar sırayla açılır: her biri öncekinin oranlarıyla başlar, yalnız değişenler yazılır.
    # Toplam hiçbir adımda %100'ü aşmasın diye önce azalanlar yazılır.
    plans = dict(plans)
    for year in range(first_year, seeder.today.year + 1):
        seeder.connection.execute("INSERT INTO plan_years (year) VALUES (?)", (year,))
        for name, percent in plans.get(year, ()):
            seeder.change("categories", seeder.categories[name], {"rate_bp": percent * 100, "year": year})


def seed_month(seeder: Seeder, offset: int) -> None:
    month = seeder.month(offset)
    level, prices = seeder.level(offset), seeder.prices(offset)
    record = seeder.record
    cost = lambda amount: seeder.vary(amount * prices)

    for name, bank in (("Elif", ELIF_BANK), ("Mert", MERT_BANK)):
        record(offset, 1, "income", "Maaş", tl(round(SALARIES[name] * level, -2)), name, bank, "Düzenli gelir")

    # Kasaya katkı, nakit çekme ve birikime ayrılanlar
    share = lambda amount: tl(round(amount * level / 500) * 500)
    record(offset, 2, "transfer", "Kasaya katkı", share(CONTRIBUTIONS["Elif"]), "Elif", ELIF_BANK, target=KASA)
    # Bu ay Mert'in katkısı beklenenden eksik: kasa sayfasındaki durum etiketi görülsün.
    mert = share(CONTRIBUTIONS["Mert"]) - (0 if offset else tl(3000))
    record(offset, 2, "transfer", "Kasaya katkı", mert, "Mert", MERT_BANK, target=KASA)
    record(offset, 1, "transfer", "Nakit çekme", tl(round(3600 * level + 3150 * prices, -2)), "Elif", KASA, target=CASH)
    record(offset, 2, "transfer", "Deniz'e harçlık", seeder.fixed(offset, 1000), "Deniz", KASA, target=DENIZ_WALLET)
    record(offset, 6, "transfer", "Kumbaraya", seeder.fixed(offset, 200), "Deniz", DENIZ_WALLET, target=DENIZ_SAVINGS)
    # Bu ayın acil durum payı henüz ayrılmadı: "Kalanı dağıt" denenebilsin.
    if offset:
        record(offset, 3, "transfer", "Acil durum birikimine", share(8000), "Elif", KASA, target=EMERGENCY)
    record(offset, 4, "transfer", "Tatil birikimine", share(6000), "Elif", KASA, target=GOAL_SAVINGS)
    record(offset, 3, "transfer", "Kişisel birikim", share(8000), "Elif", ELIF_BANK, target=ELIF_SAVINGS)
    record(offset, 3, "transfer", "Yatırım için", share(12000), "Mert", MERT_BANK, target=BROKER)

    for day, title, category, amount, account, member, yearly in MONTHLY_EXPENSES:
        record(offset, day, "expense", title, seeder.fixed(offset, amount) if yearly else cost(amount), member, account, category)
    record(offset, 15, "expense", "Doğalgaz faturası", cost(GAS_BY_MONTH[month.month - 1] * 1.3), "Mert", KASA, "Faturalar")
    if month.month not in (7, 8):
        record(offset, 2, "expense", "Okul servisi", seeder.fixed(offset, 2000), "Elif", KASA, "Ulaşım ve Araç")
    if offset % 2:
        record(offset, 19, "expense", "Kozmetik", cost(1150), "Elif", ELIF_CARD, "Kişisel Bakım")
        record(offset, 23, "expense", "Mutfak eşyası", cost(1350), "Elif", ELIF_CARD, "Ev İçi Diğer Giderler")
    else:
        record(offset, 18, "expense", "Konser biletleri", cost(1900), "Mert", MERT_CARD, "Tatil ve Eğlence")
    # Özel hedefler: kişinin kendisi için yaptığı harcamalar
    if offset % 3 == 1:
        record(offset, 12, "expense", "Fotoğrafçılık kursu", cost(5200), "Elif", ELIF_CARD, "Özel Hedefler")
    if offset % 4 == 2:
        record(offset, 13, "expense", "Motosiklet kursu", cost(6400), "Mert", MERT_CARD, "Özel Hedefler")

    # Yılın belli aylarında tekrar edenler
    if month.month in HOLIDAY_MONTHS.get(month.year, ()):
        record(offset, 8, "expense", "Bayram alışverişi", cost(5200), "Elif", ELIF_CARD, "Kişisel Bakım")
        record(offset, 10, "expense", "Bayram harçlıkları", cost(2500), "Mert", KASA, "Harçlık")
        record(offset, 9, "expense", "Bayram ziyareti yol", cost(3800), "Mert", MERT_CARD, "Tatil ve Eğlence")
    if month.month == 3:
        record(offset, 12, "expense", "Kasko ve trafik sigortası", seeder.fixed(offset, 16000), "Mert", MERT_CARD, "Ulaşım ve Araç")
    if month.month == 5:
        record(offset, 14, "expense", "Veteriner kontrolü", cost(2400), "Elif", ELIF_CARD, "Evcil Hayvan")
    if month.month == 7:
        day = seeder.when(offset, 9)
        if day:
            # Kayıtların ilk ayı temmuza denk gelirse birikim henüz küçüktür: olandan fazlası alınmaz.
            saved = min(seeder.fixed(offset, 40000), seeder.balance(GOAL_SAVINGS, day))
            record(offset, 9, "transfer", "Tatil için birikimden", saved, "Elif", GOAL_SAVINGS, target=KASA)
        record(offset, 10, "expense", "Yaz tatili (otel)", seeder.fixed(offset, 32000), "Mert", KASA, "Tatil ve Eğlence")
        record(offset, 11, "expense", "Yaz tatili (yol ve yemek)", cost(9000), "Elif", KASA, "Tatil ve Eğlence")
    if month.month == 9:
        record(offset, 8, "expense", "Okul kaydı ve kitaplar", seeder.fixed(offset, 9500), "Elif", KASA, "Eğitim")
        record(offset, 9, "expense", "Okul kıyafetleri", cost(3200), "Elif", ELIF_CARD, "Eğitim")
    if month.month == 10:
        coat = record(offset, 8, "expense", "Kışlık mont", cost(3400), "Elif", ELIF_CARD, "Kişisel Bakım")
        if coat:
            record(offset, 14, "refund", "Mont fiyat farkı iadesi", tl(round(600 * prices, -1)), "Elif", ELIF_CARD, "Kişisel Bakım", refund_of=coat)
    if month.month in (2, 8, 11):
        record(offset, 16, "income", "Serbest iş ödemesi", cost(9500), "Elif", ELIF_BANK, "Ek gelir")
    if month.month == 1:
        record(offset, 15, "income", "Yıllık ikramiye", seeder.fixed(offset, 38000), "Mert", MERT_BANK, "Ek gelir")
    if month.month in (4, 11):
        record(offset, 25, "expense", "Ev tamiri", cost(2800), "Mert", KASA, "Ev İçi Diğer Giderler")
    # Arada bir bölünmüş market fişi
    split_day = seeder.when(offset, 11)
    if split_day and offset % 3 == 0:
        parts = (("Mutfak", 1850), ("Evcil Hayvan", 420), ("Ev İçi Diğer Giderler", 385.5))
        apply_write(seeder.connection, "POST", "transactions", None, {
            "title": "Büyük market alışverişi", "transaction_date": split_day.isoformat(), "transaction_type": "expense",
            "member_id": seeder.members["Elif"], "account_id": seeder.accounts[KASA],
            "splits": [{"category_id": seeder.categories[name], "amount_minor": cost(amount)} for name, amount in parts]})


def seed_installments(seeder: Seeder) -> None:
    """Taksitli alışverişler; sonraki ayların taksitleri ileri tarihlidir."""
    for offset, day, title, amount, count, category, card, member in (
        (-32, 6, "Çamaşır makinesi", 21000, 9, "Ev İçi Diğer Giderler", ELIF_CARD, "Elif"),
        (-24, 12, "Diz üstü bilgisayar", 38000, 12, "Eğitim", MERT_CARD, "Mert"),
        (-15, 17, "Koltuk takımı", 42000, 10, "Ev İçi Diğer Giderler", ELIF_CARD, "Elif"),
        (-3, 8, "Buzdolabı", 36000, 9, "Ev İçi Diğer Giderler", ELIF_CARD, "Elif"),
        (-2, 20, "Cep telefonu", 28800, 12, "Kişisel Bakım", MERT_CARD, "Mert"),
        (0, 9, "Uçak bileti", 12600, 3, "Tatil ve Eğlence", ELIF_CARD, "Elif"),
    ):
        price = round(amount * seeder.prices(offset), -2)
        seeder.record(offset, day, "expense", title, tl(price), member, card, category, installments=count)


def pay_card_statements(seeder: Seeder) -> None:
    """Her son ödeme gününde kesim günündeki borç ödenir (bütün harcamalar girildikten sonra, eskiden yeniye)."""
    for offset in range(FIRST, 1):
        for name, bank, member in ((ELIF_CARD, ELIF_BANK, "Elif"), (MERT_CARD, MERT_BANK, "Mert")):
            statement_day, payment_day, _ = CARD_TERMS[name]
            due_date = day_in(seeder.month(offset), payment_day)
            card = dict(seeder.connection.execute("SELECT * FROM accounts WHERE id = ?", (seeder.accounts[name],)).fetchone())
            cut = statement_cuts(statement_day, due_date)[-2].isoformat()
            # İlk ayın ekstresi kayıtlardan önce kesilmiştir: açılıştaki borç ödenir.
            debt = -account_balance(seeder.connection, card, cut) if cut >= card["opening_date"] else -card["opening_balance_minor"]
            if debt > 0:
                seeder.record(offset, payment_day, "transfer", "Kart ekstresi ödemesi", debt, member, bank, target=name)


def sweep_surplus(seeder: Seeder) -> None:
    """Geçmiş ayların sonunda hesapta biriken fazla para birikime aktarılır; bakiyeler gerçekçi kalır."""
    for offset in range(FIRST, 0):
        day = day_in(seeder.month(offset), 28)
        level = seeder.level(offset)
        for source, target, keep, member, title in (
            (ELIF_BANK, ELIF_SAVINGS, 15000, "Elif", "Artan parayı birikime"),
            (MERT_BANK, BROKER, 18000, "Mert", "Artan parayı yatırıma"),
            (KASA, EMERGENCY, 25000, "Elif", "Kasada artanı birikime"),
        ):
            extra = seeder.balance(source, day) - tl(keep * level)
            extra -= extra % tl(500)
            if extra >= tl(1000):
                seeder.record(offset, 28, "transfer", title, extra, member, source, target=target)


def seed_goals(seeder: Seeder) -> None:
    """Aile ve kişisel birikim hedefleri: biri elle ayrılan tutarlarla, diğerleri hesap bakiyesinden izlenir."""
    ahead = lambda months: day_in(seeder.month(months), 15).isoformat()
    for name, member, target, target_date, account, months in (
        ("Yaz tatili", None, 90000, ahead(6), GOAL_SAVINGS, ()),
        ("Acil durum fonu", None, 600000, ahead(12), EMERGENCY, ()),
        ("Araba peşinatı", "Elif", 380000, ahead(18), ELIF_SAVINGS, ()),
        ("Bisiklet", "Deniz", 9000, ahead(8), DENIZ_SAVINGS, ()),
        ("Motosiklet ehliyeti", "Mert", 18000, ahead(4), None, range(-4, 1)),
        ("Fotoğraf makinesi", "Elif", 24000, None, None, range(-20, -12)),
    ):
        goal = seeder.add("goals", {
            "name": name, "member_id": seeder.members.get(member), "target_minor": tl(target), "target_date": target_date,
            "account_id": seeder.accounts.get(account)})
        for offset in months:
            when = seeder.when(offset, 5)
            if when:
                seeder.add("goal_entries", {"goal_id": goal, "amount_minor": tl(3000), "entry_date": when.isoformat()})
        if name == "Fotoğraf makinesi":
            seeder.change("goals", goal, {"active": False})


def seed_recurring(seeder: Seeder) -> None:
    for title, amount, category, account, member, day in (
        ("Ev kirası", 22000, "Kira ve Aidat", KASA, "Elif", 3),
        ("İnternet", 850, "Faturalar", KASA, "Elif", 26),
        ("Dijital abonelik", 229.99, "Tatil ve Eğlence", ELIF_CARD, "Elif", 21),
        ("Spor salonu üyeliği", 2000, "Hobi/Spor Aktiviteleri", ELIF_CARD, "Elif", 3),
        ("Burs bağışı", 2000, "Burs", ELIF_BANK, "Elif", 5),
    ):
        seeder.add("recurring", {
            "title": title, "amount_minor": tl(amount), "transaction_type": "expense",
            "category_id": seeder.categories[category], "member_id": seeder.members[member],
            "account_id": seeder.accounts[account], "frequency": "monthly",
            "next_date": next_after(seeder.today, day).isoformat()})
    march = date(seeder.today.year + (seeder.today >= date(seeder.today.year, 3, 12)), 3, 12)
    seeder.add("recurring", {
        "title": "Kasko ve trafik sigortası", "amount_minor": tl(19000), "transaction_type": "expense",
        "category_id": seeder.categories["Ulaşım ve Araç"], "member_id": seeder.members["Mert"],
        "account_id": seeder.accounts[MERT_CARD], "frequency": "yearly", "next_date": march.isoformat()})


def seed_investments(seeder: Seeder) -> None:
    yesterday = seeder.today - timedelta(days=1)

    def path(first: float, last: float, noise: float) -> list[float]:
        """İlk aydan bu aya uydurma bir fiyat eğrisi; son değer tam `last`."""
        steps = HISTORY_MONTHS - 1
        values = [first * (last / first) ** (i / steps) * (1 + seeder.random.uniform(-noise, noise)) for i in range(steps)]
        return [round(v, 2) for v in values] + [last]

    def on(offset: int) -> date:
        return min(seeder.month(offset), yesterday)

    usd = path(30.2, 43.1, 0.008)
    for offset, rate in zip(range(FIRST, 1), usd):
        upsert_fx(seeder.connection, {"currency": "USD", "rate_date": on(offset).isoformat(), "rate_micro": round(rate * 1e6)})
    upsert_fx(seeder.connection, {"currency": "USD", "rate_date": yesterday.isoformat(), "rate_micro": 43_100_000})
    rate_at = lambda offset: usd[offset - FIRST]

    # ad, sembol, tür, para birimi, sahip, ödeme hesabı, fiyatlar, alımlar (ay, gün, adet; adet yoksa TL tutarı)
    funds = path(2.05, 6.40, 0.02)
    monthly_fund = tuple((offset, 4, None) for offset in range(FIRST, 1))
    assets = (
        ("Örnek Hisse Senedi Fonu", "ORF", "fon", "TRY", None, BROKER, funds, monthly_fund),
        ("BIST örnek hisse", "ORNK", "hisse", "TRY", None, BROKER, path(118, 312.75, 0.07),
         ((-30, 9, 240), (-20, 9, 150), (-9, 11, 120))),
        ("Gram altın", "ALTIN", "altin", "TRY", "Elif", ELIF_SAVINGS, path(2050, 5980, 0.03),
         ((-33, 5, 8), (-27, 6, 6), (-19, 6, 6), (-11, 7, 5), (-5, 5, 4))),
        ("ABD örnek ETF", "OETF", "etf", "USD", "Elif", ELIF_SAVINGS, path(392, 537.1, 0.04), ((-22, 11, 3), (-8, 11, 2))),
        ("Bitcoin", "BTC", "kripto", "USD", "Elif", ELIF_SAVINGS, path(43000, 58500, 0.12), ((-18, 7, 0.01), (-6, 7, 0.006))),
        ("Nakit", "TL", "nakit", "TRY", None, BROKER, [1.0] * HISTORY_MONTHS, ((-2, 6, 5000),)),
    )
    for name, symbol, kind, currency, owner, account, prices, buys in assets:
        asset_id = seeder.add("assets", {
            "name": name, "symbol": symbol, "asset_type": kind, "currency": currency,
            "owner_member_id": seeder.members.get(owner), "account_id": seeder.accounts[account]})
        for offset, day, quantity in buys:
            value = seeder.when(offset, day)
            if value is None:
                continue
            price = prices[offset - FIRST]
            amount = quantity if quantity is not None else round(8000 * seeder.level(offset) / price, 2)
            seeder.add("trades", {"asset_id": asset_id, "trade_type": "buy", "trade_date": value.isoformat(),
                                  "quantity_micro": round(amount * 1e6), "price_minor": tl(price),
                                  "fx_rate_micro": round((rate_at(offset) if currency == "USD" else 1) * 1e6), "fee_minor": 0})
        if kind == "nakit":
            continue
        for offset, price in zip(range(FIRST, 1), prices):
            upsert_price(seeder.connection, {"asset_id": asset_id, "price_date": on(offset).isoformat(), "price_minor": tl(price)})
        upsert_price(seeder.connection, {"asset_id": asset_id, "price_date": yesterday.isoformat(), "price_minor": tl(prices[-1])})
        if symbol == "ORNK":
            for offset in range(FIRST + 8, 1):
                if seeder.month(offset).month == 5 and seeder.when(offset, 20):
                    seeder.add("trades", {"asset_id": asset_id, "trade_type": "dividend", "trade_date": seeder.when(offset, 20).isoformat(),
                                          "amount_minor": seeder.fixed(offset, 1800), "fee_minor": 0})


def seed_scenarios(seeder: Seeder) -> None:
    """İki örnek senaryo (devrede değil): tek üyenin gelirini kaybetmesi ya da yarıya inmesi."""
    for name, member, drop, extra, note, cuts in (
        ("Mert işsiz kalırsa", "Mert", 10000, 22000, "Örnek: işsizlik ödeneği ek gelir olarak yazıldı",
         {"Tatil ve Eğlence": 10000, "Yatırım": 10000, "Özel Hedefler": 10000, "Dışarıda Yemek": 5000, "Hobi/Spor Aktiviteleri": 5000}),
        ("Elif yarı zamanlı çalışırsa", "Elif", 5000, 0, "Örnek: maaş yarıya iner",
         {"Tatil ve Eğlence": 5000, "Özel Hedefler": 5000, "Yatırım": 4000, "Dışarıda Yemek": 3000}),
    ):
        seeder.add("scenarios", {"name": name, "member_id": seeder.members[member], "income_drop_bp": drop,
                                 "extra_income_minor": tl(extra), "note": note,
                                 "rules": [{"category_id": seeder.categories[c], "cut_bp": bp} for c, bp in cuts.items()]})


def seed_users(seeder: Seeder) -> None:
    """İki yönetici (eşler), üyenin PIN'i, paylaşım tercihleri ve onay bekleyen bir katılma isteği."""
    connection = seeder.connection
    for name in DEMO_ADMINS:
        connection.execute("UPDATE members SET role_id = ? WHERE id = ?", (access.admin_role_id(connection), seeder.members[name]))
        access.store_secret(connection, seeder.members[name], access.hash_password(DEMO_ADMIN_PASSWORD), password=True)
    for name, pin in DEMO_PINS.items():
        access.store_secret(connection, seeder.members[name], access.hash_pin(pin))
    # Deniz kayıtlarını paylaşır; Elif ve Mert paylaşmaz (yönetici olmayanlar yalnız kategori toplamlarını görür).
    connection.execute("UPDATE members SET sharing = 1 WHERE id = ?", (seeder.members["Deniz"],))
    connection.execute("INSERT INTO join_requests (name, pin_hash) VALUES ('Nermin', ?)", (access.hash_pin("4444"),))


def seed_family_demo(today: date | None = None) -> int:
    """Üç kişilik örnek aile ve üç yıllık kayıt: maaşlar, kasa, kartlar, taksitler, birikim, yatırımlar,
    hedefler, senaryolar ve kullanıcı girişleri. Yalnız boş veritabanına ekler; eklenen işlem sayısını döner."""
    today = today or date.today()
    initialize_database()
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        for table in ("transactions", "members", "accounts", "assets", "admin_account"):
            if connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                raise RuntimeError(NOT_EMPTY)
        seeder = Seeder(connection, today)
        save_household(connection, {"name": "Yılmaz Ailesi", "owner_name": "Elif", "setup_completed": True})
        seed_members(seeder)
        seed_accounts(seeder)
        seed_year_rates(seeder)
        for offset in range(FIRST, 1):
            seed_month(seeder, offset)
        seed_installments(seeder)
        pay_card_statements(seeder)
        seed_investments(seeder)
        sweep_surplus(seeder)
        seed_recurring(seeder)
        seed_goals(seeder)
        seed_scenarios(seeder)
        # Geçmiş yıllar kapatılır (en eskisinden başlayarak).
        for year in range(seeder.month(FIRST).year, today.year):
            close_year(connection, year)
        seed_users(seeder)
        return connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]


if __name__ == "__main__":
    try:
        count = seed_family_demo()
    except (RuntimeError, ValueError, KeyError, ApiError) as error:
        raise SystemExit(str(error)) from error
    print(f"Örnek aile kuruldu: {count} uydurma işlem, kartlar, birikim hesapları ve yatırımlar eklendi.")
    print(DEMO_HINT)
