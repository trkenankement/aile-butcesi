"""Hesap para birimi ve iki bacaklı transfer için saf hesap regresyonları."""
from __future__ import annotations

import sys
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "server"))

from access import ApiError
from account_currency import DatedRate, convert_minor, quote_transfer
from fields import MAX_AMOUNT_MINOR, MAX_SCALED

DAY = "2026-01-02"
RATE = DatedRate(32_000_000, DAY)


class AccountCurrencyTests(unittest.TestCase):
    def quote(self, **overrides):
        data = dict(source_currency="USD", target_currency="TRY", reporting_currency="TRY",
                    transaction_date=DAY, source_minor=10_000, target_minor=320_000,
                    transfer_rate=RATE, source_reporting_rate=RATE,
                    source_opening_date="2025-01-01", target_opening_date="2025-01-01")
        return quote_transfer(**{**data, **overrides})

    def test_native_legs_and_reporting(self):
        quote = self.quote()
        self.assertEqual((quote.native_debit_minor, quote.native_credit_minor), (-10_000, 320_000))
        self.assertEqual((quote.source_reporting_minor, quote.target_reporting_minor), (320_000, 320_000))
        self.assertEqual(quote.reporting_difference_minor, 0)
        self.assertEqual(quote.transfer_rate.rate_date, DAY)

    def test_execution_spread_visible_not_budget_income(self):
        quote = self.quote(source_reporting_rate=DatedRate(33_000_000, DAY))
        self.assertEqual((quote.source_reporting_minor, quote.target_reporting_minor), (330_000, 320_000))
        self.assertEqual(quote.reporting_difference_minor, -10_000)

    def test_same_currency_legacy(self):
        for unit in ("TRY", "USD", "EUR", "GBP"):
            with self.subTest(unit=unit):
                quote = quote_transfer(source_currency=unit, target_currency=unit, reporting_currency=unit,
                                       transaction_date=DAY, source_minor=101)
                self.assertEqual((quote.native_debit_minor, quote.native_credit_minor), (-101, 101))
                self.assertEqual(quote.reporting_difference_minor, 0)

    def test_same_foreign_currency_requires_reporting_and_reuses_equal_rate(self):
        quote = self.quote(target_currency="USD", target_minor=10_000, transfer_rate=None)
        self.assertEqual(quote.target_reporting_rate, RATE)
        self.assertEqual(quote.reporting_difference_minor, 0)
        with self.assertRaises(ApiError):
            self.quote(target_currency="USD", target_minor=10_000, transfer_rate=None,
                       target_reporting_rate=DatedRate(31_000_000, DAY))

    def test_two_foreign_currencies_in_third_reporting_currency(self):
        quote = self.quote(source_currency="EUR", target_currency="USD", reporting_currency="GBP",
                           source_minor=1_000, target_minor=1_200,
                           transfer_rate=DatedRate(1_200_000, DAY),
                           source_reporting_rate=DatedRate(840_000, DAY),
                           target_reporting_rate=DatedRate(700_000, DAY))
        self.assertEqual((quote.native_debit_minor, quote.native_credit_minor), (-1000, 1200))
        self.assertEqual((quote.source_reporting_minor, quote.target_reporting_minor), (840, 840))

    def test_missing_explicit_input(self):
        for key in ("transfer_rate", "source_reporting_rate", "target_minor"):
            with self.subTest(key=key), self.assertRaises(ApiError):
                self.quote(**{key: None})
        with self.assertRaises(ApiError):
            self.quote(target_currency="EUR", target_minor=8_000, transfer_rate=DatedRate(800_000, DAY))

    def test_unmatched_target_and_nonunit_identity(self):
        with self.assertRaises(ApiError):
            self.quote(target_minor=320_001)
        with self.assertRaises(ApiError):
            self.quote(target_currency="USD", target_minor=20_000, transfer_rate=DatedRate(2_000_000, DAY))

    def test_bad_amounts(self):
        for key in ("source_minor", "target_minor"):
            for value in (0, -1, True, 1.5, "100", MAX_AMOUNT_MINOR + 1):
                with self.subTest(key=key, value=value), self.assertRaises(ApiError):
                    self.quote(**{key: value})

    def test_bad_rates(self):
        for value in (0, -1, True, 1.2, "32000000", MAX_SCALED + 1):
            with self.subTest(value=value), self.assertRaises(ApiError):
                self.quote(transfer_rate=DatedRate(value, DAY))
        with self.assertRaises(ApiError):
            self.quote(transfer_rate=32_000_000)

    def test_invalid_dates(self):
        for day in ("2026-1-2", "2026-02-30", "1999-12-31", None, "2026-01-03"):
            with self.subTest(day=day), self.assertRaises(ApiError):
                self.quote(transfer_rate=DatedRate(32_000_000, day))
        for key in ("source_opening_date", "target_opening_date"):
            with self.subTest(key=key), self.assertRaises(ApiError):
                self.quote(**{key: "2026-01-03"})
        with self.assertRaises(ApiError):
            self.quote(transaction_date="2026-02-30")
        self.assertEqual(self.quote(transfer_rate=DatedRate(32_000_000, "2026-01-01")).target_minor, 320_000)

    def test_invalid_currency(self):
        for key in ("source_currency", "target_currency", "reporting_currency"):
            for unit in ("JPY", "", None, [], "usd"):
                with self.subTest(key=key, unit=unit), self.assertRaises(ApiError):
                    self.quote(**{key: unit})

    def test_half_minor_unit_rounds_away_from_zero(self):
        for amount, expected in [(1, 1), (3, 2), (-1, -1), (-3, -2), (0, 0)]:
            self.assertEqual(convert_minor(amount, "USD", "EUR", DAY, DatedRate(500_000, DAY)), expected)

    def test_rate_rounded_to_six_decimals_accepts_the_real_bank_amounts(self):
        """42.300 TRY ile 1.000 USD alındı: 6 ondalıklı hiçbir kur kuruşu kuruşuna 1.000 vermez."""
        buy = dict(source_currency="TRY", target_currency="USD", target_reporting_rate=DatedRate(42_300_000, DAY), source_reporting_rate=None)
        for source, target, rate in ((4_230_000, 100_000, 23_641), (2_115_000, 50_000, 23_641), (423_000, 10_000, 23_641)):
            with self.subTest(source=source):
                quote = self.quote(**buy, source_minor=source, target_minor=target, transfer_rate=DatedRate(rate, DAY))
                self.assertEqual((quote.native_debit_minor, quote.native_credit_minor), (-source, target))
                self.assertEqual(quote.reporting_difference_minor, 0)
        for target, rate in ((100_000, 23_640), (100_000, 23_642), (100_010, 23_641), (99_990, 23_641)):
            with self.subTest(target=target, rate=rate), self.assertRaises(ApiError):
                self.quote(**buy, source_minor=4_230_000, target_minor=target, transfer_rate=DatedRate(rate, DAY))
        with self.assertRaises(ApiError):  # aynı para biriminde tutarlar bire bir aynıdır
            self.quote(target_currency="USD", source_minor=10_000_000, target_minor=10_000_001, transfer_rate=None)

    def test_return_is_immutable_and_overflow_rejected(self):
        with self.assertRaises(FrozenInstanceError):
            self.quote().target_minor = 9
        with self.assertRaises(ApiError):
            convert_minor(MAX_AMOUNT_MINOR, "USD", "TRY", DAY, RATE)
        with self.assertRaises(ApiError):
            self.quote(source_minor=1, target_minor=1, transfer_rate=DatedRate(1, DAY))

    def test_integer_rounding_for_many_synthetic_values(self):
        for amount in range(-100, 101):
            for rate in (1, 50_001, 333_333, 500_000, 999_999, 1_500_000, 42_000_000):
                got = convert_minor(amount, "USD", "TRY", DAY, DatedRate(rate, DAY))
                expected = (abs(amount) * rate + 500_000) // 1_000_000
                self.assertEqual(got, expected if amount >= 0 else -expected)


if __name__ == "__main__":
    unittest.main()
