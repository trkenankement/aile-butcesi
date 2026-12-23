from __future__ import annotations

import calendar
import json
import random
from datetime import date, timedelta
from pathlib import Path

from server import (ApiError, RequestHandler, TRANSACTION_TYPES, account_balance, database, initialize_database,
                    save_household, statement_cuts, sync_member_income, upsert_fx, upsert_price, validate_transaction)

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
# Dolu örnek aile: tarihler bugüne göre üretilir, son altı ay dolu görünür.
# Bütün adlar, tutarlar ve fiyatlar uydurmadır.

HISTORY_MONTHS = 6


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
        _, body = RequestHandler.apply(self.connection, "POST", resource, None, payload)
        return body["id"]

    def vary(self, amount: float) -> int:
        """Tutarı en fazla %12 oynatır, çeyrek liraya yuvarlar."""
        return round(amount * self.random.uniform(0.88, 1.12) * 4) * 25

    def when(self, offset: int, day: int) -> date | None:
        value = day_in(month_start(self.today, offset), day)
        return value if value <= self.today else None

    def record(self, offset: int, day: int, kind: str, title: str, amount: int, member: str, account: str,
               category: str | None = None, target: str | None = None, **extra: object) -> int | None:
        value = self.when(offset, day)
        if value is None:
            return None
        payload = {"title": title, "transaction_date": value.isoformat(), "amount_minor": amount, "transaction_type": kind,
                   "member_id": self.members[member], "account_id": self.accounts[account], **extra}
        if category:
            payload["category_id"] = self.categories[category]
        if target:
            payload["target_account_id"] = self.accounts[target]
        return self.add("transactions", payload)


KASA, ELIF_BANK, MERT_BANK = "Ortak ev hesabı", "Elif maaş hesabı", "Mert maaş hesabı"
ELIF_CARD, MERT_CARD, CASH = "Elif kredi kartı", "Mert kredi kartı", "Nakit"
EMERGENCY, ELIF_SAVINGS, BROKER = "Acil durum birikimi", "Elif birikim hesabı", "Yatırım hesabı"
GOAL_SAVINGS = "Hedef birikimi"
# Birikim kutuları: hesap -> kategori
SAVING_BOXES = {EMERGENCY: "Sağlık ve Acil Durum", BROKER: "Yatırım", GOAL_SAVINGS: "Özel Hedefler"}

# Kart: hesap kesim günü, son ödeme günü, limit (TL)
CARD_TERMS = {ELIF_CARD: (30, 10, 60000), MERT_CARD: (17, 27, 80000)}

# (gün, başlık, kategori, tutar TL, hesap, üye, sabit mi)
MONTHLY_EXPENSES = (
    (1, "Harçlık", "Harçlık", 1500, CASH, "Elif", True),
    (15, "Harçlık", "Harçlık", 1500, CASH, "Mert", True),
    (3, "Ev kirası", "Kira ve Aidat", 17500, KASA, "Elif", True),
    (5, "Apartman aidatı", "Kira ve Aidat", 2400, KASA, "Mert", True),
    (2, "Haftalık market", "Mutfak", 2600, KASA, "Mert", False),
    (6, "Pazar alışverişi", "Mutfak", 900, CASH, "Elif", False),
    (9, "Market alışverişi", "Mutfak", 2200, ELIF_CARD, "Elif", False),
    (13, "Kasap", "Mutfak", 1750, KASA, "Mert", False),
    (20, "Haftalık market", "Mutfak", 2650, MERT_CARD, "Mert", False),
    (22, "Manav", "Mutfak", 720, CASH, "Elif", False),
    (8, "Elektrik faturası", "Faturalar", 1450, KASA, "Elif", False),
    (12, "Su faturası", "Faturalar", 620, KASA, "Elif", False),
    (18, "Telefon faturaları", "Faturalar", 890, KASA, "Mert", False),
    (5, "Akaryakıt", "Ulaşım ve Araç", 1900, MERT_CARD, "Mert", False),
    (19, "Akaryakıt", "Ulaşım ve Araç", 1800, MERT_CARD, "Mert", False),
    (11, "Toplu taşıma kartı", "Ulaşım ve Araç", 600, CASH, "Elif", True),
    (7, "Temizlik malzemeleri", "Ev İçi Diğer Giderler", 950, ELIF_CARD, "Elif", False),
    (4, "Kurs ücreti", "Eğitim", 1600, KASA, "Mert", True),
    (8, "Kedi maması ve kumu", "Kedi", 1150, ELIF_CARD, "Elif", False),
    (10, "Kuaför", "Kişisel Bakım", 950, ELIF_CARD, "Elif", False),
    (17, "Saç kesimi", "Kişisel Bakım", 430, CASH, "Mert", False),
    (14, "Sinema biletleri", "Tatil ve Eğlence", 560, MERT_CARD, "Mert", False),
    (6, "Akşam yemeği", "Dışarda Yemek", 1400, MERT_CARD, "Mert", False),
    (16, "Öğle yemeği", "Dışarda Yemek", 520, ELIF_CARD, "Elif", False),
    (21, "Kahve ve tatlı", "Dışarda Yemek", 380, CASH, "Elif", False),
    (3, "Spor salonu üyeliği", "Hobi/Spor Aktiviteleri", 1400, ELIF_CARD, "Elif", True),
    (16, "Yüzme havuzu", "Hobi/Spor Aktiviteleri", 680, MERT_CARD, "Mert", False),
    (5, "Burs bağışı", "Burs", 1500, ELIF_BANK, "Elif", True),
    (21, "Dijital abonelik", "Tatil ve Eğlence", 229.99, ELIF_CARD, "Elif", True),
    (26, "İnternet", "Faturalar", 649, KASA, "Elif", True),
)
# Doğalgaz faturası mevsime göre değişir (ocak..aralık).
GAS_BY_MONTH = (2600, 2400, 1900, 1300, 800, 500, 420, 400, 480, 900, 1600, 2150)


