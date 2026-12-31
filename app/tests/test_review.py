"""Bütçe hesapları, kullanıcı yetkileri ve kayıt tutarlılığı."""

from __future__ import annotations

import http.client
import json
import sqlite3
import time
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest import mock

import test_server
from test_server import access, clock, config, db, market, source_now

import balances
import records
import recovery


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


class SimulationTests(ReviewCase):
    """İki yıllık kullanım denemelerinde bulunanlar."""

    def box(self) -> int:
        category = next(c for c in self.settings()["categories"] if c["behavior"] == "investment_allocation")
        return self.add("accounts", {"name": "Yatırım hesabı", "kind": "yatirim", "saving_category_id": category["id"], "track_balance": True,
                                     "opening_balance_minor": 10000000, "opening_date": "2026-01-01"})["id"]

    def test_goal_on_an_investment_account_counts_its_assets(self) -> None:
        account = self.box()
        goal = self.add("goals", {"name": "Ev", "target_minor": 50000000, "account_id": account})["id"]
        asset = self.add("assets", {"name": "Fon A", "asset_type": "fon", "currency": "TRY", "account_id": account})["id"]
        self.add("trades", {"asset_id": asset, "trade_type": "buy", "trade_date": "2026-02-01", "quantity_micro": 100000000, "price_minor": 50000})
        saved = lambda: next(g for g in self.settings()["goals"] if g["id"] == goal)["saved_minor"]
        self.assertEqual(saved(), 10000000)
        self.add("prices", {"asset_id": asset, "price_date": "2026-03-01", "price_minor": 60000}, 200)
        self.assertEqual(saved(), 11000000)

    def test_monthly_flow_rows_add_up_when_rent_is_paid_from_the_box(self) -> None:
        account = self.box()
        self.add("transactions", {**self.valid_transaction(transaction_date="2026-02-05", amount_minor=300000), "account_id": account})
        with mock.patch.object(clock, "today", return_value=date(2026, 12, 20)):  # liste son 24 ayı gösterir
            flow = {row["month"]: row for row in self.settings()["investment_flow"]}
        self.assertEqual((flow["2026-02"]["other_minor"], flow["2026-02"]["waiting_minor"]), (-300000, 9700000))

    def test_sale_messages_tell_what_is_held(self) -> None:
        asset = self.add("assets", {"name": "Altın", "asset_type": "altin", "currency": "TRY"})["id"]
        trade = {"asset_id": asset, "trade_date": "2026-02-01", "quantity_micro": 2500000, "price_minor": 100000}
        bought = self.add("trades", {**trade, "trade_type": "buy"})["id"]
        self.assertIn("(2,5)", self.add("trades", {**trade, "trade_type": "sell", "quantity_micro": 3000000}, 400)["error"])
        self.add("trades", {**trade, "trade_type": "sell"})
        status, result = self.json_request("DELETE", f"/api/trades/{bought}")
        self.assertEqual(status, 400)
        self.assertIn("önce o satışı", result["error"])

    def test_leaving_member_does_not_change_past_limits(self) -> None:
        self.add("transactions", {**self.valid_transaction(transaction_date="2026-01-05", amount_minor=9000000, transaction_type="income"),
                                  "category": "Düzenli gelir"})
        self.add("transactions", self.valid_transaction(transaction_date="2025-05-05"))
        before = self.settings()["limits"]
        self.assertTrue(before["2026-01"])
        self.assertIn("2025-05", before)  # plana eklenmemiş ama kaydı olan yıl
        member = self.named("members", "Mert")
        self.change(f"members/{member['id']}", {"active": False})
        after = self.settings()["limits"]
        self.assertEqual(after["2026-01"], before["2026-01"])

    def test_pin_reset_ends_the_waiting_time(self) -> None:
        access.SESSIONS._failures[("1.2.3.4", 2)] = (5, 1e12)
        access.SESSIONS._failures[("1.2.3.4", 1)] = (5, 1e12)
        access.SESSIONS.forgive(2)
        self.assertEqual(list(access.SESSIONS._failures), [("1.2.3.4", 1)])
        access.SESSIONS._failures.clear()

    def test_installments_without_refund_are_not_called_refunded(self) -> None:
        card = self.add("accounts", {"name": "Deneme kartı", "kind": "kredi_karti"})["id"]
        self.add("transactions", {**self.valid_transaction(transaction_date="2026-03-01", amount_minor=1000000), "account_id": card, "installments": 3})
        top = self.json_request("GET", "/api/reports/2026")[1]["top_expenses"][0]
        self.assertEqual((top["net_minor"], top["refund_minor"]), (1000000, 0))


