"""Hesap bakiyesi, kart ekstresi, aile kasası ve birikim özetleri."""

from __future__ import annotations

import calendar
import sqlite3
from datetime import date, timedelta

from fields import next_month
from access import ApiError
from investments import to_try, trade_cash_minor


def movement_history(connection: sqlite3.Connection, accounts: list[dict], today: str
                     ) -> tuple[dict[int, dict[str, int]], dict[int, dict[str, int]]]:
    """Hesap ve ay bazında (net hareket, yatırımın nakit etkisi). Her hesabın açılış günü ayrı uygulanır."""
    net = {a["id"]: {} for a in accounts}
    trades = {a["id"]: {} for a in accounts}
    candidate = bool(accounts) and "currency" in accounts[0].keys()
    source_amount = "COALESCE(t.source_native_minor,t.amount_minor)" if candidate else "t.amount_minor"
    target_amount = "COALESCE(t.target_native_minor,t.amount_minor)" if candidate else "t.amount_minor"
    # Eski SQLite sürümlerindeki 999 parametre sınırının altında kal.
    for offset in range(0, len(accounts), 400):
        batch = accounts[offset:offset + 400]
        params = [value for a in batch for value in (a["id"], a["opening_date"] or "0000-00-00")]
        scope = "WITH tracked(id, start) AS (VALUES " + ",".join("(?,?)" for _ in batch) + ") "
        if candidate:
            # Legacy base-only records may lack optional FX fields; foreign legs must never fall back to base amounts.
            invalid = connection.execute(scope + """
                SELECT 1 FROM tracked a JOIN accounts ca ON ca.id=a.id
                JOIN transactions t ON t.account_id=a.id OR t.target_account_id=a.id
                JOIN household h ON h.id=1
                WHERE t.transaction_date BETWEEN a.start AND ?
                  AND COALESCE(ca.currency,h.currency)<>h.currency
                  AND ((t.account_id=a.id AND (t.source_native_minor IS NULL OR t.source_currency IS NULL OR t.source_currency<>ca.currency))
                    OR (t.transaction_type='transfer' AND t.target_account_id=a.id AND
                        (t.target_native_minor IS NULL OR t.target_currency IS NULL OR t.target_currency<>ca.currency)))
                LIMIT 1""", (*params,today)).fetchone()
            if invalid:
                raise ApiError(409,"Yerel tutar bilgisi eksik; bakiye hesaplanamıyor.")
            if connection.execute(scope + """
                SELECT 1 FROM tracked a JOIN accounts ca ON ca.id=a.id
                JOIN household h ON h.id=1 JOIN assets s ON s.account_id=a.id
                JOIN investment_trades t ON t.asset_id=s.id
                WHERE t.trade_date BETWEEN a.start AND ?
                  AND COALESCE(ca.currency,h.currency)<>h.currency LIMIT 1""",(*params,today)).fetchone():
                raise ApiError(409,"Döviz hesabında bağlı yatırım nakdi desteklenmiyor.")
        for key, month, amount in connection.execute(scope + f"""
                SELECT a.id, substr(t.transaction_date, 1, 7), SUM(CASE
                    WHEN t.transaction_type = 'income' AND t.account_id = a.id THEN {source_amount}
                    WHEN t.transaction_type IN ('expense', 'transfer') AND t.account_id = a.id THEN -{source_amount}
                    WHEN t.transaction_type = 'transfer' AND t.target_account_id = a.id THEN {target_amount}
                    ELSE 0 END)
                FROM tracked a JOIN transactions t ON t.account_id = a.id OR t.target_account_id = a.id
                WHERE t.transaction_date BETWEEN a.start AND ?
                GROUP BY 1, 2""", (*params, today)):
            net[key][month] = amount
        for trade in connection.execute(scope + """
                SELECT s.account_id, t.* FROM tracked a JOIN assets s ON s.account_id = a.id
                JOIN investment_trades t ON t.asset_id = s.id
                WHERE t.trade_date BETWEEN a.start AND ?""", (*params, today)):
            key, month = trade["account_id"], trade["trade_date"][:7]
            amount = to_try(trade_cash_minor(trade), trade["fx_rate_micro"])
            trades[key][month] = trades[key].get(month, 0) + amount
            net[key][month] = net[key].get(month, 0) + amount
    return net, trades


