# Privacy policy

[English](privacy.md) | [Türkçe](privacy.tr.md) · [Home](../README.md)

## Data storage

Aile Bütçesi stores household member names, accounts, financial movements, budget plans, investments and backups on the computer or home server running the application. It does not connect to bank accounts or send financial records or usage analytics to the developer. A code signing service, if used, receives distribution artifacts, not personal budget files.

The Windows data path is `%LOCALAPPDATA%\AileButcesi`. Docker and Home Assistant use `/data`. Home Assistant backups may include app data. Where external copies are kept depends on your system.

- Roles, ownership and sharing determine application-level access. Administrators can view all records. Automated interest consent is stored locally; restoring a backup inside the app clears its consent.
- Session cookies, language and theme preferences and temporary form data may be stored in the browser. Sign out and close the tab on shared devices.
- Database and backup encryption is optional. JSON, CSV and XLSX downloads are unencrypted.
- Windows uninstall leaves records and backups intact. If you no longer want the data, manage the data directory, copies and browser site data separately.
- Server logs may include connection address, request path and status. Remove private information before sharing logs.

## Network connections

Windows is local-only by default, with market queries disabled. The separate local-network option uses HTTP; enable it only on a trusted network. Market data can be enabled for a launch with the documented `--piyasa` option. Docker, Home Assistant and direct source installations allow market queries by default. Automatic renewal, manual refresh, provider selection and inflation requests may initiate connections.

| Provider and privacy notice | Data requested |
|---|---|
| [TCMB](https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Bottom+Menu/Diger/KisiselVerilerinKorunmasi) | Exchange rates and inflation tables |
| [TEFAS / Takasbank](https://www.tefas.gov.tr/tr/kisisel-verilerin-korunmasi) | Fund price by code |
| [Yahoo Finance](https://legal.yahoo.com/us/en/yahoo/privacy/index.html) | Stock or ETF price by symbol |
| [CoinGecko](https://www.coingecko.com/en/privacy) | Cryptocurrency price by identifier and currency |

Providers may see the request IP address, client information and queried symbol or code. Queries do not transmit household member names, account balances, holdings or transaction history.

For general questions, use [GitHub Issues](https://github.com/trkenankement/aile-butcesi/issues). Do not publish private records, backups, passwords or recovery keys.
