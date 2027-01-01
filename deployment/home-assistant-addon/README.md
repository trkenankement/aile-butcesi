# Home Assistant installation

[English](README.md) | [Türkçe](README.tr.md) · [Home](../../README.md)

The app runs on Home Assistant OS on 64-bit ARM (`aarch64`) or x86-64 (`amd64`). Use only one of the following installation methods; each has its own data directory.

## Repository installation (recommended)

1. Open **Settings → Apps → App store** and select **Repositories**.
2. Add the repository URL:

   ```text
   https://github.com/trkenankement/aile-butcesi
   ```

3. Select **Aile Bütçesi → Install → Start**. The first build may take a few minutes. Enable the sidebar entry if desired.

If switching to a different repository URL or local installation, use JSON export and restore rather than assuming data is shared.

## Local installation

1. Build the package on your computer:

   ```bash
   python deployment/home-assistant-addon/paketle.py
   ```

2. Enable the Home Assistant Samba share and open the `local_apps` shared directory (`addons` on installations that use that name).
3. Extract the ZIP and copy the `aile_butcesi` directory into that share.
4. Under **Settings → Apps → App store**, check for updates. Find the local app, install and start it.

For updates, replace the local source directory and select Update or Rebuild. Application data remains in `/data`.

See [app documentation](../../DOCS.md) for setup, backup, recovery and security.