def account_balance(connection: sqlite3.Connection, account: dict, today: str, *,
                    movements: dict[int, dict[str, int]] | None = None) -> int | None:
    """Açılış bakiyesi + açılış tarihinden bugüne kadarki hareketler. Kredi kartında eksi değer borçtur."""
    if not account["track_balance"]:
        return None
    if account["opening_date"] and account["opening_date"] > today:
        return 0
    if movements is None:
        movements, _ = movement_history(connection, [account], today)
    return account["opening_balance_minor"] + sum(movements[account["id"]].values())


def day_of_month(year: int, month: int, day: int) -> date:
    """Ayın `day` günü; kısa ayda son güne kayar. `month` 1-12 dışında verilebilir (0 = önceki yılın aralığı)."""
    year, month = year + (month - 1) // 12, (month - 1) % 12 + 1
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


CARD_PERIODS = 6


def statement_cuts(statement_day: int | None, today: date) -> list[date]:
    """Geçmiş son 6 hesap kesim tarihi ve sıradaki kesim (en yenisi sonda). Kesim günü boşsa ay sonu alınır.
    Kesim günündeki harcama o ekstreye girer; bu yüzden kesim günü bugünse dönem henüz açıktır."""
    day = statement_day or 31
    offset = 0 if day_of_month(today.year, today.month, day) < today else -1
    return [day_of_month(today.year, today.month + offset + step, day) for step in range(1 - CARD_PERIODS, 2)]


def due_after(cut: date, payment_day: int | None) -> date | None:
    """Kesimden sonraki ilk son ödeme günü."""
    if payment_day is None:
        return None
    due = day_of_month(cut.year, cut.month, payment_day)
    return due if due > cut else day_of_month(cut.year, cut.month + 1, payment_day)


def card_summary(connection: sqlite3.Connection, card: dict, today: date, balance: int | None = None) -> dict[str, object]:
    """Ekstre dönemi harcaması, son ekstrenin ödenme durumu ve limit kullanımı."""

    def total(where: str, *values: object) -> int:
        return connection.execute(f"SELECT COALESCE(SUM(amount_minor), 0) FROM transactions WHERE {where}", values).fetchone()[0]

    def spent(after: date, until: date) -> int:
        # İleri tarihli taksitler limiti doldurur. Eksi gider olan iade ancak gününde düşer.
        return total("account_id = ? AND transaction_type IN ('expense', 'transfer')"
                     " AND transaction_date > ? AND transaction_date <= ?"
                     " AND (amount_minor > 0 OR transaction_date <= ?)",
                     card["id"], after.isoformat(), until.isoformat(), today.isoformat())

    cuts = statement_cuts(card["statement_day"], today)
    previous, last, upcoming = cuts[-3], cuts[-2], cuts[-1]
    tracked = bool(card["track_balance"])
    # Bakiye izleniyorsa ekstre, kesim günündeki borçtur (ödenmeyen eski borç dahil).
    if tracked and (card["opening_date"] or "") > today.isoformat():
        statement = 0
    elif tracked and (card["opening_date"] or "") <= last.isoformat():
        statement = max(0, -account_balance(connection, card, last.isoformat()))
    elif tracked and (due_after(last, card["payment_day"]) or date.min).isoformat() >= card["opening_date"]:
        # Kart, son ekstresi kesilmiş ama ödenmemişken eklendi: açılış borcu o ekstrenindir.
        statement = max(0, -card["opening_balance_minor"])
    else:
        statement = max(0, spent(previous, last))
    def credited(after: date) -> int:
        """Karta o günden sonra giren para: ödeme ve gelir. Bakiyesi izlenen kartta iade de borcu kapatır; açılış
        tarihinden önce girenler açılış borcundan zaten düşülmüştür."""
        if tracked and card["opening_date"]:
            after = max(after, date.fromisoformat(card["opening_date"]) - timedelta(days=1))
        money = total("((transaction_type = 'transfer' AND target_account_id = ?) OR (transaction_type = 'income' AND account_id = ?))"
                      " AND transaction_date > ? AND transaction_date <= ?", card["id"], card["id"], after.isoformat(), today.isoformat())
        if not tracked:
            return money
        return money - total("account_id = ? AND transaction_type = 'expense' AND amount_minor < 0 AND transaction_date > ?"
                             " AND transaction_date <= ?", card["id"], after.isoformat(), today.isoformat())

    paid = credited(last)
    # Önceki ekstrenin son ödeme günü geçtiği halde ödenmeyen kısmı, yeni ekstrenin içinde gecikmiş borçtur.
    overdue, earlier_due = 0, due_after(previous, card["payment_day"])
    if tracked and earlier_due and earlier_due < today and (card["opening_date"] or "") <= previous.isoformat():
        overdue = max(0, -account_balance(connection, card, previous.isoformat()) - credited(previous))
    paid = min(paid, statement)
    if tracked:
        # Kesimden sonra karta gelen iade de borcu kapatır; güncel borçtan fazlası istenmez.
        if balance is None:
            balance = account_balance(connection, card, today.isoformat())
        paid = max(paid, statement - max(0, -balance))
        # Güncel borç ve ileri tarihli harcamalar limitten düşer.
        used = max(0, -balance + spent(today, date(9999, 1, 1)))
    else:
        used = max(0, statement - paid + spent(last, date(9999, 1, 1)))
    limit = card["credit_limit_minor"]
    due = due_after(last, card["payment_day"])
    next_due = due_after(upcoming, card["payment_day"])
    return {
        "statement_date": last.isoformat(),
        "due_date": due.isoformat() if due else None,
        "statement_minor": statement,
        "paid_minor": paid,
        "remaining_minor": statement - paid,
        "overdue_minor": min(overdue, statement - paid),
        "overdue_due_date": earlier_due.isoformat() if min(overdue, statement - paid) > 0 and earlier_due else None,
        "period_start": (last + timedelta(days=1)).isoformat(),
        "period_end": upcoming.isoformat(),
        "period_due_date": next_due.isoformat() if next_due else None,
        "period_spent_minor": spent(last, upcoming),
        "used_minor": used,
        "available_minor": None if limit is None else limit - used,
        "periods": [{"start": (start + timedelta(days=1)).isoformat(), "end": end.isoformat(), "spent_minor": spent(start, end)}
                    for start, end in zip(cuts, cuts[1:])],
    }


