# Docker installation

[English](README.md) | [Türkçe](README.tr.md) · [Home](../../README.md)

Run on a Linux server or NAS (64-bit ARM or x86-64) with Docker and Compose. For Home Assistant OS, use the [Home Assistant app](../home-assistant-addon/README.md).

## Install

```bash
git clone https://github.com/trkenankement/aile-butcesi.git
cd aile-butcesi/deployment/docker
docker compose up -d --build
```

Open `http://SERVER-IP:8765`. Set up the first administrator yourself. The service uses `restart: unless-stopped`.

The published image is available at `ghcr.io/trkenankement/aile-butcesi`. For a prebuilt image:

```bash
docker compose pull
docker compose up -d
```

## HTTPS (recommended)

The HTTPS Compose variant uses [Caddy](https://caddyserver.com). Stop the HTTP deployment without deleting its data volume before starting HTTPS.

1. Copy `ornek.env` to `.env`. Set `AILE_AD` to the server name or address, for example `AILE_AD=192.168.1.20`.
2. Start the HTTPS service:

   ```bash
   docker compose -f compose.https.yaml up -d --build
   ```

3. Use the corresponding HTTPS address. If port 443 is unavailable, set `AILE_HTTPS_PORT` in `.env`.

Caddy can use a local certificate authority. Trust the root certificate only on devices you control after verifying it belongs to your own server; do not bypass browser security warnings. Retrieve the local root certificate:

```bash
docker compose -f compose.https.yaml cp https:/data/caddy/pki/authorities/local/root.crt aile-kok.crt
```

Use `-f compose.https.yaml` consistently for commands when running this variant.

## Configuration

Copy:

```bash
cp ornek.env .env
```

| Setting | Purpose |
|---|---|
| `AILE_PORT` | HTTP port, default 8765 |
| `AILE_SAAT_DILIMI` | Application timezone, default Europe/Istanbul |
| `AILE_ADLAR` | Comma-separated server names if needed |
| `AILE_AD`, `AILE_HTTPS_PORT` | HTTPS server address and port |

Keep deployment configuration in `.env`, not by directly editing Compose files.

## Update and backups

```bash
git pull
docker compose up -d --build
```

Database records remain in the `aile-veri` volume. **Do not use `docker compose down -v` if keeping records.** The app makes daily backups; copy a backup to independent storage.

```bash
docker compose cp aile-butcesi:/data/yedekler ./yedekler
```

To migrate the budget from another installation, export JSON there and restore it from Settings on the destination as administrator.

## Administrator password recovery

Stop the service first because the data directory is locked while in use.

```bash
docker compose stop
docker compose run --rm aile-butcesi python3 -B /opt/aile/app/src/server/server.py --yonetici-sifirla
docker compose up -d
```

The recovery command prints the administrator name and a recovery code. Complete the reset at the application login screen. Data is not deleted.

## Network security

Use HTTPS on the local network and do not forward the application port directly to the internet. For remote access, use a trusted private VPN. Authentication is required to read data. If configuring your own reverse proxy, use the documented `AILE_BUTCESI_TRUSTED_PROXY` setting and ensure the proxy appends the connecting address to `X-Forwarded-For`. See [Privacy](../../docs/privacy.md) and [Architecture](../../docs/architecture.md).