def seed_accounts(seeder: Seeder) -> None:
    opening = month_start(seeder.today, -(HISTORY_MONTHS - 1)).isoformat()
    elif_id, mert_id = seeder.members["Elif"], seeder.members["Mert"]
    for name, kind, owner, balance in (
        (KASA, "ortak", None, 18000),
        (ELIF_BANK, "banka", elif_id, 14000),
        (MERT_BANK, "banka", mert_id, 11000),
        (ELIF_CARD, "kredi_karti", elif_id, -8450),
        (MERT_CARD, "kredi_karti", mert_id, -9820),
        (CASH, "nakit", None, 2500),
        (EMERGENCY, "birikim", None, 120000),
        (ELIF_SAVINGS, "birikim", elif_id, 35000),
        (GOAL_SAVINGS, "birikim", None, 8000),
        (BROKER, "yatirim", None, 45000),
    ):
        statement_day, payment_day, limit = CARD_TERMS.get(name, (None, None, None))
        seeder.accounts[name] = seeder.add("accounts", {
            "name": name, "kind": kind, "owner_member_id": owner, "payment_day": payment_day,
            "statement_day": statement_day, "credit_limit_minor": None if limit is None else tl(limit),
            "track_balance": True, "opening_balance_minor": tl(balance), "opening_date": opening,
            "is_kasa": name in (KASA, EMERGENCY),
            "saving_category_id": seeder.categories[SAVING_BOXES[name]] if name in SAVING_BOXES else None})


