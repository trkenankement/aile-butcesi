"""Bütçe dağılımı ve geçmiş portföy değerleri için tutarlılık kontrolleri."""

from test_gaps import DirectCase, db

import investments
import networth
import plan


class AllocationTests(DirectCase):
    def test_one_cent_is_not_allocated_twice(self):
        with db.database() as c:
            member = self.add(c, "members", name="Elif", monthly_income_minor=0)
            account = self.add(c, "accounts", name="Banka", kind="banka")
            expense, reserve = [c.execute("SELECT id FROM categories WHERE behavior = ? LIMIT 1", (kind,)).fetchone()[0]
                                for kind in ("expense", "reserve")]
            c.execute("UPDATE categories SET rate_bp = 0")
            c.execute("UPDATE categories SET rate_bp = 5000, sort_order = -1, is_family = 0 WHERE id = ?", (expense,))
            c.execute("UPDATE categories SET rate_bp = 5000 WHERE id = ?", (reserve,))
            income = c.execute("SELECT id FROM categories WHERE behavior = 'income' LIMIT 1").fetchone()[0]
            self.add(c, "transactions", title="Gelir", transaction_type="income", member_id=member,
                     account_id=account, category_id=income, transaction_date="2025-01-01", amount_minor=1)
            summary = plan.year_summary(c, 2025)
            self.assertEqual(summary["allocated_minor"], 1)
            self.assertEqual(sum(r["plan_minor"] for r in summary["remaining"]), 0)
            self.assertEqual(sum(r["amount_minor"] for r in summary["remaining"]), 1)
            self.assertEqual(plan.personal_limits(c, "2025-12-31")[0]["2025-01"][str(expense)], 1)
            c.execute("UPDATE categories SET sort_order = -2 WHERE id = ?", (reserve,))
            summary = plan.year_summary(c, 2025)
            self.assertEqual(summary["allocated_minor"], 0)
            self.assertEqual(sum(r["plan_minor"] for r in summary["remaining"]), 1)
            closed = plan.close_year(c, 2025)
            self.assertEqual(closed["categories"], summary["categories"])
            c.execute("UPDATE categories SET sort_order = -3 WHERE id = ?", (expense,))
            self.assertEqual(sum(r["planned_minor"] for r in plan.year_report(c, 2025)["categories"]), 0)
            self.assertEqual(plan.personal_limits(c, "2026-12-15")[0]["2025-01"][str(expense)], 0)
            # Önceki sürümde kaydedilen toplam farklıysa rapor onu korumalı.
            c.execute("UPDATE categories SET sort_order = -4 WHERE id = ?", (reserve,))
            c.execute("UPDATE year_closings SET allocated_minor = 1, leftover_minor = 1 WHERE year = 2025")
            self.assertEqual(sum(r["planned_minor"] for r in plan.year_report(c, 2025)["categories"]), 1)


