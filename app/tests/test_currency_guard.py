"""An existing monetary amount must never silently acquire a different currency."""
from __future__ import annotations

import sqlite3

from test_gaps import DirectCase
from test_server import db
from access import ApiError
import backup
import family


class BaseCurrencyGuardTests(DirectCase):
    def permitted(self, connection):
        self.assertTrue(family.currency_change_allowed(connection))
        for code in ("USD", "EUR", "GBP", "TRY"):
            self.assertEqual(family.save_household(connection, {"currency":code})["currency"],code)

    def blocked(self, connection):
        self.assertFalse(family.currency_change_allowed(connection))
        with self.assertRaises(ApiError) as problem:
            family.save_household(connection, {"currency":"USD"})
        self.assertEqual(problem.exception.status,409)
        self.assertEqual(family.household_settings(connection)["currency"],"TRY")

    def test_empty_metadata_and_zero_opening_balance(self):
        with db.database() as connection:
            member=self.add(connection,"members",name="QA zero")
            self.add(connection,"accounts",name="QA empty",kind="banka",owner_member_id=member,
                     track_balance=True,opening_balance_minor=0,opening_date="2026-01-01")
            self.add(connection,"assets",name="QA empty asset",asset_type="nakit")
            self.permitted(connection)

    def test_monetary_sources_are_independently_guarded(self):
        with db.database() as connection:
            member=self.add(connection,"members",name="QA zero")
            account=self.add(connection,"accounts",name="QA bank",kind="banka",owner_member_id=member)
            card=self.add(connection,"accounts",name="QA card",kind="kredi_karti",owner_member_id=member)
            category=connection.execute("SELECT id FROM categories WHERE behavior='expense'").fetchone()[0]
            asset=self.add(connection,"assets",name="QA asset",asset_type="nakit")
            self.permitted(connection)
            statements=(
                ("negative opening", "UPDATE accounts SET opening_balance_minor=-100 WHERE id=?", (card,)),
                ("credit limit", "UPDATE accounts SET credit_limit_minor=100 WHERE id=?", (card,)),
                ("current salary", "UPDATE members SET monthly_income_minor=100 WHERE id=?", (member,)),
                ("historic salary","INSERT OR REPLACE INTO member_incomes(member_id,effective_month,monthly_income_minor) VALUES(?,'2020-01',100)",(member,)),
                ("contribution","INSERT OR REPLACE INTO kasa_expectations(member_id,effective_month,amount_minor) VALUES(?,'2020-01',100)",(member,)),
                ("individual limit","INSERT INTO member_limits(member_id,category_id,effective_month,amount_minor) VALUES(?,?,'2020-01',100)",(member,category)),
                ("scenario","UPDATE scenarios SET extra_income_minor=100",()),
                ("goal","INSERT INTO goals(name,target_minor) VALUES('QA',100)",()),
                ("price history","INSERT INTO asset_prices(asset_id,price_date,price_minor) VALUES(?,'2026-01-01',100)",(asset,)),
            )
            for name,sql,args in statements:
                with self.subTest(name=name):
                    connection.execute("SAVEPOINT guard")
                    try:
                        connection.execute(sql,args)
                        self.blocked(connection)
                    finally:
                        connection.execute("ROLLBACK TO guard")
                        connection.execute("RELEASE guard")
            self.assertTrue(family.currency_change_allowed(connection))

    def test_transaction_old_json_restore_preserves_currency_and_rows(self):
        with db.database() as connection:
            family.save_household(connection,{"currency":"EUR"})
            member=self.add(connection,"members",name="QA zero")
            account=self.add(connection,"accounts",name="QA bank",owner_member_id=member)
            category=connection.execute("SELECT id FROM categories WHERE behavior='expense'").fetchone()[0]
            tx=self.add(connection,"transactions",title="QA expense",transaction_type="expense",
                        amount_minor=12345,transaction_date="2026-01-01",account_id=account,member_id=member,category_id=category)
            export=backup.export_data(connection)
        with sqlite3.connect(":memory:",isolation_level=None) as restored:
            restored.row_factory=sqlite3.Row
            backup.build_from_export(export,restored)
            self.assertFalse(family.currency_change_allowed(restored))
            with self.assertRaises(ApiError):
                family.save_household(restored,{"currency":"USD"})
            self.assertEqual(family.household_settings(restored)["currency"],"EUR")
            self.assertEqual(restored.execute("SELECT amount_minor FROM transactions WHERE id=?",(tx,)).fetchone()[0],12345)

    def test_recurring_and_closed_year_are_guarded_even_without_transactions(self):
        with db.database() as connection:
            member=self.add(connection,"members",name="QA zero")
            account=self.add(connection,"accounts",name="QA bank",owner_member_id=member)
            category=connection.execute("SELECT id FROM categories WHERE behavior='expense'").fetchone()[0]
            self.add(connection,"recurring",title="QA future",transaction_type="expense",amount_minor=123,
                     frequency="monthly",next_date="2026-01-01",account_id=account,member_id=member,category_id=category)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM transactions").fetchone()[0],0)
            self.blocked(connection)
            connection.execute("DELETE FROM recurring")
            self.assertTrue(family.currency_change_allowed(connection))
            import plan
            plan.close_year(connection,2025)
            self.blocked(connection)
