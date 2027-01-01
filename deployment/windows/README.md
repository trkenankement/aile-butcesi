# Windows installation

[English](README.md) | [Türkçe](README.tr.md) · [Home](../../README.md)

Windows 10 or 11, 64-bit. The package includes Python and installs for the current user without administrator privileges.

[Code signing policy](../../docs/code-signing.md) · [Privacy policy](../../docs/privacy.md)

## Download and run

Choose a file from [Releases](https://github.com/trkenankement/aile-butcesi/releases).

| File | Use |
|---|---|
| `aile-butcesi-…-windows-kurulum.exe` | Installer with optional shortcuts, startup and phone access |
| `aile-butcesi-…-windows.zip` | Portable; extract the entire ZIP and double-click Aile Butcesi |

The installer is unsigned. Compare the downloaded SHA-256 digest with the release information. A launcher window starts the service and opens the browser. Closing the launcher stops the app. Starting again opens the existing instance.

## Offline and local network access

The standard shortcut listens on `127.0.0.1` only and does not query market providers. Enter prices and rates manually. Phone access is a separate option and does not authorize market queries; use the installer option or **Aile Butcesi - telefondan da ac** shortcut. Only grant firewall access to private networks. The network connection uses HTTP, so use it only at home.

To explicitly enable market queries for one launch, close the app and run from the program directory:

```powershell
.\python\python.exe -I -B -X utf8 baslat.py --piyasa
```

Rates, prices and inflation may be obtained from the providers in the [privacy policy](../../docs/privacy.md), without transmitting balances or transaction records.

## Data, updates and removal

Records and backups are located in `%LOCALAPPDATA%\AileButcesi`. Save open forms and close the application before installing updates or uninstalling. Install a new installer or extract the new ZIP. Neither update nor uninstall removes the data directory. Keep external backups.

For a source installation, export JSON as administrator, close it, complete initial setup in the package and restore the exported file. The package uses a separate data directory.

If the administrator password is forgotten, use the **Yonetici sifresini sifirla** launcher. It starts the local recovery process, displaying the recovery code; complete password reset through the application's login screen. Records are not deleted.

## Build the package

Python 3.11+ and internet access are required. Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) to build the installer.

```bash
python deployment/windows/paketle.py
```

From the repository root in PowerShell:

```powershell
$surum = python -c "import sys; sys.path.insert(0, 'app/src/server'); import config; print(config.APP_VERSION)"
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" "/DSurum=$surum" "/DKaynak=$PWD\dist\windows\AileButcesi" "/O$PWD\dist" deployment\windows\kurulum.iss
```

The packaged Python comes from the official Python Software Foundation NuGet distribution, with version and digest pinned in `paketle.py`.
