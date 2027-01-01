# Architecture and data model

[English](architecture.md) | [Türkçe](architecture.tr.md) · [Home](../README.md)

## Application

The application runs a single Python HTTP server and a browser interface. Production JavaScript is bundled and does not require a build step or external runtime dependencies. Records are stored in SQLite. Optional encryption uses the existing SQLCipher and cryptographic dependencies.

| Path | Responsibility |
|---|---|
| `app/src/server/` | API, authorization, database, financial calculations, backup and recovery |
| `app/src/web/` | Pages, shared UI code, translations, styles and local assets |
| `app/migrations/` | Ordered database schema migrations |
| `app/tests/` | Unit, integration, UI and package tests with fixtures |
| `deployment/` | Distribution and installation files |

`AILE_BUTCESI_DATA_DIR` controls the data directory and `AILE_BUTCESI_PORT` the port (default 8765). Schema migrations are executed in order after a backup and tracked via `PRAGMA user_version`. A database with a newer unsupported schema is not opened.

| Deployment | Data | Access |
|---|---|---|
| Windows | `%LOCALAPPDATA%\AileButcesi` | Local computer; optional local network |
| Docker | `aile-veri` volume, `/data` | Trusted network; optional HTTPS |
| Home Assistant | `/data` | Ingress |
| Source | `local-data/` | Local computer by default |

## Data model (schema 47)

| Tables | Responsibility |
|---|---|
| household | Name, setup state, reporting currency, market-data and session preferences |
| members, roles | Member profiles, access roles, sharing and credential metadata |
| member_incomes | Effective-dated monthly income expectations |
| accounts | Owner, type, tracked balance, opening amount and date, card limit and statement dates, currency and interest rule |
| account_activity | Effective-dated account activity and historic visibility |
| categories | Type, allocation percentage, ordering and activity |
| transactions | Income, expense, transfer, refunds, splits and instalments, related IDs, dates, native/reporting amounts and rates |
| recurring | Rule, schedule, member/account/category, next occurrence and version |
| year_closings, plan_rates, plan_limits | Closed-year snapshots and frozen allocations |
| kasa_expectations, member_limits | Effective-dated treasury expectations and personal limits |
| goals, goal_entries | Targets and manual contributions |
| assets, investment_trades, asset_prices, fx_rates | Holdings, dated trades, prices and exchange rates |
| inflation_rates | Yearly inflation for report comparisons |
| scenarios, scenario_rules | Income and category-cut assumptions |
| interest_postings | Interest periods, posting metadata and linked transactions |

The API enforces ownership, dated balances, valid record relationships, fixed-point amount bounds, open-year restrictions and record version checks. In-use members, accounts and categories are made inactive rather than removing historic references.

## Financial behavior

- Transfers debit and credit accounts without counting as budget income or expense. Card repayments are separate from purchases. Refunds reduce expenses and can be linked to the originating expense.
- Tracked balances include opening balance and valid movements on or after the opening date. Future-dated items do not alter today's balance. Unknown balances are not treated as money available for automatic transfers.
- A card statement uses its closing date; repayments reduce the outstanding amount. Instalment amounts are split into whole minor units with the remainder applied consistently; later instalments remain in credit-limit exposure calculations.
- Household budget uses recorded or expected income as appropriate for the period. Outside-budget income is visible in reporting but does not fund category allocation. Closing a year freezes its relevant rates and limits.
- Treasury contributions track transfers into treasury and incoming receipts. Treasury-to-treasury transfer is not a second contribution.
- A linked goal reflects its account balance; a manual goal maintains its own entries. Investment trades and market valuation use separate cash and asset calculations.
- Historical net worth uses dated balances and prices; unknown FX values remain unavailable. See [Financial calculations](financial-calculations.md) and [Account currencies](account-currencies.md).

## API conventions

The HTTP API handles session and member settings, transaction records, recurring rules, accounts/categories, portfolio, goals, scenarios, reports, year closing, interest and backup operations. The application uses request keys to prevent duplicate submissions; keys and undo state are transient. Edits and deletion that depend on a record version reject stale requests instead of overwriting newer values.

The sign-in page accepts at most 10 pending join requests. Permissions apply server-side. Hiding a page in the browser is a convenience, not an authorization control. Private personal data is filtered for non-authorized viewers; they may receive relevant aggregate category totals without private row details. Administrators can see household records, while account/card ownership and active member login rules constrain changes.

## Backups and recovery

Backups are created on startup as needed, daily during operation, before migration, before restoration and on request. Automatic retention keeps 30 recent daily backups and the first of each month for 24 months. Manually created backups are retained until explicitly removed.

Home Assistant backup hooks temporarily pause writes and new logins while reads continue. Restore stages and validates the supplied data in a separate database; validation failure leaves the current database intact. JSON export excludes login metadata, security events and pending join requests. XLSX and CSV are analysis formats and are not database restores.

If a database cannot be opened, the local recovery screen offers available backups; network-enabled and Home Assistant recovery require an additional local recovery step. Do not assume an unreadable database is empty.

## Markets and security

Only the server contacts the market-data providers: TCMB, TEFAS, Yahoo Finance and CoinGecko. Price and rate records keep the provider and date; manually entered values for the same day are preserved. Missing or stale values are indicated. Windows defaults to offline access.

The server validates allowed hosts and request origin; trusted proxy settings are explicit, sessions use HttpOnly/SameSite cookies and remain in memory. Authenticated member roles and ownership protect reads and writes, and authentication attempts are rate-limited. Two-factor authentication and encryption are optional. Local logs do not contain transaction values, passwords or keys. See [Privacy](privacy.md) and [Two-factor authentication](two-factor-authentication.md).

The Turkish [technical reference](architecture.tr.md) also contains detailed field and API-contract tables. The implementation and automated tests are the authoritative source for exact contracts.