def seed_months(seeder: Seeder) -> None:
    first = -(HISTORY_MONTHS - 1)
    for offset in range(first, 1):
        month = month_start(seeder.today, offset)
        raised = offset >= -2
        seeder.record(offset, 1, "income", "Maaş", tl(47500 if raised else 46000), "Elif", ELIF_BANK, "Düzenli gelir")
        seeder.record(offset, 1, "income", "Maaş", tl(53000), "Mert", MERT_BANK, "Düzenli gelir")

        # Kasaya katkı, nakit çekme ve birikime ayrılanlar
        seeder.record(offset, 2, "transfer", "Kasaya katkı", tl(24000), "Elif", ELIF_BANK, target=KASA)
        # Bu ay Mert'in katkısı beklenenden eksik: kasa sayfasındaki durum etiketi görülsün.
        seeder.record(offset, 2, "transfer", "Kasaya katkı", tl(28000 if offset else 25000), "Mert", MERT_BANK, target=KASA)
        seeder.record(offset, 1, "transfer", "Nakit çekme", tl(6000), "Elif", KASA, target=CASH)
        seeder.record(offset, 3, "transfer", "Acil durum birikimine", tl(8000), "Elif", KASA, target=EMERGENCY)
        # Bu ayın hedef payı henüz ayrılmadı: "Kalanı dağıt" denenebilsin.
        if offset:
            seeder.record(offset, 4, "transfer", "Hedef birikimine", tl(4000), "Elif", KASA, target=GOAL_SAVINGS)
        seeder.record(offset, 3, "transfer", "Kişisel birikim", tl(6000), "Elif", ELIF_BANK, target=ELIF_SAVINGS)
        seeder.record(offset, 3, "transfer", "Yatırım için", tl(10000), "Mert", MERT_BANK, target=BROKER)

        for day, title, category, amount, account, member, fixed in MONTHLY_EXPENSES:
            seeder.record(offset, day, "expense", title, tl(amount) if fixed else seeder.vary(amount),
                          member, account, category)
        seeder.record(offset, 15, "expense", "Doğalgaz faturası", seeder.vary(GAS_BY_MONTH[month.month - 1]),
                      "Mert", KASA, "Faturalar")
        if offset % 2:
            seeder.record(offset, 19, "expense", "Kozmetik", seeder.vary(1150), "Elif", ELIF_CARD, "Kişisel Bakım")
            seeder.record(offset, 23, "expense", "Mutfak eşyası", seeder.vary(1350), "Elif", ELIF_CARD, "Ev İçi Diğer Giderler")
        else:
            seeder.record(offset, 18, "expense", "Konser biletleri", seeder.vary(1900), "Mert", MERT_CARD, "Tatil ve Eğlence")

    # Taksitli alışverişler; sonraki ayların taksitleri ileri tarihlidir.
    for offset, day, title, amount, count, category, card, member in (
        (-3, 8, "Buzdolabı", 18000, 9, "Ev İçi Diğer Giderler", ELIF_CARD, "Elif"),
        (-2, 20, "Cep telefonu", 14400, 12, "Kişisel Bakım", MERT_CARD, "Mert"),
        (0, 9, "Uçak bileti", 6300, 3, "Tatil ve Eğlence", ELIF_CARD, "Elif"),
    ):
        seeder.record(offset, day, "expense", title, tl(amount), member, card, category, installments=count)

    # Ara sıra olan kayıtlar
    seeder.record(-4, 12, "expense", "Tatil (otel ve yol)", tl(21400), "Mert", MERT_CARD, "Tatil ve Eğlence")
    seeder.record(-2, 16, "income", "Serbest iş ödemesi", tl(6500), "Elif", ELIF_BANK, "Ek gelir")
    coat = seeder.record(-1, 8, "expense", "Kışlık mont", tl(3200), "Elif", ELIF_CARD, "Kişisel Bakım")
    if coat:
        seeder.record(-1, 14, "refund", "Mont fiyat farkı iadesi", tl(600), "Elif", ELIF_CARD, "Kişisel Bakım", refund_of=coat)
    seeder.record(0, 19, "expense", "Mutfak musluğu tamiri", tl(940), "Mert", KASA, "Ev İçi Diğer Giderler")
    split_date = seeder.when(0, 11)
    if split_date:
        parts = (("Mutfak", 1850), ("Kedi", 420), ("Ev İçi Diğer Giderler", 385.5))
        RequestHandler.apply(seeder.connection, "POST", "transactions", None, {
            "title": "Büyük market alışverişi", "transaction_date": split_date.isoformat(), "transaction_type": "expense",
            "member_id": seeder.members["Elif"], "account_id": seeder.accounts[KASA],
            "splits": [{"category_id": seeder.categories[name], "amount_minor": tl(amount)} for name, amount in parts]})

    pay_card_statements(seeder, first)


def seed_goals(seeder: Seeder) -> None:
    """Aile ve kişisel birikim hedefleri: biri elle ayrılan tutarlarla, diğerleri hesap bakiyesinden izlenir."""
    ahead = lambda months: day_in(month_start(seeder.today, months), 15).isoformat()
    for name, member, target, target_date, account, monthly in (
        ("Yaz tatili", None, 60000, ahead(6), GOAL_SAVINGS, 0),
        ("Acil durum fonu", None, 240000, ahead(12), EMERGENCY, 0),
        ("Araba peşinatı", "Elif", 150000, ahead(18), ELIF_SAVINGS, 0),
        ("Motosiklet ehliyeti", "Mert", 18000, ahead(4), None, 3000),
    ):
        goal = seeder.add("goals", {
            "name": name, "member_id": seeder.members.get(member), "target_minor": tl(target), "target_date": target_date,
            "account_id": seeder.accounts.get(account)})
        for offset in range(-4, 1) if monthly else ():
            when = seeder.when(offset, 5)
            if when:
                seeder.add("goal_entries", {"goal_id": goal, "amount_minor": tl(monthly), "entry_date": when.isoformat()})


