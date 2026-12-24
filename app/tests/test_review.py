"""25 Aralık 2026 incelemesinde bulunan hataların testleri (docs/analiz). Her test bulgunun kodunu taşır."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

import test_server
from test_server import clock, db, market, source_now


class ReviewCase(unittest.TestCase):
    setUp = test_server.TransactionApiTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown
    request = test_server.TransactionApiTests.request
    json_request = test_server.TransactionApiTests.json_request
    valid_transaction = staticmethod(test_server.TransactionApiTests.valid_transaction)

    def settings(self) -> dict:
        return self.json_request("GET", "/api/settings")[1]

    def named(self, table: str, name: str) -> dict:
        return next(row for row in self.settings()[table] if row["name"] == name)

    def add(self, resource: str, body: dict, expected: int = 201) -> dict:
        status, result = self.json_request("POST", f"/api/{resource}", body)
        self.assertEqual(status, expected, result)
        return result

    def change(self, path: str, body: dict, expected: int = 200) -> dict:
        status, result = self.json_request("PUT", f"/api/{path}", body)
        self.assertEqual(status, expected, result)
        return result


class MoneyReviewTests(ReviewCase):
    def rule(self, **overrides: object) -> dict:
        return self.add("recurring", {"title": "Kira", "transaction_type": "expense", "amount_minor": 2000000, "member_name": "Elif",
                                      "account_name": "Banka hesabı", "category": "Kira ve Aidat", "frequency": "monthly",
                                      "next_date": "2026-12-31", **overrides})

    def test_p01_second_save_of_the_same_due_date_is_refused(self) -> None:
        rule = self.rule()["id"]
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", {"occurrence": "2026-12-31"})[0], 201)
        for action in ("post", "skip"):
            self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/{action}", {"occurrence": "2026-12-31"})[0], 409)
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 1)

    def test_p04_refund_of_same_numbered_expense_does_not_lock_rule(self) -> None:
        first = self.add("transactions", self.valid_transaction(transaction_date="2026-12-01"))["id"]
        self.add("transactions", self.valid_transaction(transaction_type="refund", refund_of=first, amount_minor=100, transaction_date="2026-12-02"))
        rule = self.rule()["id"]
        self.assertEqual(rule, first)
        self.change(f"recurring/{rule}", {"amount_minor": 2100000})
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", {"occurrence": "2026-12-31"})[0], 201)

    def test_p06_editing_in_february_keeps_day_31(self) -> None:
        rule = self.rule(next_date="2027-01-31")["id"]
        self.json_request("POST", f"/api/recurring/{rule}/skip")
        self.change(f"recurring/{rule}", {"amount_minor": 2100000, "next_date": "2027-02-28"})
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/skip")[1]["next_date"], "2027-03-31")
        # Tarih gerçekten değiştirilirse gün de değişir.
        self.change(f"recurring/{rule}", {"next_date": "2027-03-15"})
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/skip")[1]["next_date"], "2027-04-15")

    def test_p07_spending_of_a_category_turned_into_saving_stays_in_year_end(self) -> None:
        self.add("transactions", self.valid_transaction(transaction_type="income", category="Düzenli gelir", amount_minor=10000000, transaction_date="2025-03-01"))
        self.add("transactions", self.valid_transaction(category="Eğitim", amount_minor=1000000, transaction_date="2025-03-02"))
        before = self.json_request("GET", "/api/years/2025/close")[1]
        self.change(f"categories/{self.named('categories', 'Eğitim')['id']}", {"behavior": "reserve"})
        after = self.json_request("GET", "/api/years/2025/close")[1]
        self.assertEqual((before["spent_minor"], after["spent_minor"]), (1000000, 1000000))
        self.assertEqual(sum(row["spent_minor"] for row in after["categories"]), after["spent_minor"])

    def test_p09_member_added_later_does_not_change_earlier_months(self) -> None:
        deniz = self.add("members", {"name": "Deniz", "monthly_income_minor": 4000000, "income_from": "2026-12"})["id"]
        rows = {row["effective_month"]: row["monthly_income_minor"] for row in self.settings()["member_incomes"] if row["member_id"] == deniz}
        self.assertEqual(rows, {"2000-01": 0, "2026-12": 4000000})

    def test_p10_planned_raise_does_not_bring_back_a_deactivated_member(self) -> None:
        mert = self.add("members", {"name": "Kaan", "monthly_income_minor": 5300000})["id"]
        with mock.patch.object(clock, "today", return_value=date(2026, 12, 20)):
            self.change(f"members/{mert}", {"monthly_income_minor": 6000000, "income_from": "2027-03"})
            self.change(f"members/{mert}", {"active": False})
            history = [(row["effective_month"], row["monthly_income_minor"]) for row in self.settings()["member_incomes"] if row["member_id"] == mert]
            self.assertEqual(history[-1], ("2027-01", 0))
            self.change(f"members/{mert}", {"active": True})
            self.assertEqual(self.named("members", "Kaan")["monthly_income_minor"], 5300000)

    def test_p14_bonus_alone_does_not_replace_the_expected_salary(self) -> None:
        extra = next(c["name"] for c in self.settings()["categories"] if c["behavior"] == "income" and not c["is_regular"])
        self.add("transactions", self.valid_transaction(transaction_type="income", category=extra, amount_minor=500000, transaction_date="2026-10-05"))
        from plan import monthly_bases
        with db.database() as connection:
            self.assertEqual(monthly_bases(connection, [2026], "2026-12-20")["2026-10"], 4750000 + 5300000 + 500000)
        self.add("transactions", self.valid_transaction(transaction_type="income", category="Düzenli gelir", amount_minor=4000000, transaction_date="2026-10-01"))
        with db.database() as connection:
            self.assertEqual(monthly_bases(connection, [2026], "2026-12-20")["2026-10"], 4500000)

    def test_p15_deactivating_in_january_keeps_the_open_previous_year(self) -> None:
        self.add("transactions", self.valid_transaction(transaction_type="income", category="Düzenli gelir", amount_minor=10000000, transaction_date="2025-03-01"))
        before = self.json_request("GET", "/api/years/2025/close")[1]["allocated_minor"]
        category = self.named("categories", "Eğitim")
        with mock.patch.object(clock, "today", return_value=date(2026, 1, 5)):
            self.change(f"categories/{category['id']}", {"active": False})
            self.assertEqual(self.json_request("GET", "/api/years/2025/close")[1]["allocated_minor"], before)
            self.assertEqual(self.named("categories", "Eğitim")["inactive_from"], 2026)
            self.assertNotIn("Eğitim", [row["name"] for row in self.json_request("GET", "/api/years/2026/close")[1]["categories"]])
            self.change(f"categories/{category['id']}", {"active": True})
            self.assertIsNone(self.named("categories", "Eğitim")["inactive_from"])

    def test_p17_deleting_an_old_entry_cannot_make_a_goal_negative(self) -> None:
        goal = self.add("goals", {"name": "Tatil", "target_minor": 1000000})["id"]
        first = self.add("goal_entries", {"goal_id": goal, "amount_minor": 300000, "entry_date": "2026-01-05"})["id"]
        draw = self.add("goal_entries", {"goal_id": goal, "amount_minor": -300000, "entry_date": "2026-01-06"})["id"]
        self.assertEqual(self.json_request("DELETE", f"/api/goal_entries/{first}")[0], 409)
        self.assertEqual(self.json_request("DELETE", f"/api/goal_entries/{draw}")[0], 200)
        self.assertEqual(self.json_request("DELETE", f"/api/goal_entries/{first}")[0], 200)

    def test_p19_top_expenses_group_installments_and_drop_refunded_ones(self) -> None:
        card = self.add("accounts", {"name": "Kart", "kind": "kredi_karti"})["id"]
        body = {**self.valid_transaction(title="Laptop", amount_minor=1200000, transaction_date="2026-03-01"), "account_id": card, "installments": 3}
        body.pop("account_name")
        laptop = self.add("transactions", body)["id"]
        top = self.json_request("GET", "/api/reports/2026")[1]["top_expenses"]
        self.assertEqual([(row["title"], row["net_minor"]) for row in top], [("Laptop", 1200000)])
        self.add("transactions", {**body, "installments": 1, "transaction_type": "refund", "refund_of": laptop})
        self.assertEqual(self.json_request("GET", "/api/reports/2026")[1]["top_expenses"], [])

    def test_p20_allocation_never_exceeds_income(self) -> None:
        from plan import share_out
        self.assertEqual(sum(share_out(10000005, [3000, 3000, 4000])), 10000005)
        self.assertEqual(sum(share_out(100, [3333, 3333, 3333])), 100)
        self.assertEqual(share_out(0, [5000]), [0])


class InvestmentReviewTests(ReviewCase):
    def asset(self, name: str = "Fon", **fields: object) -> int:
        return self.add("assets", {"name": name, "asset_type": "fon", **fields})["id"]

    def trade(self, asset: int, kind: str, day: str, expected: int = 201, **fields: object) -> dict:
        return self.add("trades", {"asset_id": asset, "trade_type": kind, "trade_date": day, **fields}, expected)

    def holding(self, asset: int) -> dict:
        return next(row for row in self.json_request("GET", "/api/portfolio")[1]["assets"] if row["asset_id"] == asset)

    def test_y01_unit_price_below_a_cent(self) -> None:
        fund = self.asset()
        # 1.000.000 adet × 0,034567 TL
        trade = self.trade(fund, "buy", "2026-01-05", quantity_micro=10**12, price_e10=345_670_000)
        self.assertEqual((self.holding(fund)["cost_minor"], self.holding(fund)["value_minor"]), (3456700, 3456700))
        # Yalnız adet düzeltilince ayrıntılı fiyat korunur; kuruşla yazılınca o geçerlidir.
        self.change(f"trades/{trade['id']}", {"quantity_micro": 2 * 10**12})
        self.assertEqual(self.holding(fund)["cost_minor"], 6913400)
        self.change(f"trades/{trade['id']}", {"price_minor": 4})
        self.assertEqual(self.holding(fund)["cost_minor"], 8000000)
        self.assertEqual(self.json_request("POST", "/api/prices", {"asset_id": fund, "price_date": "2026-02-01", "price_e10": 20_000_000})[0], 200)
        self.assertEqual(self.holding(fund)["value_minor"], 400000)

    def test_y03_future_trades_wait_for_their_day(self) -> None:
        fund = self.asset()
        self.trade(fund, "buy", "2026-01-05", quantity_micro=10_000_000, price_minor=10000)
        self.trade(fund, "sell", "2090-01-05", quantity_micro=5_000_000, price_minor=10000)
        self.assertEqual((self.holding(fund)["quantity_micro"], self.holding(fund)["trade_count"]), (10_000_000, 2))
        self.trade(fund, "sell", "2090-01-06", 400, quantity_micro=6_000_000, price_minor=10000)

    def test_y05_inactive_and_unused_assets(self) -> None:
        fund = self.asset("THY")
        self.json_request("POST", "/api/prices", {"asset_id": fund, "price_date": "2026-02-01", "price_minor": 100})
        self.assertEqual(self.json_request("DELETE", f"/api/assets/{fund}")[1], {"deleted_id": fund})
        fund = self.asset("THY")
        self.trade(fund, "buy", "2026-01-05", quantity_micro=1_000_000, price_minor=100)
        self.assertTrue(self.json_request("DELETE", f"/api/assets/{fund}")[1]["deactivated"])
        self.assertIn("pasif", self.add("assets", {"name": "thy", "asset_type": "hisse"}, 409)["error"])

    def test_y06_bonus_and_merge_change_only_quantity(self) -> None:
        stock = self.asset("Hisse")
        self.trade(stock, "bonus", "2026-01-01", 400, quantity_micro=1_000_000)
        self.trade(stock, "buy", "2026-01-05", quantity_micro=100_000_000, price_minor=20000)
        self.trade(stock, "bonus", "2026-02-05", quantity_micro=100_000_000)
        row = self.holding(stock)
        self.assertEqual((row["quantity_micro"], row["cost_minor"], row["value_minor"], row["price_minor"]), (200_000_000, 2000000, 2000000, 10000))
        self.json_request("POST", "/api/prices", {"asset_id": stock, "price_date": "2026-02-01", "price_minor": 22000})
        self.assertEqual(self.holding(stock)["value_minor"], 2200000)  # bölünmeden önceki fiyat orana göre düzeltilir
        self.json_request("POST", "/api/prices", {"asset_id": stock, "price_date": "2026-02-06", "price_minor": 10500})
        self.assertEqual(self.holding(stock)["value_minor"], 2100000)
        self.trade(stock, "merge", "2026-03-01", 400, quantity_micro=200_000_000)
        self.trade(stock, "merge", "2026-03-01", quantity_micro=180_000_000)
        row = self.holding(stock)
        self.assertEqual((row["quantity_micro"], row["value_minor"], row["unrealized_minor"]), (20_000_000, 2100000, 100000))
        self.assertEqual(self.settings()["trades"][0]["cash_try_minor"], 0)

    def test_y09_cash_currency_is_stale_only_by_its_rate(self) -> None:
        dollar = self.asset("Kasadaki dolar", asset_type="doviz", currency="USD")
        today = date.today().isoformat()
        self.trade(dollar, "buy", "2026-01-05", quantity_micro=1000_000_000, price_minor=100, fx_rate_micro=40_000_000)
        self.assertEqual((self.holding(dollar)["stale_price"], self.holding(dollar)["stale_fx"]), (False, True))
        self.json_request("POST", "/api/fx", {"currency": "USD", "rate_date": today, "rate_micro": 42_000_000})
        self.assertFalse(self.holding(dollar)["stale"])

    def test_y10_y11_y12_price_round(self) -> None:
        import urllib.error
        first = self.asset("A fonu", price_source="tefas", price_code="AAA")
        self.asset("B fonu", price_source="tefas", price_code="BBB")
        day = source_now().date().isoformat()

        def deleting(code: str, currency: str) -> tuple[str, int]:
            if code == "BBB":  # alım sürerken başka biri A'yı siler
                self.json_request("DELETE", f"/api/assets/{first}")
            return day, 10**10

        with mock.patch.dict(market.PRICE_READERS, {"tefas": deleting}):
            result = market.fetch_prices(False)
        self.assertEqual([row["name"] for row in result["updated"]], ["B fonu"])
        self.asset("C fonu", price_source="tefas", price_code="CCC")
        self.asset("D fonu", price_source="tefas", price_code="DDD")
        calls = []

        def busy(code: str, currency: str) -> tuple[str, int]:
            calls.append(code)
            raise urllib.error.HTTPError("https://ornek", 429, "", {}, None)

        with mock.patch.dict(market.PRICE_READERS, {"tefas": busy}):
            failed = market.fetch_prices(False)["failed"]
        self.assertEqual((len(calls), len(failed)), (2, 3))
        self.assertIn("çok sık istek", failed[1]["error"])

    def test_y13_only_the_new_asset_is_asked(self) -> None:
        self.asset("A fonu", price_source="tefas", price_code="AAA")
        new = self.asset("B fonu", price_source="tefas", price_code="BBB")
        asked = []
        reader = lambda code, currency: (asked.append(code), (source_now().date().isoformat(), 10**10))[1]
        with mock.patch.dict(market.PRICE_READERS, {"tefas": reader}):
            self.assertEqual(self.json_request("POST", f"/api/prices/fetch?auto=1&asset={new}")[0], 200)
        self.assertEqual(asked, ["BBB"])


if __name__ == "__main__":
    unittest.main()
