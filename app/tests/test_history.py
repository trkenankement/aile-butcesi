"""2.1.1: kapalı yılı, bağlı kayıtları ve bakiyeyi sonradan bozan yollar; bozuk şifreli dosya."""

from __future__ import annotations

import sqlite3
import unittest
from contextlib import closing
from datetime import date
from unittest import mock

import test_gaps
import test_server
from test_server import config, db

import backup
import balances
import family
import plan
import recovery
import server
import statement
import undo
import vault
from access import ApiError
from planning import change_group
from writes import apply_write, close_and_move


class HistoryCase(test_gaps.DirectCase):
    def put(self, connection, resource: str, item: int, **payload: object):
        return apply_write(connection, "PUT", resource, item, payload)

    def delete(self, connection, resource: str, item: int) -> dict:
        return apply_write(connection, "DELETE", resource, item, {})[1]

    def category(self, connection, behavior: str = "expense", regular: int = 0) -> int:
        return connection.execute("SELECT id FROM categories WHERE behavior = ? AND is_regular = ?", (behavior, regular)).fetchone()[0]

    def balance(self, connection, account: int) -> int:
        row = dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (account,)).fetchone())
        return balances.account_balance(connection, row, self.today.isoformat())

    def entry(self, connection, member: int, account: int, amount: int, day: str, **extra: object) -> int:
        body = {"title": "Market", "transaction_type": "expense", "category_id": self.category(connection)}
        return self.add(connection, "transactions", **{**body, "transaction_date": day, "amount_minor": amount, "member_id": member,
                                                       "account_id": account, **extra})


class ClosedYearTests(HistoryCase):
    def setUp(self) -> None:
        super().setUp()
        self.today = date(2025, 6, 1)
        with db.database() as connection:
            self.member = self.add(connection, "members", name="Elif", monthly_income_minor=100_000)
            self.other = self.add(connection, "members", name="Mert", monthly_income_minor=50_000)
            connection.execute("UPDATE members SET created_at = '2025-06-01 10:00:00'")
        self.today = date(2026, 2, 1)

    def test_member_with_only_an_income_is_kept_for_the_past(self) -> None:
        with db.database() as connection:
            close_and_move(connection, 2025, {}, None)
            before = plan.monthly_bases(connection, [2025], "2026-02-01")
            limits = plan.personal_limits(connection, "2026-02-01")[0]
            shown = {row["id"]: row["used"] for row in family.load_settings(connection)["members"]}
            self.assertTrue(shown[self.other])
            self.assertTrue(self.delete(connection, "members", self.other).get("deactivated"))
            self.assertEqual(plan.monthly_bases(connection, [2025], "2026-02-01"), before)
            after = plan.personal_limits(connection, "2026-02-01")[0]
            self.assertEqual({k: v for k, v in after.items() if k < "2026"}, {k: v for k, v in limits.items() if k < "2026"})

    def test_member_without_income_still_shares_the_closed_year(self) -> None:
        self.today = date(2025, 6, 1)
        with db.database() as connection:
            child = self.add(connection, "members", name="Can")
            connection.execute("UPDATE members SET created_at = '2025-06-01 10:00:00'")
        self.today = date(2026, 2, 1)
        with db.database() as connection:
            self.assertFalse({row["id"]: row["used"] for row in family.load_settings(connection)["members"]}[child])
            close_and_move(connection, 2025, {}, None)
            self.assertTrue(self.delete(connection, "members", child).get("deactivated"))

    def test_member_added_by_mistake_is_still_deleted(self) -> None:
        with db.database() as connection:
            close_and_move(connection, 2025, {}, None)
            new = self.add(connection, "members", name="Yanlış", monthly_income_minor=1_000)
            connection.execute("UPDATE members SET created_at = '2026-02-01 10:00:00' WHERE id = ?", (new,))
            self.assertEqual(self.delete(connection, "members", new), {"deleted_id": new})

    def test_category_kind_cannot_rewrite_a_closed_year(self) -> None:
        with db.database() as connection:
            account = self.add(connection, "accounts", name="Banka", kind="banka")
            category, salary = self.category(connection), self.category(connection, "income", 1)
            self.entry(connection, self.member, account, 5_000, "2025-05-01", category_id=category)
            self.entry(connection, self.member, account, 900_000, "2025-05-02", category_id=salary, transaction_type="income")
            self.put(connection, "categories", category, behavior="donation")
            self.put(connection, "categories", category, behavior="expense")
            close_and_move(connection, 2025, {}, None)
            before = plan.year_report(connection, 2025)
            for item, change in ((category, {"behavior": "income"}), (category, {"behavior": "reserve"}), (salary, {"is_regular": False})):
                with self.subTest(change=change), self.assertRaises(ApiError) as raised:
                    self.put(connection, "categories", item, **change)
                self.assertEqual(raised.exception.status, 409)
            self.put(connection, "categories", category, name="Yeni ad")
            self.put(connection, "categories", category, name="Kira ve Aidat")
            self.assertEqual(plan.year_report(connection, 2025)["expense_minor"], before["expense_minor"])
            fresh = self.add(connection, "categories", name="Yeni", group_name="G", behavior="expense")
            self.put(connection, "categories", fresh, behavior="income")