class MoneyReviewTests(ReviewCase):
    def rule(self, **overrides: object) -> dict:
        return self.add("recurring", {"title": "Kira", "transaction_type": "expense", "amount_minor": 2000000, "member_name": "Elif",
                                      "account_name": "Banka hesabı", "category": "Kira ve Aidat", "frequency": "monthly",
                                      "next_date": "2026-12-31", **overrides})

    def test_p01_second_save_of_the_same_due_date_is_refused(self) -> None:
        rule = self.rule()["id"]
        snapshot = next(r for r in self.settings()["recurring"] if r["id"] == rule)
        body = {"occurrence": snapshot["next_date"], "version": snapshot["version"]}
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", body)[0], 201)
        for action in ("post", "skip"):
            self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/{action}", body)[0], 409)
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), 1)

    def test_stale_recurring_snapshot_cannot_debit_edited_account_or_skip(self) -> None:
        banks = [self.add("accounts", {"name": name, "kind": "banka", "track_balance": True,
                                       "opening_date": "2026-12-01", "opening_balance_minor": 5000})["id"]
                 for name in ("Version test bank one", "Version test bank two")]
        rule = self.rule(title="Recurring version", account_id=banks[0], amount_minor=1000)["id"]
        def snapshot():
            return next(r for r in self.settings()["recurring"] if r["id"] == rule)
        def balances():
            return {a["id"]: a["balance_minor"] for a in self.settings()["accounts"] if a["id"] in banks}
        first = snapshot()
        self.change(f"recurring/{rule}", {"account_id": banks[1], "amount_minor": 1500})
        current = snapshot()
        self.assertEqual(current["next_date"], first["next_date"])
        self.assertNotEqual(current["version"], first["version"])
        before_balances, before_rows = balances(), self.json_request("GET", "/api/transactions")[1]
        stale = {"occurrence": first["next_date"], "version": first["version"], "amount_minor": 1000}
        # Old cached clients lacking a version, even with valid date/amount, must refresh.
        for body in (stale, {k:v for k,v in stale.items() if k != "version"},
                     {"amount_minor": 1000}, {"transaction_date": current["next_date"]},
                     {"occurrence": current["next_date"], "version": True},
                     {"occurrence": current["next_date"], "version": str(current["version"])}):
            for action in ("post", "skip"):
                status, result = self.json_request("POST", f"/api/recurring/{rule}/{action}", body)
                self.assertEqual(status, 409, result)
                self.assertIn("yenile", result["error"].lower())
                self.assertEqual(snapshot(), current)
                self.assertEqual(balances(), before_balances)
                self.assertEqual(self.json_request("GET", "/api/transactions")[1], before_rows)
        # Fresh explicit snapshot can override the amount/date intentionally.
        fresh = {"occurrence": current["next_date"], "version": current["version"], "amount_minor": 1700,
                 "transaction_date": current["next_date"]}
        status, result = self.json_request("POST", f"/api/recurring/{rule}/post", fresh)
        self.assertEqual(status, 201, result)
        row = next(t for t in self.json_request("GET", "/api/transactions")[1] if t["id"] == result["transaction_id"])
        self.assertEqual((row["account_id"], row["amount_minor"]), (banks[1], 1700))
        self.assertEqual(balances(), {banks[0]: before_balances[banks[0]], banks[1]: before_balances[banks[1]] - 1700})
        # Retry of the already processed snapshot cannot post or skip the next period.
        for action in ("post", "skip"):
            self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/{action}", fresh)[0], 409)
        after_post = snapshot()
        status, skipped = self.json_request("POST", f"/api/recurring/{rule}/skip",
                                             {"occurrence": after_post["next_date"], "version": after_post["version"]})
        self.assertEqual(status, 200, skipped)
        self.assertNotEqual(snapshot()["next_date"], after_post["next_date"])
        self.assertEqual(len(self.json_request("GET", "/api/transactions")[1]), len(before_rows) + 1)

    def test_p04_refund_of_same_numbered_expense_does_not_lock_rule(self) -> None:
        first = self.add("transactions", self.valid_transaction(transaction_date="2026-12-01"))["id"]
        self.add("transactions", self.valid_transaction(transaction_type="refund", refund_of=first, amount_minor=100, transaction_date="2026-12-02"))
        rule = self.rule()["id"]
        self.assertEqual(rule, first)
        self.change(f"recurring/{rule}", {"amount_minor": 2100000})
        snapshot = next(r for r in self.settings()["recurring"] if r["id"] == rule)
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", {"occurrence": snapshot["next_date"], "version": snapshot["version"]})[0], 201)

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


class DataReviewTests(ReviewCase):
    def backups(self) -> list[str]:
        return [path.name for path in db.backup_files()]

    def test_v01_second_save_does_not_erase_the_first(self) -> None:
        item = self.add("transactions", self.valid_transaction(amount_minor=10000))["id"]
        opened = self.json_request("GET", "/api/transactions")[1][0]["version"]
        body = self.valid_transaction(amount_minor=99900)
        self.change(f"transactions/{item}", {**body, "version": opened})
        self.assertIn("siz açtıktan sonra", self.change(f"transactions/{item}", {**body, "title": "Başka", "version": opened}, 409)["error"])
        self.assertEqual(self.json_request("GET", "/api/transactions")[1][0]["amount_minor"], 99900)
        member = self.named("members", "Elif")
        self.assertEqual(self.change(f"members/{member['id']}", {"name": "Elif", "version": member["version"]})["version"], member["version"] + 1)
        self.change(f"members/{member['id']}", {"name": "Elif", "version": member["version"]}, 409)

    def test_v02_v03_failed_backup_leaves_no_file_and_does_not_stop_the_app(self) -> None:
        with mock.patch.object(db, "healthy", side_effect=sqlite3.OperationalError("disk full")):
            db.daily_backup()
        self.assertEqual((self.backups(), list(db.backup_dir().iterdir())), ([], []))
        self.assertIn("alınamadı", self.settings()["backup_problem"])
        (db.backup_dir() / f"aile-butcesi-{date.today():%Y%m%d}-000000-gunluk.sqlite3").touch()  # eski sürümden kalan boş dosya
        db.daily_backup()
        self.assertEqual(len(self.backups()), 1)
        self.assertIsNone(self.settings()["backup_problem"])

    def test_v04_newer_database_is_not_opened(self) -> None:
        with db.database() as connection:
            connection.execute("PRAGMA user_version = 99")
        with self.assertRaisesRegex(access.ApiError, "daha yeni"):
            db.initialize_database()

    def test_v06_damaged_database_does_not_replace_good_backups(self) -> None:
        with mock.patch.object(db, "healthy", return_value=False):
            db.daily_backup()
            self.assertEqual(self.backups(), [])
            self.assertIn("bozulma", db.backup_problem)
            self.assertTrue(db.create_backup("geri-yukleme-oncesi", damaged_ok=True).exists())
        db.backup_problem = None

    def test_v07_lost_or_broken_file_offers_backups(self) -> None:
        db.create_backup("elle")
        name = self.backups()[0]
        recovery.restart = lambda: recovery.open_records(db.initialize_database)
        for content in (None, b"", b"bozuk" * 1000, None):
            for attempt in range(40):  # Windows: önceki isteğin iş parçacığı dosyayı az sonra bırakır
                try:
                    config.DATABASE_PATH.unlink() if content is None else config.DATABASE_PATH.write_bytes(content)
                    break
                except PermissionError:
                    time.sleep(0.05)
            with mock.patch("sys.stderr"):
                recovery.restart()
            status, page = self.request("GET", "/")
            self.assertEqual((status, name in page.decode()), (200, True))
            self.assertEqual(self.request("GET", "/api/session")[0], 503)
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request("POST", "/yedekten-don", f"yedek={name}", {"Content-Type": "application/x-www-form-urlencoded"})
            self.assertEqual(connection.getresponse().status, 303)
            connection.close()
            self.assertEqual(len(self.settings()["members"]), 2)
        self.assertTrue(any(path.name.startswith("acilamayan-") for path in config.DATA_DIR.iterdir()))
        self.assertEqual(self.request("POST", "/yedekten-don")[0], 404)

    def test_v08_v09_incomplete_file_and_impossible_date_are_refused(self) -> None:
        self.add("goals", {"name": "Tatil", "target_minor": 1000, "target_date": "2027-02-28"})
        data = json.loads(self.request("GET", "/api/export")[1])
        missing = {**data, "tables": {key: rows for key, rows in data["tables"].items() if key != "goals"}}
        self.assertIn("goals", self.json_request("POST", "/api/restore", missing)[1]["error"])
        data["tables"]["goals"][0]["target_date"] = "2027-02-31"
        self.assertEqual(self.json_request("POST", "/api/restore", data)[0], 400)
        data["tables"]["goals"] = []
        result = self.json_request("POST", "/api/restore?dry_run=1", data)[1]
        self.assertEqual((result["counts"]["goals"], result["current"]["goals"]), (0, 1))

    def test_v10_nothing_is_written_between_backup_and_restore(self) -> None:
        data = json.loads(self.request("GET", "/api/export")[1])
        original = db.create_backup
        blocked = []

        def checking(*args: object, **options: object):
            blocked.append(db._closed)
            return original(*args, **options)

        with mock.patch("backup.create_backup", checking):
            self.assertEqual(self.json_request("POST", "/api/restore", data)[0], 200)
        self.assertEqual((blocked, db._closed), ([True], False))

    def test_v12_new_backup_survives_a_wrong_clock(self) -> None:
        db.create_backup("elle")
        folder = db.backup_dir()
        for index in range(10):
            (folder / f"aile-butcesi-2090010{index}-000000-geri-yukleme-oncesi.sqlite3").write_bytes(b"x")
        self.assertTrue(db.create_backup("geri-yukleme-oncesi").exists())
        self.assertEqual(len(self.backups()), 11)

    def test_g06_hidden_rule_in_a_backup_is_refused(self) -> None:
        path = db.create_backup("elle")
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("CREATE TRIGGER gizli AFTER INSERT ON transactions BEGIN UPDATE transactions SET amount_minor = 2 * amount_minor; END")
            connection.commit()
        status, body = self.json_request("POST", f"/api/backups/{path.name}/restore")
        self.assertEqual((status, "gizli kural" in body["error"]), (400, True))


