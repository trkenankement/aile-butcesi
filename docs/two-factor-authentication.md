# Two-factor authentication and security events

[English](two-factor-authentication.md) | [Türkçe](two-factor-authentication.tr.md) · [Home](../README.md)

## Enable and manage

Open My Page → Two-factor authentication. Confirm your PIN or administrator password, scan the QR code in an authenticator app (or enter the key), and enter the current six-digit code. Setup takes effect only after successful validation. No internet connection is needed to generate the codes.

Members with their own PIN or password, including members with the Administrator role, can enable 2FA. If using a legacy separate administrator account, use a member with the Administrator role for 2FA; confirm access before removing any obsolete login.

Recovery codes are displayed once. Store them separately from your phone. Each code is single-use. Regenerating the codes invalidates the old set. Disabling your own second factor requires your current credentials and a valid authenticator or recovery code. An authorized administrator can reset another member's second factor through Family and Accounts; users must then sign in again.

## Sessions

The second factor is requested only after successful password/PIN validation. Attempts are independently rate-limited; a code cannot be reused. Enabling/disabling 2FA closes other sessions for the member. The current verified session continues. Regenerating recovery codes does not close verified sessions. Administrator recovery of another member closes all that member's sessions. Server restart requires sign-in because sessions are kept in memory.

## Security events

Settings → Security log is available to authorized administrators. The log records security-event time, affected member, actor and device information for logins, lockouts, roles, authentication and backups. It does not record transaction amounts, passwords, PINs, TOTP secrets or recovery-code values.

## Storage and backups

The TOTP secret stays in the database; recovery-code hashes are stored instead of the codes. Database encryption is recommended when others can access local files. JSON exports and unencrypted downloaded backup copies exclude second factors and security events. Local backups and encrypted backup packages preserve their storage protections; ordinary in-app restore preserves authentication state on the destination. A complete device recovery may require a valid backup and the administrator's recovery key.

2FA is not a replacement for encrypted storage or regular backups.
