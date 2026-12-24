"""Aile Bütçesi sunucusu. Çalıştırma: python app/src/server/server.py

Modüller: config (ayarlar), db, backup, fields, ledger (işlemler), records, plan, investments, market,
balances, writes (yetkili yazma), family (ayar ve oturum), web (HTTP), access (giriş ve görünürlük)."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from http.server import ThreadingHTTPServer

import config
import demo_mode
from config import HOST, PORT
from db import backup_dir, daily_backup, database, demo_active, initialize_database, using
from web import RequestHandler

BACKUP_CHECK_SECONDS = 60 * 60

# Eski Windows konsolu Türkçe harfi yazamazsa program durmaz; yazılamayan harf "?" olur.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(errors="replace")


def keep_daily_backups(stop: threading.Event) -> None:
    """Uygulama günlerce açık kalırsa (ev sunucusu) her günün yedeği yine alınır."""
    while not stop.wait(BACKUP_CHECK_SECONDS):
        try:
            daily_backup()
        except (OSError, sqlite3.Error) as error:
            print(f"Günlük yedek alınamadı: {type(error).__name__}", file=sys.stderr)


def apply_addon_options() -> None:
    """Eklenti ayarı "yonetici_sifirla" açıldıysa yönetici hesabını bir kez kaldırır; kapatılınca yeniden kurulur."""
    done = config.DATA_DIR / "yonetici-sifirlandi"
    try:
        options = json.loads((config.DATA_DIR / "options.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(options, dict) or options.get("yonetici_sifirla") is not True:
        done.unlink(missing_ok=True)
    elif not done.exists():
        reset_admin()
        done.touch()


class Server(ThreadingHTTPServer):
    # Windows'ta SO_REUSEADDR ikinci bir kopyanın aynı porta bağlanmasına izin verir; orada kapalıdır.
    allow_reuse_address = os.name != "nt"


def run() -> None:
    with using(config.DATABASE_PATH):
        initialize_database()
    if demo_active():
        initialize_database()
    if config.INGRESS_PROXY:
        apply_addon_options()
    daily_backup()
    stop = threading.Event()
    threading.Thread(target=keep_daily_backups, args=(stop,), daemon=True).start()
    server = Server((HOST, PORT), RequestHandler)
    note = f" (yalnız {config.INGRESS_PROXY} adresinden)" if config.INGRESS_PROXY else \
        " (ev ağına açık; tarayıcıya sunucunun IP adresini yazın)" if config.network_access() else ""
    print(f"Aile Bütçesi: http://{HOST}:{PORT}{note}")
    print("Veritabanı:", config.DATABASE_PATH)
    print("Yedekler:", backup_dir())
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


def reset_pin(name: str) -> None:
    """Yönetici PIN'ini unutursa: python app/src/server/server.py --pin-sifirla "Ad" """
    demo_mode.close_demo()
    initialize_database()
    with database() as connection:
        changed = connection.execute("UPDATE members SET pin_hash = NULL, has_password = 0 WHERE name = ?", (name,)).rowcount
    print(f"{name} adlı üyenin PIN'i kaldırıldı." if changed else f"{name} adlı üye bulunamadı.")


def reset_admin() -> None:
    """Yönetici şifresi unutulursa: python app/src/server/server.py --yonetici-sifirla
    Yönetici üyelerin şifresi kaldırılır, eski ayrı yönetici hesabı silinir; kayıtlara dokunulmaz."""
    demo_mode.close_demo()
    initialize_database()
    with database() as connection:
        connection.execute("DELETE FROM admin_account")
        connection.execute("UPDATE members SET pin_hash = NULL, has_password = 0"
                           " WHERE role_id IN (SELECT id FROM roles WHERE is_admin = 1)")
    print("Yönetici şifresi sıfırlandı. Yönetici giriş ekranında adına dokunup yeni şifre belirler; "
          "yönetici üye yoksa kurulum ekranı gelir.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--pin-sifirla"] and len(sys.argv) == 3:
        reset_pin(sys.argv[2])
    elif sys.argv[1:] == ["--yonetici-sifirla"]:
        reset_admin()
    else:
        run()
