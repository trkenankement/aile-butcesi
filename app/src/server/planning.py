"""Yıllık planın düzeni: yıl ekleme ve silme, kategori grupları."""

from __future__ import annotations

import sqlite3

import access
import clock
from access import ApiError
from fields import MAX_DATE, MIN_DATE, clean_int, clean_name, require_object, turkish_fold
from plan import check_rate_totals, effective_rates, keep_following_year, plan_years
from writes import apply_write

MAX_NEW_CATEGORIES = 50


def set_inflation(connection: sqlite3.Connection, payload: object, viewer: access.Viewer | None) -> dict[str, object]:
    """Yılın önceki yıla göre ortalama enflasyonu (onbinde); boş gönderilirse silinir."""
    payload = require_object(payload)
    year = clean_int(payload.get("year"), "Yıl", MIN_DATE.year, MAX_DATE.year)
    rate = payload.get("rate_bp")
    if rate is None:
        connection.execute("DELETE FROM inflation_rates WHERE year = ?", (year,))
    else:
        connection.execute("INSERT INTO inflation_rates (year, rate_bp) VALUES (?, ?) ON CONFLICT (year) DO UPDATE SET rate_bp = excluded.rate_bp",
                           (year, clean_int(rate, "Enflasyon", -5000, 100000)))
    return {"year": year, "rate_bp": rate}


def add_year(connection: sqlite3.Connection, payload: object, viewer: access.Viewer | None) -> dict[str, object]:
    """Yılı plana ekler. Verilmeyen oranlar önceki yıldan kopyalanır; yeni kategoriler aynı istekte eklenebilir."""
    payload = require_object(payload)
    year = clean_int(payload.get("year"), "Yıl", MIN_DATE.year, MAX_DATE.year)
    if year in plan_years(connection):
        raise ApiError(409, f"{year} yılı zaten ekli")
    chosen = payload.get("rates") or {}
    added = payload.get("categories") or []
    if not isinstance(chosen, dict) or not isinstance(added, list) or len(added) > MAX_NEW_CATEGORIES:
        raise ApiError(400, "Oranlar ve kategoriler okunamadı")
    current = effective_rates(connection, year)
    active = [row[0] for row in connection.execute("SELECT id FROM categories WHERE active = 1 AND behavior <> 'income'")]
    if set(chosen) - {str(category_id) for category_id in active}:
        raise ApiError(400, "Oranı girilen kategori bulunamadı")
    keep_following_year(connection, year, active)
    connection.execute("INSERT INTO plan_years (year) VALUES (?)", (year,))
    for category_id in active:
        rate = clean_int(chosen.get(str(category_id), current[category_id]), "Oran", 0, 10000)
        connection.execute("INSERT OR REPLACE INTO year_rates (year, category_id, rate_bp) VALUES (?, ?, ?)", (year, category_id, rate))
    check_rate_totals(connection, year)
    for category in added:
        apply_write(connection, "POST", "categories", None, {**require_object(category), "year": year}, viewer)
    return {"year": year}


def remove_year(connection: sqlite3.Connection, year: int) -> dict[str, object]:
    """Yanlış eklenen yılı plandan kaldırır. Kaydı olan ya da kapatılmış yıl kalır."""
    years = plan_years(connection)
    if year not in years:
        raise ApiError(404, f"{year} yılı planda yok")
    if connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
        raise ApiError(409, f"{year} yılı kapatılmış; silmek için önce yeniden açın")
    if len(years) == 1:
        raise ApiError(409, "Planda en az bir yıl kalmalıdır")
    # Taksitler sonraki yıla kendiliğinden kayıt yazar; henüz başlamamış yıl onlara rağmen silinebilir.
    if year <= clock.today().year and connection.execute(
            "SELECT 1 FROM transactions WHERE transaction_date BETWEEN ? AND ? LIMIT 1", (f"{year}-01-01", f"{year}-12-31")).fetchone():
        raise ApiError(409, f"{year} yılında kayıt var; planı silinemez")
    keep_following_year(connection, year, [row[0] for row in connection.execute("SELECT id FROM categories WHERE behavior <> 'income'")])
    connection.execute("DELETE FROM year_rates WHERE year = ?", (year,))
    connection.execute("DELETE FROM plan_years WHERE year = ?", (year,))
    return {"deleted_year": year}


def change_group(connection: sqlite3.Connection, payload: object, viewer: access.Viewer | None) -> dict[str, object]:
    """Kategori grubunun adını ya da sırasını değiştirir; `remove` grubu kategorileriyle kaldırır
    (kullanılmış kategori silinmez, pasifleşir)."""
    payload = require_object(payload)
    name = clean_name(payload.get("name"), "Grup")
    if connection.execute("SELECT 1 FROM categories WHERE group_name = ?", (payload["name"],)).fetchone():
        name = payload["name"]  # adında görünmez karakter kalmış eski grup da bulunur; yeni ad temizlenir
    members = connection.execute("SELECT id, behavior FROM categories WHERE group_name = ? ORDER BY sort_order, id", (name,)).fetchall()
    if not members:
        raise ApiError(404, "Grup bulunamadı")
    if payload.get("remove") is True:
        kept = [apply_write(connection, "DELETE", "categories", row["id"], {}, viewer)[1].get("deactivated", False) for row in members]
        return {"name": name, "deactivated": sum(kept), "deleted": len(kept) - sum(kept)}
    new_name = clean_name(payload.get("new_name", name), "Grup")
    # Yalnız harf büyüklüğü farklı iki grup oluşmasın: var olan grubun yazılışı kullanılır.
    for row in connection.execute("SELECT DISTINCT group_name FROM categories WHERE group_name <> ?", (name,)).fetchall():
        if turkish_fold(row[0]) == turkish_fold(new_name):
            new_name = row[0]
    connection.execute("UPDATE categories SET group_name = ? WHERE group_name = ?", (new_name, name))
    if "position" in payload:
        rows = connection.execute("SELECT id, group_name FROM categories WHERE behavior <> 'income' ORDER BY sort_order, id").fetchall()
        groups = list(dict.fromkeys(row["group_name"] for row in rows))
        if new_name in groups:
            groups.remove(new_name)
            groups.insert(clean_int(payload["position"], "Sıra", 0, 1000), new_name)
            ordered = sorted(rows, key=lambda row: groups.index(row["group_name"]))
            connection.executemany("UPDATE categories SET sort_order = ? WHERE id = ?",
                                   [(10 * (index + 1), row["id"]) for index, row in enumerate(ordered)])
    return {"name": new_name}
