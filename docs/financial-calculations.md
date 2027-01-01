# Financial calculations

[English](financial-calculations.md) | [Türkçe](financial-calculations.tr.md) · [Home](../README.md)

## Calculation rules

- Amounts are represented in integer minor units; allocation percentages use basis points. Distribute rounding remainders by the largest fractional share, breaking ties by category order. If allocations total less than 100%, distribute only the allocated share.
- Annual plans use expected income; closure uses realized in-budget income. Deduct fixed personal limits before dividing the remaining category allocation. Closed years preserve their recorded allocations and limits.
- Historical net worth starts with opening balances and prior movements. Account visibility is determined before aggregation, and each month's net movements are applied once.
- Portfolio trades are processed by date and record ID. Future trades do not affect today's holdings. A same-day market price takes priority over the trade price; a split adjusts only earlier prices.
- Market valuation multiplies quantity, precise price and exchange rate before rounding to the nearest reporting minor unit, with halves away from zero. Cash movements retain their actual stored amounts. Portfolio totals sum displayed per-asset values without a second rounding. Missing rates do not become zero or one.
- Reads use the current ledger; a later edit changes subsequent calculations, not earlier stored transaction rates.

## Simple interest

The owner of an eligible tracked personal term deposit or credit card enters principal, annual rate, 360/365/366-day basis and start/end dates. Deposit withholding is optional. Shared treasury, unowned accounts and term deposits linked to investments are excluded.

The start is inclusive and end exclusive; no accrual beyond maturity. Deposit interest uses principal × annual rate × days / day basis and requires sufficient balance each day. Card interest uses eligible overdue statement principal, reduced by subsequent payments, income and refunds. New spending does not increase that principal. Previously included interest on eligible overdue statements is excluded; interest posted to a statement not yet due is not deducted again. Compounding and variable-rate accrual are unsupported.

Preview does not alter balances. Explicit posting revalidates owner, permissions, period, eligible category and amount, and requires the posting year to be open. A period that started in a closed year can still be posted; the entry belongs to the posting year and the closed year stays unchanged. A card posting becomes an expense; net deposit interest is outside-budget income. Gross, withholding and net values remain linked to the recorded entry. Overlapping periods, duplicates and edits/deletions of posted interest are disallowed.

Automatic posting requires separate, explicit consent from the currently authenticated owner for one future maturity. It is off by default, can process at most seven days late, and uses the actual posting date. An invalid principal or changed financial rule stops posting. If the posting year is closed, the authorization waits and posts once if the year is reopened within the seven days. Manual posting completes the same period without duplication. In-app restore clears automatic consent.

## Technical references

- [Actual Budget](https://github.com/actualbudget/actual/blob/91cc5b4b8bf684da45771080185f5bcb02435580/packages/loot-core/src/shared/util.ts): integer money representation.
- [Firefly III](https://github.com/firefly-iii/firefly-iii/blob/6534e32814746d805f75b5839fdfee974dd19068/app/Repositories/Account/AccountTasker.php): account balance periods.
- [Sure](https://github.com/we-promise/sure/blob/848e6282014cbbe9e20a6d8270a69d0a2a99739b/app/models/balance_sheet/net_worth_series_builder.rb): net worth history.
- [Wealthfolio](https://github.com/wealthfolio/wealthfolio/blob/9de018c185a27e31bad5def2b023323004baf166/docs/architecture/portfolio-engine.md): separation of trades and valuation.
- [Ghostfolio](https://github.com/ghostfolio/ghostfolio/blob/c0db7a11cfe70b8708d1660a1c99eb565b8a42ce/apps/api/src/services/portfolio/calculator/portfolio-calculator.ts): dated market values.

See [Architecture](architecture.md) for the data model and [Account currencies](account-currencies.md) for FX semantics.
