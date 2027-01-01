"""Hesap ve ekstre kuralları."""

from __future__ import annotations

import itertools
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from test_server import clock, config, db, new_database

import backup
import balances
import encryption
import family
import fields
import recovery
import server
import networth
from access import ApiError
from writes import apply_write, close_and_move


class DirectCase(unittest.TestCase):
    """Geçici veritabanı; bugünün tarihi testten ayarlanır."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.today = date(2026, 12, 15)
        for target, name, value in ((config, "DATA_DIR", Path(folder.name)), (config, "DATABASE_PATH", Path(folder.name) / "t.sqlite3"),
                                    (clock, "today", lambda: self.today)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        new_database()

    def add(self, connection, resource: str, **payload: object) -> int:
        return apply_write(connection, "POST", resource, None, payload)[1]["id"]


class CardRefundTests(DirectCase):
    def card(self, connection) -> tuple[int, dict]:
        self.member = self.add(connection, "members", name="Elif", monthly_income_minor=100_000)
        card = self.add(connection, "accounts", name="Kart", kind="kredi_karti", owner_member_id=self.member, statement_day=20, payment_day=1,
                        track_balance=True, opening_date="2026-01-01", opening_balance_minor=0)
        return card, dict(connection.execute("SELECT * FROM accounts WHERE id = ?", (card,)).fetchone())

    def spend(self, connection, card: int, day: str, amount: int, **extra: object) -> int:
        category = connection.execute("SELECT id FROM categories WHERE behavior = 'expense'").fetchone()[0]
        return self.add(connection, "transactions", title="x", transaction_type=extra.pop("kind", "expense"), amount_minor=amount,
                        transaction_date=day, account_id=card, member_id=self.member, category_id=category, **extra)

    def test_refunded_statement_is_not_overdue(self) -> None:
        with db.database() as connection:
            card, row = self.card(connection)
            first = self.spend(connection, card, "2026-10-10", 10_000)
            self.spend(connection, card, "2026-10-25", 10_000, kind="refund", refund_of=first)
            self.spend(connection, card, "2026-11-05", 50_000)
            summary = balances.card_summary(connection, row, date(2026, 12, 5))
            self.assertEqual((summary["overdue_minor"], summary["remaining_minor"]), (0, 50_000))

    def test_previous_overdue_due_date_survives_new_statement(self) -> None:
        with db.database() as connection:
            card, row = self.card(connection)
            self.spend(connection, card, "2026-11-10", 10_001)
            self.spend(connection, card, "2026-12-10", 5_002)
            summary = balances.card_summary(connection, row, date(2026, 12, 25))
            self.assertEqual((summary["remaining_minor"], summary["overdue_minor"]), (15_003, 10_001))
            self.assertEqual(summary["overdue_due_date"], "2026-12-01")
            self.assertEqual(summary["due_date"], "2027-01-01")

    def test_refund_settles_the_statement_even_with_new_spending(self) -> None:
        with db.database() as connection:
            card, row = self.card(connection)
            first = self.spend(connection, card, "2026-10-10", 10_000)
            self.spend(connection, card, "2026-10-25", 10_000, kind="refund", refund_of=first)
            self.spend(connection, card, "2026-10-26", 50_000)
            summary = balances.card_summary(connection, row, date(2026, 10, 28))
            self.assertEqual((summary["statement_minor"], summary["remaining_minor"]), (10_000, 0))


class ClosedYearIncomeTests(DirectCase):
    def family(self, connection) -> int:
        member = self.add(connection, "members", name="Elif", monthly_income_minor=100_000)
        apply_write(connection, "PUT", "members", member, {"monthly_income_minor": 200_000, "income_from": "2026-03"})
        self.today = date(2026, 12, 31)
        close_and_move(connection, 2026, {}, None)
        return member

    def months(self, connection) -> list[tuple]:
        return [tuple(row) for row in connection.execute(
            "SELECT member_id, effective_month, monthly_income_minor FROM member_incomes WHERE effective_month <= '2026-12' ORDER BY 1, 2")]

    def test_no_income_change_reaches_a_closed_year(self) -> None:
        with db.database() as connection:
            member = self.family(connection)
        for change in ({"remove_income_from": "2026-03"}, {"monthly_income_minor": 999_999, "income_from": "2000-01"},
                       {"monthly_income_minor": 999_999}):
            with self.subTest(change=change), self.assertRaises(ApiError) as refused, db.database() as connection:
                before = self.months(connection)
                apply_write(connection, "PUT", "members", member, change)
            self.assertEqual(refused.exception.status, 409)
            with db.database() as connection:
                self.assertEqual(self.months(connection), before)

    def test_new_member_and_next_year_leave_closed_months_alone(self) -> None:
        with db.database() as connection:
            member = self.family(connection)
            new = self.add(connection, "members", name="Deniz", monthly_income_minor=50_000)
            self.assertEqual([row for row in self.months(connection) if row[0] == new and row[2]], [])
            apply_write(connection, "PUT", "members", member, {"monthly_income_minor": 300_000, "income_from": "2027-01"})
            apply_write(connection, "PUT", "members", member, {"name": "Elif Y"})


class HouseholdTests(DirectCase):
    def test_retired_card_debt_stays_in_net_worth(self) -> None:
        with db.database() as connection:
            member = self.add(connection, "members", name="Elif", monthly_income_minor=100_000)
            tracked = {"track_balance": True, "opening_date": "2026-01-01", "owner_member_id": member}
            self.add(connection, "accounts", name="Banka", kind="banka", opening_balance_minor=100_000, **tracked)
            card = self.add(connection, "accounts", name="Kart", kind="kredi_karti", opening_balance_minor=-40_000, **tracked)
            apply_write(connection, "PUT", "accounts", card, {"active": False})
            last = networth.net_worth(connection, "2026-12-15")["all"][-1]
            self.assertEqual(last["total_minor"], 60_000)

    def test_cash_asset_follows_the_household_currency(self) -> None:
        with db.database() as connection:
            self.add(connection, "members", name="Elif", monthly_income_minor=0)
            asset = self.add(connection, "assets", name="Nakit", asset_type="nakit")
            family.save_household(connection, {"currency": "USD"})
            self.assertEqual(connection.execute("SELECT currency FROM assets WHERE id = ?", (asset,)).fetchone()[0], "USD")


class RecoveryTests(DirectCase):
    def setUp(self) -> None:
        super().setUp()
        for name in ("problem", "offer_backups", "restart", "code"):
            patch = mock.patch.object(recovery, name, getattr(recovery, name))
            patch.start()
            self.addCleanup(patch.stop)
        recovery.restart = lambda: None

    def test_damaged_file_with_a_valid_header_reaches_the_recovery_page(self) -> None:
        db.create_backup("elle")
        config.DATABASE_PATH.write_bytes(b"SQLite format 3\x00" + bytes(range(256)) * 32)
        recovery.open_records(db.initialize_database)
        self.assertIsNotNone(recovery.problem)
        self.assertTrue(recovery.offer_backups)

    def test_disk_error_is_reported_instead_of_crashing(self) -> None:
        def full() -> None:
            raise OSError("disk full")
        recovery.open_records(full)
        self.assertIn(recovery.BLOCKED, recovery.problem)

    def test_network_service_needs_the_code_from_the_log(self) -> None:
        db.create_backup("elle")
        config.DATABASE_PATH.unlink()
        with mock.patch.object(config, "HOST", "0.0.0.0"), mock.patch.object(config, "INGRESS_PROXY", ""):
            recovery.open_records(db.initialize_database)
        name = db.backup_files()[0].name
        self.assertIn(b'name="kod"', recovery.page())
        with self.assertRaises(ApiError) as refused:
            recovery.return_to(name, "yanlis")
        self.assertEqual(refused.exception.status, 403)
        self.assertFalse(config.DATABASE_PATH.exists())
        recovery.return_to(name, recovery.code)
        self.assertTrue(config.DATABASE_PATH.exists())

    def test_home_assistant_asks_for_the_code_too(self) -> None:
        with mock.patch.object(config, "INGRESS_PROXY", "172.30.32.2"):
            recovery.report(recovery.BROKEN, True)
        self.assertTrue(recovery.code)
        with self.assertRaises(ApiError) as refused:
            recovery.return_to("aile-butcesi-20260101-000000-elle.sqlite3", "")
        self.assertEqual(refused.exception.status, 403)

    def test_page_speaks_english_to_an_english_browser(self) -> None:
        recovery.report(recovery.BROKEN, False)
        self.assertIn(b"Your records could not be opened", recovery.page(english=True))
        self.assertIn(b"appears to be damaged", recovery.page(english=True))


class CalendarEndTests(DirectCase):
    """Uygulamanın takvimi 2100 sonunda biter; hiçbir kayıt yedeğin geri yüklenmesini engellemez."""

    def rule(self, connection, day: str, repeat: str) -> int:
        member = self.add(connection, "members", name="Elif")
        account = self.add(connection, "accounts", name="Banka", kind="banka", owner_member_id=member)
        category = connection.execute("SELECT id FROM categories WHERE behavior = 'expense'").fetchone()[0]
        status, body = apply_write(connection, "POST", "transactions", None, {
            "title": "Kira", "transaction_type": "expense", "amount_minor": 100, "transaction_date": day, "account_id": account,
            "member_id": member, "category_id": category, "repeat": repeat})
        return body["recurring_id"]

    def restorable(self) -> None:
        name = db.create_backup("elle")
        self.assertIn("counts", backup.restore_from("sqlite", name.read_bytes(), True))
        with db.database() as connection:
            data = json.dumps(backup.export_data(connection)).encode()
        self.assertIn("counts", backup.restore_from("json", data, True))

    def test_repeat_past_the_calendar_is_refused(self) -> None:
        with db.database() as connection, self.assertRaises(ApiError) as refused:
            self.rule(connection, "2100-12-31", "monthly")
        self.assertEqual(refused.exception.status, 400)

    def test_last_occurrence_ends_the_rule(self) -> None:
        with db.database() as connection:
            rule = self.rule(connection, "2100-11-30", "monthly")
            _, body = apply_write(connection, "POST", "recurring/post", rule, {})
            self.assertEqual((body["next_date"], body["active"]), ("2100-12-30", False))
        self.restorable()

    def test_backup_of_an_older_version_with_such_a_rule_is_restored(self) -> None:
        with db.database() as connection:
            rule = self.rule(connection, "2026-12-01", "monthly")
            connection.execute("UPDATE recurring SET next_date = '2101-01-31' WHERE id = ?", (rule,))
        self.restorable()


class JoinedMonthTests(DirectCase):
    def test_member_added_after_midnight_belongs_to_the_new_month(self) -> None:
        self.today = date(2027, 1, 1)
        with db.database() as connection:
            self.add(connection, "members", name="Elif")
            self.assertEqual(connection.execute("SELECT substr(created_at, 1, 10) FROM members").fetchone()[0], "2027-01-01")


class StoredFileTests(DirectCase):
    def test_hourly_backup_crosses_midnight_once_and_resumes_after_recovery(self) -> None:
        with db.database() as connection:
            self.add(connection, "members", name="Elif")
        stop = mock.Mock()
        now = datetime(2026, 12, 31, 23, 40)
        with mock.patch.object(db, "datetime") as clock_db, mock.patch.object(recovery, "problem", None), \
                mock.patch.object(server.checkup, "run") as check:
            clock_db.now.return_value = now
            db.daily_backup()
            self.assertEqual(len(db.backup_files()), 1)

            def tick(seconds):
                self.assertEqual(seconds, 3600)
                clock_db.now.return_value += timedelta(seconds=seconds)
                return clock_db.now.return_value.hour == 2

            stop.wait.side_effect = tick
            server.keep_daily_backups(stop)
            self.assertEqual(check.call_args_list, [mock.call(force=False)] * 2)
            self.assertEqual([p.name for p in db.backup_files()], [
                "aile-butcesi-20270101-004000-gunluk.sqlite3",
                "aile-butcesi-20261231-234000-gunluk.sqlite3",
            ])
            with db.using(db.backup_files()[0]), db.database() as copy:
                self.assertTrue(db.healthy(copy))
                self.assertEqual(copy.execute("SELECT name FROM members").fetchone()[0], "Elif")

            recovery.problem = "onarım gerekiyor"
            clock_db.now.return_value = now + timedelta(days=1)
            server.keep_daily_backups(stop)
            self.assertEqual(len(db.backup_files()), 2)
            self.assertEqual(check.call_count, 2)
            recovery.problem = None
            clock_db.now.return_value = now + timedelta(days=1)
            server.keep_daily_backups(stop)
            self.assertEqual(len(db.backup_files()), 3)

    def test_only_manual_backups_are_deleted(self) -> None:
        manual, automatic = db.create_backup("elle"), db.create_backup("gunluk")
        db.delete_backup(manual.name)
        self.assertEqual([p.name for p in db.backup_files()], [automatic.name])
        for name, status in ((automatic.name, 409), (manual.name, 404), ("../t.sqlite3", 404)):
            with self.assertRaises(ApiError) as refused:
                db.delete_backup(name)
            self.assertEqual(refused.exception.status, status, name)
        self.assertTrue(automatic.exists() and config.DATABASE_PATH.exists())

    def test_set_aside_files_are_counted_and_deleted(self) -> None:
        for name in ("acilamayan-20260101-010101.sqlite3", "acilamayan-20260101-010101.sqlite3-journal", "acilamayan-notlar.txt"):
            (config.DATA_DIR / name).write_bytes(b"x")
        self.assertEqual(encryption.status()["unreadable"], 1)
        self.assertEqual(db.delete_unreadable(), 2)
        self.assertEqual([p.name for p in config.DATA_DIR.glob("acilamayan-*")], ["acilamayan-notlar.txt"])
        self.assertTrue(config.DATABASE_PATH.exists())


class DurabilityTests(DirectCase):
    def setUp(self) -> None:
        super().setUp()
        for name in ("problem", "offer_backups", "restart", "code"):
            patch = mock.patch.object(recovery, name, getattr(recovery, name))
            patch.start()
            self.addCleanup(patch.stop)
        recovery.restart = lambda: None

    def test_leftover_journal_is_not_applied_to_the_restored_backup(self) -> None:
        backup = db.create_backup("elle")
        config.DATABASE_PATH.unlink()
        journal = config.DATABASE_PATH.with_name(config.DATABASE_PATH.name + "-journal")
        journal.write_bytes(b"eski yazma")
        recovery.open_records(db.initialize_database)
        recovery.return_to(backup.name)
        self.assertFalse(journal.exists())
        recovery.disarm_restored_interest()
        with db.database() as connection:
            self.assertNotEqual(db.records_id(connection), "0")  # eski sayfa dönülen yedeğe yazamaz
        self.assertEqual(len(list(config.DATA_DIR.glob("acilamayan-*-journal"))), 1)

    def test_damaged_pages_reach_the_recovery_page(self) -> None:
        db.create_backup("elle")
        content = bytearray(config.DATABASE_PATH.read_bytes())
        content[100:4096] = b"\x5a" * 3996
        config.DATABASE_PATH.write_bytes(content)
        recovery.open_records(db.initialize_database)
        self.assertIsNotNone(recovery.problem)
        self.assertTrue(recovery.offer_backups)

    def test_repeated_updates_keep_the_first_backup_of_each_version(self) -> None:
        folder = db.backup_dir()
        folder.mkdir(parents=True)
        names = ["aile-butcesi-20260101-000000-goc-oncesi-v25.sqlite3"]
        names += [f"aile-butcesi-202602{day:02d}-000000-goc-oncesi-v37.sqlite3" for day in range(1, 9)]
        for name in names:
            (folder / name).write_bytes(b"x")
        db.prune_backups()
        left = {path.name for path in folder.iterdir()}
        self.assertIn(names[0], left)
        self.assertIn(names[1], left)  # v37'nin ilk yedeği
        self.assertEqual(len(left), 7)

    def test_broken_demo_data_does_not_touch_the_family_records(self) -> None:
        db.demo_folder().mkdir(parents=True)
        db.demo_path().write_bytes(b"bozuk" * 1000)
        db.demo_marker().touch()
        with mock.patch.object(server, "daily_backup", lambda: None), mock.patch.object(config, "INGRESS_PROXY", ""):
            server.prepare()
        self.assertFalse(db.demo_active())


class NameTests(unittest.TestCase):
    def test_invisible_characters_cannot_imitate_a_name(self) -> None:
        for name, seen in (("Elif\u200b", "Elif"), ("\u202efilE", "filE"), ("El\u2060if", "Elif")):
            with self.subTest(name=ascii(name)):
                self.assertEqual(fields.clean_name(name, "Ad"), seen)  # aynı ad denetimi temizlenmiş ada bakar
        self.assertEqual(fields.clean_name("Aile \U0001f468\u200d\U0001f469", "Ad"), "Aile \U0001f468\u200d\U0001f469")


if __name__ == "__main__":
    unittest.main()