class LinkedRecordTests(HistoryCase):
    def sale(self, connection) -> None:
        self.member = self.add(connection, "members", name="Elif")
        self.source = self.add(connection, "accounts", name="Aracı", kind="yatirim", track_balance=True, opening_balance_minor=100_000, opening_date="2026-01-01")
        self.target = self.add(connection, "accounts", name="Banka", kind="banka", track_balance=True, opening_balance_minor=0, opening_date="2026-01-01")
        self.asset = self.add(connection, "assets", name="Fon", asset_type="fon", account_id=self.source,
                              first_trade={"trade_date": "2026-02-01", "quantity_micro": 10_000_000, "price_minor": 1_000})
        self.trade = self.add(connection, "trades", asset_id=self.asset, trade_type="sell", trade_date="2026-03-01",
                              quantity_micro=10_000_000, price_minor=2_000, move_to_account_id=self.target)
        self.transfer = connection.execute("SELECT transfer_id FROM investment_trades WHERE id = ?", (self.trade,)).fetchone()[0]

    def test_undone_transfer_belongs_to_its_sale_again(self) -> None:
        with db.database() as connection:
            self.sale(connection)
            undo.restore(connection, None, self.delete(connection, "transactions", self.transfer)["undo"])
            self.put(connection, "trades", self.trade, move_to_account_id=self.target)
            self.assertEqual((self.balance(connection, self.source), self.balance(connection, self.target)), (90_000, 20_000))
            self.delete(connection, "trades", self.trade)
            self.assertEqual((self.balance(connection, self.source), self.balance(connection, self.target)), (90_000, 0))

    def test_transfer_does_not_return_beside_a_changed_sale(self) -> None:
        with db.database() as connection:
            self.sale(connection)
            token = self.delete(connection, "transactions", self.transfer)["undo"]
            self.put(connection, "trades", self.trade, move_to_account_id=self.target)
        with self.assertRaises(ApiError) as raised, db.database() as connection:
            undo.restore(connection, None, token)
        self.assertEqual(raised.exception.status, 409)
        with db.database() as connection:
            self.assertEqual(self.balance(connection, self.target), 20_000)

    def test_account_with_an_asset_or_goal_does_not_become_a_card(self) -> None:
        with db.database() as connection:
            self.sale(connection)
            self.add(connection, "goals", name="Tatil", target_minor=1_000, account_id=self.target)
            for account in (self.source, self.target):
                with self.subTest(account=account), self.assertRaises(ApiError):
                    self.put(connection, "accounts", account, kind="kredi_karti")

    def test_removing_a_split_part_keeps_the_refund_with_its_own_part(self) -> None:
        with db.database() as connection:
            member = self.add(connection, "members", name="Elif")
            account = self.add(connection, "accounts", name="Banka", kind="banka")
            first, second, third = [row[0] for row in connection.execute("SELECT id FROM categories WHERE behavior = 'expense' LIMIT 3")]
            body = {"title": "Market", "transaction_date": "2026-12-01", "transaction_type": "expense", "member_id": member, "account_id": account}
            parts = [{"category_id": first, "amount_minor": 100}, {"category_id": second, "amount_minor": 200}, {"category_id": third, "amount_minor": 300}]
            ids = apply_write(connection, "POST", "transactions", None, {**body, "splits": parts})[1]["ids"]
            refund = self.entry(connection, member, account, 150, "2026-12-02", transaction_type="refund", category_id=second, refund_of=ids[1])
            self.put(connection, "transactions", ids[0], **body, splits=parts[1:])
            linked = connection.execute("SELECT o.category_id, o.amount_minor FROM transactions r JOIN transactions o ON o.id = r.refund_of WHERE r.id = ?", (refund,)).fetchone()
            self.assertEqual(tuple(linked), (second, 200))
            self.assertEqual([tuple(row) for row in connection.execute(
                "SELECT category_id, amount_minor FROM transactions WHERE amount_minor > 0 ORDER BY id")], [(second, 200), (third, 300)])
            self.assertEqual(connection.execute("SELECT COUNT(DISTINCT split_group) FROM transactions WHERE amount_minor > 0 AND split_group IS NOT NULL").fetchone()[0], 1)

    def test_category_holding_a_savings_account_is_deactivated(self) -> None:
        with db.database() as connection:
            category = self.category(connection, "investment_allocation")
            account = self.add(connection, "accounts", name="Birikim", kind="ortak", saving_category_id=category)
            self.assertTrue(self.delete(connection, "categories", category).get("deactivated"))
            self.assertEqual(connection.execute("SELECT saving_category_id FROM accounts WHERE id = ?", (account,)).fetchone()[0], category)

    def test_repeating_income_stays_outside_the_budget(self) -> None:
        with db.database() as connection:
            member = self.add(connection, "members", name="Elif")
            account = self.add(connection, "accounts", name="Banka", kind="banka")
            category = self.category(connection, "income")
            rule = apply_write(connection, "POST", "transactions", None, {
                "title": "Kira geliri", "transaction_date": "2026-10-01", "amount_minor": 600, "transaction_type": "income", "member_id": member,
                "account_id": account, "category_id": category, "outside_budget": True, "repeat": "monthly"})[1]["recurring_id"]
            apply_write(connection, "POST", "recurring/post", rule, {})
            self.put(connection, "recurring", rule, amount_minor=700)
            apply_write(connection, "POST", "recurring/post", rule, {})
            self.assertEqual([row[0] for row in connection.execute("SELECT outside_budget FROM transactions")], [1, 1, 1])
            # Tür sonradan düzenli gelir olursa kayıt reddedilmez; düzenli gelir her zaman bütçededir.
            self.put(connection, "categories", category, is_regular=True)
            apply_write(connection, "POST", "recurring/post", rule, {})
            self.assertEqual(connection.execute("SELECT outside_budget FROM transactions ORDER BY id DESC").fetchone()[0], 0)

    def test_old_rules_take_the_mark_from_their_first_entry(self) -> None:
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as old:
            db.apply_migrations(old, upto=38)
            old.execute("INSERT INTO members (id, name) VALUES (1, 'Elif')")
            old.execute("INSERT INTO accounts (id, name, kind) VALUES (1, 'Banka', 'banka')")
            for rule, outside in ((1, 1), (2, 0)):
                old.execute("INSERT INTO recurring (id, title, transaction_type, amount_minor, member_id, account_id, frequency, anchor_day, next_date)"
                            " VALUES (?, 'x', 'income', 100, 1, 1, 'monthly', 1, '2026-12-01')", (rule,))
                for mark in (outside, 0):
                    old.execute("INSERT INTO transactions (title, category, member_name, account_name, transaction_date, amount_minor, transaction_type, recurring_id, outside_budget)"
                                " VALUES ('x', 'c', 'Elif', 'Banka', '2026-10-01', 100, 'income', ?, ?)", (rule, mark))
            db.apply_migrations(old)
            self.assertEqual(old.execute("SELECT outside_budget FROM recurring ORDER BY id").fetchall(), [(1,), (0,)])


