# Aile Bütçesi 3.0

[English](README.md) | [Türkçe](README.tr.md)

<img align="right" src="assets/branding/fbm-mark.svg" alt="FBM coat of arms" width="96">

A private, local-first family budget manager. Track income, expenses, credit cards, shared accounts, savings goals and investments without connecting to your bank. Your records remain on the device where the application runs.

[Download for Windows](https://github.com/trkenankement/aile-butcesi/releases/latest) · [User guide](docs/user-guide.md) · [Release notes](CHANGELOG.md) · [Code signing policy](docs/code-signing.md) · [Privacy policy](docs/privacy.md)

## Features

- Monthly budgets, annual plans, spending limits and what-if scenarios.
- Personal and shared accounts, credit cards, instalments, refunds, recurring payments and payment calendar.
- Savings goals, family treasury, investments and multi-currency bank or cash accounts.
- Reports, CSV and Excel export, JSON/SQLite backups and restore.
- Household roles, private sharing, optional two-factor authentication, database encryption and local data health checks.
- English and Turkish interface. Windows runs offline by default; local network access and market data are independent options.

## Installation

### Windows

Windows 10 or 11 (64-bit); no separate Python installation is required. Download the installer or portable ZIP from [Releases](https://github.com/trkenankement/aile-butcesi/releases). Extract the complete ZIP and launch **Aile Butcesi** for portable use. The Windows installer is unsigned; verify the SHA-256 digest listed with the release. See the [Windows guide](deployment/windows/README.md).

### Home Assistant

Home Assistant OS on 64-bit ARM or x86-64. Open **Settings → Apps → App store → Repositories**, add:

```text
https://github.com/trkenankement/aile-butcesi
```

Choose **Aile Bütçesi → Install → Start**. The image is built locally on first installation. See the [Home Assistant guide](deployment/home-assistant-addon/README.md).

### Docker

On a Linux server or NAS with Docker and Compose:

```bash
git clone https://github.com/trkenankement/aile-butcesi.git
cd aile-butcesi/deployment/docker
docker compose up -d --build
```

Open `http://SERVER-IP:8765` from your trusted home network. For HTTPS, configuration and backups, see the [Docker guide](deployment/docker/README.md).

## Getting started

1. Create the administrator account and select the household name, language and reporting currency.
2. Add members and expected monthly income.
3. Add accounts and credit cards, including opening balances where tracked.
4. Set category allocations in Annual Plan and record your first transaction.
5. Issue member access codes or approve join requests.

The household currency is locked after monetary data is recorded. A member's permissions and sharing choice govern what other members can see. Administrators can access all records. See the [user guide](docs/user-guide.md) for details.

## Data and privacy

Records reside in a local SQLite database: `%LOCALAPPDATA%\AileButcesi` on Windows, `/data` on Docker/Home Assistant, or `local-data/` for a source installation. The app creates regular backups; keep a separate copy.

Database and backup encryption is optional. Store your recovery key away from the device; losing it and all administrator passwords makes encrypted data unrecoverable. JSON, CSV and Excel exports are unencrypted. Excel is for analysis; use JSON or SQLite backups for restoration. See [Privacy](docs/privacy.md) and [two-factor authentication](docs/two-factor-authentication.md).

## Development

Python 3.11+; install dependencies from the locked requirements file.

```bash
python -m pip install --only-binary=:all: --require-hashes -r app/requirements.txt
python app/src/server/server.py
```

Open `http://127.0.0.1:8765`. For a separate example household, use `python app/src/server/demo.py` (port 8766).

```bash
python -m unittest discover -s app/tests
node --test app/tests/web.test.mjs
npm ci --ignore-scripts --prefix app/tests/ekran
npm test --prefix app/tests/ekran
```

| Path | Purpose |
|---|---|
| `app/src/server` | Python server, financial logic and access control |
| `app/src/web` | Browser interface and bundled assets |
| `app/migrations` | Database schema and upgrade migrations |
| `app/tests` | Automated tests and example fixtures |
| `deployment` | Windows, Docker and Home Assistant packaging |
| `.github` | CI, release workflow and supporting scripts |
| `docs` | [Documentation](docs/user-guide.md), [architecture](docs/architecture.md), [financial calculations](docs/financial-calculations.md) and [account currencies](docs/account-currencies.md) |

## License and dependencies

[MIT](LICENSE). The interface includes [Tabler](https://github.com/tabler/tabler) and [Tabler Icons](https://github.com/tabler/tabler-icons) (MIT), and [Source Sans 3](https://github.com/adobe-fonts/source-sans) (OFL), bundled for local use. Their license notices are in `app/src/web/vendor/`. Additional distribution notices are in `app/src/UCUNCU-TARAF.txt`.