class AccessReviewTests(unittest.TestCase):
    """Elif (1) ve Mert (2) girişli; Mert aile ayarlarını değiştiremez."""
    setUp = test_server.PrivacyTests.setUp
    tearDown = test_server.PrivacyTests.tearDown
    call = test_server.PrivacyTests.call
    login = test_server.PrivacyTests.login

    def test_g01_reset_admin_needs_the_code(self) -> None:
        with db.database() as connection:
            connection.execute("UPDATE members SET role_id = (SELECT id FROM roles WHERE is_admin = 1) WHERE id = 1")
            codes = access.clear_admin_secrets(connection)
        send = lambda code: self.call("POST", "/api/session", {"member_id": 1, "new_pin": "yeni-sifre", "code": code})[0]
        self.assertEqual((send(None), send("000000x"), send(dict(codes)["Elif"])), (401, 401, 200))

    def test_g02_downloaded_backup_has_no_login(self) -> None:
        import backup
        self.assertEqual(self.call("PUT", "/api/me", {"pin": "2468"}, self.elif_cookie)[0], 200)
        path = db.create_backup("elle")
        with closing(sqlite3.connect(path)) as connection:
            stored = connection.execute("SELECT pin_hash FROM members WHERE pin_hash IS NOT NULL").fetchone()[0]
        self.assertIn(stored.encode(), path.read_bytes())
        self.assertNotIn(b"pbkdf2", backup.without_logins(path))

    def test_g04_restricted_member_cannot_open_a_kasa(self) -> None:
        with db.database() as connection:
            connection.execute("UPDATE members SET role_id = (SELECT id FROM roles WHERE manage_settings = 0) WHERE id = 2")
        account = {"name": "Benim ortak", "kind": "ortak", "owner_member_id": 2}
        self.assertEqual(self.call("POST", "/api/accounts", account, self.mert_cookie)[0], 403)
        self.assertEqual(self.call("POST", "/api/accounts", {**account, "is_kasa": False}, self.mert_cookie)[0], 201)

    def test_g07_slow_hash_does_not_hold_the_write_lock(self) -> None:
        original = access._digest

        def checking(*args: object) -> bytes:
            with closing(sqlite3.connect(config.DATABASE_PATH, timeout=0)) as other:
                other.execute("BEGIN IMMEDIATE")
                other.rollback()
            return original(*args)

        self.assertEqual(self.call("PUT", "/api/me", {"pin": "2468"}, self.elif_cookie)[0], 200)
        with mock.patch.object(access, "_digest", checking), mock.patch.object(access, "has_admin", return_value=True):
            self.assertEqual(self.call("POST", "/api/join", {"name": "Ayşe", "pin": "1234"})[0], 201)
            self.assertEqual(self.call("POST", "/api/session", {"member_id": 1, "pin": "0000"})[0], 401)

    def test_g08_wrong_tries_block_only_that_device(self) -> None:
        store, right, wrong = access.SessionStore(), lambda: True, lambda: False
        self.addCleanup(setattr, access.client, "address", "")

        def attempt(device: str, check) -> int:
            access.client.address = device
            try:
                store.require(1, check, "yanlış")
            except access.ApiError as error:
                return error.status
            return 200

        self.assertEqual(attempt("ev", right), 200)
        self.assertEqual([attempt("saldırgan", wrong) for _ in range(6)], [401] * 5 + [429])
        self.assertEqual(attempt("ev", right), 200)
        self.assertEqual(attempt("yeni telefon", right), 200)
        for index in range(20):  # cihaz değiştirerek deneme
            attempt(f"cihaz {index}", wrong)
        self.assertEqual((attempt("başka", right), attempt("ev", right)), (429, 200))

    def test_g09_other_applications_cookies_do_not_hide_ours(self) -> None:
        self.assertEqual(self.call("GET", "/api/settings", cookie='tema=koyu mavi; json={"a": 1}; ' + self.elif_cookie)[0], 200)