class BalanceTests(HistoryCase):
    def test_payment_before_the_opening_day_is_not_deducted_twice(self) -> None:
        self.today = date(2026, 12, 12)
        with db.database() as connection:
            member = self.add(connection, "members", name="Elif")
            bank = self.add(connection, "accounts", name="Banka", kind="banka")
            card = self.add(connection, "accounts", name="Kart", kind="kredi_karti", track_balance=True, opening_balance_minor=-100_000,
                            opening_date="2026-12-10", statement_day=1, payment_day=20)
            pay = {"transaction_type": "transfer", "category_id": None, "target_account_id": card}
            left = lambda: balances.card_summary(connection, dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (card,)).fetchone()), self.today)["remaining_minor"]
            self.entry(connection, member, bank, 40_000, "2026-12-05", **pay)
            self.assertEqual(left(), 100_000)
            self.entry(connection, member, bank, 30_000, "2026-12-10", **pay)  # açılış günündeki ödeme sayılır
            self.assertEqual(left(), 70_000)

    def test_real_balance_is_reached_even_if_the_screen_was_old(self) -> None:
        with db.database() as connection:
            member = self.add(connection, "members", name="Elif")
            account = self.add(connection, "accounts", name="Banka", kind="banka", track_balance=True, opening_balance_minor=100_000, opening_date="2026-01-01")
            self.entry(connection, member, account, 30_000, "2026-12-14")
            self.put(connection, "accounts", account, opening_balance_minor=100_000, opening_date="2026-06-01", real_balance_minor=65_000)
            self.assertEqual(self.balance(connection, account), 65_000)
            self.assertEqual(connection.execute("SELECT opening_date FROM accounts").fetchone()[0], "2026-01-01")
            untracked = self.add(connection, "accounts", name="Nakit", kind="nakit")
            for value, item in (("1", account), (True, account), (100, untracked)):
                with self.subTest(value=value), self.assertRaises(ApiError):
                    self.put(connection, "accounts", item, real_balance_minor=value)


