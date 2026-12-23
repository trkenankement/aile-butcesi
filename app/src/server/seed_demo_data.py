from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from server import ApiError, TRANSACTION_TYPES, database, initialize_database, sync_member_income, validate_transaction

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATASET_PATH = PROJECT_ROOT / "sample-data" / "demo-household.json"


def seed_demo_data() -> int:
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
            raise RuntimeError("Yerel veritabanı boş değil; örnek veriler eklenmedi")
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


if __name__ == "__main__":
    try:
        count = seed_demo_data()
    except (RuntimeError, ValueError, KeyError, ApiError) as error:
        raise SystemExit(str(error)) from error
    print(f"{count} sentetik işlem iki örnek üye için SQLite'a eklendi.")