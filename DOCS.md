# Aile Bütçesi

[English](DOCS.md) | [Türkçe](https://github.com/trkenankement/aile-butcesi/blob/main/DOCS.tr.md)

Family income, expenses, accounts, savings and investments. Records stay on this Home Assistant device.

## Getting started

Start the app and open its web interface or sidebar entry. The first person to enter their name and password becomes an administrator. Set up the household, add members and their accounts, and assign roles under Family and Accounts. The default Member role cannot change household settings; Limited Member sees only their own records and spending limit.

Choose English or Turkish and the reporting currency at setup. The currency cannot be changed after monetary records exist.

## Moving records

Export JSON as administrator on the source installation. On the destination, complete setup with the same administrator name and import the file through Settings → Restore from file. The destination's records are replaced. Passwords and PINs are not transferred through JSON; issue new member access codes.

## Data and backups

- The database and application backups are in `/data` (`aile-butcesi.sqlite3` and `yedekler/`).
- Uninstalling the app removes that directory, including backups. Export or make a Home Assistant backup beforehand. Updating or restarting does not delete records.
- Home Assistant backs up the data directory. While that backup runs, the app remains open and allows reading, but new logins and writes are paused. Retry when the backup finishes.
- The app also makes daily backups available in Settings.

## Security

Access is through Home Assistant Ingress only; no separate listening port is exposed. Application login is required even after Home Assistant authentication.

Optional encryption protects the database and backups. An administrator must unlock the database after restart unless automatic unlocking is selected. Keep the recovery key outside the device. PIN guessing is rate-limited. Recovery from an inaccessible database is available from the local recovery screen using a valid backup and the required recovery credentials.

## Administrator password recovery

Use the app configuration option to reset the administrator account and restart. The app log shows the administrator name and a recovery code. Select that name at login and complete the reset. Turn the reset option off afterward. Records remain intact. An administrator may reset a member's forgotten PIN from the application.

[User guide](docs/user-guide.md) · [Home Assistant installation](deployment/home-assistant-addon/README.md) · [Privacy policy](docs/privacy.md)
