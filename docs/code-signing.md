# Code signing policy

[English](code-signing.md) | [Türkçe](code-signing.tr.md) · [Home](../README.md)

The current Windows installer is unsigned. Aile Bütçesi is applying to the SignPath Foundation program. The attribution below applies only to a release explicitly identified as signed under this program; it does not indicate that a certificate has been granted.

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

## Scope and responsibilities

Only the Windows installer `aile-butcesi-<version>-windows-kurulum.exe` is proposed for signing. Bundled third-party binaries keep upstream signatures, if any. Portable ZIP, Home Assistant and Docker packages are outside this policy.

| Role | Maintainer | Responsibility |
|---|---|---|
| Author / committer | [@trkenankement](https://github.com/trkenankement) | Source, installer and builds |
| Reviewer | [@trkenankement](https://github.com/trkenankement) | Review changes before merge |
| Signing approver | [@trkenankement](https://github.com/trkenankement) | Approve or reject each signing request |

Project access requires MFA for GitHub and SignPath. Outside contributors have no signing authority.

## Release checks

1. Build from a version tag using the [GitHub Actions workflow](../.github/workflows/surum.yml). Verify that the source version matches the tag and that dependency hashes are pinned.
2. Verify installer product name and version, and test installation, upgrade, removal and portable use.
3. Configure signing to check build origin and restrict its scope to this product's installer. Review the commit, workflow and test results for each request.
4. For any signed release, verify Windows Authenticode signature and publisher before publishing. A failed signing request is never labeled signed.

Releases and digests are available on [GitHub Releases](https://github.com/trkenankement/aile-butcesi/releases). See [Privacy](privacy.md) and the [SignPath Foundation terms](https://signpath.org/terms).
