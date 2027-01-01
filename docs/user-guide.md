# User guide

[English](user-guide.md) | [Türkçe](user-guide.tr.md) · [Home](../README.md)

The app records financial activity manually; it does not connect to banks or execute actual transfers. Each page has an in-app help button.

## Setup

1. Enter your name and administrator password.
2. Select the household name, interface language and reporting currency.
3. Add members, expected income, bank/cash accounts and credit cards with opening balances where tracked.
4. Review category allocations in Annual Plan.
5. Record the first expense and issue access codes to other members.

To explore the app separately from your records, enable the example household under Settings → Demo data.

## Using each page

| Page | What to do |
|---|---|
| Overview | Inspect the selected month's income, spending, remaining budget and upcoming payments. Record or skip a recurring payment. |
| My Page | Review personal spending limits, accounts, cards and goals; choose sharing, theme, language, password and optional two-factor authentication. |
| Transactions | Record income, expenses, transfers, refunds, savings allocations and recurring transactions. Search/filter or undo a recent deletion. |
| Cards | Set statement date, due date and credit limit. Record a payment after paying the bank; this is not a second expense. Future instalments are included in limit checks. |
| Payment Calendar | View bills, rent, card payments, instalments and income. Mark a due payment recorded or skipped. Estimates subtract payments already made before the statement closes. |
| Family Treasury | Track shared-account balances and contributions. Allocate remaining funds to savings accounts. |
| Investments | Record holdings, purchases, sales, dividends, fees, prices and exchange rates. |
| Goals | Create goals with target amount and optional deadline. Link a tracked account or enter contributions manually. |
| Annual Plan | Adjust category percentages, personal limits and annual closures. |
| Scenarios | Estimate the effects of income changes and category cuts without changing the ledger. |
| Reports | Review annual income, expenses, prior year comparisons, inflation and net worth; export the selected year to CSV. |
| Family and Accounts | Manage members, roles, accounts, monthly expected income, access codes and individual category limits. |
| Settings | Manage backup/restore, Excel export, encryption, session timeout, hidden pages, demo data and data health. Excel headings follow the screen language. Administrator only. |

## Transactions and budget

| Activity | Record as |
|---|---|
| Groceries, bills, rent | Expense |
| Salary | Income |
| Bonus, inheritance or other one-time receipts | Income outside the budget, if not to be allocated |
| Credit card repayment | Pay debt from Cards |
| Contribution to family treasury | Transfer from personal to shared account |
| Money set aside | Savings or investment allocation |
| Returned purchase | Refund |

An outside-budget receipt appears in the account and reports but does not increase the budget or spending limits. Transfers change balances, not income or expenses. For a credit card, the purchase is the expense, not repayment. Refunds reduce expenses; linked refunds cannot exceed the purchase. Recorded transfers and card payments are subject to the applicable ownership, date and balance rules.

## Income and annual planning

Under Family and Accounts, set each member's recurring income. For a raise, enter the new amount and effective month. For different monthly income, enter the 12 amounts separately or paste a column into January. A temporary benefit can be specified for a number of months followed by zero. An empty amount for a selected month indicates income has ended.

These values are expectations; recorded salary is the actual income. A personal category is shared equally unless an administrator sets a member-specific amount; the remainder is shared among the other members.

Annual closure freezes the plan. If you choose to transfer unspent funds into a savings account dated December 31, the source must have a tracked and sufficient balance both then and now. If no eligible source exists, close without transfer or choose another valid source. No budget amount is carried into the next year; recurring payments and instalments continue. A closed year can be reopened.

## Card statements and recurring payments

A closing date and due date define the statement and repayment obligation. Pending payments and future instalments appear in Cards and the Payment Calendar. A statement not yet issued is an estimate based on entered transactions, less any payment made before the closing date.

Recurring rules offer Record or Skip rather than automatically adding payments. A rule retains its fixed day across shorter months. Check the amount and selected account before recording.

## Shared funds, goals and investments

The treasury includes accounts marked as shared treasury accounts. Contributions from a personal account and incoming receipts increase the treasury; withdrawals back to a member reduce their contribution. Transfers between treasury accounts do not count again. Expected monthly contributions are compared using their effective dates.

A goal can follow a tracked account's balance or manual goal entries. Manual goal entries do not transfer money between accounts. Mark achieved goals complete.

For investments, create an asset and enter initial purchases. On sales or dividends, select the receiving account in the record; do not add a second transfer. Correcting or deleting the record updates its related cash movement. Eligible market prices can be fetched from TEFAS, Yahoo Finance and CoinGecko; foreign exchange rates from TCMB. Gold prices, including Altın S1, are entered manually. On Windows, use manual prices or explicitly enable [market data](../deployment/windows/README.md).

## Foreign-currency accounts

Personal tracked bank or cash accounts support TRY, USD, EUR and GBP. A foreign-currency account opens at zero; record a deposit or transfer. Enter the actual native amount and dated exchange rate. Completed records retain their historical rate. Missing rates are shown as missing, never zero.

To exchange between currencies, select two eligible personal accounts owned by the same member. Use the actual amounts from the bank, with the transaction exchange rate to six decimal places. Accounts linked to goals or investments are excluded from this flow; recurring base-currency payments do not prevent otherwise eligible currency exchanges. Cross-member FX transfers, foreign credit cards, shared treasury, instalments, refunds, recurring FX transactions and future-dated FX transactions are not supported. Incorrect foreign transactions should be deleted and entered again. See [Account currencies](account-currencies.md).

## Interest

Enable the optional estimate on a term deposit or credit card. Supply principal, annual rate, dates, day basis and optional deposit withholding. The application uses simple interest and user-entered rates, not legal or bank-rate assumptions.

Preview interest before posting. Posting finalizes the period; the resulting entry cannot be directly edited or deleted. Automatic posting is optional, off by default, and must be authorized by the account owner for one future maturity. It can process up to seven days late using the actual recording date; after that, no automatic entry is made. Restoring inside the app disables automation consent. After restoring an external device or Home Assistant backup, review any consent before proceeding. See [Financial calculations](financial-calculations.md).

## Scenarios and reports

A scenario compares household or individual income reduction, optional extra income and category cuts. Activating it changes the comparison, not budget records. A fixed spending limit is displayed rather than cut automatically.

Reports include annual category and income totals, expenses net of refunds, and a prior-year comparison. If an annual inflation value is entered, the comparison adjusts amounts to the current year's purchasing power. Net worth is tracked balances plus investment value, less card debt. Missing FX values are indicated rather than silently treated as zero. Administrators can download a comprehensive XLSX workbook under Settings → Data and backups.

## Privacy, accounts and permissions

| Role | Access | Changes |
|---|---|---|
| Administrator | All data, including private records | Administration and authorized household changes |
| Full access | Household budget, treasury, investments, shared records | Household settings and shared funds within permissions |
| Member | Household budget, treasury, investments, shared records | Own records |
| Limited member | Own records and spending limits | Own records |

Private records are not visible to other members except administrators; budget-authorized members see aggregate category spending. A member may choose sharing under My Page. See [Two-factor authentication](two-factor-authentication.md) and [Privacy](privacy.md).

## Backup, encryption and data health

Download backups regularly and hold a separate copy. Enable database encryption if desired, and keep the recovery key securely away from the device. JSON, CSV and XLSX downloads are unencrypted; use backup/restore for database migration rather than XLSX.

Local record health checks report inconsistencies without modifying financial records. The application checks storage space before large backup, restore and encryption writes. These checks are local, with no telemetry. Select a suitable session timeout on shared computers. For a mobile shortcut, add the web app to the home screen from the browser menu.