def monthly_transfers(connection: sqlite3.Connection, today: str) -> list[sqlite3.Row]:
    """Bugüne kadarki transferler: ay, kaynak hesap, hedef hesap ve üye başına toplam."""
    return connection.execute(
        "SELECT substr(transaction_date, 1, 7) AS month, account_id, target_account_id, member_id, SUM(amount_minor) AS amount_minor"
        " FROM transactions WHERE transaction_type = 'transfer' AND transaction_date <= ?"
        " GROUP BY month, account_id, target_account_id, member_id", (today,)).fetchall()


def kasa_summary(connection: sqlite3.Connection, today: str) -> list[dict[str, object]]:
    """Aile kasasının ay ay dökümü, ilk kasa hareketinden bu aya.

    Katkı: kasa dışı hesaptan kasaya transfer (kaynak hesabın sahibine, sahibi yoksa işlemdeki üyeye yazılır)
    ve kasaya doğrudan girilen gelir. Kendi hesabından doğrudan birikim kutusuna aktarılan para da katkıdır:
    kasaya girip aynı gün kutuya ayrılmış sayılır. Kasadan bir üyenin kendi hesabına dönen para o üyenin geri aldığıdır.
    Kasa hesapları arasındaki transfer ve ileri tarihli kayıtlar sayılmaz. Üye bilinmiyorsa anahtar "0"dır."""
    accounts = {row["id"]: dict(row) for row in connection.execute("SELECT * FROM accounts")}
    kasa = [account for account in accounts.values() if account["is_kasa"]]
    boxes = {account["id"] for account in accounts.values() if account["saving_category_id"] and not account["is_kasa"]}
    if not kasa and not boxes:
        return []
    ids = [account["id"] for account in kasa]
    marks = ", ".join("?" * len(ids))
    # Aynı ayın aynı türden hareketleri veritabanında toplanır; yıllar sonra da her kayıt tek tek okunmaz.
    rows = connection.execute(
        "SELECT substr(t.transaction_date, 1, 7) AS month, t.transaction_type, t.account_id, t.target_account_id, t.member_id,"
        " COALESCE(c.name, t.category) AS category_name, SUM(t.amount_minor) AS amount_minor"
        " FROM transactions t LEFT JOIN categories c ON c.id = t.category_id"
        f" WHERE t.transaction_date <= ? AND (t.account_id IN ({marks}) OR t.target_account_id IN ({marks}))"
        " GROUP BY month, t.transaction_type, t.account_id, t.target_account_id, t.member_id, category_name",
        (today, *ids, *ids)).fetchall()
    months: dict[str, dict] = {}

    def month_entry(month: str) -> dict:
        return months.setdefault(month, {"month": month, "contributions": {}, "withdrawals": {}, "spent_minor": 0,
                                         "card_paid_minor": 0, "moved_minor": 0, "categories": {}, "balance_minor": None,
                                         "family_paid": {}, "saved": {}, "from_savings_minor": 0})

    def add(totals: dict, key: str, amount: int) -> None:
        totals[key] = totals.get(key, 0) + amount

    for row in rows:
        entry = month_entry(row["month"])
        amount, source, target = row["amount_minor"], row["account_id"], row["target_account_id"]
        if row["transaction_type"] == "income" and source in ids:
            add(entry["contributions"], str(row["member_id"] or 0), amount)
        elif row["transaction_type"] == "expense" and source in ids:
            entry["spent_minor"] += amount
            add(entry["categories"], row["category_name"], amount)
        elif row["transaction_type"] == "transfer" and (source in ids) != (target in ids):
            if target in ids:
                # Birikimden kasaya dönen para bir üyenin katkısı değildir.
                if accounts.get(source, {}).get("saving_category_id"):
                    entry["from_savings_minor"] += amount
                    continue
                owner = accounts.get(source, {}).get("owner_member_id")
                add(entry["contributions"], str(owner or row["member_id"] or 0), amount)
                continue
            other = accounts.get(target, {})
            if other.get("kind") == "kredi_karti":
                entry["card_paid_minor"] += amount
            elif other.get("saving_category_id"):
                add(entry["saved"], str(other["saving_category_id"]), amount)
            elif other.get("owner_member_id"):
                add(entry["withdrawals"], str(other["owner_member_id"]), amount)
            else:
                entry["moved_minor"] += amount

    for row in monthly_transfers(connection, today):
        source, target = row["account_id"], row["target_account_id"]
        if source in ids or target in ids or (source in boxes) == (target in boxes):
            continue
        entry = month_entry(row["month"])
        if target in boxes:
            add(entry["contributions"], str(accounts.get(source, {}).get("owner_member_id") or row["member_id"] or 0), row["amount_minor"])
            add(entry["saved"], str(accounts[target]["saving_category_id"]), row["amount_minor"])
            continue
        other = accounts.get(target, {})
        entry["from_savings_minor"] += row["amount_minor"]
        if other.get("kind") == "kredi_karti":
            entry["card_paid_minor"] += row["amount_minor"]
        elif other.get("owner_member_id"):
            add(entry["withdrawals"], str(other["owner_member_id"]), row["amount_minor"])
        else:
            entry["moved_minor"] += row["amount_minor"]

    # Üyenin kendi hesabından ya da kartından ödediği aile harcaması (kasaya katkıdan ayrı gösterilir).
    for row in connection.execute(
            "SELECT substr(t.transaction_date, 1, 7) AS month, SUM(t.amount_minor) AS amount_minor, COALESCE(a.owner_member_id, t.member_id) AS payer"
            " FROM transactions t LEFT JOIN accounts a ON a.id = t.account_id"
            " WHERE t.transaction_type = 'expense' AND t.is_family = 1 AND COALESCE(a.is_kasa, 0) = 0 AND t.transaction_date <= ?"
            " GROUP BY month, payer", (today,)):
        add(month_entry(row["month"])["family_paid"], str(row["payer"] or 0), row["amount_minor"])

    # Ay sonu bakiyeleri her ay baştan toplanmaz; aylık hareketler sırayla eklenir.
    movements, _ = movement_history(connection, [a for a in kasa if a["track_balance"]], today)
    month = min(months, default=today[:7])
    running = {key: sum(amount for past, amount in rows.items() if past < month) for key, rows in movements.items()}
    while month <= today[:7]:
        entry = month_entry(month)
        year, number = int(month[:4]), int(month[5:])
        end = min(day_of_month(year, number, 31).isoformat(), today)
        for key, rows in movements.items():
            running[key] += rows.get(month, 0)
        tracked = [a for a in kasa if a["track_balance"] and (a["opening_date"] or "") <= end]
        if tracked:
            entry["balance_minor"] = sum(a["opening_balance_minor"] + running[a["id"]] for a in tracked)
        month = next_month(month)
    return [months[month] for month in sorted(months)]


