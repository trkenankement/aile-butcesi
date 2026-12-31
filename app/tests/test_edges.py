"""Sınır değerler ve yuvarlama kuralları."""

from __future__ import annotations

import unittest

import test_server
from test_review import ReviewCase
from test_server import access, clock, db


class EdgeTests(ReviewCase):
    def category(self, behavior: str) -> int:
        return next(c["id"] for c in self.settings()["categories"] if c["behavior"] == behavior)

    def card(self) -> int:
        return self.add("accounts", {"name": "Kart", "kind": "kredi_karti", "statement_day": 5, "payment_day": 15})["id"]

    def test_dates_are_accepted_only_in_one_form(self) -> None:
        asset = self.add("assets", {"name": "Fon", "asset_type": "fon"})["id"]
        for day in ("20260105", "2026-W02-1", "2026-1-5", "2026-02-30", "1999-12-31", "2101-01-01", 20260105, None, ""):
            self.add("prices", {"asset_id": asset, "price_date": day, "price_minor": 100}, 400)
            self.add("transactions", self.valid_transaction(transaction_date=day), 400)
        self.assertEqual(self.json_request("GET", "/api/transactions")[1], [])

    def test_smallest_instalment_is_one_kurus(self) -> None:
        purchase = {"title": "Küçük", "transaction_type": "expense", "transaction_date": "2026-01-05", "account_id": self.card(),
                    "member_id": self.settings()["members"][0]["id"], "category_id": self.category("expense"), "installments": 3}
        self.add("transactions", {**purchase, "amount_minor": 2}, 400)
        self.assertEqual(len(self.add("transactions", {**purchase, "amount_minor": 3})["ids"]), 3)
        self.assertEqual([t["amount_minor"] for t in self.json_request("GET", "/api/transactions")[1]], [1, 1, 1])

    def test_recurring_day_is_between_1_and_31(self) -> None:
        rule = {"title": "Kira", "transaction_type": "expense", "amount_minor": 100, "frequency": "monthly", "next_date": "2026-01-31",
                "member_id": self.settings()["members"][0]["id"], "account_id": self.settings()["accounts"][0]["id"], "category_id": self.category("expense")}
        for day in (0, 32):
            self.add("recurring", {**rule, "anchor_day": day}, 400)
        self.add("recurring", {**rule, "anchor_day": 31})

    def test_price_of_the_trade_day_wins_over_the_trade(self) -> None:
        asset = self.add("assets", {"name": "Fon", "asset_type": "fon"})["id"]
        self.add("trades", {"asset_id": asset, "trade_type": "buy", "trade_date": "2026-01-05", "quantity_micro": 10_000_000, "price_minor": 1000})
        value = lambda: self.json_request("GET", "/api/portfolio")[1]
        self.add("prices", {"asset_id": asset, "price_date": "2026-01-04", "price_minor": 3000}, 200)
        self.assertIn("10000", str(value()))
        self.assertNotIn("30000", str(value()))
        self.add("prices", {"asset_id": asset, "price_date": "2026-01-05", "price_minor": 2000}, 200)
        self.assertIn("20000", str(value()))

    def test_zero_dividend_and_fee_are_refused(self) -> None:
        asset = self.add("assets", {"name": "Fon", "asset_type": "fon"})["id"]
        self.add("trades", {"asset_id": asset, "trade_type": "buy", "trade_date": "2026-01-05", "quantity_micro": 10_000_000, "price_minor": 1000})
        for kind in ("dividend", "fee"):
            self.add("trades", {"asset_id": asset, "trade_type": kind, "trade_date": "2026-01-06", "amount_minor": 0}, 400)

    def test_year_end_money_does_not_leave_a_card_or_a_box(self) -> None:
        saving = self.category("reserve")
        box = self.add("accounts", {"name": "Kutu", "kind": "birikim", "saving_category_id": saving})["id"]
        items = [{"category_id": saving, "account_id": box, "amount_minor": 100}]
        for source in (self.card(), box):
            status, body = self.json_request("POST", "/api/years/2025/close", {"source_account_id": source, "items": items})
            self.assertEqual(status, 400, body)
            self.assertIn("aktarılır", body["error"])
        self.assertEqual(self.json_request("GET", "/api/transactions")[1], [])

    def test_year_close_rejects_transfers_before_tracked_account_opening(self) -> None:
        saving = self.category("reserve")
        def account(name, kind, opening):
            return self.add("accounts", {"name": name, "kind": kind, "track_balance": True,
                                         "opening_date": opening, "opening_balance_minor": 10_000})["id"]
        source = account("Source", "ortak", "2025-12-31")
        target = account("Target", "birikim", "2025-12-31")
        later_source = account("Later source", "ortak", "2026-01-01")
        later_target = account("Later target", "birikim", "2026-01-01")
        def close(src, dst):
            return self.json_request("POST", "/api/years/2025/close", {
                "source_account_id": src, "items": [{"category_id": saving, "account_id": dst, "amount_minor": 100}]})
        for src, dst in ((later_source, target), (source, later_target)):
            status, body = close(src, dst)
            self.assertEqual(status, 400, body)
            self.assertIn("açılış", body["error"])
            self.assertFalse(self.json_request("GET", "/api/years/2025/close")[1]["closed"])
            self.assertEqual(self.json_request("GET", "/api/transactions")[1], [])
        status, body = close(source, target)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["moved_minor"], 100)
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 1)

    def test_year_close_checks_all_source_funds_before_writing(self) -> None:
        def add_account(name, balance=None, opening="2025-01-01"):
            body = {"name": name, "kind": "ortak"}
            if balance is not None:
                body.update(track_balance=True, opening_date=opening, opening_balance_minor=balance)
            return self.add("accounts", body)["id"]

        source = add_account("Kaynak", 100)
        zero = add_account("Sıfır", 0)
        unknown = add_account("İzlenmeyen")
        first, second = add_account("Birinci"), add_account("İkinci")
        savings = [self.category("reserve"), self.category("investment_allocation")]
        def close(account, amounts):
            return self.json_request("POST", "/api/years/2025/close", {
                "source_account_id": account,
                "items": [{"category_id": cat, "account_id": dst, "amount_minor": amount}
                          for cat, dst, amount in zip(savings, (first, second), amounts)]})
        def assert_intact():
            self.assertFalse(self.json_request("GET", "/api/years/2025/close")[1]["closed"])
            self.assertEqual(self.json_request("GET", "/api/transactions")[1], [])
            accounts = {a["id"]: a for a in self.settings()["accounts"]}
            self.assertEqual(accounts[source]["balance_minor"], 100)
            self.assertEqual(accounts[zero]["balance_minor"], 0)
            self.assertIsNone(accounts[first]["saving_category_id"])
            self.assertIsNone(accounts[second]["saving_category_id"])
        for acc, amounts in ((unknown, (1,)), (zero, (1,)), (source, (60, 41)), (source, (0,)), (source, (99, 2))):
            self.assertEqual(close(acc, amounts)[0], 400)
            assert_intact()
        status, body = close(source, (99, 1))
        self.assertEqual((status, body["closed"], body["moved_minor"]), (200, True, 100))
        self.assertEqual(next(a for a in self.settings()["accounts"] if a["id"] == source)["balance_minor"], 0)
        self.assertEqual(sorted(t["amount_minor"] for t in self.json_request("GET", "/api/transactions")[1]), [1, 99])

    def test_year_close_requires_both_historical_and_present_balance(self) -> None:
        def source(name, balance):
            return self.add("accounts", {"name": name, "kind": "banka", "track_balance": True,
                                         "opening_date": "2025-01-01", "opening_balance_minor": balance})["id"]
        historical = source("Sonradan para gelen", 0)
        present = source("Sonradan para çıkan", 100)
        target = self.add("accounts", {"name": "Hedef", "kind": "birikim"})["id"]
        category = self.category("reserve")
        for account, kind, cat in ((historical, "income", "Ek gelir"), (present, "expense", "Mutfak")):
            self.add("transactions", self.valid_transaction(account_id=account, transaction_type=kind,
                     category=cat, amount_minor=100, transaction_date="2026-01-01"))
        before = self.json_request("GET", "/api/transactions")[1]
        for account in (historical, present):
            status, body = self.json_request("POST", "/api/years/2025/close", {
                "source_account_id": account, "items": [
                    {"category_id": category, "account_id": target, "amount_minor": 1}]})
            self.assertEqual(status, 400, body)
            self.assertFalse(self.json_request("GET", "/api/years/2025/close")[1]["closed"])
            self.assertEqual(self.json_request("GET", "/api/transactions")[1], before)
            self.assertIsNone(next(a for a in self.settings()["accounts"] if a["id"] == target)["saving_category_id"])

    def test_switching_off_a_passive_category_again_keeps_its_last_year(self) -> None:
        category = self.named("categories", "Mutfak")["id"]
        self.add("transactions", self.valid_transaction(category="Mutfak", transaction_date="2025-06-01"))
        self.assertEqual(self.request("DELETE", f"/api/categories/{category}")[0], 200)
        with db.database() as connection:
            connection.execute("UPDATE categories SET inactive_from = 2024 WHERE id = ?", (category,))
        self.assertEqual(self.request("DELETE", f"/api/categories/{category}")[0], 200)
        with db.database() as connection:
            self.assertEqual(connection.execute("SELECT inactive_from FROM categories WHERE id = ?", (category,)).fetchone()[0], 2024)

    def test_closed_year_messages_name_the_next_year(self) -> None:
        self.assertEqual(self.json_request("POST", "/api/years/2025/close", {})[0], 200)
        member = self.settings()["members"][0]["id"]
        for body in ({"incomes": {"2025": [1] * 12}}, {"monthly_income_minor": 5, "income_from": "2025-12"}):
            self.assertIn("en erken Ocak 2026", self.change(f"members/{member}", body, 409)["error"])
        self.change(f"members/{member}", {"incomes": {"2026": [1] * 12}})

    def test_new_year_does_not_take_a_passive_category(self) -> None:
        category = self.named("categories", "Mutfak")["id"]
        self.add("transactions", self.valid_transaction(category="Mutfak", transaction_date="2025-06-01"))
        self.request("DELETE", f"/api/categories/{category}")
        year = clock.today().year + 3
        self.assertEqual(self.json_request("POST", "/api/years", {"year": year, "rates": {str(category): 100}})[0], 400)
        self.assertEqual(self.json_request("POST", "/api/years", {"year": year})[0], 201)
        with db.database() as connection:
            self.assertIsNone(connection.execute("SELECT 1 FROM year_rates WHERE year = ? AND category_id = ?", (year, category)).fetchone())

    def test_report_compares_years_and_counts_investments(self) -> None:
        for day, amount in (("2023-12-31", 1), ("2024-01-01", 10_000), ("2024-12-31", 5_000), ("2025-01-01", 40_000)):
            self.add("transactions", self.valid_transaction(category="Mutfak", transaction_date=day, amount_minor=amount))
        asset = self.add("assets", {"name": "Fon", "asset_type": "fon"})["id"]
        trade = {"asset_id": asset, "trade_type": "buy", "trade_date": "2025-02-01", "quantity_micro": 10_000_000, "price_minor": 1000, "fee_minor": 50}
        self.add("trades", trade)
        self.add("trades", {**trade, "trade_type": "sell", "trade_date": "2025-03-01", "quantity_micro": 4_000_000, "price_minor": 2000, "fee_minor": 30})
        self.add("trades", {"asset_id": asset, "trade_type": "dividend", "trade_date": "2025-04-01", "amount_minor": 700})
        with db.database() as connection:
            connection.execute("INSERT INTO inflation_rates (year, rate_bp) VALUES (2025, 5000)")
        report = self.json_request("GET", "/api/reports/2025")[1]
        self.assertEqual((report["expense_minor"], report["previous_expense_minor"], report["previous_has_records"]), (40_000, 15_000, True))
        self.assertFalse(self.json_request("GET", "/api/reports/2023")[1]["previous_has_records"])
        self.assertEqual((report["investments"]["buy_minor"], report["investments"]["sell_minor"]), (10_050, 7_970))
        status, table = self.request("GET", "/api/reports/2025.csv")
        self.assertEqual(status, 200)
        row = next(line for line in table.decode("utf-8-sig").splitlines() if line.startswith("Mutfak"))
        self.assertTrue(row.endswith("150,00;225,00"), row)

    def test_report_rounds_foreign_trades_like_the_account_and_portfolio(self) -> None:
        account = self.add("accounts", {"name": "Yatırım", "kind": "yatirim", "track_balance": True,
                                        "opening_balance_minor": 1_000_000, "opening_date": "2025-01-01"})["id"]
        asset = self.add("assets", {"name": "ABD fonu", "asset_type": "fon", "currency": "USD", "account_id": account})["id"]
        trade = {"asset_id": asset, "fee_minor": 1, "fx_rate_micro": 40_500_000}
        self.add("trades", {**trade, "trade_type": "buy", "trade_date": "2025-02-01", "quantity_micro": 2_000_000, "price_minor": 100})
        self.add("trades", {**trade, "trade_type": "sell", "trade_date": "2025-03-01", "quantity_micro": 1_000_000, "price_minor": 100})
        self.add("trades", {**trade, "trade_type": "dividend", "trade_date": "2025-04-01", "amount_minor": 100})
        invested = self.json_request("GET", "/api/reports/2025")[1]["investments"]
        # 2,01 / 0,99 / 0,99 dolar x 40,5: masraf ayrı yuvarlansaydı 8.141 / 4.009 / 4.009 kuruş çıkardı.
        self.assertEqual((invested["buy_minor"], invested["sell_minor"], invested["income_minor"]), (8_141, 4_010, 4_010))
        self.assertEqual(self.json_request("GET", "/api/portfolio")[1]["income_minor"], invested["income_minor"])
        balance = next(a["balance_minor"] for a in self.settings()["accounts"] if a["id"] == account)
        self.assertEqual(balance - 1_000_000, invested["sell_minor"] + invested["income_minor"] - invested["buy_minor"])

    def test_joining_needs_an_administrator(self) -> None:
        with db.database() as connection:
            connection.execute("DELETE FROM admin_account")
            connection.execute("UPDATE members SET pin_hash = NULL")
        status, body = self.json_request("POST", "/api/join", {"name": "Yabancı", "pin": "1234"})
        self.assertEqual(status, 409, body)
        with db.database() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM join_requests").fetchone()[0], 0)

    def test_last_instalment_stays_inside_the_calendar(self) -> None:
        purchase = {"title": "Uzak", "transaction_type": "expense", "transaction_date": "2100-11-05", "account_id": self.card(), "amount_minor": 900,
                    "member_id": self.settings()["members"][0]["id"], "category_id": self.category("expense")}
        self.add("transactions", {**purchase, "installments": 3}, 400)
        self.add("transactions", {**purchase, "installments": 2})
        single = self.add("transactions", {**purchase, "installments": 1})  # tek çekim taksitli sayılmaz
        row = next(t for t in self.json_request("GET", "/api/transactions")[1] if t["id"] == single["id"])
        self.assertIsNone(row["installment_group"])

    def test_moving_a_trade_never_leaves_a_sale_uncovered(self) -> None:
        first, second = (self.add("assets", {"name": name, "asset_type": "fon"})["id"] for name in ("Bir", "İki"))
        trade = {"asset_id": first, "trade_type": "buy", "trade_date": "2026-01-05", "quantity_micro": 10_000_000, "price_minor": 1000}
        entry = self.add("trades", trade)["id"]
        sale = self.add("trades", {**trade, "trade_type": "sell", "trade_date": "2026-01-07", "quantity_micro": 4_000_000})["id"]
        self.change(f"trades/{entry}", {**trade, "asset_id": second}, 400)  # satış karşılıksız kalırdı
        self.change(f"trades/{entry}", {**trade, "price_minor": 1100})
        self.assertEqual(self.request("DELETE", f"/api/trades/{sale}")[0], 200)
        self.change(f"trades/{entry}", {**trade, "asset_id": second})
        self.add("trades", {"asset_id": second, "trade_type": "bonus", "trade_date": "2026-01-06", "quantity_micro": 0}, 400)

    def test_changing_one_limit_leaves_the_others(self) -> None:
        member = self.settings()["members"][0]["id"]
        first, second = (str(self.named("categories", name)["id"]) for name in ("Harçlık", "Kişisel Bakım"))
        self.change(f"members/{member}", {"limits": {first: 7000, second: 9000}})
        self.change(f"members/{member}", {"limits": {first: 8000}})
        with db.database() as connection:
            rows = {str(row[0]): row[1] for row in connection.execute("SELECT category_id, amount_minor FROM member_limits WHERE member_id = ?", (member,))}
        self.assertEqual(rows, {first: 8000, second: 9000})


