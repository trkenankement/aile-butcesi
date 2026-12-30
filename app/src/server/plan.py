"""Yıllık plan, oranlar, yıl kapanışı ve raporlar."""

from __future__ import annotations

import csv
import io
import sqlite3
import unicodedata
from datetime import date

import access
import clock
from access import ApiError
from balances import savings_summary
from fields import TRANSACTION_QUERY, div_round, turkish_fold
from investments import to_try, trade_gross_minor

def investment_target(connection: sqlite3.Connection) -> sqlite3.Row | None:
    """Yıl sonu kalanının aktarılacağı genel yatırım kategorisi."""
    return connection.execute(
        "SELECT id, name FROM categories WHERE behavior = 'investment_allocation' AND active = 1"
        " ORDER BY CASE WHEN name = 'Yatırım' THEN 0 ELSE 1 END, sort_order, id LIMIT 1"
    ).fetchone()


def plan_years(connection: sqlite3.Connection) -> list[int]:
    """Plana eklenmiş yıllar."""
    return [row[0] for row in connection.execute("SELECT year FROM plan_years ORDER BY year")]


def effective_rates(connection: sqlite3.Connection, year: int) -> dict[int, int]:
    """Yılın oranları: o yıl ya da daha önceki bir yıl için en son girilen; hiç girilmediyse kategorinin genel oranı."""
    rates = {row["id"]: row["rate_bp"] for row in connection.execute("SELECT id, rate_bp FROM categories")}
    for row in connection.execute("SELECT category_id, rate_bp FROM year_rates WHERE year <= ? ORDER BY year", (year,)):
        rates[row["category_id"]] = row["rate_bp"]
    return rates


def in_use(category: sqlite3.Row, year: int) -> bool:
    """Kategorinin o yılın planında payı var mı: etkinse ya da daha sonraki bir yılda pasifleştirildiyse."""
    return bool(category["active"]) or (category["inactive_from"] is not None and year < category["inactive_from"])


