"""Silinen işlemi geri alma. Silinen satırlar kısa süre yalnız bellekte tutulur; dosyaya ve yedeğe yazılmaz."""

from __future__ import annotations

import secrets
import sqlite3
import threading
import time

import access
import db
import vault
from fields import ApiError, ensure_year_open
from currency_ledger import is_foreign_movement, is_foreign_transfer
from fx_bank_contract import preview_bank_transfer, preview_foreign_movement
from investments import linked_transfer

KEEP_SECONDS = 600
MAX_KEPT = 50

_lock = threading.Lock()
_kept: dict[str, dict] = {}


def remember(connection: sqlite3.Connection, viewer: access.Viewer | None, ids: list[int]) -> str:
    """Silinmek üzere olan satırları saklar; geri almak için gereken anahtarı verir."""
    marks = ", ".join("?" * len(ids))
    rows = [dict(row) for row in connection.execute(f"SELECT * FROM transactions WHERE id IN ({marks}) ORDER BY id", ids)]
    refunds = [tuple(row) for row in connection.execute(
        f"SELECT id, refund_of, version FROM transactions WHERE refund_of IN ({marks}) AND id NOT IN ({marks})", ids * 2)]
    # Satışla birlikte girilen aktarma geri gelince yine o satışa bağlanır.
    trades = [(row["id"], row["transfer_id"], row["version"]) for row in connection.execute(
        f"SELECT * FROM investment_trades WHERE transfer_id IN ({marks})", ids).fetchall() if linked_transfer(connection, row) is not None]
    token, now = secrets.token_urlsafe(18), time.monotonic()
    with _lock:
        for old in [key for key, kept in _kept.items() if now - kept["time"] > KEEP_SECONDS] + list(_kept)[:max(0, len(_kept) - MAX_KEPT + 1)]:
            _kept.pop(old, None)
        _kept[token] = {"time": now, "viewer": viewer.id if viewer else None, "path": db.current_path(), "rows": rows, "refunds": refunds, "trades": trades}
    return token


def forget_all() -> None:
    with _lock:
        _kept.clear()


def fits(connection: sqlite3.Connection, refund: dict) -> bool:
    """İade, bağlı olduğu harcamaya hâlâ uyuyor mu? İade silikken harcamanın türü ya da tarihi değiştirilmiş,
    tutarı küçülmüş olabilir: tür gider kalmalı, tarih iadeden sonra olmamalı, kalan tutar (taksitliyse bütününün) yetmeli."""
    original = connection.execute("SELECT transaction_type, amount_minor, transaction_date FROM transactions WHERE id = ?",
                                  (refund["refund_of"],)).fetchone()
    if original is None or original["transaction_type"] != "expense" or original["amount_minor"] <= 0 \
            or original["transaction_date"] > refund["transaction_date"]:
        return False
    cap = connection.execute("SELECT SUM(amount_minor) FROM transactions WHERE id = :o OR installment_group = :o", {"o": refund["refund_of"]}).fetchone()[0]
    used = connection.execute("SELECT COALESCE(SUM(-amount_minor), 0) FROM transactions WHERE refund_of = ?", (refund["refund_of"],)).fetchone()[0]
    return used - refund["amount_minor"] <= cap


def restore(connection: sqlite3.Connection, viewer: access.Viewer | None, token: object) -> dict[str, object]:
    with _lock:
        kept = _kept.get(token) if isinstance(token, str) else None
    if kept is None or time.monotonic() - kept["time"] > KEEP_SECONDS or kept["viewer"] != (viewer.id if viewer else None) \
            or kept["path"] != db.current_path():
        raise ApiError(410, "Geri alma süresi doldu; kaydı yeniden girin")
    failed = ApiError(409, "Geri alınamadı: kaydın üyesi, hesabı ya da kategorisi bu arada değişmiş")
    restored = {row["id"] for row in kept["rows"]}
    try:
        for row in kept["rows"]:
            ensure_year_open(connection, row["transaction_date"])
            if is_foreign_movement(row):
                source=connection.execute("SELECT * FROM accounts WHERE id=?",(row["account_id"],)).fetchone()
                if source is None:
                    raise failed
                if is_foreign_transfer(row):
                    target=connection.execute("SELECT * FROM accounts WHERE id=?",(row["target_account_id"],)).fetchone()
                    if target is None:
                        raise failed
                    preview_bank_transfer(connection,row,dict(source),dict(target))
                else:
                    preview_foreign_movement(connection,row,dict(source))
            if row["refund_of"] is not None and row["refund_of"] not in restored and not fits(connection, row):
                row = {**row, "refund_of": None}  # harcaması bu arada silinmiş ya da değişmiş: bağımsız iade olarak döner
            if row["recurring_id"] is not None and connection.execute("SELECT 1 FROM recurring WHERE id = ?", (row["recurring_id"],)).fetchone() is None:
                row = {**row, "recurring_id": None}
            connection.execute(f"INSERT INTO transactions ({', '.join(row)}) VALUES ({', '.join(':' + key for key in row)})",
                               {**row, "version": row["version"] + 1})
        for refund, original, version in kept["refunds"]:  # arada düzenlenen iade bağımsız kalır
            connection.execute("UPDATE transactions SET refund_of = ? WHERE id = ? AND refund_of IS NULL AND version = ?", (original, refund, version))
        for trade, transfer, version in kept["trades"]:
            # Satış bu arada değişmiş ya da silinmişse aktarma tek başına dönüp parayı ikinci kez taşımasın.
            if not connection.execute("UPDATE investment_trades SET transfer_id = ? WHERE id = ? AND transfer_id IS NULL AND version = ?",
                                      (transfer, trade, version)).rowcount:
                raise ApiError(409, "Geri alınamadı: bağlı yatırım işlemi bu arada değişmiş")
    except vault.IntegrityError:
        raise failed from None
    with _lock:
        _kept.pop(token, None)
    return {"ids": sorted(restored)}