class ScreenReviewTests(ReviewCase):
    def test_e15_same_name_with_different_turkish_case_is_refused(self) -> None:
        for path, body in (("/api/members", {"name": "Ömer"}), ("/api/accounts", {"name": "İş kartı"}),
                           ("/api/categories", {"name": "Çiçek", "group_name": "İstekler", "behavior": "expense"})):
            self.assertEqual(self.json_request("POST", path, body)[0], 201, path)
            twin = {**body, "name": body["name"].replace("Ö", "ö").replace("İ", "i").replace("Ç", "ç")}
            self.assertEqual(self.json_request("POST", path, twin)[0], 409, path)
        # Kendi adının yazılışı düzeltilebilir.
        with db.database() as connection:
            member = connection.execute("SELECT id FROM members WHERE name = 'Ömer'").fetchone()[0]
        self.assertEqual(self.json_request("PUT", f"/api/members/{member}", {"name": "ömer"})[0], 200)


class RobustnessTests(ReviewCase):
    def test_too_large_amount_is_explained_without_kurus(self) -> None:
        huge = 10**15
        for path, body, field in (("members", {"name": "Zengin", "monthly_income_minor": huge}, "Aylık gelir"),
                                  ("accounts", {"name": "Kart", "kind": "kredi_karti", "track_balance": True, "opening_balance_minor": -huge,
                                                "opening_date": "2026-01-01"}, "Açılış bakiyesi"),
                                  ("goals", {"name": "Ev", "target_minor": huge}, "Hedef tutar")):
            with self.subTest(path=path):
                self.assertEqual(self.add(path, body, 400)["error"], f"{field} izin verilen üst sınırı aşıyor")

    def raw(self, method: str, path: str, body: bytes = b"", **headers: str) -> tuple[int, dict, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request(method, path, body or None, {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def test_k02_later_installment_cannot_enter_a_closed_year(self) -> None:
        card = self.add("accounts", {"name": "Kart", "kind": "kredi_karti"})
        with db.database() as connection:
            connection.execute("INSERT INTO year_closings (year, income_minor, allocated_minor, spent_minor, leftover_minor, transfer_minor)"
                               " VALUES (2027, 0, 0, 0, 0, 0)")
        body = {**self.valid_transaction(), "account_id": card["id"], "amount_minor": 30000, "transaction_date": "2026-12-10", "installments": 3}
        body.pop("account_name", None)
        self.assertEqual(self.json_request("POST", "/api/transactions", body)[0], 409)
        self.assertEqual(self.json_request("GET", "/api/transactions")[1], [])

    def test_k02_payment_on_statement_day_belongs_to_the_closed_statement(self) -> None:
        with db.database() as connection:
            card = connection.execute("INSERT INTO accounts (name, kind, statement_day, track_balance) VALUES ('Kart', 'kredi_karti', 10, 0)").lastrowid
            bank = connection.execute("SELECT id FROM accounts WHERE kind = 'banka'").fetchone()[0]
            member = connection.execute("SELECT id FROM members").fetchone()[0]
            add = ("INSERT INTO transactions (title, transaction_date, amount_minor, transaction_type, member_name, member_id, account_name,"
                   " account_id, target_account_id, category) VALUES ('x', ?, ?, ?, '', ?, '', ?, ?, '')")
            connection.execute(add, ("2026-05-05", 1000, "expense", member, card, None))
            connection.execute(add, ("2026-05-10", 400, "transfer", member, bank, card))
            row = dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (card,)).fetchone())
            self.assertEqual(balances.card_summary(connection, row, date(2026, 5, 20))["paid_minor"], 0)
            connection.execute(add, ("2026-05-11", 300, "transfer", member, bank, card))
            self.assertEqual(balances.card_summary(connection, row, date(2026, 5, 20))["paid_minor"], 300)

    def test_k02_hidden_spending_is_split_by_month(self) -> None:
        viewer = mock.Mock(sees_budget=True)
        viewer.sees_movement.return_value = False
        viewer.hidden_accounts.return_value = {}
        row = {"transaction_type": "expense", "member_id": 1, "category_id": 2, "category": "Mutfak", "member_name": "Mert", "account_id": 1, "target_account_id": None}
        rows = [{**row, "transaction_date": day, "amount_minor": amount} for day, amount in (("2026-01-05", 100), ("2026-01-20", 50), ("2026-02-01", 7))]
        _, totals, _ = access.hidden_totals(viewer, rows)
        self.assertEqual({t["transaction_date"]: t["amount_minor"] for t in totals}, {"2026-01-01": 150, "2026-02-01": 7})

    def test_k02_restore_signs_everyone_out(self) -> None:
        data = self.request("GET", "/api/export")[1]
        with mock.patch.object(access.SESSIONS, "clear") as clear:
            self.assertEqual(self.json_request("POST", "/api/restore", json.loads(data))[0], 200)
        clear.assert_called_once()

    def test_k03_running_kasa_balance_equals_full_sum(self) -> None:
        import seed_demo_data
        config.DATABASE_PATH = config.DATA_DIR / "aile.sqlite3"
        seed_demo_data.seed_family_demo()
        today = clock.today().isoformat()
        with db.database() as connection:
            kasa = [dict(row) for row in connection.execute("SELECT * FROM accounts WHERE is_kasa = 1 AND track_balance = 1")]
            checked = 0
            for entry in balances.kasa_summary(connection, today):
                if "balance_minor" not in entry or entry["balance_minor"] is None:
                    continue
                year, month = map(int, entry["month"].split("-"))
                end = min(balances.day_of_month(year, month, 31).isoformat(), today)
                self.assertEqual(entry["balance_minor"], sum(balances.account_balance(connection, a, end) for a in kasa if (a["opening_date"] or "") <= end))
                checked += 1
            self.assertGreater(checked, 12)

    def test_k04_files_and_lists_are_compressed_and_not_sent_twice(self) -> None:
        status, headers, body = self.raw("GET", "/tabler/tabler.min.css" if (config.WEB_ROOT / "tabler").is_dir() else "/styles.css", Accept_Encoding="gzip")
        self.assertEqual((status, headers["Content-Encoding"]), (200, "gzip"))
        self.assertEqual(self.raw("GET", "/styles.css")[2], (config.WEB_ROOT / "styles.css").read_bytes())
        tag = self.raw("GET", "/styles.css")[1]["ETag"]
        self.assertEqual(self.raw("GET", "/styles.css", If_None_Match=tag)[0::2], (304, b""))
        tag = self.raw("GET", "/api/transactions")[1]["ETag"]
        self.assertEqual(self.raw("GET", "/api/transactions", If_None_Match=tag)[0], 304)
        self.assertEqual(self.json_request("POST", "/api/transactions", self.valid_transaction())[0], 201)
        self.assertEqual(self.raw("GET", "/api/transactions", If_None_Match=tag)[0], 200)

    def test_k05_broken_requests_get_a_plain_answer(self) -> None:
        for body in (b'{"name": ' + b"9" * 5000 + b"}", b"[" * 16000, b'{"name": "\\ud800"}', b"{"):
            self.assertEqual(self.raw("POST", "/api/members", body)[0], 400, body[:20])
        self.assertEqual(self.raw("POST", "/api/members", b"{}", Content_Length="iki")[0], 400)
        for name in ("a\x00b", "\u200b", "\u3164", "\u200d \u200b"):
            self.assertEqual(self.json_request("POST", "/api/members", {"name": name})[0], 400, ascii(name))
        self.add("members", {"name": " Ada\n Naz "})
        self.assertTrue(self.named("members", "Ada Naz"))


class FiveMemberSimulationTests(ReviewCase):
    """İki yıllık aile bütçesi senaryoları."""

    def today(self, *day: int):
        return mock.patch.object(clock, "today", return_value=date(*day))

    def rule(self, **changes: object) -> dict:
        body = self.valid_transaction(title="Kira", amount_minor=2400000, transaction_date="2026-01-01")
        body.pop("transaction_date")
        return {**body, "frequency": "monthly", "next_date": "2026-02-01", **changes}

    def test_s02_leaving_with_the_button_ends_the_income_too(self) -> None:
        member = self.add("members", {"name": "Can", "monthly_income_minor": 3880000})["id"]
        self.add("transactions", {**self.valid_transaction(), "member_id": member, "member_name": "Can"})
        self.assertEqual(self.json_request("DELETE", f"/api/members/{member}")[1].get("deactivated"), True)
        rows = [row for row in self.settings()["member_incomes"] if row["member_id"] == member]
        self.assertEqual(rows[-1]["monthly_income_minor"], 0)

    def test_s03_rule_on_a_closed_account_waits_for_a_new_account(self) -> None:
        old = self.add("accounts", {"name": "Eski kasa", "kind": "ortak"})["id"]
        new = self.add("accounts", {"name": "Yeni kasa", "kind": "ortak"})["id"]
        body = self.rule(account_id=old)
        body.pop("account_name")
        rule = self.add("recurring", body)["id"]
        self.change(f"accounts/{old}", {"active": False})
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", {})[0], 409)
        self.change(f"recurring/{rule}", {"account_id": new})
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", {})[0], 201)

    def test_s11_stale_edit_cannot_bring_a_posted_month_back(self) -> None:
        rule = self.add("recurring", self.rule())["id"]
        opened = next(row for row in self.settings()["recurring"] if row["id"] == rule)
        self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", {})[0], 201)
        self.change(f"recurring/{rule}", {"amount_minor": 2600000, "next_date": opened["next_date"], "version": opened["version"]}, 409)

    def test_s12_second_distribution_with_old_amounts_is_refused(self) -> None:
        category = next(c for c in self.settings()["categories"] if c["behavior"] == "investment_allocation")["id"]
        kasa = self.add("accounts", {"name": "Kasa", "kind": "ortak", "track_balance": True, "opening_date": "2026-01-01", "opening_balance_minor": 1_000_000})["id"]
        box = self.add("accounts", {"name": "Fon hesabı", "kind": "yatirim"})["id"]
        body = {"source_account_id": kasa, "date": "2026-01-10", "items": [{"category_id": category, "account_id": box, "amount_minor": 500000, "saved_minor": 0}]}
        self.add("kasa/distribute", body)
        self.add("kasa/distribute", body, 409)
        body["items"][0]["saved_minor"] = 500000
        self.add("kasa/distribute", body)

    def test_s27_unspent_money_goes_to_the_same_years_investment(self) -> None:
        self.add("transactions", self.valid_transaction(transaction_type="income", category="Düzenli gelir", amount_minor=100_000_000, transaction_date="2025-02-01"))
        categories = {c["id"]: c for c in self.settings()["categories"]}
        invest = next(c for c in categories.values() if c["behavior"] == "investment_allocation")
        kasa = self.add("accounts", {"name": "Kasa", "kind": "ortak", "track_balance": True,
                                     "opening_date": "2025-01-01", "opening_balance_minor": 100_000_000})["id"]
        box = self.add("accounts", {"name": "Fon hesabı", "kind": "yatirim", "saving_category_id": invest["id"]})["id"]
        move = {**self.valid_transaction(transaction_type="transfer", amount_minor=1_000_000, transaction_date="2025-06-01"), "target_account_id": box}
        move.pop("category")
        self.add("transactions", move)
        summary = self.json_request("GET", "/api/years/2025/close")[1]
        row = next(r for r in summary["remaining"] if r["category_id"] == invest["id"])
        self.assertEqual((row["plan_minor"], row["saved_minor"]), (invest["rate_bp"] * 10_000, 1_000_000))
        self.assertEqual(row["amount_minor"], row["plan_minor"] - 1_000_000 + summary["leftover_minor"])
        body = {"source_account_id": kasa, "items": [{"category_id": invest["id"], "account_id": box, "amount_minor": row["amount_minor"]}]}
        # Hatalı hesapta yıl da kapanmaz, para da aktarılmaz.
        self.assertEqual(self.json_request("POST", "/api/years/2025/close", {**body, "source_account_id": box})[0], 400)
        self.assertFalse(self.json_request("GET", "/api/years/2025/close")[1]["closed"])
        status, closed = self.json_request("POST", "/api/years/2025/close", body)
        self.assertEqual((status, closed["closed"], closed["moved_minor"]), (200, True, row["amount_minor"]))
        last = next(t for t in self.json_request("GET", "/api/transactions")[1] if t["amount_minor"] == row["amount_minor"])
        self.assertEqual((last["transaction_date"], last["transaction_type"], last["target_account_id"]), ("2025-12-31", "transfer", box))
        # Yeniden açılan yılda aktarılan para ayrılmış sayılır, ikinci kez istenmez.
        reopened = self.json_request("DELETE", "/api/years/2025/close")[1]
        self.assertEqual(next(r for r in reopened["remaining"] if r["category_id"] == invest["id"])["amount_minor"], 0)

    def test_deleted_transaction_can_be_taken_back(self) -> None:
        rows = lambda: sorted(self.json_request("GET", "/api/transactions")[1], key=lambda row: row["id"])
        bare = lambda: [{k: v for k, v in row.items() if k != "version"} for row in rows()]
        spend = self.add("transactions", self.valid_transaction(amount_minor=50_000))["id"]
        refund = self.add("transactions", self.valid_transaction(transaction_type="refund", refund_of=spend, amount_minor=20_000))["id"]
        self.add("accounts", {"name": "Kart", "kind": "kredi_karti", "statement_day": 10})
        plan = self.add("transactions", self.valid_transaction(amount_minor=90_000, installments=3, account_name="Kart"))["ids"][0]
        before = bare()
        for item in (spend, refund, plan):
            token = self.json_request("DELETE", f"/api/transactions/{item}")[1]["undo"]
            self.assertLess(len(rows()), len(before))
            self.assertEqual(self.json_request("POST", "/api/transactions/undo", {"undo": token})[0], 200)
            self.assertEqual(bare(), before)
            self.assertEqual(self.json_request("POST", "/api/transactions/undo", {"undo": token})[0], 410)
        # Harcaması bu arada küçülen iade bağımsız döner; toplam iade harcamayı aşmaz.
        token = self.json_request("DELETE", f"/api/transactions/{refund}")[1]["undo"]
        self.change(f"transactions/{spend}", self.valid_transaction(amount_minor=10_000))
        self.assertEqual(self.json_request("POST", "/api/transactions/undo", {"undo": token})[0], 200)
        self.assertIsNone(next(row for row in rows() if row["id"] == refund)["refund_of"])
        old = self.add("transactions", self.valid_transaction(transaction_date="2025-05-01"))["id"]
        token = self.json_request("DELETE", f"/api/transactions/{old}")[1]["undo"]
        self.assertEqual(self.json_request("POST", "/api/years/2025/close")[0], 200)
        self.assertEqual(self.json_request("POST", "/api/transactions/undo", {"undo": token})[0], 409)  # yıl kapandı
        for bad in (None, 5, "yok"):
            self.assertEqual(self.json_request("POST", "/api/transactions/undo", {"undo": bad})[0], 410)

    def test_s36_expected_contribution_keeps_its_history(self) -> None:
        member = self.settings()["members"][0]["id"]
        history = lambda: [(row["effective_month"], row["amount_minor"]) for row in self.settings()["kasa_expectations"]]
        with self.today(2026, 3, 10):
            self.change(f"members/{member}", {"kasa_expected_minor": 100_000})
        with self.today(2026, 8, 10):
            self.change(f"members/{member}", {"kasa_expected_minor": 150_000})
            self.change(f"members/{member}", {"name": "Başka ad"})
        with self.today(2026, 9, 1):
            self.change(f"members/{member}", {"kasa_expected_minor": None})
        self.assertEqual(history(), [("2026-03", 100_000), ("2026-08", 150_000), ("2026-09", 0)])

    def test_s38_reached_goal_can_be_finished(self) -> None:
        box = self.add("accounts", {"name": "Tatil hesabı", "kind": "birikim", "track_balance": True, "opening_balance_minor": 0, "opening_date": "2026-01-01"})["id"]
        goal = self.add("goals", {"name": "Tatil", "target_minor": 100_000, "account_id": box})["id"]
        self.change(f"goals/{goal}", {"completed": True})
        row = self.named("goals", "Tatil")
        self.assertEqual((row["active"], row["completed_date"]), (0, clock.today().isoformat()))
        self.add("goals", {"name": "Yeni tatil", "target_minor": 100_000, "account_id": box})  # hesap serbest kaldı
        self.assertEqual(self.json_request("PUT", f"/api/goals/{goal}", {"active": True})[0], 400)
        self.change(f"goals/{goal}", {"active": True, "account_id": None})
        self.assertIsNone(self.named("goals", "Tatil")["completed_date"])

    def test_s08_fixed_limit_replaces_the_equal_share(self) -> None:
        people = [row["id"] for row in self.settings()["members"] if row["active"]]
        pocket = self.named("categories", "Harçlık")
        if pocket["is_family"]:
            self.change(f"categories/{pocket['id']}", {"is_family": False})
        for person in people:
            self.change(f"members/{person}", {"monthly_income_minor": 10_000_000, "income_from": "2026-01"})
        month, key, child = clock.today().strftime("%Y-%m"), str(pocket["id"]), str(people[0])
        before = self.settings()["limits"][month][key]
        self.change(f"members/{child}", {"limits": {key: 100_000}})
        after = self.settings()
        self.assertEqual(after["fixed_limits"][month][child], {key: 100_000})
        self.assertAlmostEqual(after["limits"][month][key], (before * len(people) - 100_000) / (len(people) - 1), delta=1)
        self.assertNotIn(child, after["fixed_limits"].get(f"{int(month[:4]) - 1}-12", {}))  # geçmiş aylar değişmez
        self.assertEqual(self.json_request("PUT", f"/api/members/{child}", {"limits": {str(self.named('categories', 'Mutfak')['id']): 1}})[0], 400)
        self.change(f"members/{child}", {"limits": {key: None}})
        self.assertEqual((self.settings()["fixed_limits"], self.settings()["limits"][month][key]), ({}, before))

    def card(self, **changes: object) -> int:
        return self.add("accounts", {"name": "Kart", "kind": "kredi_karti", "statement_day": 15, "payment_day": 5, "track_balance": True,
                                     "opening_balance_minor": -500000, "opening_date": "2026-01-10", **changes})["id"]

    def summary(self, card: int, *day: int) -> dict:
        with db.database() as connection:
            return balances.card_summary(connection, dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (card,)).fetchone()), date(*day))

    def test_s14_debt_of_a_retired_card_can_be_paid(self) -> None:
        card = self.card()
        self.change(f"accounts/{card}", {"active": False})
        pay = {**self.valid_transaction(transaction_type="transfer", amount_minor=500000), "target_account_id": card, "transaction_date": "2026-02-01"}
        pay.pop("category")
        self.add("transactions", pay)
        self.add("transactions", pay, 400)  # borç bitti

    def test_s15_opening_debt_is_the_statement_waiting_for_payment(self) -> None:
        card = self.card(opening_date="2025-12-25")
        first = self.summary(card, 2025, 12, 26)
        self.assertEqual((first["remaining_minor"], first["due_date"]), (500000, "2026-01-05"))
        # Son ödeme günü geçmişken eklenen kartın borcu, kesilmemiş dönemindir.
        self.assertEqual(self.summary(self.card(name="Öteki", opening_date="2026-01-10"), 2026, 1, 11)["remaining_minor"], 0)

    def test_s33_unpaid_old_statement_stays_overdue(self) -> None:
        card = self.card(opening_date="2025-12-01")
        self.assertEqual(self.summary(card, 2026, 1, 20)["overdue_minor"], 500000)
        pay = {**self.valid_transaction(transaction_type="transfer", amount_minor=500000), "target_account_id": card, "transaction_date": "2026-01-18"}
        pay.pop("category")
        self.add("transactions", pay)
        self.assertEqual(self.summary(card, 2026, 1, 20)["overdue_minor"], 0)

    def test_refund_after_the_cut_is_not_asked_again(self) -> None:
        card = self.card(opening_balance_minor=0, opening_date="2026-01-01")
        spend = {**self.valid_transaction(amount_minor=40000), "account_id": card, "transaction_date": "2026-01-10"}
        spend.pop("account_name", None)
        original = self.add("transactions", spend)["id"]
        self.assertEqual(self.summary(card, 2026, 1, 20)["remaining_minor"], 40000)
        self.add("transactions", {**spend, "transaction_type": "refund", "refund_of": original, "amount_minor": 30000, "transaction_date": "2026-01-18"})
        after = self.summary(card, 2026, 1, 20)
        self.assertEqual((after["statement_minor"], after["paid_minor"], after["remaining_minor"]), (40000, 30000, 10000))

    def test_s21_rules_follow_a_category_made_personal(self) -> None:
        kitchen = self.named("categories", "Mutfak")
        body = self.rule(category="Mutfak")
        rule = self.add("recurring", body)["id"]
        self.assertTrue(next(r for r in self.settings()["recurring"] if r["id"] == rule)["is_family"])
        self.change(f"categories/{kitchen['id']}", {"is_family": False})
        self.assertFalse(next(r for r in self.settings()["recurring"] if r["id"] == rule)["is_family"])

    def test_s22_family_goal_does_not_open_a_personal_balance(self) -> None:
        own = self.add("accounts", {"name": "Kişisel", "kind": "birikim", "owner_member_id": 1, "track_balance": True})["id"]
        self.add("goals", {"name": "Tatil", "target_minor": 100, "account_id": own}, 400)
        self.add("goals", {"name": "Tatil", "target_minor": 100, "account_id": own, "member_id": 1})

    def test_s35_income_cannot_change_a_closed_year(self) -> None:
        self.assertEqual(self.json_request("POST", "/api/years/2025/close")[0], 200)
        self.change("members/1", {"monthly_income_minor": 1, "income_from": "2025-03"}, 409)
        self.change("members/1", {"monthly_income_minor": 1, "income_from": "2026-01"})

    def test_s41_s42_prices_follow_what_is_held(self) -> None:
        asked = []
        reader = {"yahoo": lambda code, currency: asked.append(code) or ("2026-03-01", 10 ** 10)}
        trade = {"trade_date": "2026-02-01", "quantity_micro": 1000000, "price_minor": 100}
        ids = {}
        for code in ("ELDE", "SATILDI", "YENI"):
            ids[code] = self.add("assets", {"name": code, "asset_type": "hisse", "currency": "TRY", "price_source": "yahoo", "price_code": code})["id"]
        for code in ("ELDE", "SATILDI"):
            self.add("trades", {**trade, "asset_id": ids[code], "trade_type": "buy"})
        self.add("trades", {**trade, "asset_id": ids["SATILDI"], "trade_type": "sell", "price_minor": 0})  # borsadan çıktı
        self.change(f"assets/{ids['ELDE']}", {"active": False})
        with mock.patch.dict(market.PRICE_READERS, reader):
            market.fetch_prices(False)
        self.assertEqual(sorted(asked), ["ELDE", "YENI"])

    def test_s43_rent_is_one_line_in_top_expenses(self) -> None:
        rule = self.add("recurring", self.rule())["id"]
        for _ in range(3):
            self.assertEqual(self.json_request("POST", f"/api/recurring/{rule}/post", {})[0], 201)
        self.add("transactions", self.valid_transaction(title="Buzdolabı", amount_minor=3000000))
        top = self.json_request("GET", "/api/reports/2026")[1]["top_expenses"]
        self.assertEqual([(row["title"], row["net_minor"], row["times"]) for row in top], [("Kira", 7200000, 3), ("Buzdolabı", 3000000, 1)])

    def test_s54_clock_that_went_back_does_not_stop_prices(self) -> None:
        with mock.patch.dict(market.PRICE_STATE, {"last_attempt": time.time() + 1e7}), mock.patch.dict(market.PRICE_READERS, {"yahoo": lambda *_: ("2026-03-01", 10 ** 10)}):
            self.add("assets", {"name": "A", "asset_type": "hisse", "currency": "TRY", "price_source": "yahoo", "price_code": "A"})
            self.assertNotIn("skipped", market.fetch_prices(True))

    def test_s55_first_backup_of_each_month_is_kept(self) -> None:
        folder = db.backup_dir()
        folder.mkdir(parents=True, exist_ok=True)
        for month in ("202401", "202612"):
            for day in ("03", "04", "05"):
                (folder / f"aile-butcesi-{month}{day}-080000-gunluk.sqlite3").write_bytes(b"x")
        with mock.patch.dict(config.AUTO_BACKUP_KEEP, {"gunluk": 1}):
            db.prune_backups()
        self.assertEqual([p.name[13:21] for p in db.backup_files()], ["20261205", "20261203", "20240103"])


