"""Net varlık: ay sonlarında hesaplardaki para, yatırımların değeri ve kart borcu."""

from __future__ import annotations

import sqlite3

import access
from balances import day_of_month, movement_history
from investments import portfolio_history

NET_WORTH_MONTHS = 24
GROUPS = {"ortak": "cash_minor", "banka": "cash_minor", "nakit": "cash_minor", "kredi_karti": "cards_minor",
          "birikim": "savings_minor", "yatirim": "savings_minor"}


def net_worth(connection: sqlite3.Connection, today: str, viewer: access.Viewer | None = None) -> dict[str, list]:
    """Son 24 ayın ay sonu net varlığı; içinde bulunulan ayda bugünkü. `all`: üyenin görebildiği bütün hesaplar
    ve yatırımlar, `own`: yalnız kendisininkiler. Hesap, bakiyesi izlenmeye başlandığı aydan önce sayılmaz."""
    accounts = []
    tracked = [dict(row) for row in connection.execute("SELECT * FROM accounts WHERE track_balance = 1 ORDER BY id")
               if viewer is None or viewer.sees_account(row["id"])]
    movements, _ = movement_history(connection, tracked, today)
    for account in tracked:
        changes = movements[account["id"]]
        balance = account["opening_balance_minor"] + sum(changes.values())
        # Kapatılmış hesap geçmişi için sayılır; içinde para kalmış pasif hesap bakiye toplamlarında da yoktur.
        # Borcu süren pasif kart ise ekrandaki toplamda olduğu gibi burada da sayılır.
        if not account["active"] and balance and not (account["kind"] == "kredi_karti" and balance < 0):
            continue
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
    for day, assets, _ in portfolio_history(connection, days, viewer):
        for account in accounts:
            key = account["id"]
            running[key] += movements[key].get(day[:7], 0)
        for name, points in result.items():
            mine = name == "all" or viewer is None or viewer.account
            entry = {"date": day, "cash_minor": 0, "cards_minor": 0, "savings_minor": 0, "started": []}
            for account in accounts:
                if account["start"] > day[:7] or not (mine or account["owner_member_id"] == viewer.id):
                    continue
                entry[GROUPS[account["kind"]]] += running[account["id"]]
                if account["start"] == day[:7] and account["opening_balance_minor"]:
                    entry["started"].append(account["name"])
            entry["savings_minor"] += sum(asset["value_minor"] or 0 for asset in assets
                                          if mine or viewer.assets.get(asset["asset_id"]) == viewer.id)
            entry["total_minor"] = entry["cash_minor"] + entry["cards_minor"] + entry["savings_minor"]
            points.append(entry)
    return result
