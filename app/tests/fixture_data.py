"""Sunucu testlerinin kullandığı sabit kayıtlar."""

import json
from datetime import date
from pathlib import Path

import config
from db import database, initialize_database
from fields import TRANSACTION_TYPES
from ledger import validate_transaction
from records import sync_member_income
from seed_demo_data import NOT_EMPTY

DATASET_PATH = Path(__file__).with_name("demo-household.json")
_empty: dict[date, bytes] = {}


def new_database() -> None:
    """Boş, güncel şemalı veritabanı. Göçler bir kez çalışır, sonraki testler dosyanın kopyasıyla başlar; her göç diske
    ayrı yazıldığından her testte yinelenmesi, özellikle Windows'ta, denemeyi uzatıyordu. Göçleri test_upgrade.py dener."""
    if (made := _empty.get(date.today())) is None:  # göçler içinde bulunulan yılı plana ekler
        initialize_database()
        _empty[date.today()] = config.DATABASE_PATH.read_bytes()
    else:
        config.DATABASE_PATH.write_bytes(made)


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
