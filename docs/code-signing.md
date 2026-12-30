# Code signing policy

**Status — 30 December 2026.** Aile Bütçesi is applying to the SignPath Foundation program. Version 2.2.0 and earlier Windows installers are unsigned. No certificate has been granted to this project. The following attribution applies only to future releases explicitly identified as signed under this program.

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

## Scope and responsibilities

Only the Aile Bütçesi Windows installer, `aile-butcesi-<version>-windows-kurulum.exe`, is proposed for signing. Python and other third-party binaries retain their upstream signatures, if any. They are excluded from individual signing requests. The portable ZIP, Home Assistant package and Docker images are outside the scope of this policy.

| Role | Responsible maintainer | Responsibility |
| --- | --- | --- |
| Author / committer | [@trkenankement](https://github.com/trkenankement) | Maintains the source, installer and build scripts. |
| Reviewer | [@trkenankement](https://github.com/trkenankement) | Reviews outside contributions, including automated dependency changes, before merging. |
| Signing approver | [@trkenankement](https://github.com/trkenankement) | Checks each release and manually approves or rejects each signing request. |

This is a single-maintainer project. Everyone with project access must use multi-factor authentication for GitHub and SignPath. External contributors have no signing authority.

## Release checks

1. Build from a version tag in the [public GitHub Actions workflow](../.github/workflows/surum.yml). The tag must match the version in the source. The build checks the pinned Python distribution and Python package hashes.
2. Check the installer product name (`Aile Bütçesi`) and product version against the release. Test the portable build, installation, upgrade and removal on Windows.
3. Before signing is enabled, configure SignPath to verify the build origin and restrict the artifact to this installer, product name and release version. The approver must check the commit, workflow run and test results for every request.
4. For a signed release, verify the resulting Windows Authenticode signature and publisher before publishing the file. Identify the signed file in the release notes. A failed signing request must never be labeled as signed.

Downloads and file digests are available on [GitHub Releases](https://github.com/trkenankement/aile-butcesi/releases). See the [privacy policy](privacy.md) and [SignPath Foundation terms](https://signpath.org/terms).

## Türkçe

2.2.0 ve önceki Windows kurulum dosyaları imzasızdır. SignPath Foundation programına başvuruyoruz. Kabul edilirse yalnızca projenin Windows kurulum dosyası için imza istenecek. Proje sahibi her isteği ayrı ayrı inceleyip onaylayacak. İmzalanan dosyalar sürüm notlarında belirtilecek. [Gizlilik politikası](privacy.md) uygulamanın kayıtları ve ağ bağlantılarını açıklar.