class LimitedViewTests(unittest.TestCase):
    setUp = test_server.PrivacyTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown
    call = test_server.PrivacyTests.call
    login = test_server.PrivacyTests.login

    def test_limited_member_sees_only_their_own_expected_contribution(self) -> None:
        with db.database() as connection:
            connection.execute("INSERT INTO members (id, name, role_id) VALUES (3, 'Deniz', 3)")
            connection.executemany("INSERT INTO kasa_expectations (member_id, effective_month, amount_minor) VALUES (?, '2026-01', ?)", ((1, 111), (3, 333)))
        seen = self.call("GET", "/api/settings", cookie=self.login(3))[1]["kasa_expectations"]
        self.assertEqual({row["member_id"] for row in seen}, {3})

    def test_personal_investment_move_stays_hidden_from_other_members(self) -> None:
        with db.database() as connection:
            connection.execute("INSERT INTO members (id, name, role_id) VALUES (3, 'Tam', 1)")
            connection.execute("UPDATE members SET sharing = 1 WHERE id = 1")
            connection.execute("INSERT INTO accounts (id, name, kind, owner_member_id) VALUES (50, 'Elif yatırım', 'yatirim', 1)")
        move = {"title": "Yatırıma", "transaction_date": "2026-01-05", "amount_minor": 70_000, "transaction_type": "transfer", "member_id": 1, "account_id": 2, "target_account_id": 50}
        self.assertEqual(self.call("POST", "/api/transactions", move, self.elif_cookie)[0], 201)
        titles = lambda cookie: [row["title"] for row in self.call("GET", "/api/transactions", cookie=cookie)[1]]
        self.assertIn("Yatırıma", titles(self.elif_cookie))
        self.assertNotIn("Yatırıma", titles(self.login(3)))

    def test_own_net_worth_counts_only_own_assets(self) -> None:
        with db.database() as connection:
            for number, owner, price in ((60, 1, 1000), (61, None, 5000)):
                connection.execute("INSERT INTO assets (id, name, asset_type, owner_member_id) VALUES (?, ?, 'fon', ?)", (number, f"Fon {number}", owner))
                connection.execute("INSERT INTO investment_trades (asset_id, trade_type, trade_date, quantity_micro, price_minor) VALUES (?, 'buy', '2026-01-05', 1000000, ?)", (number, price))
        worth = self.call("GET", "/api/net-worth", cookie=self.elif_cookie)[1]
        self.assertEqual((worth["own"][-1]["savings_minor"], worth["all"][-1]["savings_minor"]), (1000, 6000))


if __name__ == "__main__":
    unittest.main()
