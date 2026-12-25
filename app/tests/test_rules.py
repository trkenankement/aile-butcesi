"""Rastgele işlemlerle sınanan kurallar: hangi sırayla ne girilirse girilsin tutarlar birbirini tutmalıdır.

Örnekli testler bilinen durumları denetler; burada her tohum yüzlerce ekleme, düzeltme, silme ve geri alma yapar.
Beklenen değerler uygulamanın sorgularından değil, tabloların baştan ve en yalın biçimde toplanmasından gelir.
Hata çıkarsa iletideki tohumla aynı sıra yeniden çalışır."""

from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "server"))

import backup
import balances
import clock
import config
import db
import investments
import networth
import plan
import undo
from access import ApiError
from writes import apply_write

TODAY = date(2026, 12, 15)
SEEDS = range(6)
STEPS = 400
# Hatalar en çok sınır günlerinde olur: hesabın açılışı, kart kesimi, ay ve yıl sonu, bugün ve yarın.
EDGES = ("2025-05-31", "2025-06-01", "2025-12-31", "2026-01-01", "2026-01-31", "2026-02-28", "2026-10-20", "2026-11-20", "2026-11-21",
         "2026-12-01", "2026-12-15", "2026-12-16")


def some_day(rng: random.Random) -> str:
    return rng.choice(EDGES) if rng.random() < .3 else (date(2025, 1, 1) + timedelta(days=rng.randrange(800))).isoformat()


class RandomRulesTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for target, name, value in ((config, "DATA_DIR", Path(folder.name)), (config, "DATABASE_PATH", Path(folder.name) / "test.sqlite3"),
                                    (clock, "today", lambda: TODAY)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def start_family(self, connection) -> None:
        add = lambda resource, **payload: apply_write(connection, "POST", resource, None, payload)[1]["id"]
        self.members = [add("members", name=name, monthly_income_minor=income) for name, income in (("Elif", 6_000_000), ("Mert", 4_500_033), ("Deniz", 0))]
        boxes = {row["behavior"]: row["id"] for row in connection.execute(
            "SELECT id, behavior FROM categories WHERE behavior IN ('reserve', 'investment_allocation')")}
        tracked = {"track_balance": True, "opening_date": "2025-06-01"}
        self.accounts = [
            add("accounts", name="Kasa", kind="ortak", opening_balance_minor=1_000_000, **tracked),
            add("accounts", name="Elif banka", kind="banka", owner_member_id=self.members[0], opening_balance_minor=250_050, **tracked),
            add("accounts", name="Mert nakit", kind="nakit", owner_member_id=self.members[1]),
            add("accounts", name="Acil", kind="birikim", saving_category_id=boxes["reserve"], **tracked),
            add("accounts", name="Yatırım", kind="yatirim", saving_category_id=boxes["investment_allocation"], opening_balance_minor=77_700, **tracked)]
        self.cards = [add("accounts", name="Kart", kind="kredi_karti", owner_member_id=self.members[0], credit_limit_minor=9_000_000,
                          statement_day=20, payment_day=1, opening_balance_minor=-150_000, **tracked)]
        self.spend = [row[0] for row in connection.execute("SELECT id FROM categories WHERE behavior IN ('expense', 'donation', 'personal_goal')")]
        self.earn = [row[0] for row in connection.execute("SELECT id FROM categories WHERE behavior = 'income'")]
        self.assets = [add("assets", name="Fon", asset_type="fon", account_id=self.accounts[4]),
                       add("assets", name="Dolar", asset_type="doviz", currency="USD", account_id=self.accounts[4])]

    # ---- Rastgele adımlar ----
    def payload(self, rng: random.Random, connection) -> dict:
        kind = rng.choices(["expense", "income", "transfer", "refund"], [6, 2, 3, 3])[0]
        payload = {"title": f"Kayıt {rng.randrange(20)}", "transaction_type": kind, "member_id": rng.choice(self.members),
                   "transaction_date": some_day(rng),
                   "amount_minor": rng.choice([1, rng.randrange(1, 1000), rng.randrange(1, 5_000_000)]),
                   "account_id": rng.choice(self.accounts + self.cards * 3)}
        if kind == "transfer":
            payload["target_account_id"] = rng.choice(self.accounts + self.cards * 3)
            return payload
        payload["category_id"] = rng.choice(self.earn if kind == "income" else self.spend)
        if kind == "income" and rng.random() < .5:
            payload["outside_budget"] = True
        if kind == "refund":
            original = connection.execute("SELECT id, amount_minor, transaction_date FROM transactions WHERE amount_minor > 0 AND transaction_type = 'expense'"
                                          " ORDER BY id LIMIT 1 OFFSET ?", (rng.randrange(12),)).fetchone()
            if original and rng.random() < .8:  # tamamı ya da yarısı: birkaç iade üst üste gelince sınıra dayanır
                payload.update(refund_of=original["id"], amount_minor=max(1, original["amount_minor"] // rng.choice([1, 2])),
                               transaction_date=max(payload["transaction_date"], original["transaction_date"]))
        elif kind == "expense" and rng.random() < .25:
            payload.update(account_id=self.cards[0], installments=rng.randrange(1, 13))
        elif kind == "expense" and rng.random() < .2:
            amounts = [rng.randrange(1, 90_000) for _ in range(rng.randrange(1, 5))]
            payload.update(amount_minor=sum(amounts), splits=[{"category_id": rng.choice(self.spend), "amount_minor": part} for part in amounts])
        elif rng.random() < .05:
            payload["repeat"] = rng.choice(["weekly", "monthly", "yearly"])
        return payload

    def trade(self, rng: random.Random) -> dict:
        asset = rng.choice(self.assets)
        kind = rng.choice(["buy", "buy", "buy", "sell", "dividend", "fee", "bonus", "merge"])
        return {"asset_id": asset, "trade_type": kind, "trade_date": some_day(rng),
                "quantity_micro": rng.randrange(1, 50_000_000), "price_e10": rng.randrange(1, 10 ** 13), "amount_minor": rng.randrange(1, 90_000),
                "fee_minor": rng.randrange(0, 500), "fx_rate_micro": rng.randrange(30_000_000, 45_000_000)}

    def step(self, rng: random.Random, connection) -> None:
        ids = [row[0] for row in connection.execute("SELECT id FROM transactions")]
        action = rng.random()
        if action < .5 or not ids:
            payload = self.payload(rng, connection)
            self.check_written(connection, payload, apply_write(connection, "POST", "transactions", None, payload)[1])
        elif action < .65:
            refunded = [row[0] for row in connection.execute("SELECT refund_of FROM transactions WHERE refund_of IS NOT NULL")]
            payload = self.payload(rng, connection)
            if refunded and rng.random() < .5:  # iadesi olan harcamanın düzeltilmesi ayrıca denenir
                target = rng.choice(refunded)
                payload = {**{key: payload[key] for key in ("title", "member_id", "account_id", "transaction_date")}, "transaction_type": "expense",
                           "category_id": rng.choice(self.spend), "amount_minor": rng.choice([1, rng.randrange(1, 5_000_000)])}
            else:
                target = rng.choice(ids)
            self.check_written(connection, payload, apply_write(connection, "PUT", "transactions", target, payload)[1])
        elif action < .85:
            before = self.rows(connection)
            token = apply_write(connection, "DELETE", "transactions", rng.choice(ids), {})[1]["undo"]
            if rng.random() < .5:
                undo.restore(connection, None, token)
                self.assertEqual(self.rows(connection), before, "geri alınan kayıt eskisinden farklı")
            else:
                self.deleted.append(token)
        elif action < .89 and self.deleted:  # arada başka kayıtlar değişmişken geri alma
            undo.restore(connection, None, self.deleted.pop(rng.randrange(len(self.deleted))))
        elif action < .91:
            rules = [row[0] for row in connection.execute("SELECT id FROM recurring WHERE active = 1 ORDER BY id")]
            if rules:
                apply_write(connection, "POST", rng.choice(["recurring/post", "recurring/skip"]), rng.choice(rules), {})
        else:
            self.trade_step(rng, connection)

    def trade_step(self, rng: random.Random, connection) -> None:
        payload = self.trade(rng)
        if rng.random() < .4:
            payload["move_to_account_id"] = rng.choice(self.accounts)
        known = [row[0] for row in connection.execute("SELECT id FROM investment_trades")]
        action = rng.random()
        if action < .75 or not known:
            item = apply_write(connection, "POST", "trades", None, payload)[1]["id"]
        elif action < .9:
            item = rng.choice(known)
            apply_write(connection, "PUT", "trades", item, payload)
        else:
            apply_write(connection, "DELETE", "trades", rng.choice(known), {})
            return
        # Aktarılan tutar her zaman o işlemden hesaba giren paradır.
        moved = connection.execute("SELECT x.amount_minor, x.target_account_id FROM investment_trades t JOIN transactions x ON x.id = t.transfer_id"
                                   " WHERE t.id = ?", (item,)).fetchone()
        if payload.get("move_to_account_id") is not None:
            trade = dict(connection.execute("SELECT * FROM investment_trades WHERE id = ?", (item,)).fetchone())
            self.assertEqual(tuple(moved), (self.trade_cash(trade), payload["move_to_account_id"]))

    @staticmethod
    def rows(connection) -> list[dict]:
        hidden = ("version", "updated_at")
        return [{key: row[key] for key in row.keys() if key not in hidden} for row in connection.execute("SELECT * FROM transactions ORDER BY id")]

    # ---- Kurallar ----
    def check_written(self, connection, payload: dict, answer: dict) -> None:
        """Kaydedilen, istenenin aynısıdır; bölünen ve taksitlenen tutar kuruşu kuruşuna korunur."""
        ids = answer.get("ids") or [answer["id"]]
        rows = [dict(row) for row in connection.execute(f"SELECT * FROM transactions WHERE id IN ({', '.join('?' * len(ids))}) ORDER BY id", ids)]
        refund = payload["transaction_type"] == "refund"
        self.assertEqual(sum(row["amount_minor"] for row in rows), -payload["amount_minor"] if refund else payload["amount_minor"])
        self.assertEqual(min(row["transaction_date"] for row in rows), payload["transaction_date"])
        for row in rows:
            self.assertEqual((row["account_id"], row["member_id"], row["target_account_id"], row["refund_of"]),
                             (payload["account_id"], payload["member_id"], payload.get("target_account_id"), payload.get("refund_of")))

    @staticmethod
    def trade_cash(trade: dict) -> int:
        """Alım satımın TL etkisi; uygulamanın yuvarlamasıyla (yarımlar sıfırdan uzağa) ama kendi hesabıyla."""
        def rounded(value: Fraction) -> int:
            return int(abs(value) + Fraction(1, 2)) * (1 if value >= 0 else -1)
        price = Fraction(trade["price_e10"], 10 ** 8) if trade["price_e10"] else Fraction(trade["price_minor"])
        gross, fee = rounded(Fraction(trade["quantity_micro"], 10 ** 6) * price), trade["fee_minor"]
        amount = {"buy": -gross - fee, "sell": gross - fee, "dividend": trade["amount_minor"] - fee, "fee": -trade["amount_minor"]}.get(trade["trade_type"], 0)
        return rounded(Fraction(amount * trade["fx_rate_micro"], 10 ** 6))

    def check_ledger(self, rows: list[dict]) -> None:
        by_id = {row["id"]: row for row in rows}
        refunds: dict[int, int] = {}
        for row in rows:
            self.assertTrue((row["transaction_type"] == "transfer") == (row["target_account_id"] is not None) == (row["category_id"] is None))
            self.assertTrue(row["amount_minor"] > 0 or row["transaction_type"] == "expense" and row["amount_minor"] < 0)
            if row["refund_of"]:
                refunds[row["refund_of"]] = refunds.get(row["refund_of"], 0) - row["amount_minor"]
                self.assertLessEqual(by_id[row["refund_of"]]["transaction_date"], row["transaction_date"])
        for original, total in refunds.items():
            spent = sum(row["amount_minor"] for row in rows if row["id"] == original or row["installment_group"] == original)
            self.assertLessEqual(total, spent, "iadeler harcamayı aştı")
        for group in {row["installment_group"] for row in rows} - {None}:
            parts = sorted((row for row in rows if row["installment_group"] == group), key=lambda row: row["installment_no"])
            self.assertEqual([row["installment_no"] for row in parts], list(range(1, parts[0]["installment_count"] + 1)))
            self.assertEqual([row["transaction_date"] for row in parts], sorted(row["transaction_date"] for row in parts))
            self.assertEqual(parts[0]["id"], group)
        for group in {row["split_group"] for row in rows} - {None}:
            self.assertGreater(sum(row["split_group"] == group for row in rows), 1)

    def check_balances(self, connection, rows: list[dict]) -> dict[int, int]:
        today, expected = TODAY.isoformat(), {}
        trades = [dict(row) for row in connection.execute("SELECT t.*, a.account_id FROM investment_trades t JOIN assets a ON a.id = t.asset_id")]
        for account in map(dict, connection.execute("SELECT * FROM accounts WHERE track_balance = 1")):
            key, total = account["id"], account["opening_balance_minor"]
            for row in rows:
                if account["opening_date"] <= row["transaction_date"] <= today:
                    sign = 1 if row["transaction_type"] == "income" else -1
                    total += (sign * row["amount_minor"] if row["account_id"] == key else 0) + (row["amount_minor"] if row["target_account_id"] == key else 0)
            for row in trades:
                if row["account_id"] == key and account["opening_date"] <= row["trade_date"] <= today:
                    total += self.trade_cash(row)
            self.assertEqual(balances.account_balance(connection, account, today), total, account["name"])
            expected[key] = total
        kasa = balances.kasa_summary(connection, today)
        self.assertEqual(kasa[-1]["month"], today[:7])
        self.assertEqual(kasa[-1]["balance_minor"], expected[self.accounts[0]])
        for month in kasa:  # ay içindeki hareketler bakiyedeki değişimi açıklar
            self.assertEqual(month["spent_minor"], sum(month["categories"].values()))
        flow = balances.investment_flow(connection, today)
        self.assertEqual(flow[-1]["waiting_minor"], expected[self.accounts[4]])
        for before, month in zip(flow, flow[1:]):
            self.assertEqual(month["waiting_minor"] - before["waiting_minor"], month["allocated_minor"] - month["invested_minor"] + month["other_minor"])
        card = dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (self.cards[0],)).fetchone())
        summary = balances.card_summary(connection, card, TODAY)
        self.assertTrue(0 <= summary["paid_minor"] <= summary["statement_minor"] and 0 <= summary["overdue_minor"] <= summary["remaining_minor"])
        self.assertEqual(summary["used_minor"] + summary["available_minor"], card["credit_limit_minor"])
        return expected

    def check_reports(self, connection, rows: list[dict]) -> None:
        for year in (2025, 2026):
            report = plan.year_report(connection, year)
            inside = [row for row in rows if row["transaction_date"][:4] == str(year)]
            for kind, key in (("income", "income_minor"), ("expense", "expense_minor")):
                total = sum(row["amount_minor"] for row in inside if row["transaction_type"] == kind)
                self.assertEqual([report[key], sum(row[key] for row in report["months"]), sum(row[key] for row in report["members"])], [total] * 3)
            self.assertEqual(sum(row["spent_minor"] for row in report["categories"]), report["expense_minor"])
            summary = plan.year_summary(connection, year)
            self.assertLessEqual(sum(row["allocated_minor"] for row in summary["categories"]), summary["income_minor"])
            outside = sum(row["amount_minor"] for row in inside if row["outside_budget"])
            self.assertEqual((summary["income_minor"], summary["outside_minor"]), (report["income_minor"] - outside, outside))
            self.assertEqual(sum(row["spent_minor"] for row in summary["categories"]), report["expense_minor"])

    def check_limits(self, connection) -> None:
        today = TODAY.isoformat()
        limits, fixed = plan.personal_limits(connection, today)
        bases = plan.monthly_bases(connection, sorted({int(month[:4]) for month in limits}), today)
        for month, shares in limits.items():
            rates = plan.effective_rates(connection, int(month[:4]))
            for category, share in shares.items():
                self.assertLessEqual(abs(share * len(self.members) - bases[month] * rates[int(category)] / 10000), len(self.members))
        self.assertEqual(fixed, {})

    def check_net_worth(self, connection) -> None:
        points = networth.net_worth(connection, TODAY.isoformat())["all"]
        self.assertEqual((points[-1]["date"], len({point["date"][:7] for point in points})), (TODAY.isoformat(), len(points)))
        accounts = [dict(row) for row in connection.execute("SELECT * FROM accounts WHERE track_balance = 1")]
        for point in points:  # her ay sonu, o günün hesap bakiyeleri ve portföyüyle aynıdır
            total = sum(balances.account_balance(connection, account, point["date"]) for account in accounts if account["opening_date"] <= point["date"])
            self.assertEqual(point["total_minor"], total + investments.portfolio(connection, point["date"])["value_minor"], point["date"])

    def check_portfolio(self, connection) -> None:
        result = investments.portfolio(connection, TODAY.isoformat())
        for asset in result["assets"]:
            self.assertGreaterEqual(asset["quantity_micro"], 0)
            if asset["quantity_micro"] == 0:
                self.assertEqual(asset["cost_minor"], 0)
        # Para sağlaması: eldekinin maliyeti = alımlara çıkan − satıştan gelen + gerçekleşen kâr.
        paid = sum(self.trade_cash(dict(row)) for row in connection.execute(
            "SELECT * FROM investment_trades WHERE trade_type IN ('buy', 'sell') AND trade_date <= ?", (TODAY.isoformat(),)))
        self.assertEqual(result["cost_minor"], result["realized_minor"] - paid)

    def test_random_entries_keep_every_total_consistent(self) -> None:
        for seed in SEEDS:
            with self.subTest(tohum=seed):
                config.DATABASE_PATH.unlink(missing_ok=True)
                db.initialize_database()
                rng, done, self.deleted = random.Random(seed), 0, []
                with db.database() as connection:
                    self.start_family(connection)
                    for number in range(STEPS):
                        connection.execute("SAVEPOINT adim")
                        try:
                            self.step(rng, connection)
                            done += 1
                        except ApiError:  # kurala uymayan adım geri çevrilir; veriye dokunmamalıdır
                            connection.execute("ROLLBACK TO adim")
                        connection.execute("RELEASE adim")
                        if number % 40 == 39:
                            rows = self.rows(connection)
                            self.check_ledger(rows)
                            self.check_balances(connection, rows)
                            self.check_reports(connection, rows)
                            self.check_limits(connection)
                            self.check_portfolio(connection)
                            self.check_net_worth(connection)
                    self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertGreater(done, STEPS * .6)
                self.check_round_trip()

    def test_late_undo_and_single_part_split(self) -> None:
        db.initialize_database()
        with db.database() as connection:
            self.start_family(connection)
            spend = {"title": "Ayakkabı", "transaction_type": "expense", "member_id": self.members[0], "transaction_date": "2026-01-10",
                     "account_id": self.accounts[1], "category_id": self.spend[0], "amount_minor": 1000}
            bought = apply_write(connection, "POST", "transactions", None, spend)[1]["id"]
            refund = apply_write(connection, "POST", "transactions", None, {**spend, "transaction_type": "refund", "refund_of": bought, "amount_minor": 800})[1]["id"]
            token = apply_write(connection, "DELETE", "transactions", refund, {})[1]["undo"]
            apply_write(connection, "PUT", "transactions", bought, {**spend, "amount_minor": 500})
            undo.restore(connection, None, token)  # harcama küçüldü: iade geri gelir ama ona bağlanmaz
            self.assertEqual([(row["amount_minor"], row["refund_of"]) for row in self.rows(connection)], [(500, None), (-800, None)])
            # İade silikken harcama ileri tarihe alınır ya da gelire çevrilirse de bağlanmaz.
            income = {**spend, "transaction_type": "income", "category_id": self.earn[0], "amount_minor": 500}
            for change in ({**spend, "amount_minor": 500, "transaction_date": "2026-03-01"}, income):
                bought = apply_write(connection, "POST", "transactions", None, {**spend, "amount_minor": 500})[1]["id"]
                refund = apply_write(connection, "POST", "transactions", None,
                                     {**spend, "transaction_type": "refund", "refund_of": bought, "amount_minor": 100, "transaction_date": "2026-02-01"})[1]["id"]
                token = apply_write(connection, "DELETE", "transactions", refund, {})[1]["undo"]
                apply_write(connection, "PUT", "transactions", bought, change)
                undo.restore(connection, None, token)
                self.assertIsNone(connection.execute("SELECT refund_of FROM transactions WHERE id = ?", (refund,)).fetchone()[0])
            parts = [{"category_id": category, "amount_minor": 500} for category in self.spend[:2]]
            split = apply_write(connection, "POST", "transactions", None, {**spend, "splits": parts})[1]
            alone = apply_write(connection, "PUT", "transactions", split["id"], {**spend, "splits": [{**parts[0], "amount_minor": 1000}]})[1]
            self.assertEqual((alone["ids"], alone["split_group"]), ([split["id"]], None))

    def test_monthly_budget_matches_the_shared_examples(self) -> None:
        """Aylık bütçe hem burada hem tarayıcıda (budgetBase) hesaplanır; iki yan aynı örneklerle denetlenir (web.test.mjs)."""
        examples = json.loads(Path(__file__).with_name("butce_ornekleri.json").read_text(encoding="utf-8"))
        for number, case in enumerate(examples["cases"]):
            with self.subTest(ornek=number):
                config.DATABASE_PATH.unlink(missing_ok=True)
                db.initialize_database()
                with db.database() as connection:
                    kinds = {regular: connection.execute("SELECT id, name FROM categories WHERE behavior = 'income' AND is_regular = ?", (regular,)).fetchone()
                             for regular in (0, 1)}
                    for member in case["members"]:
                        connection.execute("INSERT INTO members (id, name, active, monthly_income_minor) VALUES (?, ?, ?, ?)",
                                           (member["id"], f"Üye {member['id']}", int(member["active"]), member["monthly_income_minor"]))
                    connection.executemany("INSERT INTO member_incomes (member_id, effective_month, monthly_income_minor) VALUES (?, ?, ?)", case["history"])
                    for day, member_id, regular, outside, amount in case["income"]:
                        connection.execute("INSERT INTO transactions (title, category, category_id, member_name, member_id, account_name, transaction_date,"
                                           " amount_minor, transaction_type, outside_budget) VALUES ('Gelir', ?, ?, 'Üye', ?, 'Hesap', ?, ?, 'income', ?)",
                                           (kinds[regular]["name"], kinds[regular]["id"], member_id, day, amount, int(outside)))
                    bases = plan.monthly_bases(connection, [2026, 2027], examples["today"])
                    self.assertEqual({month: bases[month] for month in case["base"]}, case["base"])

    def check_round_trip(self) -> None:
        with db.database() as connection:
            before = backup.export_data(connection)
        backup.restore_from("json", json.dumps(before).encode("utf-8"), dry_run=False)
        with db.database() as connection:
            after = backup.export_data(connection)
        self.assertEqual(before["tables"], after["tables"], "dışa aktarılan dosya geri yüklenince kayıtlar değişti")


if __name__ == "__main__":
    unittest.main()
