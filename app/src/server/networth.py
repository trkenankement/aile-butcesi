"""Net varlık: ay sonlarında hesaplardaki para, yatırımların değeri ve kart borcu."""

from __future__ import annotations

import sqlite3
from collections import defaultdict

import access
from balances import day_of_month, movement_history
from investments import portfolio_history
from currency_projection import base_currency, value_with_rate

NET_WORTH_MONTHS = 24
GROUPS = {"ortak": "cash_minor", "banka": "cash_minor", "nakit": "cash_minor", "kredi_karti": "cards_minor",
          "birikim": "savings_minor", "yatirim": "savings_minor"}


def net_worth(connection: sqlite3.Connection, today: str, viewer: access.Viewer | None = None) -> dict[str, list]:
    """Son 24 ayın ay sonu net varlığı; içinde bulunulan ayda bugünkü. `all`: üyenin görebildiği bütün hesaplar
    ve yatırımlar, `own`: yalnız kendisininkiler. Hesap, bakiyesi izlenmeye başlandığı aydan önce sayılmaz."""
    accounts = []
    base = base_currency(connection)
    tracked = [dict(row) for row in connection.execute("SELECT * FROM accounts WHERE track_balance = 1 ORDER BY id")
               if viewer is None or viewer.sees_account(row["id"])]
    movements, _ = movement_history(connection, tracked, today)
    tracked_ids = {a["id"] for a in tracked}
    activity = defaultdict(list)
    for row in connection.execute("SELECT * FROM account_activity ORDER BY account_id, effective_date"):
        if row["account_id"] in tracked_ids:
            activity[row["account_id"]].append(row)
    for account in tracked:
        changes = movements[account["id"]]
        balance = account["opening_balance_minor"] + sum(changes.values())
        # Geçiş tarihi bilinmeyen eski kayıtta önceki davranış aynen kalır.
        # Bilinen geçişler yalnız gerçekleştiği günden sonraki noktaları etkiler.
        history = activity[account["id"]]
        if not history and not account["active"] and balance and not (account["kind"] == "kredi_karti" and balance < 0):
            continue
        account["history"] = history
        account["start"] = (account["opening_date"] or min(changes, default=today))[:7]
        if account["start"] <= today[:7]:
            accounts.append(account)
    trades = connection.execute("SELECT asset_id, MIN(trade_date) AS first FROM investment_trades WHERE trade_date <= ? GROUP BY asset_id", (today,))
    starts = [row["first"][:7] for row in trades if viewer is None or viewer.sees_asset(row["asset_id"])]
    starts += [account["start"] for account in accounts]
    result: dict[str, list] = {"all": [], "own": []}
    if not starts:
        return result
    this_year, this_month = int(today[:4]), int(today[5:7])
    days = [day_of_month(this_year, this_month - back, 31).isoformat() for back in range(NET_WORTH_MONTHS - 1, 0, -1)] + [today]
    first = min(starts)
    days = [day for day in days if day[:7] >= first]
    running = {}
    for account in accounts:
        key = account["id"]
        prior = sum(value for month, value in movements[key].items() if month < days[0][:7])
        running[key] = account["opening_balance_minor"] + prior
    for day, assets, rates in portfolio_history(connection, days, viewer):
        for account in accounts:
            key = account["id"]
            running[key] += movements[key].get(day[:7], 0)
        for name, points in result.items():
            mine = name == "all" or viewer is None or viewer.account
            entry = {"date": day, "cash_minor": 0, "cards_minor": 0, "savings_minor": 0, "started": []}
            for account in accounts:
                if account["start"] > day[:7] or not (mine or account["owner_member_id"] == viewer.id):
                    continue
                key = account["id"]
                history = account["history"]
                if history:
                    active = bool(history[0]["prior_visible"])
                    for change in history:
                        if change["effective_date"] > day:
                            break
                        active = bool(change["active"])
                    # Bugünkü nokta, güncel hesap ekranının etkinlik kuralıyla aynıdır.
                    if day == today:
                        active = bool(account["active"])
                    # Pasif kartın ödenmemiş borcu net varlıktan düşmeye devam eder.
                    if not active and not (account["kind"] == "kredi_karti" and running[key] < 0):
                        continue
                amount=running[key]
                unit=account.get("currency") or base
                if unit!=base:
                    converted=value_with_rate(amount,unit,base,day,rates.get(unit))
                    if converted.reporting_minor is None:
                        if converted.problem == "out_of_range":
                            entry["valuation_range"] = True
                        entry.setdefault("missing_currencies",[])
                        if converted.currency not in entry["missing_currencies"]:
                            entry["missing_currencies"].append(converted.currency)
                        continue
                    amount=converted.reporting_minor
                entry[GROUPS[account["kind"]]] += amount
                if account["start"] == day[:7] and account["opening_balance_minor"]:
                    entry["started"].append(account["name"])
            entry["savings_minor"] += sum(asset["value_minor"] or 0 for asset in assets
                                          if mine or viewer.assets.get(asset["asset_id"]) == viewer.id)
            entry["total_minor"] = (None if entry.get("missing_currencies") else
                                    entry["cash_minor"] + entry["cards_minor"] + entry["savings_minor"])
            points.append(entry)
    return result
