"""Hareketler, kart ekstresi ve net varlık aynı gün için uzlaşmalı."""

from datetime import date

from test_gaps import DirectCase, db

import balances
import currency_projection
import family
import networth
import undo
from access import ApiError
from writes import apply_write


class LedgerReconciliationTests(DirectCase):
    def setUp(self):
        super().setUp()
        with db.database() as c:
            self.member = self.add(c, "members", name="Ada")
            self.food = c.execute("SELECT id FROM categories WHERE behavior='expense' LIMIT 1").fetchone()[0]
            self.bank = self.add(c, "accounts", kind="banka", name="Vadesiz", owner_member_id=self.member, track_balance=True,
                                 opening_balance_minor=50_000, opening_date="2024-01-01")

    def expense(self, account):
        return dict(member_id=self.member, account_id=account, category_id=self.food,
                    title="Ev alışverişi", transaction_type="expense", amount_minor=10_001)

    def card(self, c):
        key = self.add(c, "accounts", kind="kredi_karti", name="Kart", track_balance=True,
                       opening_date="2024-01-01", statement_day=31, payment_day=10, credit_limit_minor=20_000)
        return dict(c.execute("SELECT * FROM accounts WHERE id=?", (key,)).fetchone())

    def test_leap_day_installments_reserve_limit_but_only_due_rows_reduce_net_worth(self):
        with db.database() as c:
            card = self.card(c)
            self.add(c, "transactions", **self.expense(card["id"]), transaction_date="2024-01-31", installments=3)
            # 100,01 TL = 33,35 + 33,33 + 33,33. Kesim gününün kendisi açık döneme aittir.
            for day, balance, statement in [
                ("2024-01-31", -3335, 0), ("2024-02-28", -3335, 3335),
                ("2024-02-29", -6668, 3335), ("2024-03-01", -6668, 6668),
                ("2024-03-31", -10001, 6668), ("2024-04-01", -10001, 10001),
            ]:
                with self.subTest(day=day):
                    summary = balances.card_summary(c, card, date.fromisoformat(day))
                    self.assertEqual(summary["statement_minor"], statement)
                    self.assertEqual(summary["available_minor"], 9999)
                    point = networth.net_worth(c, day)["all"][-1]
                    self.assertEqual((point["cards_minor"], point["total_minor"]), (balance, 50_000 + balance))

    def test_payment_moves_cash_without_changing_total_then_refund_cancels_remaining_debt(self):
        with db.database() as c:
            card = self.card(c)
            purchase = self.add(c, "transactions", **self.expense(card["id"]), transaction_date="2024-01-31")
            self.add(c, "transactions", title="Ödeme", transaction_type="transfer", account_id=self.bank,
                     target_account_id=card["id"], member_id=self.member, amount_minor=7000, transaction_date="2024-02-01")
            refund = dict(self.expense(card["id"]), transaction_type="refund", refund_of=purchase, amount_minor=3001)
            self.add(c, "transactions", **refund, transaction_date="2024-02-02")
            for day, cash, debt, total in [("2024-01-31", 50000, 10001, 39999),
                                          ("2024-02-01", 43000, 3001, 39999),
                                          ("2024-02-02", 43000, 0, 43000)]:
                with self.subTest(day=day):
                    point = networth.net_worth(c, day)["all"][-1]
                    self.assertEqual((point["cash_minor"], point["cards_minor"], point["total_minor"]),
                                     (cash, -debt, total))
                    summary = balances.card_summary(c, card, date.fromisoformat(day))
                    if day > "2024-01-31":
                        self.assertEqual(summary["remaining_minor"], debt)

    def test_undo_from_middle_installment_restores_refund_and_dismisses_stale_edit(self):
        with db.database() as c:
            card = self.card(c)
            purchase = dict(self.expense(card["id"]), transaction_date="2024-01-31", installments=3)
            _, group = apply_write(c, "POST", "transactions", None, purchase)
            first, middle, last = group["ids"]
            refund = dict(self.expense(card["id"]), transaction_type="refund", refund_of=first,
                          amount_minor=4000, transaction_date="2024-04-01")
            returned = self.add(c, "transactions", **refund)

            def rows():
                return {r["id"]: dict(r) for r in c.execute("SELECT * FROM transactions")}

            before = rows()
            _, deleted = apply_write(c, "DELETE", "transactions", middle, {"version": before[middle]["version"]})
            self.assertEqual(list(rows()), [returned])
            self.assertIsNone(rows()[returned]["refund_of"])
            self.assertEqual(undo.restore(c, None, deleted["undo"])["ids"], [first, middle, last])
            restored = rows()
            self.assertEqual(restored[returned]["refund_of"], first)
            for key in group["ids"]:
                self.assertEqual(restored[key]["version"], before[key]["version"] + 1)
            with self.assertRaises(ApiError) as stale:
                apply_write(c, "PUT", "transactions", last, dict(purchase, version=before[last]["version"]))
            self.assertEqual(stale.exception.status, 409)
            with self.assertRaises(ApiError) as repeated:
                undo.restore(c, None, deleted["undo"])
            self.assertEqual(repeated.exception.status, 410)
            self.assertEqual(rows(), restored)
            self.assertEqual(balances.account_balance(c, card, "2024-04-01"), -6001)

    def test_future_refund_does_not_free_up_limit_before_credit_date(self):
        with db.database() as c:
            card = self.card(c)
            purchase = self.add(c, "transactions", **self.expense(card["id"]), transaction_date="2024-01-31")
            refund = dict(self.expense(card["id"]), transaction_type="refund", refund_of=purchase, amount_minor=3001)
            self.add(c, "transactions", **refund, transaction_date="2024-02-02")
            for day, available in [("2024-02-01", 9999), ("2024-02-02", 13000)]:
                with self.subTest(day=day):
                    self.today = date.fromisoformat(day)
                    rows = family.load_settings(c)["accounts"]
                    summary = next(a["card"] for a in rows if a["id"] == card["id"])
                    self.assertEqual(summary["available_minor"], available)

    def test_fx_revaluation_keeps_original_transfer_and_month_end_rates(self):
        with db.database() as c:
            usd = self.add(c, "accounts", kind="banka", name="Dolar", owner_member_id=self.member,
                           track_balance=True, currency="USD", opening_date="2026-01-01")
            # Yalnız bu testin veritabanındaki örnek kurlar kullanılır.
            def quote(day, micro):
                c.execute("INSERT INTO fx_rates(currency,rate_date,rate_micro,source) VALUES ('USD',?,?,'elle')",
                          (day, micro))

            quote("2026-01-31", 32_000_000)
            key = self.add(c, "transactions", title="Döviz alımı", transaction_type="transfer",
                           transaction_date="2026-01-31", member_id=self.member, account_id=self.bank,
                           target_account_id=usd, amount_minor=32_000, source_native_minor=32_000,
                           target_native_minor=1000, transfer_rate_micro=31_250, transfer_rate_date="2026-01-31",
                           target_reporting_rate_micro=32_000_000, target_reporting_rate_date="2026-01-31")
            quote("2026-03-01", 35_000_500)
            quote("2026-04-01", 40_000_000)
            self.today = date(2026, 3, 15)
            # 180 TL + 10 USD. Martta 35000,5 kuruş üst kuruşa yuvarlanır.
            points = networth.net_worth(c, self.today.isoformat())["all"][-3:]
            self.assertEqual([(p["date"], p["total_minor"]) for p in points],
                             [("2026-01-31", 50000), ("2026-02-28", 50000), ("2026-03-15", 53001)])
            accounts = {a["id"]: a for a in family.load_settings(c)["accounts"]}
            self.assertEqual(accounts[self.bank]["balance_minor"], 18000)
            self.assertEqual((accounts[usd]["native_balance_minor"], accounts[usd]["balance_minor"]), (1000, 35001))
            row = c.execute("SELECT amount_minor, target_native_minor FROM transactions WHERE id=?", (key,)).fetchone()
            self.assertEqual(tuple(row), (32000, 1000))

    def test_edited_month_end_rule_skips_february_and_posts_march_only_once(self):
        with db.database() as c:
            rule = self.add(c, "recurring", **self.expense(self.bank), frequency="monthly",
                            next_date="2024-01-31", end_date="2024-03-31")

            def snapshot():
                row = c.execute("SELECT * FROM recurring WHERE id=?", (rule,)).fetchone()
                return {"occurrence": row["next_date"], "version": row["version"]}

            apply_write(c, "POST", "recurring/post", rule, snapshot())
            february = snapshot()
            self.assertEqual(february["occurrence"], "2024-02-29")
            apply_write(c, "PUT", "recurring", rule, {"amount_minor": 12003, "version": february["version"]})
            with self.assertRaises(ApiError) as stale:
                apply_write(c, "POST", "recurring/skip", rule, february)
            self.assertEqual(stale.exception.status, 409)
            self.assertEqual(snapshot()["occurrence"], "2024-02-29")
            apply_write(c, "POST", "recurring/skip", rule, snapshot())
            march = snapshot()
            self.assertEqual(march["occurrence"], "2024-03-31")
            _, result = apply_write(c, "POST", "recurring/post", rule, march)
            self.assertFalse(result["active"])
            with self.assertRaises(ApiError) as repeated:
                apply_write(c, "POST", "recurring/post", rule, march)
            self.assertEqual(repeated.exception.status, 409)
            rows = c.execute("SELECT transaction_date, amount_minor FROM transactions WHERE recurring_id=? "
                             "ORDER BY transaction_date", (rule,))
            self.assertEqual([tuple(row) for row in rows], [("2024-01-31", 10001), ("2024-03-31", 12003)])
            points = networth.net_worth(c, "2024-03-31")["all"]
            self.assertEqual([p["total_minor"] for p in points], [39999, 39999, 27996])

    def test_current_month_opening_balance_starts_on_the_opening_day(self):
        with db.database() as c:
            key = self.add(c, "accounts", kind="banka", name="Yeni hesap", track_balance=True,
                           opening_balance_minor=12_345, opening_date="2026-12-16")
            account = dict(c.execute("SELECT * FROM accounts WHERE id=?", (key,)).fetchone())
            for day, expected in [("2026-12-16", 12345), ("2026-12-15", 0)]:
                with self.subTest(day=day):
                    self.today = date.fromisoformat(day)
                    amount = currency_projection.tracked_balance(c, account, day)
                    balance = balances.account_balance(c, account, day)
                    settings = next(a for a in family.load_settings(c)["accounts"] if a["id"] == key)
                    point = networth.net_worth(c, day)["all"][-1]
                    total = point["total_minor"]
                    self.assertEqual((amount, balance, settings["balance_minor"], total),
                                     (expected, expected, expected, 50000 + expected))
                    self.assertEqual(point["started"], ["Yeni hesap"] if expected else [])

    def test_balance_correction_before_opening_cannot_change_future_principal(self):
        with db.database() as c:
            key = self.add(c, "accounts", kind="banka", name="Vadeli", track_balance=True,
                           opening_balance_minor=12_345, opening_date="2026-12-16")
            with self.assertRaises(ApiError) as error:
                apply_write(c, "PUT", "accounts", key, {"real_balance_minor": 500})
            self.assertEqual(error.exception.status, 400)
            account = dict(c.execute("SELECT * FROM accounts WHERE id=?", (key,)).fetchone())
            self.assertEqual(balances.account_balance(c, account, "2026-12-16"), 12_345)
            self.today = date(2026, 12, 16)
            apply_write(c, "PUT", "accounts", key, {"real_balance_minor": 500})
            self.assertEqual(c.execute("SELECT opening_balance_minor FROM accounts WHERE id=?", (key,)).fetchone()[0], 500)

    def test_untracked_card_reserves_future_expense_but_not_future_refund(self):
        with db.database() as c:
            key = self.add(c, "accounts", kind="kredi_karti", name="Ek kart", track_balance=False,
                           statement_day=31, credit_limit_minor=20_000)
            card = dict(c.execute("SELECT * FROM accounts WHERE id=?", (key,)).fetchone())
            first = self.add(c, "transactions", **self.expense(key), transaction_date="2024-02-01")
            refund = dict(self.expense(key), transaction_type="refund", refund_of=first, amount_minor=3001)
            self.add(c, "transactions", **refund, transaction_date="2024-02-03")
            self.add(c, "transactions", **dict(self.expense(key), amount_minor=500), transaction_date="2024-03-10")
            self.assertIsNone(balances.account_balance(c, card, "2024-02-02"))
            for day, spent in [(2, 10001), (3, 7000)]:
                with self.subTest(day=day):
                    summary = balances.card_summary(c, card, date(2024, 2, day))
                    self.assertEqual(summary["used_minor"], spent + 500)
                    self.assertEqual(summary["period_spent_minor"], spent)

    def test_future_card_opening_debt_is_not_due_during_previous_payment_window(self):
        with db.database() as c:
            key = self.add(c, "accounts", kind="kredi_karti", name="Yeni kart", track_balance=True,
                           statement_day=10, payment_day=25, credit_limit_minor=20_000,
                           opening_date="2026-12-16", opening_balance_minor=-7500)
            for day, debt in [(15, 0), (16, 7500)]:
                with self.subTest(day=day):
                    self.today = date(2026, 12, day)
                    row = next(a for a in family.load_settings(c)["accounts"] if a["id"] == key)
                    summary = row["card"]
                    self.assertEqual((summary["statement_minor"], summary["remaining_minor"], summary["used_minor"]),
                                     (debt, debt, debt))