def pay_card_statements(seeder: Seeder, first: int) -> None:
    """Her son ödeme gününde kesim günündeki borç ödenir (bütün harcamalar girildikten sonra, eskiden yeniye)."""
    for offset in range(first, 1):
        for name, bank, member in ((ELIF_CARD, ELIF_BANK, "Elif"), (MERT_CARD, MERT_BANK, "Mert")):
            statement_day, payment_day, _ = CARD_TERMS[name]
            due_date = day_in(month_start(seeder.today, offset), payment_day)
            card = dict(seeder.connection.execute("SELECT * FROM accounts WHERE id = ?", (seeder.accounts[name],)).fetchone())
            cut = statement_cuts(statement_day, due_date)[-2].isoformat()
            # İlk ayın ekstresi kayıtlardan önce kesilmiştir: açılıştaki borç ödenir.
            debt = -account_balance(seeder.connection, card, cut) if cut >= card["opening_date"] else -card["opening_balance_minor"]
            if debt > 0:
                seeder.record(offset, payment_day, "transfer", "Kart ekstresi ödemesi", debt, member, bank, target=name)


def seed_recurring(seeder: Seeder) -> None:
    for title, amount, category, account, member, day in (
        ("Ev kirası", 17500, "Kira ve Aidat", KASA, "Elif", 3),
        ("İnternet", 649, "Faturalar", KASA, "Elif", 26),
        ("Dijital abonelik", 229.99, "Tatil ve Eğlence", ELIF_CARD, "Elif", 21),
    ):
        seeder.add("recurring", {
            "title": title, "amount_minor": tl(amount), "transaction_type": "expense",
            "category_id": seeder.categories[category], "member_id": seeder.members[member],
            "account_id": seeder.accounts[account], "frequency": "monthly",
            "next_date": next_after(seeder.today, day).isoformat()})


def seed_investments(seeder: Seeder) -> None:
    yesterday = seeder.today - timedelta(days=1)
    # Döviz kuru geçmişi (uydurma): her ay başı ve dün.
    usd = (39.4, 40.1, 40.9, 41.6, 42.3, 42.8)
    for offset, rate in zip(range(-(HISTORY_MONTHS - 1), 1), usd):
        day = min(month_start(seeder.today, offset), yesterday)
        upsert_fx(seeder.connection, {"currency": "USD", "rate_date": day.isoformat(), "rate_micro": round(rate * 1e6)})
    upsert_fx(seeder.connection, {"currency": "USD", "rate_date": yesterday.isoformat(), "rate_micro": 43_100_000})

    # ad, sembol, tür, para birimi, sahip, hesap, ay başı fiyatları (son değer güncel), alımlar (ay, gün, adet, fiyat, kur)
    assets = (
        ("Örnek Hisse Senedi Fonu", "ORF", "fon", "TRY", None, BROKER, (4.20, 4.45, 4.62, 4.98, 5.21, 5.40, 5.61),
         tuple((offset, 4, 1200, price, 1) for offset, price in zip(range(-5, 1), (4.21, 4.47, 4.63, 4.99, 5.22, 5.41)))),
        ("BIST örnek hisse", "ORNK", "hisse", "TRY", None, BROKER, (280, 291.5, 276, 302, 298, 305, 312.75),
         ((-4, 9, 100, 291.5, 1), (-2, 9, 50, 301, 1))),
        ("Gram altın", "ALTIN", "altin", "TRY", "Elif", None, (4100, 4380, 4700, 5200, 5450, 5750, 5980),
         ((-5, 5, 25, 4100, 1), (-2, 6, 10, 5200, 1))),
        ("ABD örnek ETF", "OETF", "etf", "USD", "Elif", None, (470, 478, 482, 495, 510, 522, 537.1),
         ((-3, 11, 8, 482, 40.9),)),
        ("Bitcoin", "BTC", "kripto", "USD", "Elif", None, (64000, 66500, 61000, 57000, 60500, 59000, 58500),
         ((-3, 7, 0.015, 61000, 40.9),)),
    )
    for name, symbol, kind, currency, owner, account, prices, buys in assets:
        asset_id = seeder.add("assets", {
            "name": name, "symbol": symbol, "asset_type": kind, "currency": currency,
            "owner_member_id": seeder.members.get(owner), "account_id": seeder.accounts[account] if account else None})
        for offset, day, quantity, price, rate in buys:
            value = seeder.when(offset, day)
            if value is None:
                continue
            seeder.add("trades", {"asset_id": asset_id, "trade_type": "buy", "trade_date": value.isoformat(),
                                  "quantity_micro": round(quantity * 1e6), "price_minor": tl(price),
                                  "fx_rate_micro": round(rate * 1e6), "fee_minor": 0})
        for offset, price in zip(range(-(HISTORY_MONTHS - 1), 1), prices):
            day = min(month_start(seeder.today, offset), yesterday)
            upsert_price(seeder.connection, {"asset_id": asset_id, "price_date": day.isoformat(), "price_minor": tl(price)})
        upsert_price(seeder.connection, {"asset_id": asset_id, "price_date": yesterday.isoformat(), "price_minor": tl(prices[-1])})
        dividend_date = seeder.when(-1, 20)
        if symbol == "ORNK" and dividend_date:
            seeder.add("trades", {"asset_id": asset_id, "trade_type": "dividend", "trade_date": dividend_date.isoformat(),
                                  "amount_minor": tl(900), "fee_minor": 0})