FLOW_MONTHS = 24


def investment_flow(connection: sqlite3.Connection, today: str) -> list[dict[str, object]]:
    """Yatırım kutusunun ay ay dökümü (son 24 ay): kutuya ayrılan, varlığa dönen ve ay sonunda hesapta
    bekleyen para. Bekleyen, bakiyesi izlenen kutu hesaplarının toplamıdır; satıştan dönen para da oradadır."""
    boxes = [dict(row) for row in connection.execute(
        "SELECT a.* FROM accounts a JOIN categories c ON c.id = a.saving_category_id"
        " WHERE c.behavior = 'investment_allocation' AND a.track_balance = 1")]
    if not boxes:
        return []
    since = {box["id"]: box["opening_date"] or "0000-00-00" for box in boxes}
    moved: dict[str, int] = {}
    for row in connection.execute("SELECT transaction_date, amount_minor, account_id, target_account_id FROM transactions"
                                  " WHERE transaction_type = 'transfer' AND transaction_date <= ?", (today,)):
        day, month = row["transaction_date"], row["transaction_date"][:7]
        source, target = (key in since and day >= since[key] for key in (row["account_id"], row["target_account_id"]))
        if source != target:
            moved[month] = moved.get(month, 0) + (row["amount_minor"] if target else -row["amount_minor"])
    last = today[:7]
    first = min([since[box["id"]][:7] for box in boxes if box["opening_date"]] + list(moved), default=last)
    year, number = int(last[:4]), int(last[5:]) - FLOW_MONTHS + 1
    month = max(first, day_of_month(year, number, 1).isoformat()[:7])
    months = []
    movements, traded = movement_history(connection, boxes, today)
    while month <= last:
        end = min(day_of_month(int(month[:4]), int(month[5:]), 31).isoformat(), today)
        invested = -sum(rows.get(month, 0) for rows in traded.values())
        months.append({
            "month": month, "allocated_minor": moved.get(month, 0),
            "invested_minor": invested,
            # Hesaptan doğrudan ödenen (kira, borç) ya da hesaba yatan para; satırlar böylece bekleyene denk gelir.
            "other_minor": sum(rows.get(month, 0) for rows in movements.values()) - moved.get(month, 0) + invested,
            "waiting_minor": sum(
                box["opening_balance_minor"] + sum(amount for past, amount in movements[box["id"]].items() if past <= month)
                for box in boxes if since[box["id"]] <= end)})
        month = next_month(month)
    return months


def savings_summary(connection: sqlite3.Connection, today: str) -> dict[str, dict[str, int]]:
    """Ay ay birikim kutularına ayrılan tutar: {ay: {kategori kimliği: kuruş}}.

    Kutunun hesaplarına dışarıdan gelen transfer eksi dışarıya giden. Aynı kutunun hesapları arasındaki
    aktarım sayılmaz; kutudan yapılan harcama bakiyeyi düşürür ama "ayrılan" tutarı değiştirmez."""
    boxes = {row["id"]: row["saving_category_id"] for row in connection.execute("SELECT id, saving_category_id FROM accounts")}
    months: dict[str, dict[str, int]] = {}
    for row in monthly_transfers(connection, today):
        source, target = boxes.get(row["account_id"]), boxes.get(row["target_account_id"])
        if source == target:
            continue
        month = months.setdefault(row["month"], {})
        for box, amount in ((source, -row["amount_minor"]), (target, row["amount_minor"])):
            if box is not None:
                month[str(box)] = month.get(str(box), 0) + amount
    return months
