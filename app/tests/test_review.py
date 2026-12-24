"""25 Aralık 2026 incelemesinde bulunan hataların testleri (docs/analiz). Her test bulgunun kodunu taşır."""

from __future__ import annotations

import unittest
from datetime import date
from unittest import mock

import test_server
from test_server import clock, db, fields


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


if __name__ == "__main__":
    unittest.main()
