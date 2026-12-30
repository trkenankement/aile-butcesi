"""Synthetic opt-in interest estimate regression tests; no ledger postings."""

from datetime import date
import sqlite3

from test_gaps import DirectCase, db
import access
import backup
import family
import interest
from writes import apply_write


class InterestEstimateTests(DirectCase):
    def rule(self, kind="term_deposit", **extra):
        return {"kind": kind, "principal_minor": 100_000, "annual_rate_bp": 1200,
                "start_date": "2026-11-15", "end_date": "2027-01-15", "day_basis": 360,
                "withholding_bp": 1500 if kind == "term_deposit" else 0, **extra}

    def account(self, connection, rule=None, kind="banka", **extra):
        owner = self.add(connection, "members", name="Fixture owner", sharing=False)
        return self.add(connection, "accounts", name="Fixture account", kind=kind, owner_member_id=owner,
                        track_balance=True, opening_date="2026-01-01", opening_balance_minor=100_000,
                        interest=rule, **extra)

    def row(self, connection, account_id, viewer=None):
        return next(row for row in family.load_settings(connection, viewer)["accounts"] if row["id"] == account_id)

    def test_card_estimate_uses_fixed_principal_without_posting(self):
        with db.database() as connection:
            account = self.account(connection, self.rule("card_late"), kind="kredi_karti")
            first = self.row(connection, account)
            second = self.row(connection, account)
            self.assertEqual(first["interest"], second["interest"])
            self.assertEqual((first["interest"]["elapsed_days"], first["interest"]["net_minor"]), (30, 1000))
            self.assertEqual(first["balance_minor"], 100_000)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 0)
            self.assertNotIn("interest_rule", first)

    def test_deposit_interest_tax_and_maturity(self):
        with db.database() as connection:
            account = self.account(connection, self.rule())
            value = self.row(connection, account)["interest"]
            self.assertEqual((value["gross_minor"], value["withholding_minor"], value["net_minor"]), (1000, 150, 850))
            self.today = date(2026, 11, 15)
            self.assertEqual(self.row(connection, account)["interest"]["gross_minor"], 0)
            self.today = date(2026, 11, 14)
            self.assertEqual(self.row(connection, account)["interest"]["elapsed_days"], 0)
            self.today = date(2027, 1, 15)
            matured = self.row(connection, account)["interest"]
            self.assertTrue(matured["matured"])
            self.assertEqual(matured["elapsed_days"], 61)
            self.today = date(2027, 2, 15)
            later = self.row(connection, account)["interest"]
            self.assertEqual(later["gross_minor"], matured["gross_minor"])
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0], 0)

    def test_day_basis_and_small_amount_rounding(self):
        for basis, expected in ((360, 1000), (365, 986), (366, 984)):
            rule = self.rule(day_basis=basis, withholding_bp=0)
            self.assertEqual(interest.estimate(rule, self.today)["gross_minor"], expected)
        rule = self.rule(principal_minor=180, annual_rate_bp=10_000, start_date="2026-12-14", withholding_bp=5000)
        amount = interest.estimate(rule, self.today)
        self.assertEqual((amount["gross_minor"], amount["withholding_minor"], amount["net_minor"]), (1, 1, 0))

    def test_off_by_default_preserve_then_disable(self):
        with db.database() as connection:
            account = self.account(connection)
            self.assertIsNone(self.row(connection, account)["interest"])
            apply_write(connection, "PUT", "accounts", account, {"interest": self.rule()})
            apply_write(connection, "PUT", "accounts", account, {"name": "Fixture renamed"})
            self.assertIsNotNone(self.row(connection, account)["interest"])
            with self.assertRaises(access.ApiError):
                apply_write(connection, "PUT", "accounts", account, {"track_balance": False})
            apply_write(connection, "PUT", "accounts", account, {"track_balance": False, "interest": None})
            self.assertIsNone(self.row(connection, account)["interest"])

    def test_invalid_rule_rejected(self):
        invalid = [
            {"annual_rate_bp": None}, {"annual_rate_bp": True}, {"annual_rate_bp": -1},
            {"principal_minor": 0}, {"day_basis": "360"}, {"day_basis": True}, {"day_basis": 367},
            {"start_date": "2025-12-31"}, {"end_date": "2026-11-15"}, {"withholding_bp": 10_001},
            {"extra_field": 0}, {"kind": "card_late"}, {"principal_minor": 10**12, "annual_rate_bp": 100_000},
        ]
        for overrides in invalid:
            with self.subTest(overrides=overrides), self.assertRaises(access.ApiError):
                interest.validate_rule(self.rule(**overrides), "banka", True, "2026-01-01")
        for kind, tracked, rule in (("nakit", True, self.rule()), ("banka", False, self.rule()),
                                    ("kredi_karti", True, self.rule("card_late", withholding_bp=1))):
            with self.subTest(kind=kind, tracked=tracked), self.assertRaises(access.ApiError):
                interest.validate_rule(rule, kind, tracked, "2026-01-01")

    def test_private_rule_hidden_from_other_members(self):
        with db.database() as connection:
            account = self.account(connection, self.rule())
            owner = connection.execute("SELECT owner_member_id FROM accounts WHERE id=?", (account,)).fetchone()[0]
            other = self.add(connection, "members", name="Fixture other")
            other_view = access.Viewer(connection, other)
            self.assertFalse(other_view.sees_account(account))
            self.assertNotIn("interest", self.row(connection, account, other_view))
            self.assertIsNotNone(self.row(connection, account, access.Viewer(connection, owner))["interest"])
            with self.assertRaises(access.ApiError):
                apply_write(connection, "PUT", "accounts", account, {"interest": None}, other_view)

    def test_export_restores_rule_and_old_schema_defaults_to_off(self):
        with db.database() as connection:
            account = self.account(connection, self.rule())
            data = backup.export_data(connection)
            with sqlite3.connect(":memory:", isolation_level=None) as work:
                backup.build_from_export(data, work)
                backup.check_restored(work)
                raw = work.execute("SELECT interest_rule FROM accounts WHERE id=?", (account,)).fetchone()[0]
                self.assertEqual(interest.decode_rule(raw, "banka", True, "2026-01-01"), self.rule())
            data["schema_version"] = 40
            for row in data["tables"]["accounts"]:
                row.pop("interest_rule")
            with sqlite3.connect(":memory:", isolation_level=None) as work:
                backup.build_from_export(data, work)
                backup.check_restored(work)
                self.assertIsNone(work.execute("SELECT interest_rule FROM accounts WHERE id=?", (account,)).fetchone()[0])

    def test_invalid_import_rule_is_refused(self):
        with db.database() as connection:
            self.account(connection, self.rule())
            data = backup.export_data(connection)
            data["tables"]["accounts"][-1]["interest_rule"] = "{}"
            with sqlite3.connect(":memory:", isolation_level=None) as work:
                backup.build_from_export(data, work)
                with self.assertRaises(access.ApiError):
                    backup.check_restored(work)