def seed_scenario(seeder: Seeder) -> None:
    """Tek üyenin gelirini kaybettiği örnek senaryo (devrede değil)."""
    cuts = {"Tatil ve Eğlence": 10000, "Yatırım": 10000, "Özel Hedefler": 10000, "Dışarda Yemek": 5000, "Hobi/Spor Aktiviteleri": 5000}
    seeder.add("scenarios", {"name": "Mert işsiz kalırsa", "member_id": seeder.members["Mert"], "income_drop_bp": 10000,
                             "extra_income_minor": tl(18000), "note": "Örnek: işsizlik ödeneği ek gelir olarak yazıldı",
                             "rules": [{"category_id": seeder.categories[name], "cut_bp": cut} for name, cut in cuts.items()]})


def seed_family_demo(today: date | None = None) -> int:
    """İki kişilik örnek aile: ortak hesap, kartlar, birikim, tekrar eden ödemeler, yatırımlar.
    Yalnız boş veritabanına ekler; eklenen işlem sayısını döner."""
    today = today or date.today()
    initialize_database()
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        for table in ("transactions", "members", "accounts", "assets"):
            if connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                raise RuntimeError(NOT_EMPTY)
        seeder = Seeder(connection, today)
        save_household(connection, {"name": "Yılmaz Ailesi", "owner_name": "Elif", "setup_completed": True})
        for name, income in (("Elif", 46000), ("Mert", 53000)):
            seeder.members[name] = seeder.add("members", {"name": name, "monthly_income_minor": tl(income)})
        RequestHandler.apply(connection, "PUT", "members", seeder.members["Elif"], {
            "monthly_income_minor": tl(47500), "income_from": month_start(today, -2).strftime("%Y-%m")})
        for name, expected in (("Elif", 24000), ("Mert", 28000)):
            RequestHandler.apply(connection, "PUT", "members", seeder.members[name], {"kasa_expected_minor": tl(expected)})
        seed_accounts(seeder)
        seed_months(seeder)
        seed_recurring(seeder)
        seed_investments(seeder)
        seed_goals(seeder)
        seed_scenario(seeder)
        # Mert spor harcamalarının satırlarını açar; Elif yalnız kategori toplamlarını paylaşır.
        connection.execute("UPDATE members SET share_details = 'categories' WHERE id = ?", (seeder.members["Mert"],))
        connection.execute("INSERT INTO member_shares (member_id, category_id) VALUES (?, ?)",
                           (seeder.members["Mert"], seeder.categories["Hobi/Spor Aktiviteleri"]))
        return connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]


if __name__ == "__main__":
    try:
        count = seed_family_demo()
    except (RuntimeError, ValueError, KeyError, ApiError) as error:
        raise SystemExit(str(error)) from error
    print(f"Örnek aile kuruldu: {count} uydurma işlem, kartlar, birikim hesapları ve yatırımlar eklendi.")