def share_out(total: int, rates: list[int], *, allocated: int | None = None) -> list[int]:
    """Tutarı oranlara göre kuruş kuruş böler; yuvarlama yüzünden payların toplamı geliri aşmaz."""
    shares = [total * rate // 10000 for rate in rates]
    order = sorted(range(len(rates)), key=lambda index: -(total * rates[index] % 10000))
    target = div_round(total * sum(rates), 10000) if allocated is None else allocated
    for index in order[:max(0, target - sum(shares))]:
        shares[index] += 1
    return shares


def category_weights(connection: sqlite3.Connection, year: int, categories: list[sqlite3.Row]) -> dict[int, int]:
    """Kuruş eşitliğinde arayüzle aynı kategori sırasını koru. Kapalı yılda oranları dondur."""
    frozen = dict(connection.execute("SELECT category_id, rate_bp FROM plan_rates WHERE year = ?", (year,)))
    if frozen:
        return {c["id"]: frozen.get(c["id"], 0) for c in categories}
    rates = effective_rates(connection, year)
    return {c["id"]: rates[c["id"]] if in_use(c, year) else 0 for c in categories}


def allocate_categories(total: int, weights: dict[int, int]) -> dict[int, int]:
    return dict(zip(weights, share_out(total, list(weights.values()))))


def keep_following_year(connection: sqlite3.Connection, year: int, category_ids: list[int]) -> None:
    """Bir yılın oranı yalnız o yılı etkilesin: eklenmiş sonraki yılın o anki oranları kendi satırına yazılır."""
    following = connection.execute("SELECT MIN(year) FROM plan_years WHERE year > ?", (year,)).fetchone()[0]
    if following is None:
        return
    rates = effective_rates(connection, following)
    connection.executemany("INSERT OR IGNORE INTO year_rates (year, category_id, rate_bp) VALUES (?, ?, ?)",
                           [(following, category_id, rates[category_id]) for category_id in category_ids])


def set_year_rate(connection: sqlite3.Connection, year: int, category_id: int, rate: int) -> None:
    keep_following_year(connection, year, [category_id])
    connection.execute("INSERT INTO year_rates (year, category_id, rate_bp) VALUES (?, ?, ?)"
                       " ON CONFLICT (year, category_id) DO UPDATE SET rate_bp = excluded.rate_bp", (year, category_id, rate))


def monthly_bases(connection: sqlite3.Connection, years: list[int], today: str) -> dict[str, int]:
    """Her ayın dağıtılan geliri (kuruş). Geçmiş ayda girilen gelir, hiç maaş girilmediyse beklenen gelir ve ek gelirler; içinde
    bulunulan ve gelecek aylarda maaşı girilen üyenin girileni, girilmeyenin bekleneni, üstüne ek gelirler.
    Arayüzdeki budgetBase ile aynı kuraldır."""
    recorded: dict[str, dict[tuple[int | None, bool], int]] = {}
    for row in connection.execute(
            "SELECT substr(t.transaction_date, 1, 7) AS month, t.member_id, COALESCE(c.is_regular, 0) AS regular, SUM(t.amount_minor) AS total"
            " FROM transactions t LEFT JOIN categories c ON c.id = t.category_id WHERE t.transaction_type = 'income'"
            " AND t.outside_budget = 0 GROUP BY month, t.member_id, regular"):
        recorded.setdefault(row["month"], {})[(row["member_id"], bool(row["regular"]))] = row["total"]
    members = connection.execute("SELECT id, active, monthly_income_minor FROM members").fetchall()
    history: dict[int, list[tuple[str, int]]] = {}
    for row in connection.execute("SELECT member_id, effective_month, monthly_income_minor FROM member_incomes ORDER BY effective_month"):
        history.setdefault(row["member_id"], []).append((row["effective_month"], row["monthly_income_minor"]))

    def expected(member: sqlite3.Row, month: str) -> int:
        rows = history.get(member["id"])
        if not rows:
            return member["monthly_income_minor"] if member["active"] else 0
        return next((amount for since, amount in reversed(rows) if since <= month), 0)

    bases = {}
    for month in (f"{year}-{number:02d}" for year in years for number in range(1, 13)):
        income = recorded.get(month, {})
        planned = {member["id"]: expected(member, month) for member in members}
        if month < today[:7]:
            salary = any(amount > 0 for (_, regular), amount in income.items() if regular)
            bases[month] = sum(income.values()) + (0 if salary else sum(planned.values()))
            continue
        bases[month] = sum(amount for (_, regular), amount in income.items() if not regular) \
            + sum(income.get((member_id, True), 0) or amount for member_id, amount in planned.items()) \
            + sum(amount for (member_id, regular), amount in income.items() if regular and member_id not in planned)
    return bases


def personal_limits(connection: sqlite3.Connection, today: str) -> tuple[dict[str, dict[str, int]], dict[str, dict[str, dict[str, int]]]]:
    """Kişisel kategorilerde aylık harcama sınırı: ({ay: {kategori: eşit pay}}, {ay: {üye: {kategori: sabit sınır}}}).
    Kategorinin o ayki bütçesinden sabit sınırlar düşülür, kalanı o ay ailede olan öteki üyelere eşit bölünür; sonradan
    ayrılan ya da katılan üye geçmiş ayları değiştirmez. Uygulamaya ilk üyenin eklenmesinden önceki aylarda o ilk
    gündeki aile esas alınır."""
    people = connection.execute("SELECT id, substr(created_at, 1, 7) AS joined, active, inactive_from FROM members").fetchall()
    categories = connection.execute("SELECT id, active, inactive_from, is_family FROM categories"
                                    " WHERE behavior <> 'income' ORDER BY sort_order, id").fetchall()
    personal = [c for c in categories if not c["is_family"]]
    if not people:
        return {}, {}
    history: dict[tuple[int, int], list[tuple[str, int | None]]] = {}
    for row in connection.execute("SELECT * FROM member_limits ORDER BY effective_month"):
        history.setdefault((row["member_id"], row["category_id"]), []).append((row["effective_month"], row["amount_minor"]))

    def fixed_for(member_id: int, category_id: int, month: str) -> int | None:
        valid = [amount for start, amount in history.get((member_id, category_id), ()) if start <= month]
        return valid[-1] if valid else None
    first = min(row["joined"] for row in people)
    # Plana eklenmemiş ama kaydı olan geçmiş yılların sınırı da görünür.
    recorded = {int(row[0]) for row in connection.execute(
        "SELECT DISTINCT substr(transaction_date, 1, 4) FROM transactions WHERE transaction_date <= ?", (today,))}
    years = sorted({*plan_years(connection), *recorded, int(today[:4])})
    bases = monthly_bases(connection, years, today)
    limits: dict[str, dict[str, int]] = {}
    fixed: dict[str, dict[str, dict[str, int]]] = {}
    kept: dict[int, list[sqlite3.Row]] = {}  # kapanışta saklananlar
    for row in connection.execute("SELECT * FROM plan_limits"):
        kept.setdefault(row["year"], []).append(row)
    for year in years:
        if year in kept:
            limits.update({f"{year}-{number:02d}": {} for number in range(1, 13)})
            for row in kept[year]:
                month, key = row["limit_month"], str(row["category_id"])
                target = limits[month] if row["member_id"] is None else fixed.setdefault(month, {}).setdefault(str(row["member_id"]), {})
                target[key] = row["amount_minor"]
            continue
        weights = category_weights(connection, year, categories)
        for month in (f"{year}-{number:02d}" for number in range(1, 13)):
            shares = {}
            allocations = allocate_categories(bases[month], weights)
            present = [row["id"] for row in people if row["joined"] <= max(month, first)
                       and (row["active"] or (row["inactive_from"] is not None and month < row["inactive_from"]))]
            for category in personal:
                key = str(category["id"])
                own = {member: amount for member in present if (amount := fixed_for(member, category["id"], month)) is not None}
                for member, amount in own.items():
                    fixed.setdefault(month, {}).setdefault(str(member), {})[key] = amount
                if weights[category["id"]] and len(present) > len(own):
                    remaining = max(0, allocations[category["id"]] - sum(own.values()))
                    shares[key] = div_round(remaining, len(present) - len(own))
            limits[month] = shares
    return limits, fixed


def keep_limits(connection: sqlite3.Connection, year: int) -> None:
    """Kapatılan yılın sınırlarını saklar; sonradan eklenen üye ya da türü değişen kategori o yılı değiştirmez."""
    limits, fixed = personal_limits(connection, f"{year + 1:04d}-01-01")
    rows = [(month, None, shares) for month, shares in limits.items()] \
        + [(month, member_id, shares) for month, people in fixed.items() for member_id, shares in people.items()]
    connection.executemany("INSERT INTO plan_limits (year, limit_month, member_id, category_id, amount_minor) VALUES (?, ?, ?, ?, ?)",
                           [(year, month, member_id and int(member_id), int(category_id), amount) for month, member_id, shares in rows
                            if month[:4] == f"{year:04d}" for category_id, amount in shares.items()])


def keep_old_limits(connection: sqlite3.Connection) -> None:
    """Kapatılmış yılların eksik sınır kayıtlarını tamamlar."""
    for row in connection.execute("SELECT year FROM year_closings WHERE year NOT IN (SELECT year FROM plan_limits)").fetchall():
        keep_limits(connection, row["year"])


def check_rate_totals(connection: sqlite3.Connection, from_year: int | None) -> None:
    """Değişiklikten etkilenen hiçbir açık yılda oranların toplamı %100'ü aşmamalı."""
    closed = {row[0] for row in connection.execute("SELECT year FROM year_closings")}
    listed = {row[0] for row in connection.execute("SELECT DISTINCT year FROM year_rates")}
    if from_year is None:  # genel oran: yıla özel kaydı olmayan yılları etkiler
        years = listed | {clock.today().year} | ({min(listed) - 1} if listed else set())
    else:
        years = {from_year} | {year for year in listed if year > from_year}
    rated = connection.execute("SELECT id, active, inactive_from FROM categories WHERE behavior <> 'income'").fetchall()
    for year in sorted(years - closed):
        rates = effective_rates(connection, year)
        total = sum(rates[category["id"]] for category in rated if in_use(category, year))
        if total > 10000:
            raise ApiError(400, f"{year} yılında oranların toplamı %100'ü aşıyor (%{total / 100:g}); önce başka bir oranı azaltın")


def year_summary(connection: sqlite3.Connection, year: int) -> dict[str, object]:
    """Yılın gerçekleşen geliri × kategori oranı ile harcamayı karşılaştırır.
    Kapalı yılda dondurulmuş oranlar, açık yılda o yılın oranları kullanılır.
    Kişisel hedef payı kişilerindir: satırı gösterilir, toplamlara ve yatırıma aktarılan kalana katılmaz.
    Hiçbir tutar sonraki yıla geçmez; `remaining` kapanmadan önce bu yılın birikimlerine aktarılacak paradır."""
    start, end = f"{year:04d}-01-01", f"{year:04d}-12-31"
    closing = connection.execute("SELECT * FROM year_closings WHERE year = ?", (year,)).fetchone()
    income, outside = connection.execute(
        "SELECT COALESCE(SUM(amount_minor * (1 - outside_budget)), 0), COALESCE(SUM(amount_minor * outside_budget), 0)"
        " FROM transactions WHERE transaction_type = 'income' AND transaction_date BETWEEN ? AND ?",
        (start, end),
    ).fetchone()
    spent_by = {row[0]: row[1] for row in connection.execute(
        "SELECT category_id, SUM(amount_minor) FROM transactions WHERE transaction_type = 'expense' AND transaction_date BETWEEN ? AND ? GROUP BY category_id",
        (start, end),
    )}
    # Harcama ve birikim ayrı yuvarlanırsa aynı kuruş iki defa ayrılabilir.
    categories = connection.execute(
        "SELECT id, name, group_name, behavior, active, inactive_from FROM categories"
        " WHERE behavior <> 'income' ORDER BY sort_order, id").fetchall()
    weights = category_weights(connection, year, categories)
    allocations = allocate_categories(income, weights)
    planned = [c for c in categories if c["behavior"] in ("expense", "donation", "personal_goal")
               and (weights[c["id"]] or spent_by.get(c["id"], 0))]
    if closing:
        # Eski yuvarlama veya değişen kategori sırası kapanışın harcama toplamını değiştiremez.
        ids = [c["id"] for c in planned if c["behavior"] != "personal_goal"]
        if sum(allocations[key] for key in ids) != closing["allocated_minor"]:
            shares = share_out(income, [weights[key] for key in ids], allocated=closing["allocated_minor"])
            allocations.update(zip(ids, shares))
    rows = []
    for category in planned:
        rate, allocated = weights[category["id"]], allocations[category["id"]]
        spent = spent_by.pop(category["id"], 0)
        rows.append({"category_id": category["id"], "name": category["name"], "group": category["group_name"], "rate_bp": rate,
                     "personal_goal": category["behavior"] == "personal_goal", "allocated_minor": allocated, "spent_minor": spent, "leftover_minor": allocated - spent})
    # Kategorisiz ya da sonradan birikime çevrilmiş kategorideki harcamalar da harcanandır; ayrı satırda gösterilir.
    other = sum(spent_by.values())
    if other:
        rows.append({"category_id": None, "name": "Diğer / kategorisiz", "group": "—", "rate_bp": 0, "personal_goal": False,
                     "allocated_minor": 0, "spent_minor": other, "leftover_minor": -other})
    shared = [r for r in rows if not r["personal_goal"]]
    allocated_total = sum(r["allocated_minor"] for r in shared)
    spent_total = sum(r["spent_minor"] for r in shared)
    leftover = allocated_total - spent_total
    target = investment_target(connection)
    remaining = []
    if not closing:
        saved: dict[str, int] = {}
        for month, boxes in savings_summary(connection, end).items():
            if month[:4] == start[:4]:
                for key, amount in boxes.items():
                    saved[key] = saved.get(key, 0) + amount
        for category in categories:
            if category["behavior"] not in ("reserve", "investment_allocation") or not in_use(category, year):
                continue
            plan, kept = allocations[category["id"]], saved.get(str(category["id"]), 0)
            # Harcama bütçesinden kalan yatırıma geçer; bütçe aşıldıysa aşım yatırıma ayrılacak parayı azaltır.
            extra = leftover if target is not None and category["id"] == target["id"] else 0
            remaining.append({"category_id": category["id"], "name": category["name"], "plan_minor": plan, "saved_minor": kept,
                              "leftover_minor": extra, "amount_minor": max(0, plan - kept + extra)})
    result: dict[str, object] = {
        "year": year,
        "closed": closing is not None,
        "closed_at": closing["closed_at"] if closing else None,
        "income_minor": income,
        "outside_minor": outside,
        "allocated_minor": allocated_total,
        "spent_minor": spent_total,
        "leftover_minor": leftover,
        "moved_minor": closing["moved_minor"] if closing else 0,
        "remaining": remaining,
        "target": dict(target) if target else None,
        "categories": rows,
        "due_recurring": connection.execute(
            "SELECT COUNT(*) FROM recurring WHERE active = 1 AND next_date <= ?", (end,)
        ).fetchone()[0],
        "closable_from": f"{year:04d}-12-31",
    }
    if closing:
        # Kapanışta kaydedilen rakamlar esastır; sonradan değişen kategori adları yalnız etiketi etkiler.
        for key in ("income_minor", "allocated_minor", "spent_minor", "leftover_minor"):
            result[key] = closing[key]
        stored_target = connection.execute("SELECT id, name FROM categories WHERE id = ?", (closing["target_category_id"],)).fetchone()
        result["target"] = dict(stored_target) if stored_target else None
    return result


def year_report(connection: sqlite3.Connection, year: int, viewer: access.Viewer | None = None) -> dict[str, object]:
    """Yıllık rapor: aylara göre gelir ve gider (iadeler düşülmüş), kategori bazında plan, gerçekleşen
    ve önceki yıl, üyeler, en büyük harcamalar ve yatırıma giden net tutar. Transferler sayılmaz."""
    start, end = f"{year:04d}-01-01", f"{year:04d}-12-31"
    months = [{"month": f"{year:04d}-{m:02d}", "income_minor": 0, "expense_minor": 0} for m in range(1, 13)]
    member_totals: dict[object, dict[str, object]] = {}
    category_months: dict[int | None, list[int]] = {}
    for row in connection.execute(
            "SELECT CAST(substr(t.transaction_date, 6, 2) AS INTEGER) AS m, t.transaction_type, t.category_id, t.member_id,"
            " COALESCE(mb.name, t.member_name) AS member_name, SUM(t.amount_minor) AS total"
            " FROM transactions t LEFT JOIN members mb ON mb.id = t.member_id"
            " WHERE t.transaction_type IN ('income', 'expense') AND t.transaction_date BETWEEN ? AND ?"
            " GROUP BY m, t.transaction_type, t.category_id, t.member_id, member_name", (start, end)):
        key = "income_minor" if row["transaction_type"] == "income" else "expense_minor"
        months[row["m"] - 1][key] += row["total"]
        # Eski kayıtlarda üye kimliği yoksa kayıttaki ad kullanılır (işlem listesindeki gibi).
        member_key = row["member_id"] if row["member_id"] is not None else ("ad", row["member_name"] or "")
        member = member_totals.setdefault(member_key, {"member_id": row["member_id"], "name": row["member_name"] or "Belirtilmemiş",
                                                       "income_minor": 0, "expense_minor": 0})
        member[key] += row["total"]
        if key == "expense_minor":
            category_months.setdefault(row["category_id"], [0] * 12)[row["m"] - 1] += row["total"]
    previous: dict[int | None, int] = {}
    previous_seen: set[int | None] = set()
    for row in connection.execute(
            "SELECT category_id, SUM(amount_minor), COUNT(*) FROM transactions WHERE transaction_type = 'expense' AND transaction_date BETWEEN ? AND ? GROUP BY category_id",
            (f"{year - 1:04d}-01-01", f"{year - 1:04d}-12-31")):
        previous[row[0]] = row[1]
        previous_seen.add(row[0])
    previous_records = connection.execute(
        "SELECT COUNT(*) FROM transactions WHERE transaction_type IN ('income', 'expense') AND transaction_date BETWEEN ? AND ?",
        (f"{year - 1:04d}-01-01", f"{year - 1:04d}-12-31")).fetchone()[0]
    previous_income = connection.execute(
        "SELECT COALESCE(SUM(amount_minor), 0) FROM transactions WHERE transaction_type = 'income' AND transaction_date BETWEEN ? AND ?",
        (f"{year - 1:04d}-01-01", f"{year - 1:04d}-12-31")).fetchone()[0]
    summary = year_summary(connection, year)
    plan = {row["category_id"]: row for row in summary["categories"]}
    categories = []
    listed: set[int | None] = set()
    for category in connection.execute("SELECT id, name, group_name, behavior FROM categories"
                                       " WHERE behavior IN ('expense', 'donation', 'personal_goal') ORDER BY sort_order, id"):
        monthly = category_months.get(category["id"], [0] * 12)
        planned = plan.get(category["id"])
        if category["id"] not in category_months and not planned and category["id"] not in previous_seen:
            continue
        listed.add(category["id"])
        categories.append({"category_id": category["id"], "name": category["name"], "group": category["group_name"],
                           "behavior": category["behavior"], "months": monthly, "spent_minor": sum(monthly),
                           "planned_minor": planned["allocated_minor"] if planned else 0,
                           "rate_bp": planned["rate_bp"] if planned else 0,
                           "previous_minor": previous.get(category["id"], 0),
                           "has_previous": category["id"] in previous_seen})
    # Kategorisiz eski kayıtlar ve sonradan gider dışı davranışa çevrilmiş kategoriler tek satırda toplanır,
    # böylece satırların toplamı gider toplamına eşit kalır.
    other = [0] * 12
    for category_id, monthly in category_months.items():
        if category_id not in listed:
            other = [a + b for a, b in zip(other, monthly)]
    other_previous = sum(v for k, v in previous.items() if k not in listed)
    if any(other) or other_previous:
        categories.append({"category_id": None, "name": "Diğer / kategorisiz", "group": "—", "behavior": "expense",
                           "months": other, "spent_minor": sum(other), "planned_minor": 0, "rate_bp": 0,
                           "previous_minor": other_previous, "has_previous": any(k not in listed for k in previous_seen)})
    members = sorted(member_totals.values(), key=lambda member: turkish_fold(str(member["name"])))
    # En büyük harcamalar, bağlı iadeler düşülmüş net tutara göre; tamamen iade edilenler listelenmez.
    # Taksitli alışveriş, o yıla düşen taksitlerinin toplamıyla tek satırdır.
    # Tekrar eden ödemenin (kira gibi) o yılki kayıtları da tek satırda toplanır.
    grouped: dict[object, dict] = {}
    hidden = viewer.hidden_accounts() if viewer is not None else {}
    for row in connection.execute(
            "SELECT * FROM (" + TRANSACTION_QUERY.replace("t.refund_of", "t.refund_of, COALESCE((SELECT SUM(p.amount_minor) FROM transactions p"
            " WHERE p.installment_group = t.installment_group AND p.transaction_date BETWEEN :start AND :end), t.amount_minor) + COALESCE("
            "(SELECT SUM(r.amount_minor) FROM transactions r WHERE r.refund_of = COALESCE(t.installment_group, t.id)), 0) AS net_minor,"
            " COALESCE((SELECT SUM(r.amount_minor) FROM transactions r WHERE r.refund_of = COALESCE(t.installment_group, t.id)), 0) AS refund_minor") +
            " WHERE t.transaction_type = 'expense' AND t.amount_minor > 0 AND t.transaction_date BETWEEN :start AND :end"
            " AND (t.installment_group IS NULL OR t.id = (SELECT MIN(p.id) FROM transactions p"
            " WHERE p.installment_group = t.installment_group AND p.transaction_date BETWEEN :start AND :end)))"
            " WHERE net_minor > 0 ORDER BY net_minor DESC, transaction_date", {"start": start, "end": end}):
        if viewer is None or viewer.sees_movement(row):
            item = grouped.setdefault(row["recurring_id"] and ("rule", row["recurring_id"]) or row["id"], {**dict(row), "net_minor": 0, "refund_minor": 0, "times": 0})
            item["net_minor"] += row["net_minor"]
            item["refund_minor"] += row["refund_minor"]
            item["times"] += 1
    top = [access.mask_accounts(item, hidden) for item in sorted(grouped.values(), key=lambda item: -item["net_minor"])[:5]]
    invested = {"buy_minor": 0, "sell_minor": 0, "income_minor": 0, "fee_minor": 0}
    for trade in connection.execute("SELECT * FROM investment_trades WHERE trade_date BETWEEN ? AND ?", (start, end)):
        if viewer is not None and not viewer.sees_asset(trade["asset_id"]):
            continue
        gross = to_try(trade_gross_minor(trade), trade["fx_rate_micro"])
        fee = to_try(trade["fee_minor"], trade["fx_rate_micro"])
        amount = to_try(trade["amount_minor"], trade["fx_rate_micro"])
        if trade["trade_type"] == "buy":
            invested["buy_minor"] += gross + fee
        elif trade["trade_type"] == "sell":
            invested["sell_minor"] += gross - fee
        elif trade["trade_type"] == "dividend":
            invested["income_minor"] += amount - fee
        else:
            invested["fee_minor"] += amount
    income = sum(m["income_minor"] for m in months)
    expense = sum(m["expense_minor"] for m in months)
    inflation = connection.execute("SELECT rate_bp FROM inflation_rates WHERE year = ?", (year,)).fetchone()
    years = sorted({int(row[0]) for row in connection.execute(
        "SELECT DISTINCT substr(transaction_date, 1, 4) FROM transactions WHERE transaction_date GLOB '[0-9][0-9][0-9][0-9]-*'")} | {clock.today().year})
    return {
        "year": year,
        "years": years,
        "closed": summary["closed"],
        "income_minor": income,
        "expense_minor": expense,
        "net_minor": income - expense,
        "previous_income_minor": previous_income,
        "previous_expense_minor": sum(previous.values()),
        "previous_has_records": previous_records > 0,
        "months": months,
        "categories": categories,
        "members": members,
        "top_expenses": top,
        "investments": invested,
        "inflation_bp": inflation[0] if inflation else None,
    }


def report_csv(report: dict[str, object]) -> bytes:
    """Kategori × ay tablosu; Excel'in Türkçe ayarıyla açılsın diye noktalı virgül ve virgüllü ondalık."""
    def money(minor: int) -> str:
        return f"{minor / 100:.2f}".replace(".", ",")

    def text(value: str) -> str:
        # Formül enjeksiyonuna karşı: hücre formül gibi başlıyorsa önüne kesme işareti konur.
        return "'" + value if unicodedata.normalize("NFKC", value[:1]) in ("=", "+", "-", "@", "\t", "\r") else value

    # Enflasyon girildiyse önceki yılın tutarları bu yılın parasıyla da yazılır.
    rate = report["inflation_bp"]

    def real(previous: int) -> list[str]:
        return [] if rate is None else [money(div_round(previous * (10000 + rate), 10000))]
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(["Kategori", "Grup", *[m["month"] for m in report["months"]], "Toplam", "Plan", "Önceki yıl", *([] if rate is None else ["Önceki yıl (bu yılın parasıyla)"])])
    writer.writerow(["Gelir", "", *[money(m["income_minor"]) for m in report["months"]], money(report["income_minor"]), "", money(report["previous_income_minor"]), *real(report["previous_income_minor"])])
    for row in report["categories"]:
        writer.writerow([text(row["name"]), text(row["group"]), *[money(v) for v in row["months"]],
                         money(row["spent_minor"]), money(row["planned_minor"]), money(row["previous_minor"]), *real(row["previous_minor"])])
    writer.writerow(["Gider toplamı", "", *[money(m["expense_minor"]) for m in report["months"]], money(report["expense_minor"]), "", money(report["previous_expense_minor"]), *real(report["previous_expense_minor"])])
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def close_year(connection: sqlite3.Connection, year: int, moved: int = 0) -> dict[str, object]:
    """Yılı kilitler ve oranlarını dondurur. `moved`, kapatırken bu yılın birikimlerine aktarılan toplamdır."""
    today = clock.today()
    if year > today.year or (year == today.year and today < date(year, 12, 31)):
        raise ApiError(400, f"{year} yılı en erken 31 Aralık'ta kapatılabilir")
    if connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
        raise ApiError(409, f"{year} yılı zaten kapatılmış")
    summary = year_summary(connection, year)
    connection.execute(
        "INSERT INTO year_closings (year, income_minor, allocated_minor, spent_minor, leftover_minor, transfer_minor, moved_minor, target_category_id)"
        " VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
        (year, summary["income_minor"], summary["allocated_minor"], summary["spent_minor"], summary["leftover_minor"],
         moved, summary["target"]["id"] if summary["target"] else None),
    )
    connection.execute("INSERT OR IGNORE INTO plan_years (year) VALUES (?)", (year,))
    rates = effective_rates(connection, year)
    connection.executemany(
        "INSERT INTO plan_rates (year, category_id, rate_bp) VALUES (?, ?, ?)",
        [(year, row["id"], rates[row["id"]] if in_use(row, year) else 0)
         for row in connection.execute("SELECT id, active, inactive_from FROM categories WHERE behavior != 'income'").fetchall()])
    keep_limits(connection, year)
    return year_summary(connection, year)


def reopen_year(connection: sqlite3.Connection, year: int) -> dict[str, object]:
    if not connection.execute("SELECT 1 FROM year_closings WHERE year = ?", (year,)).fetchone():
        raise ApiError(404, f"{year} yılı kapatılmamış")
    connection.execute("DELETE FROM plan_limits WHERE year = ?", (year,))
    connection.execute("DELETE FROM plan_rates WHERE year = ?", (year,))
    connection.execute("DELETE FROM year_closings WHERE year = ?", (year,))
    return year_summary(connection, year)