class HistoryTests(DirectCase):
    def test_transfer_across_account_batches_preserves_total(self):
        with db.database() as c:
            c.executemany("INSERT INTO accounts(id, name, kind, track_balance, opening_date, opening_balance_minor)"
                          " VALUES (?, ?, 'banka', 1, '2024-01-01', 10000)",
                          [(i, f"Banka {i}") for i in range(1, 402)])
            member = self.add(c, "members", name="Elif")
            self.add(c, "transactions", title="Virman", transaction_type="transfer", member_id=member,
                     account_id=1, target_account_id=401, transaction_date="2026-02-10", amount_minor=10)
            points = networth.net_worth(c, "2026-12-10")["all"]
            self.assertEqual([p["total_minor"] for p in points], [4_010_000] * 24)

    def test_opening_dates_before_and_inside_the_window(self):
        with db.database() as c:
            member = self.add(c, "members", name="Elif")
            bank = self.add(c, "accounts", name="Banka", kind="banka", track_balance=True,
                            opening_date="2023-01-01", opening_balance_minor=1000)
            card = self.add(c, "accounts", name="Kart", kind="kredi_karti", track_balance=True,
                            opening_date="2025-01-15", opening_balance_minor=-300)
            for day in ("2024-12-31", "2025-01-14", "2025-01-15", "2026-12-16"):
                self.add(c, "transactions", transaction_type="transfer", title="Ödeme", transaction_date=day,
                         member_id=member, account_id=bank, target_account_id=card, amount_minor=100)
            points = networth.net_worth(c, "2026-12-15")["all"]
            self.assertEqual(len(points), 24)
            self.assertEqual(points[0]["started"], ["Kart"])
            for point in points:
                self.assertEqual((point["cash_minor"], point["cards_minor"], point["total_minor"]), (700, -200, 500))

    def test_historical_rates_splits_and_same_day_prices(self):
        with db.database() as c:
            c.executescript("""
                INSERT INTO assets(id, name, asset_type, currency) VALUES (1, 'Fon', 'fon', 'USD');
                INSERT INTO investment_trades(asset_id, trade_type, trade_date, quantity_micro, price_minor, fx_rate_micro) VALUES
                    (1, 'buy', '2024-02-02', 1000000, 100, 30000000),
                    (1, 'bonus', '2024-03-01', 1000000, 0, 1000000),
                    (1, 'merge', '2024-04-01', 1000000, 0, 1000000),
                    (1, 'sell', '2024-05-01', 500000, 200, 40000000),
                    (1, 'sell', '2024-07-01', 500000, 300, 50000000);
                INSERT INTO asset_prices(asset_id, price_date, price_minor) VALUES
                    (1, '2024-02-28', 120), (1, '2024-04-01', 150), (1, '2024-05-01', 220);
                INSERT INTO fx_rates(currency, rate_date, rate_micro) VALUES
                    ('USD', '2024-03-31', 31000000), ('USD', '2024-06-16', 60000000);
            """)
            points = networth.net_worth(c, "2024-06-15")["all"]
            self.assertEqual([p["date"] for p in points], ["2024-02-29", "2024-03-31", "2024-04-30", "2024-05-31", "2024-06-15"])
            self.assertEqual([p["total_minor"] for p in points], [3600, 3720, 4650, 4400, 4400])
            for point in points:
                self.assertEqual(investments.portfolio(c, point["date"])["value_minor"], point["total_minor"])
            self.assertEqual(investments.portfolio(c, "2024-06-15")["fx_latest"]["USD"]["rate_micro"], 31_000_000)

    def test_fractional_foreign_market_value_rounds_once_without_changing_cash_cost(self):
        with db.database() as c:
            c.execute("INSERT INTO assets(id, name, asset_type, currency) VALUES (1, 'Fractional asset', 'kripto', 'USD')")
            c.execute("""INSERT INTO investment_trades(asset_id, trade_type, trade_date, quantity_micro, price_minor,
                         price_e10, fx_rate_micro) VALUES (1, 'buy', '2026-01-15', 23456, 98765, 9876543212345, 27500123)""")
            trade = dict(c.execute("SELECT * FROM investment_trades").fetchone())
            self.assertEqual(investments.trade_cash_minor(trade), -2317)  # kaydedilen USD sent tutarı
            self.assertEqual(investments.to_try(-investments.trade_cash_minor(trade), trade["fx_rate_micro"]), 63718)
            holding = investments.portfolio(c, "2026-02-15")["assets"][0]
            # 0.023456 * 987.6543212345 USD * 27.500123 TRY/USD, round only final TRY cents.
            self.assertEqual(holding["value_minor"], 63708)
            self.assertEqual(holding["cost_minor"], 63718)
            self.assertEqual(holding["unrealized_minor"], -10)
            points = networth.net_worth(c, "2026-02-15")["all"]
            self.assertEqual(points[-1]["total_minor"], 63708)
            self.assertEqual(dict(c.execute("SELECT * FROM investment_trades").fetchone()), trade)

    def test_visible_lines_sum_to_portfolio_and_missing_fx_is_not_zero(self):
        with db.database() as c:
            for number in (1, 2):
                c.execute("INSERT INTO assets(id, name, asset_type, currency) VALUES (?, ?, 'etf', 'EUR')",
                          (number, f'Tiny EUR {number}'))
                c.execute("""INSERT INTO investment_trades(asset_id, trade_type, trade_date, quantity_micro,
                             price_minor, fx_rate_micro) VALUES (?, 'buy', '2026-01-15', 100, 100, 40000000)""", (number,))
            c.execute("INSERT INTO assets(id, name, asset_type, currency) VALUES (3, 'Missing GBP', 'etf', 'GBP')")
            c.execute("INSERT INTO asset_prices(asset_id, price_date, price_minor) VALUES (3, '2026-02-01', 100)")
            result = investments.portfolio(c, "2026-02-15")
            by_id = {row["asset_id"]: row for row in result["assets"]}
            self.assertEqual([by_id[i]["value_minor"] for i in (1, 2)], [0, 0])  # her kalem 0,4 kuruş
            self.assertEqual(result["value_minor"], 0)  # toplam ekranda görünen kalemlerin toplamıdır
            self.assertEqual(investments.market_value_minor(200, 10_000_000_000, 40_000_000), 1)
            self.assertIsNone(by_id[3]["fx_rate_micro"])
            self.assertIsNone(by_id[3]["value_minor"])
            self.assertEqual(networth.net_worth(c, "2026-02-15")["all"][-1]["total_minor"], 0)

    def test_valuation_uses_only_fx_known_for_each_date(self):
        with db.database() as c:
            c.execute("INSERT INTO assets(id, name, asset_type, currency) VALUES (1, 'Fractional USD', 'etf', 'USD')")
            c.execute("""INSERT INTO investment_trades(asset_id, trade_type, trade_date, quantity_micro, price_minor,
                         price_e10, fx_rate_micro) VALUES (1, 'buy', '2026-01-15', 23456, 98765, 9876543212345, 27500123)""")
            c.execute("INSERT INTO fx_rates(currency, rate_date, rate_micro) VALUES ('USD', '2026-06-01', 30000000)")
            c.execute("INSERT INTO fx_rates(currency, rate_date, rate_micro) VALUES ('USD', '2026-12-31', 32000000)")
            original = dict(c.execute("SELECT * FROM investment_trades").fetchone())
            for day, rate, rate_date, expected in (("2026-02-15", 27500123, "2026-01-15", 63708),
                                                    ("2026-06-30", 30000000, "2026-06-01", 69499),
                                                    ("2026-12-31", 32000000, "2026-12-31", 74133)):
                row = investments.portfolio(c, day)["assets"][0]
                self.assertEqual((row["value_minor"], row["fx_rate_micro"], row["fx_date"], row["cost_minor"]),
                                 (expected, rate, rate_date, 63718))
            self.assertEqual(original, dict(c.execute("SELECT * FROM investment_trades").fetchone()))

    def test_history_query_count_does_not_grow_with_assets_or_months(self):
        with db.database() as c:
            def count():
                queries = []
                c.set_trace_callback(queries.append)
                try:
                    points = networth.net_worth(c, "2026-12-15")["all"]
                finally:
                    c.set_trace_callback(None)
                return len(queries), len(points)

            def add_asset(number, day):
                account = self.add(c, "accounts", name=f"Hesap {number}", kind="yatirim", opening_date=day, track_balance=True)
                asset = self.add(c, "assets", name=f"Fon {number}", asset_type="fon", currency="USD", account_id=account)
                self.add(c, "trades", asset_id=asset, trade_type="buy", trade_date=day,
                         quantity_micro=1_000_000, price_minor=100, fx_rate_micro=30_000_000)

            add_asset(1, "2026-12-01")
            queries, months = count()
            self.assertEqual(months, 1)
            for number in range(2, 15):
                add_asset(number, "2024-01-01")
            self.assertEqual(count(), (queries, 24))
