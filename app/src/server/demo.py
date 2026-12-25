"""Uydurma bir aileyle deneme. Ayrı bir veri klasörü kullanır, gerçek kayıtlara dokunmaz.
Giriş şifreleri ilk kurulumda yazılır ve giriş ekranında görünür.

    python app/src/server/demo.py            örnek aileyi ilk seferde kurar, sunucuyu açar
    python app/src/server/demo.py --yenile   deneme verisini silip bugüne göre yeniden kurar
    python app/src/server/demo.py --ac       sunucu açılınca tarayıcıyı da açar
"""
from __future__ import annotations

import os
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parents[3] / "local-data" / "deneme"
# Ortamda başka bir klasör yazsa bile deneme kendi klasöründe çalışır; --yenile yalnız buradaki veritabanını siler.
os.environ["AILE_BUTCESI_DATA_DIR"] = str(DEMO_DIR)
os.environ.setdefault("AILE_BUTCESI_PORT", "8766")

import access  # noqa: E402
import config  # noqa: E402  (ayarlarını yukarıdaki ortamdan okur)
import db  # noqa: E402
import seed_demo_data  # noqa: E402
import server  # noqa: E402


def has_demo_login() -> bool:
    """Klasördeki veri, şifreleri bilinen örnek aile mi?"""
    with db.database() as connection:
        admins = {row["name"]: row["pin_hash"] for row in access.admin_members(connection)}
    return all(admins.get(name) is not None and access.secret_matches(seed_demo_data.DEMO_ADMIN_PASSWORD, admins[name])
               for name in seed_demo_data.DEMO_ADMINS)


def already_running() -> bool:
    """Deneme adresinde Aile Bütçesi yanıt veriyor mu? İstek bu bilgisayardan çıkmaz."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{config.PORT}/api/session", timeout=2) as response:
            return b'"has_admin"' in response.read(65536)
    except (OSError, ValueError):
        return False


def open_when_ready() -> None:
    for _ in range(100):
        if already_running():
            webbrowser.open(f"http://127.0.0.1:{config.PORT}")
            return
        time.sleep(0.2)


def main() -> None:
    if already_running():
        print(f"Deneme zaten açık: http://127.0.0.1:{config.PORT}")
        if "--ac" in sys.argv[1:]:
            webbrowser.open(f"http://127.0.0.1:{config.PORT}")
        return
    if "--yenile" in sys.argv[1:]:
        try:
            config.DATABASE_PATH.unlink(missing_ok=True)
        except PermissionError:
            raise SystemExit("Deneme veritabanı kullanımda. Önce açık olan deneme sunucusunu durdurun.") from None
    try:
        count = seed_demo_data.seed_family_demo()
    except RuntimeError:
        print("Deneme klasöründe kayıt var; olduğu gibi açılıyor. Baştan kurmak için --yenile ekleyin.")
    else:
        print(f"Örnek aile kuruldu: {count} uydurma işlem.")
    if has_demo_login():
        os.environ["AILE_BUTCESI_DEMO_HINT"] = seed_demo_data.DEMO_HINT
        print(seed_demo_data.DEMO_HINT)
    else:
        print("Bu klasördeki veri eski bir deneme. Üç yıllık yeni örnek aile için --yenile ekleyin.")
    if "--ac" in sys.argv[1:]:
        threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        server.run()
    except OSError as error:
        raise SystemExit(f"Deneme açılamadı: {config.PORT} numaralı kapıyı başka bir program kullanıyor olabilir. ({type(error).__name__})") from None


if __name__ == "__main__":
    main()
