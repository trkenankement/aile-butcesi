"""Kayıtların kendi içinde tutarlı olup olmadığına günde bir bakar; hiçbir kaydı değiştirmez.

Uygulamanın kendisi bu durumları oluşturmaz. Bulunursa dosya dışarıdan değiştirilmiş, eski ya da elle düzenlenmiş bir
yedek yüklenmiş ya da henüz bilinmeyen bir hata var demektir; yönetici Genel Bakış'ta görür."""

from __future__ import annotations

import sqlite3
import threading

import clock

import config
import vault
from access import ApiError
from db import database, using
from investments import check_positions

problems: list[str] = []
_last_checked = None
_lock = threading.Lock()


def find(connection: sqlite3.Connection) -> list[str]:
    def count(query: str) -> int:
        return connection.execute(f"SELECT COUNT(*) FROM ({query})").fetchone()[0]

    broken_assets = 0
    trades: dict[int, list[dict]] = {}
    for row in connection.execute("SELECT id, asset_id, trade_type, trade_date, quantity_micro FROM investment_trades"):
        trades.setdefault(row["asset_id"], []).append(dict(row))
    for rows in trades.values():
        try:
            check_positions(rows)
        except (ApiError, ValueError, TypeError):
            broken_assets += 1
    found = [
        ("{} kayıt, artık bulunmayan bir üyeye, hesaba ya da kategoriye bağlı", len(connection.execute("PRAGMA foreign_key_check").fetchall())),
        ("{} harcamanın iadeleri, harcamanın kendisinden büyük", count(
            "SELECT o.id FROM transactions r JOIN transactions o ON o.id = r.refund_of GROUP BY o.id HAVING SUM(-r.amount_minor) >"
            " (SELECT SUM(amount_minor) FROM transactions p WHERE p.id = o.id OR p.installment_group = o.id)")),
        ("{} taksitli alışverişin bazı taksitleri eksik", count(
            "SELECT installment_group FROM transactions WHERE installment_group IS NOT NULL GROUP BY installment_group"
            " HAVING COUNT(*) <> MAX(installment_count) OR COUNT(DISTINCT installment_no) <> COUNT(*) OR MIN(installment_no) <> 1"
            " OR MAX(installment_no) <> MAX(installment_count)")),
        ("{} hedefte birikim eksiye düşüyor", count(
            "SELECT goal_id FROM goal_entries GROUP BY goal_id HAVING SUM(amount_minor) < 0")),
        ("{} varlıkta satılan adet, alınandan fazla", broken_assets),
        ("{} işlemin türü ile hesabı ya da kategorisi uyuşmuyor", count(
            "SELECT id FROM transactions WHERE (transaction_type = 'transfer') <> (target_account_id IS NOT NULL)"
            " OR (transaction_type = 'transfer') <> (category_id IS NULL) OR amount_minor = 0 OR (amount_minor < 0 AND transaction_type <> 'expense')")),
    ]
    return [text.format(number) for text, number in found if number]


def invalidate() -> None:
    """Eski bir veritabanının sağlık sonucunu yeni geri yüklemeye taşıma."""
    global problems, _last_checked
    with _lock:
        problems = []
        _last_checked = None


def run(*, force: bool = True) -> None:
    """Yöneticiye yalnız toplamları göster; kilitli veriye dokunma ve eski sonucu saklama."""
    global problems, _last_checked
    with _lock:
        if vault.locked() or not config.DATABASE_PATH.exists():
            problems = []
            _last_checked = None
            return
        day = clock.today()
        if not force and _last_checked == day:
            return
        try:
            with using(config.DATABASE_PATH), database() as connection:
                connection.execute("PRAGMA query_only = ON")
                problems = find(connection)
        except (OSError, ApiError, *vault.AnyError):
            problems = ["Kayıt sağlığı denetlenemedi. Daha sonra yeniden deneyin."]
        _last_checked = day