class FiveMemberAccessTests(unittest.TestCase):
    setUp = test_server.PrivacyTests.setUp
    tearDown = test_server.PrivacyTests.tearDown
    call = test_server.PrivacyTests.call
    login = test_server.PrivacyTests.login

    def test_s49_only_an_admin_opens_a_personal_category(self) -> None:
        self.call("POST", "/api/admin", {"name": "Elif", "password": "gizli123"}, self.elif_cookie)
        with db.database() as connection:
            connection.execute("UPDATE members SET role_id = 1 WHERE id = 2")
        path = f"/api/categories/{self.personal}"
        self.assertEqual(self.call("PUT", path, {"is_family": True}, self.mert_cookie)[0], 403)
        self.assertEqual(self.call("PUT", path, {"is_family": False, "name": "Bakım"}, self.mert_cookie)[0], 200)

    def test_s29_deactivated_member_signs_in_again(self) -> None:
        for active in (False, True):
            self.assertEqual(self.call("PUT", "/api/members/2", {"active": active}, self.elif_cookie)[0], 200)
        self.assertEqual(access.SESSIONS.member_for(self.mert_cookie.split("=")[1]), None)

    def test_s08_limited_member_sees_only_the_amount(self) -> None:
        with db.database() as connection:
            connection.execute("UPDATE members SET role_id = 3, monthly_income_minor = 777 WHERE id = 2")
            connection.execute("INSERT OR REPLACE INTO member_incomes VALUES (2, '2000-01', 777)")
            pocket = connection.execute("SELECT id FROM categories WHERE name = 'Kişisel Bakım'").fetchone()[0]
        self.assertEqual(self.call("PUT", "/api/members/2", {"limits": {str(pocket): 100_000}}, self.elif_cookie)[0], 200)
        body = self.call("GET", "/api/settings", None, self.mert_cookie)[1]
        self.assertEqual({row["rate_bp"] for row in body["categories"]}, {0})
        self.assertEqual([row["name"] for row in body["categories"] if row["is_family"] and row["behavior"] != "income"], [])
        self.assertEqual((body["member_incomes"], {row["monthly_income_minor"] for row in body["members"]}), ([], {0}))
        self.assertEqual((body["fixed_limits"], body["plan_rates"], body["year_rates"], body["scenarios"]), ({}, {}, {}, []))
        self.assertEqual(body["limits"][clock.today().strftime("%Y-%m")][str(pocket)], 100_000)
        self.assertEqual(self.call("PUT", "/api/members/2", {"limits": {str(pocket): 900_000}}, self.mert_cookie)[0], 403)

    def test_s50_login_code_expires(self) -> None:
        self.call("POST", "/api/admin", {"name": "Elif", "password": "gizli123"}, self.elif_cookie)
        with db.database() as connection:
            connection.execute("UPDATE members SET pin_hash = NULL WHERE id = 2")
            code = access.new_login_code(connection, 2)
        body = {"member_id": 2, "new_pin": "4321", "code": code}
        real = clock.today()
        with mock.patch.object(clock, "today", return_value=real + timedelta(days=8)):
            status, answer, _ = self.call("POST", "/api/session", body)
        self.assertEqual(status, 403, answer)
        self.assertIn("süresi doldu", answer["error"])
        self.assertEqual(self.call("POST", "/api/session", body)[0], 200)

    def test_settings_used_flags_and_shared_goal_portfolio(self) -> None:
        cookie = self.call("POST", "/api/admin", {"name": "Elif", "password": "gizli123"}, self.elif_cookie)[2]
        unused_role = self.call("POST", "/api/roles", {"name": "Geçici"}, cookie)[1]["id"]
        unused_goal = self.call("POST", "/api/goals", {"name": "Manuel", "target_minor": 100_000}, cookie)[1]["id"]
        inv_acc = self.call("POST", "/api/accounts", {
            "name": "Yatırım", "kind": "yatirim", "track_balance": True, "opening_balance_minor": 50_000, "opening_date": "2026-01-01",
        }, cookie)[1]["id"]
        bank_acc = self.call("POST", "/api/accounts", {
            "name": "Birikim", "kind": "birikim", "track_balance": True, "opening_balance_minor": 20_000, "opening_date": "2026-01-01",
        }, cookie)[1]["id"]
        asset = self.call("POST", "/api/assets", {
            "name": "Test Fon", "asset_type": "fon", "currency": "TRY", "account_id": inv_acc,
            "first_trade": {"trade_date": "2026-01-02", "quantity_micro": 1_000_000, "price_minor": 30_000},
        }, cookie)[1]["id"]
        g2 = self.call("POST", "/api/goals", {"name": "Nakit Hedef", "target_minor": 100_000, "account_id": bank_acc}, cookie)[1]["id"]
        with mock.patch.object(records, "portfolio", wraps=records.portfolio) as snapshot:
            self.assertEqual(self.call("GET", "/api/settings", None, cookie)[0], 200)
            snapshot.assert_not_called()
        g1 = self.call("POST", "/api/goals", {"name": "Yatırım Hedefi", "target_minor": 100_000, "account_id": inv_acc}, cookie)[1]["id"]
        old = self.call("POST", "/api/goals", {
            "name": "Eski hedef", "target_minor": 80_000, "account_id": inv_acc, "active": False,
        }, cookie)[1]["id"]
        with mock.patch.object(records, "portfolio", wraps=records.portfolio) as snapshot:
            body = self.call("GET", "/api/settings", None, cookie)[1]
            snapshot.assert_called_once()
        by_id = lambda key: {row["id"]: row for row in body[key]}
        self.assertFalse(by_id("roles")[unused_role]["used"])
        self.assertTrue(by_id("assets")[asset]["used"])
        self.assertFalse(by_id("goals")[unused_goal]["used"])
        self.assertTrue(by_id("accounts")[bank_acc]["used"])
        self.assertEqual(by_id("goals")[old]["saved_minor"], 50_000)
        self.assertEqual((by_id("goals")[g1]["saved_minor"], by_id("goals")[g2]["saved_minor"]), (50_000, 20_000))


if __name__ == "__main__":
    unittest.main()
