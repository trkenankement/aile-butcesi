"""Aile Bütçesi sunucusu. Çalıştırma: python app/src/server/server.py

Modüller: config (ayarlar), db, backup, fields, ledger (işlemler), records, plan, investments, market,
balances, writes (yetkili yazma), family (ayar ve oturum), web (HTTP), access (giriş ve görünürlük)."""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer

import access
import config
import checkup
import demo_mode
import encryption
import recovery
import second_factor
import security_log
import vault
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
        if recovery.problem is None:
            daily_backup()
            checkup.run(force=False)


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
    daemon_threads = True
    # Sırada bekleyebilen bağlantı. Varsayılanı 5'tir; birkaç cihaz sayfayı birlikte açınca bazı dosyalar inmiyordu.
    request_queue_size = 128

    def handle_error(self, request: object, client_address: object) -> None:
        # Karşı tarafın kopardığı bağlantı bir uygulama hatası değildir; dökümü yazılmaz.
        error = sys.exc_info()[1]
        if isinstance(error, (ConnectionError, TimeoutError)):
            print(f"Bağlantı koptu: {type(error).__name__}")
        else:
            super().handle_error(request, client_address)

    # Windows'ta SO_REUSEADDR ikinci bir kopyanın aynı porta bağlanmasına izin verir; orada kapalıdır.
    allow_reuse_address = os.name != "nt"


def prepare() -> None:
    """Kayıtlar okunabilir olunca (açılışta ya da kilit açılınca) bir kez çalışır."""
    with using(config.DATABASE_PATH):
        initialize_database()
    if demo_active():
        try:
            initialize_database()
        except Exception as error:  # bozuk deneme verisi ailenin kayıtlarını kurtarma ekranına düşürmesin
            print(f"Demo verisi açılamadı ve silindi: {type(error).__name__}", file=sys.stderr)
            demo_mode.close_demo()
    if config.INGRESS_PROXY:
        apply_addon_options()
    if config.INGRESS_PROXY or config.network_access():
        with using(config.DATABASE_PATH), database() as connection:
            for name, code in access.codes_for_waiting_admins(connection):
                print(f"{name} henüz şifre belirlemedi. Giriş ekranında istenecek kod: {code}", flush=True)
    daily_backup()
    checkup.run()


def open_or_wait() -> None:
    vault.open_from_device()
    if vault.locked():
        print("Kayıtlar şifreli ve kilitli: uygulamayı açıp yönetici şifresini ya da kurtarma anahtarını yazın.")
    else:
        prepare()


def run() -> None:
    encryption.after_unlock = prepare
    recovery.restart = lambda: recovery.open_records(open_or_wait)
    recovery.restart()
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


def still_locked() -> bool:
    """Komut satırı ayrı bir süreçtir; şifreli kayıtları ancak anahtar bu cihazda saklanıyorsa açabilir."""
    if vault._key is None:
        vault.open_from_device()
    if vault._key is not None or not vault.encrypted():
        return False
    print("Kayıtlar şifreli. Uygulamayı yeniden başlatın; kilit ekranında kurtarma anahtarını yazıp "
          "\"Yönetici şifresini unuttum\" kutusunu işaretleyin.")
    return True


def reset_pin(name: str) -> None:
    """Yönetici PIN'ini unutursa: python app/src/server/server.py --pin-sifirla "Ad" """
    if still_locked():
        return
    demo_mode.close_demo()
    initialize_database()
    with database() as connection:
        row = connection.execute("SELECT id FROM members WHERE name = ? AND active = 1", (name,)).fetchone()
        code = None
        if row is not None:
            access.store_secret(connection, row["id"], None)
            second_factor.remove(connection, row["id"])
            security_log.add(connection, "secret_reset", row["id"])
            if access.has_admin(connection) or access.is_locked(connection):
                code = access.new_login_code(connection, row["id"])
    print(f"{name} adlı üye bulunamadı." if row is None else f"{name} adlı üyenin PIN'i kaldırıldı." + (f" Yeni girişte istenecek kod: {code}" if code else ""))


def reset_admin() -> None:
    """Yönetici şifresi unutulursa: python app/src/server/server.py --yonetici-sifirla
    Yönetici üyelerin şifresi kaldırılır, eski ayrı yönetici hesabı silinir; kayıtlara dokunulmaz."""
    if still_locked():
        return
    demo_mode.close_demo()
    initialize_database()
    with database() as connection:
        codes = access.clear_admin_secrets(connection)
        security_log.add(connection, "admin_reset")
    print("Yönetici şifresi sıfırlandı. Yönetici giriş ekranında adına dokunur, aşağıdaki kodu yazar ve yeni şifre belirler."
          if codes else "Yönetici şifresi sıfırlandı; yönetici üye olmadığı için kurulum ekranı gelir.")
    for name, code in codes:
        print(f"  {name}: {code}")


if __name__ == "__main__":
    if os.name != "nt":
        os.umask(0o077)  # kayıt ve yedek dosyalarını aynı bilgisayardaki başka kullanıcılar okuyamaz
    if sys.argv[1:2] == ["--pin-sifirla"] and len(sys.argv) == 3:
        reset_pin(sys.argv[2])
    elif sys.argv[1:] == ["--yonetici-sifirla"]:
        reset_admin()
    else:
        run()
