# Account currencies

[English](account-currencies.md) | [Türkçe](account-currencies.tr.md) · [Home](../README.md)

## Supported scope

- Personal tracked bank/cash accounts support TRY, USD, EUR and GBP. Create foreign accounts with zero opening balance; record funds as income or a transfer. Existing records keep their numerical amounts when migrated.
- Record individual income/expenses and transfers between eligible accounts owned by the same member. Source and destination native amounts, transaction exchange rate, reporting amounts and dated rates are stored.
- Insufficient local balance, invalid or future rates, zero-rounded reporting amounts and inconsistent quotes are rejected. A change cannot leave a later dated balance negative.
- When both transfer amounts are entered, the rate fields are filled from them; a rate typed by hand is kept.
- A household-currency account with currency transfers keeps its owner, type, opening balance and opening date. If its balance is off, enter today's actual amount: only the opening balance shifts by the difference, transactions and rates stay unchanged.
- Deletion and undo affect both sides together. Foreign transactions are not edited in place.
- Local and household reporting amounts are displayed separately. Later rates do not rewrite historical transactions. Net worth is valued using the most recent valid rate on or before the valuation date. Missing rates are shown as unavailable, never zero or one.
- JSON/SQLite restore validates currency, ownership, amounts, dates and balance constraints. Excel includes local and reporting amounts separately.

## Limitations

Foreign credit cards, foreign shared accounts, linked goals/investments, foreign interest rules, cross-member FX transfers, refunds, instalments, split transactions, recurring FX movements and future-dated FX records are unsupported. Ordinary base-currency flows remain available. An existing base-currency recurring payment does not in itself block an eligible currency exchange. Changing the household reporting currency after monetary records exist requires a separate data conversion; an ordinary setting change is disallowed.

## Data representation

Migration `app/migrations/046_account_currency.sql` initializes accounts from the household currency and copies existing amounts without converting them. Legacy base-currency records may have empty FX metadata.

`amount_minor` holds the source reporting amount; `source_native_minor`, `target_native_minor` and `target_reporting_minor` have distinct meanings. Exchange rates are scaled to one million and use ISO dates; amounts are integer minor units. The transfer records both legs atomically. Valuation and execution differences are not recorded as ordinary budget income.
