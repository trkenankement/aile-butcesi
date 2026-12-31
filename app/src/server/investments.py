"""Yatırım varlıkları, alım satım, fiyat ve döviz kayıtları, portföy."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date

import access
from access import ApiError
from currency_ledger import account_has_foreign_transfer, is_foreign_account
from fields import (MAX_AMOUNT_MINOR, MAX_SCALED, TEXT_LIMITS, clean_active, clean_date, clean_int, clean_name, div_round,
    ensure_year_open, optional_ref, require_object, turkish_fold)
from market import CURRENCIES, MICRO, PRICE_E10_MAX, PRICE_E10_PER_MINOR, base_currency, clean_price_source, prices_status, tcmb_status

ASSET_TYPES = {"hisse", "fon", "etf", "altin", "doviz", "kripto", "tahvil", "nakit", "diger"}


# bonus: bedelsiz ve bölünme (adet artar), merge: hisse birleştirme (adet azalır). İkisi de para hareketi değildir.
TRADE_TYPES = {"buy", "sell", "dividend", "fee", "bonus", "merge"}
SPLITS = ("bonus", "merge")


# Son fiyatı bu günden eski olan varlık "fiyat eski" diye işaretlenir.
STALE_PRICE_DAYS = 7


def asset_kind(asset: sqlite3.Row | dict) -> str:
    return "nakit" if asset["is_cash"] else asset["asset_type"]


def validate_asset(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    get = lambda key, default=None: payload.get(key, current[key] if current is not None else default)
    asset_type = payload.get("asset_type", asset_kind(current) if current is not None else "hisse")
    if asset_type not in ASSET_TYPES:
        raise ApiError(400, "Geçersiz varlık türü")
    cash = asset_type == "nakit"
    base = base_currency(connection)
    currency = get("currency", base)
    if cash and currency != base:
        raise ApiError(400, "Nakit yalnız ailenin para biriminde olabilir; yabancı para için Döviz türünü seçin")
    if currency not in CURRENCIES:
        raise ApiError(400, "Para birimi TRY, USD, EUR ya da GBP olmalıdır")
    has_trades = current is not None and connection.execute(
        "SELECT 1 FROM investment_trades WHERE asset_id = ?", (current["id"],)).fetchone() is not None
    if current is not None and (currency != current["currency"] or cash != bool(current["is_cash"])):
        if has_trades:
            raise ApiError(409, "İşlemi olan varlığın para birimi değiştirilemez; nakde ya da nakitten başka türe çevrilemez")
        # Yalnız fiyatı olan varlık yanlış tanımlanmış demektir; eski fiyatlar yeni para biriminde anlamsızdır.
        connection.execute("DELETE FROM asset_prices WHERE asset_id = ?", (current["id"],))
    symbol = get("symbol")
    symbol = clean_name(symbol, "Sembol", 20).upper() if symbol not in (None, "") else None
    keep = (lambda field: current[field] if current is not None else None)
    account_id = optional_ref(connection, "accounts", get("account_id"), "Hesap", keep("account_id"))
    owner = optional_ref(connection, "members", get("owner_member_id"), "Üye", keep("owner_member_id"))
    if account_id is not None:
        account = connection.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if is_foreign_account(connection,account) or account_has_foreign_transfer(connection,account_id):
            raise ApiError(409,"Döviz hesabı veya döviz transferi geçmişi olan hesap yatırıma bağlanamaz.")
        if account["kind"] == "kredi_karti":
            raise ApiError(400, "Varlık kredi kartı hesabına bağlanamaz")
        # Ortak hesapta kişi adına yatırım açıkça tutulabilir; özel hesap başka kişiye/ortak varlığa bağlanamaz.
        if account["owner_member_id"] is not None and account["owner_member_id"] != owner and (
                current is None or current["account_id"] != account_id or current["owner_member_id"] != owner):
            raise ApiError(400, "Özel hesap ile bağlı varlığın sahibi aynı olmalıdır")
    if has_trades and account_id != current["account_id"]:
        raise ApiError(409, "İşlemi olan varlığın hesabı değiştirilemez; geçmiş işlemler o hesabın bakiyesini etkiliyor")
    price_source = "elle" if cash else get("price_source", "elle")
    price_code = clean_price_source(price_source, get("price_code"), currency)
    name = clean_name(get("name"), "Varlık adı")
    for other in connection.execute("SELECT id, name, active FROM assets WHERE id IS NOT ?", (current["id"] if current is not None else None,)):
        if turkish_fold(other["name"]) == turkish_fold(name):
            raise ApiError(409, "Bu adla bir varlık zaten var" if other["active"] else
                           "Bu adla pasif bir varlık var; Yatırımlar'da pasif varlıkları gösterip yeniden etkinleştirin")
    return {
        "name": name,
        "symbol": symbol,
        "asset_type": "diger" if cash else asset_type,
        "is_cash": int(cash),
        "currency": currency,
        "owner_member_id": owner,
        "account_id": account_id,
        "active": clean_active(payload, current["active"] if current is not None else 1),
        "price_source": price_source,
        "price_code": price_code,
    }


def unit_price_e10(row: sqlite3.Row | dict) -> int:
    return row["price_e10"] or row["price_minor"] * PRICE_E10_PER_MINOR


def clean_unit_price(payload: dict, minor: object, scaled: object) -> tuple[int, int | None]:
    """(kuruş, × 10^10) çifti. Yalnız kuruş gönderildiyse eski ayrıntılı fiyat geçersizdir."""
    if payload.get("price_e10") is None and "price_minor" in payload:
        scaled = None
    if scaled is None:
        return clean_int(minor, "Birim fiyat", 0, MAX_SCALED), None
    scaled = clean_int(scaled, "Birim fiyat", 1, min(PRICE_E10_MAX, MAX_SCALED * PRICE_E10_PER_MINOR))
    return div_round(scaled, PRICE_E10_PER_MINOR), scaled


def trade_gross_minor(trade: sqlite3.Row | dict) -> int:
    return div_round(trade["quantity_micro"] * unit_price_e10(trade), MICRO * PRICE_E10_PER_MINOR)


def trade_cash_minor(trade: sqlite3.Row | dict) -> int:
    """İşlemin varlık para birimindeki nakit etkisi: alımda eksi, satışta, temettüde artı, masrafta eksi."""
    gross = trade_gross_minor(trade)
    kind = trade["trade_type"]
    if kind == "buy":
        return -(gross + trade["fee_minor"])
    if kind == "sell":
        return gross - trade["fee_minor"]
    if kind == "dividend":
        return trade["amount_minor"] - trade["fee_minor"]
    return -trade["amount_minor"]


def to_try(amount_minor: int, fx_rate_micro: int) -> int:
    return div_round(amount_minor * fx_rate_micro, MICRO)


def market_value_minor(quantity_micro: int, price_e10: int, fx_rate_micro: int) -> int:
    """Gerçek nakit hareketinden ayrı piyasa değerlemesi: yalnız aile para birimindeki son tutarı yuvarla."""
    return div_round(quantity_micro * price_e10 * fx_rate_micro, MICRO * PRICE_E10_PER_MINOR * MICRO)


def linked_transfer(connection: sqlite3.Connection, trade: sqlite3.Row | dict) -> sqlite3.Row | None:
    """Satışla birlikte girilen transfer. Elle değiştirilmişse artık satışa bağlı sayılmaz ve ona dokunulmaz."""
    if trade["transfer_id"] is None:
        return None
    return connection.execute(
        "SELECT x.* FROM transactions x JOIN assets a ON a.id = ? WHERE x.id = ? AND x.transaction_type = 'transfer'"
        " AND x.account_id = a.account_id AND x.transaction_date = ? AND x.amount_minor = ?",
        (trade["asset_id"], trade["transfer_id"], trade["trade_date"], to_try(trade_cash_minor(trade), trade["fx_rate_micro"]))).fetchone()


def quantity_text(micro: int) -> str:
    whole, rest = divmod(micro, MICRO)
    return f"{whole:,}".replace(",", ".") + (f",{rest:06d}".rstrip("0") if rest else "")


def check_positions(trades: list[dict], removing: bool = False) -> None:
    held = 0
    for trade in sorted(trades, key=lambda t: (t["trade_date"], t.get("id") or 0)):
        day = f"{date.fromisoformat(trade['trade_date']):%d/%m/%Y}"
        if trade["trade_type"] == "buy":
            held += trade["quantity_micro"]
        elif trade["trade_type"] == "sell":
            held -= trade["quantity_micro"]
            if held < 0 and removing:
                raise ApiError(400, f"Bu kayıt kalkarsa {day} tarihindeki satış eldeki adedi aşar; önce o satışı silin ya da düzeltin")
            if held < 0:
                raise ApiError(400, f"{day} tarihindeki satış, o tarihte eldeki adetten ({quantity_text(held + trade['quantity_micro'])}) fazla. Aynı gün aldıysanız önce alımı girin")
        elif trade["trade_type"] in SPLITS:
            if not held:
                raise ApiError(400, f"{day} tarihinde elde bu varlıktan yok; bedelsiz ya da birleştirme girilemez")
            held += trade["quantity_micro"] * (1 if trade["trade_type"] == "bonus" else -1)
            if held <= 0:
                raise ApiError(400, f"{day} tarihindeki birleştirmede azalan adet, eldeki adetten az olmalıdır")


def validate_trade(connection: sqlite3.Connection, payload: object, current: sqlite3.Row | None) -> dict[str, object]:
    payload = require_object(payload)
    get = lambda key, default=None: payload.get(key, current[key] if current is not None else default)
    asset_id = optional_ref(connection, "assets", get("asset_id"), "Varlık", current["asset_id"] if current is not None else None)
    if asset_id is None:
        raise ApiError(400, "Varlık seçilmelidir")
    asset = connection.execute("SELECT currency, is_cash FROM assets WHERE id = ?", (asset_id,)).fetchone()
    if current is not None:
        ensure_year_open(connection, current["trade_date"])
        previous_currency = connection.execute("SELECT currency FROM assets WHERE id = ?", (current["asset_id"],)).fetchone()["currency"]
        if get("trade_type") not in SPLITS and asset["currency"] != base_currency(connection) and previous_currency != asset["currency"] and "fx_rate_micro" not in payload:
            raise ApiError(400, "Varlığın para birimi farklı; bu işlem için kuru da girin")
    trade_type = get("trade_type")
    price_minor, price_e10 = clean_unit_price(payload, get("price_minor", 0), get("price_e10"))
    if trade_type not in TRADE_TYPES:
        raise ApiError(400, "İşlem türü geçersiz")
    values: dict[str, object] = {
        "asset_id": asset_id,
        "trade_type": trade_type,
        "trade_date": clean_date(get("trade_date"), "Tarih", future_ok=True),
        "quantity_micro": clean_int(get("quantity_micro", 0), "Adet", 0, MAX_SCALED),
        "price_minor": price_minor,
        "price_e10": price_e10,
        "amount_minor": clean_int(get("amount_minor", 0), "Tutar", 0, MAX_AMOUNT_MINOR),
        "fee_minor": clean_int(get("fee_minor", 0), "Masraf", 0, MAX_AMOUNT_MINOR),
        "fx_rate_micro": MICRO if asset["currency"] == base_currency(connection) or trade_type in SPLITS else clean_int(get("fx_rate_micro"), "Döviz kuru", 1, MAX_SCALED),
        "note": clean_name(get("note"), "Not", TEXT_LIMITS["title"]) if get("note") not in (None, "") else None,
    }
    ensure_year_open(connection, values["trade_date"])
    if asset["is_cash"] and trade_type in ("buy", "sell"):
        values["price_minor"], values["price_e10"], values["fee_minor"] = 100, None, 0
    if trade_type in ("buy", "sell"):
        # Borsadan çıkan ya da batan varlık sıfır fiyatla satılarak kapatılır.
        if not values["quantity_micro"] or (trade_type == "buy" and not (values["price_minor"] or values["price_e10"])):
            raise ApiError(400, "Alımda adet ve birim fiyat, satışta adet sıfırdan büyük olmalıdır")
        values["amount_minor"] = 0
        if trade_type == "sell" and values["fee_minor"] > trade_gross_minor(values):
            raise ApiError(400, "Satış masrafı satış tutarından büyük olamaz")
    elif trade_type in SPLITS:
        if asset["is_cash"]:
            raise ApiError(400, "Nakitte bedelsiz ya da birleştirme olmaz")
        if not values["quantity_micro"]:
            raise ApiError(400, "Eklenen ya da azalan adet sıfırdan büyük olmalıdır")
        values.update(price_minor=0, price_e10=None, amount_minor=0, fee_minor=0, fx_rate_micro=MICRO)
    else:
        if not values["amount_minor"]:
            raise ApiError(400, "Temettü ve masrafta tutar sıfırdan büyük olmalıdır")
        values["quantity_micro"] = values["price_minor"] = 0
        values["price_e10"] = None
        if trade_type == "fee":
            values["fee_minor"] = 0
        elif values["fee_minor"] > values["amount_minor"]:
            raise ApiError(400, "Temettü masrafı temettü tutarından büyük olamaz")
    if any(to_try(amount, values["fx_rate_micro"]) > MAX_AMOUNT_MINOR for amount in (trade_gross_minor(values), values["amount_minor"], values["fee_minor"])):
        raise ApiError(400, "Tutar izin verilen üst sınırı aşıyor")
    others = [dict(row) for row in connection.execute("SELECT * FROM investment_trades WHERE asset_id = ? AND id IS NOT ?",
                                                      (asset_id, current["id"] if current is not None else None))]
    check_positions(others + [{**values, "id": current["id"] if current is not None else 1 << 62}])
    if current is not None and current["asset_id"] != asset_id:
        check_positions([dict(row) for row in connection.execute(
            "SELECT * FROM investment_trades WHERE asset_id = ? AND id != ?", (current["asset_id"], current["id"]))], removing=True)
    return values


def upsert_price(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    payload = require_object(payload)
    asset_id = optional_ref(connection, "assets", payload.get("asset_id"), "Varlık")
    if asset_id is None:
        raise ApiError(400, "Varlık seçilmelidir")
    if connection.execute("SELECT is_cash FROM assets WHERE id = ?", (asset_id,)).fetchone()[0]:
        raise ApiError(400, "Nakdin birim fiyatı hep 1'dir")
    price_date = clean_date(payload.get("price_date"), "Fiyat tarihi", future_ok=False)
    price, scaled = clean_unit_price(payload, payload.get("price_minor"), payload.get("price_e10"))
    if not price and not scaled:
        raise ApiError(400, "Fiyat sıfırdan büyük olmalıdır")
    connection.execute(
        "INSERT INTO asset_prices (asset_id, price_date, price_minor, price_e10, source) VALUES (?, ?, ?, ?, 'elle')"
        " ON CONFLICT (asset_id, price_date) DO UPDATE SET price_minor = excluded.price_minor, price_e10 = excluded.price_e10, source = 'elle'",
        (asset_id, price_date, max(1, price), scaled))
    return {"asset_id": asset_id, "price_date": price_date}


def upsert_fx(connection: sqlite3.Connection, payload: object) -> dict[str, object]:
    payload = require_object(payload)
    currency = payload.get("currency")
    if currency not in CURRENCIES - {base_currency(connection)}:
        raise ApiError(400, "Kur, ailenin para biriminden farklı bir para birimi (TRY, USD, EUR, GBP) için girilir")
    rate_date = clean_date(payload.get("rate_date"), "Kur tarihi", future_ok=False)
    rate = clean_int(payload.get("rate_micro"), "Kur", 1, MAX_SCALED)
    from currency_projection import validate_market_rate
    import clock
    validate_market_rate(connection, currency, rate_date, rate, clock.today().isoformat())
    connection.execute(
        "INSERT INTO fx_rates (currency, rate_date, rate_micro, source) VALUES (?, ?, ?, 'elle')"
        " ON CONFLICT (currency, rate_date) DO UPDATE SET rate_micro = excluded.rate_micro, source = excluded.source", (currency, rate_date, rate))
    return {"currency": currency, "rate_date": rate_date}


@dataclass
class _Position:
    """Bir varlığın son işlenen güne kadarki durumu. Yalnız bu hesaplama boyunca yaşar."""

    asset: sqlite3.Row
    quantity: int = 0
    cost: int = 0
    realized: int = 0
    income: int = 0
    fees: int = 0
    last_trade_price: int | None = None
    last_trade_date: str | None = None
    last_trade_fx: int | None = None
    # Son alım satımdan sonraki bölünmeler: tarih, önceki ve sonraki adet.
    splits: list[tuple[str, int, int]] = field(default_factory=list)

    def apply(self, trade: sqlite3.Row) -> None:
        fx = trade["fx_rate_micro"]
        kind = trade["trade_type"]
        if kind == "buy":
            self.quantity += trade["quantity_micro"]
            self.cost += to_try(-trade_cash_minor(trade), fx)
        elif kind == "sell":
            removed = div_round(self.cost * trade["quantity_micro"], self.quantity) if self.quantity else 0
            self.quantity -= trade["quantity_micro"]
            self.cost -= removed
            self.realized += to_try(trade_cash_minor(trade), fx) - removed
        elif kind == "dividend":
            self.income += to_try(trade_cash_minor(trade), fx)
        elif kind in SPLITS:
            before = self.quantity
            self.quantity += trade["quantity_micro"] * (1 if kind == "bonus" else -1)
            self.splits.append((trade["trade_date"], before, self.quantity))
            if self.last_trade_price:
                self.last_trade_price = max(1, div_round(self.last_trade_price * before, self.quantity))
        else:
            self.fees += to_try(trade["amount_minor"], fx)
        if kind in ("buy", "sell"):
            self.splits.clear()
            self.last_trade_price, self.last_trade_date, self.last_trade_fx = unit_price_e10(trade), trade["trade_date"], fx

    def snapshot(self, today: str, base: str, price_row: sqlite3.Row | None, fx_row: sqlite3.Row | None) -> dict:
        asset = self.asset
        today_date = date.fromisoformat(today)
        if price_row is not None and (self.last_trade_date is None or price_row["price_date"] >= self.last_trade_date):
            price_e10, price_date, price_source = unit_price_e10(price_row), price_row["price_date"], price_row["source"]
            for split_date, before, after in self.splits:
                if price_date < split_date:
                    price_e10 = max(1, div_round(price_e10 * before, after))
        else:
            price_e10, price_date, price_source = self.last_trade_price, self.last_trade_date, "son işlem"
        if asset["is_cash"]:
            price_e10, price_date, price_source = 100 * PRICE_E10_PER_MINOR, today, None
        price = div_round(price_e10, PRICE_E10_PER_MINOR) if price_e10 is not None else None
        fx_rate, fx_date = MICRO, None
        if asset["currency"] != base:
            if fx_row is not None and (self.last_trade_date is None or fx_row["rate_date"] >= self.last_trade_date):
                fx_rate, fx_date = fx_row["rate_micro"], fx_row["rate_date"]
            elif self.last_trade_fx is not None:
                fx_rate, fx_date = self.last_trade_fx, self.last_trade_date
            else:
                fx_rate = None
        value = None
        if price is not None and fx_rate is not None:
            value = market_value_minor(self.quantity, price_e10, fx_rate)
        old = lambda day: bool(day) and (today_date - date.fromisoformat(day)).days > STALE_PRICE_DAYS
        # Kasadaki dövizin birim fiyatı hep 1'dir; yalnız kuru eskir.
        unit = asset["asset_type"] == "doviz" and price_e10 == 100 * PRICE_E10_PER_MINOR
        old_price, old_fx = bool(self.quantity) and not unit and old(price_date), bool(self.quantity) and old(fx_date)
        stale = bool(self.quantity) and (value is None or old_price or old_fx)
        return {
            "asset_id": asset["id"], "name": asset["name"], "symbol": asset["symbol"], "asset_type": asset_kind(asset),
            "currency": asset["currency"], "owner_member_id": asset["owner_member_id"], "account_id": asset["account_id"],
            "active": bool(asset["active"]), "quantity_micro": self.quantity, "cost_minor": self.cost, "value_minor": value,
            "unrealized_minor": value - self.cost if value is not None else None, "realized_minor": self.realized,
            "income_minor": self.income, "fees_minor": self.fees, "price_minor": price, "price_e10": price_e10, "price_date": price_date, "price_source": price_source,
            "auto_source": asset["price_source"], "price_code": asset["price_code"],
            "fx_rate_micro": fx_rate, "fx_date": fx_date, "stale": stale, "stale_price": old_price, "stale_fx": old_fx,
            "trade_count": asset["trade_count"],
        }


def portfolio_history(connection: sqlite3.Connection, days: list[str], viewer: access.Viewer | None = None
                      ) -> Iterator[tuple[str, list[dict], dict[str, sqlite3.Row]]]:
    """Tek gün veya sıralı ay sonları. Her işlem bir kez uygulanır, her gün kendi fiyat ve kurunu kullanır."""
    if not days:
        return
    base = base_currency(connection)
    # Kayıt sayısı ileri tarihli emirleri de kapsar, değerleme yalnız günü gelen işlemleri.
    assets = connection.execute(
        "SELECT a.*, (SELECT COUNT(*) FROM investment_trades WHERE asset_id = a.id) AS trade_count"
        " FROM assets a ORDER BY active DESC, name")
    positions = {a["id"]: _Position(a) for a in assets if viewer is None or viewer.sees_asset(a["id"])}
    # (varlık, tarih) ve (para birimi, tarih) dizinlerinden yalnız istenen günlerin son kaydını seç.
    dates = "WITH days(day) AS (VALUES " + ",".join("(?)" for _ in days) + ") "
    prices = {(r["day"], r["asset_id"]): r for r in connection.execute(
        dates + "SELECT d.day, p.* FROM days d CROSS JOIN assets a JOIN asset_prices p ON p.id = ("
        "SELECT id FROM asset_prices WHERE asset_id = a.id AND price_date <= d.day ORDER BY price_date DESC LIMIT 1)", days)
        if r["asset_id"] in positions}
    rates: dict[str, dict[str, sqlite3.Row]] = {day: {} for day in days}
    currencies = ",".join("(?)" for _ in CURRENCIES)
    for row in connection.execute(
            dates + f", currencies(code) AS (VALUES {currencies}) "
            "SELECT d.day, f.* FROM days d CROSS JOIN currencies c JOIN fx_rates f ON f.id = ("
            "SELECT id FROM fx_rates WHERE currency = c.code AND rate_date <= d.day ORDER BY rate_date DESC LIMIT 1)",
            (*days, *sorted(CURRENCIES))):
        rates[row["day"]][row["currency"]] = row
    trades = connection.execute("SELECT * FROM investment_trades WHERE trade_date <= ? ORDER BY trade_date, id", (days[-1],))
    trade = next(trades, None)
    for day in days:
        while trade is not None and trade["trade_date"] <= day:
            if trade["asset_id"] in positions:
                positions[trade["asset_id"]].apply(trade)
            trade = next(trades, None)
        rows = [position.snapshot(day, base, prices.get((day, key)), rates[day].get(position.asset["currency"]))
                for key, position in positions.items()]
        yield day, rows, rates[day]


def portfolio(connection: sqlite3.Connection, today: str, viewer: access.Viewer | None = None) -> dict[str, object]:
    """Ortalama maliyet, değer ve kâr/zarar, ailenin para biriminde."""
    _, rows, rates = next(portfolio_history(connection, [today], viewer))
    held = [row for row in rows if row["quantity_micro"]]
    return {
        "assets": rows,
        "value_minor": sum(row["value_minor"] or 0 for row in held),
        "cost_minor": sum(row["cost_minor"] for row in held),
        "unrealized_minor": sum(row["unrealized_minor"] or 0 for row in held),
        "realized_minor": sum(row["realized_minor"] for row in rows),
        "income_minor": sum(row["income_minor"] for row in rows),
        "fees_minor": sum(row["fees_minor"] for row in rows),
        "missing_price": [row["name"] for row in held if row["value_minor"] is None],
        "latest_price_date": max((row["price_date"] for row in held if row["price_date"]), default=None),
        "stale_days": STALE_PRICE_DAYS,
        "fx_latest": {row["currency"]: {"rate_micro": row["rate_micro"], "rate_date": row["rate_date"], "source": row["source"]}
                      for row in rates.values()},
        "fx_auto": tcmb_status(),
        "prices_auto": access.filter_prices(connection, viewer, prices_status()),
    }