class PastedTextTests(HistoryCase):
    def test_hidden_characters_do_not_stop_an_import_or_an_edit(self) -> None:
        with db.database() as connection:
            member = self.add(connection, "members", name="Elif")
            account = self.add(connection, "accounts", name="Banka", kind="banka")
            category = self.category(connection)
            table = "Tarih;Açıklama;Tutar\n01.12.2026;MIGROS;-10,00\n02.12.2026;SOK\u200b MARKET\ufeff;-20,00\n".encode()
            rows = statement.preview(connection, None, table, account)["rows"]
            self.assertEqual([row["title"] for row in rows], ["MIGROS", "SOK MARKET"])
            rows[0]["title"] = "MIG\u200eROS"
            ids = statement.import_rows(connection, None, {"account_id": account, "member_id": member, "rows": [{**row, "category_id": category} for row in rows]})["ids"]
            self.assertEqual(connection.execute("SELECT title FROM transactions WHERE id = ?", (ids[0],)).fetchone()[0], "MIGROS")
            connection.execute("UPDATE categories SET name = 'Ay\u200bdat', group_name = 'Te\u200bmel' WHERE id = ?", (category,))
            self.put(connection, "categories", category, sort_order=5)
            self.assertEqual(connection.execute("SELECT name FROM categories WHERE id = ?", (category,)).fetchone()[0], "Aydat")
            connection.execute("UPDATE categories SET group_name = 'Te\u200bmel' WHERE id = ?", (category,))
            self.assertEqual(change_group(connection, {"name": "Te\u200bmel", "new_name": "Yeni"}, None), {"name": "Yeni"})
            with self.assertRaises(ApiError):
                self.add(connection, "members", name="El\u200bif")  # görünüşte aynı ad ikinci kez eklenmez
            with self.assertRaises(ApiError):
                self.add(connection, "members", name="\u200b\u200b")

    def test_malformed_export_file_gets_a_clear_answer(self) -> None:
        for body in (b"[" * 200_000, b'{"a":' + b"9" * 5_000 + b"}", b"\xff", b"{"):
            with self.subTest(body=body[:5]), self.assertRaises(ApiError) as raised:
                backup.restore_from("json", body, True)
            self.assertEqual(str(raised.exception), "Geçersiz JSON dosyası")


@unittest.skipIf(vault.sqlcipher is None, "sqlcipher3 ve cryptography kurulu değil")
class DamagedEncryptedTests(unittest.TestCase):
    call = test_server.EncryptionTests.call
    first_admin = test_server.EncryptionTests.first_admin
    setUp = test_server.EncryptionTests.setUp
    tearDown = test_server.EncryptionTests.tearDown
    turn_on = test_server.EncryptionTests.turn_on
    restart = test_server.EncryptionTests.restart
    titles = test_server.EncryptionTests.titles
    login = test_server.EncryptionTests.login

    def test_right_password_on_a_damaged_file_opens_the_recovery_page(self) -> None:
        saved = recovery.problem, recovery.offer_backups, recovery.restart, recovery.code
        self.addCleanup(lambda: [setattr(recovery, name, value) for name, value in zip(("problem", "offer_backups", "restart", "code"), saved)])
        self.turn_on()
        name = db.backup_files()[0].name
        sound = config.DATABASE_PATH.read_bytes()
        for page in (0, len(sound) // 4096 // 2, len(sound) // 4096 - 1):
            with self.subTest(page=page):
                self.restart()
                body = bytearray(sound)
                body[page * 4096 + 100:page * 4096 + 200] = b"\0" * 100
                config.DATABASE_PATH.write_bytes(bytes(body))
                recovery.restart = lambda: recovery.open_records(server.open_or_wait)
                recovery.restart()
                self.assertEqual(self.call("POST", "/api/unlock", {"secret": "yanlis"})[0], 401)
                self.assertIsNone(recovery.problem)
                status, answer, _ = self.call("POST", "/api/unlock", {"secret": "gizli123"})
                self.assertEqual((status, answer), (503, {"error": recovery.BROKEN, "recovery": True}))
                self.assertIn(name.encode(), recovery.page())
                with mock.patch.object(server, "daily_backup", lambda: None):
                    recovery.return_to(name, recovery.code)
                    self.assertIsNone(recovery.problem)
                    self.assertEqual(self.call("POST", "/api/unlock", {"secret": "gizli123"})[0], 200)
                with db.database() as connection:
                    self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
