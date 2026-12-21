from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from server import DATABASE_PATH, TRANSACTION_TYPES, database, initialize_database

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
        connection.executemany(
            """
            INSERT INTO transactions
            (title, category, member_name, account_name, transaction_date, amount_minor, transaction_type)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    transaction["title"],
                    transaction["category"],
                    transaction["member_name"],
                    transaction["account_name"],
                    transaction["transaction_date"],
                    transaction["amount_minor"],
                    transaction["transaction_type"],
                )
                for transaction in transactions
            ],
        )
    return len(transactions)


if __name__ == "__main__":
    try:
        count = seed_demo_data()
    except (RuntimeError, ValueError, KeyError) as error:
        raise SystemExit(str(error)) from error
    print(f"{count} sentetik işlem iki örnek üye için SQLite'a eklendi.")